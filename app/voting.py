from flask import Blueprint, render_template, flash, redirect, url_for, request, jsonify
from flask_login import login_required, current_user
from app import db, socketio
from app.models import Election, Position, Candidate, Vote, AuditLog
from datetime import datetime
from flask_socketio import emit

voting_bp = Blueprint('voting', __name__)

@voting_bp.route('/dashboard')
@login_required
def dashboard():
    # Check payment status
    if current_user.payment_status != 'Paid':
        flash('⚠️ Please complete your payment to access the dashboard.', 'warning')
        return redirect(url_for('user_mgmt.validate_member'))
    
    # Check if user is active and verified
    if not current_user.is_active or not current_user.is_verified:
        flash('Your account is not active or verified. Please contact support.', 'error')
        return redirect(url_for('auth.logout'))
    
    now = datetime.utcnow()
    
    # Get active elections
    active_elections = Election.query.filter(
        Election.start_date <= now,
        Election.end_date >= now,
        Election.is_active == True
    ).all()
    
    # Get upcoming elections
    upcoming_elections = Election.query.filter(
        Election.start_date > now,
        Election.is_active == True
    ).all()
    
    # Get past elections
    past_elections = Election.query.filter(
        Election.end_date < now
    ).order_by(Election.end_date.desc()).limit(5).all()
    
    # Check which elections user has already voted in
    voted_elections = [v.election_id for v in Vote.query.filter_by(voter_id=current_user.id).all()]
    
    return render_template('dashboard.html', 
                         active_elections=active_elections,
                         upcoming_elections=upcoming_elections,
                         past_elections=past_elections,
                         user=current_user,
                         voted_elections=voted_elections,
                         now=now)

@voting_bp.route('/election/<int:election_id>')
@login_required
def view_election(election_id):
    # Check payment status
    if current_user.payment_status != 'Paid':
        flash('⚠️ Please complete your payment to vote.', 'warning')
        return redirect(url_for('user_mgmt.validate_member'))
    
    election = Election.query.get_or_404(election_id)
    
    # Check if user has already voted
    has_voted = Vote.query.filter_by(
        voter_id=current_user.id,
        election_id=election_id
    ).first() is not None
    
    if has_voted:
        flash('You have already voted in this election', 'warning')
        return redirect(url_for('voting.results', election_id=election_id))
    
    # Check if election is active
    now = datetime.utcnow()
    if now < election.start_date:
        flash('This election has not started yet', 'warning')
        return redirect(url_for('voting.dashboard'))
    
    if now > election.end_date:
        flash('This election has ended', 'warning')
        return redirect(url_for('voting.results', election_id=election_id))
    
    if not election.is_active:
        flash('This election is not active', 'warning')
        return redirect(url_for('voting.dashboard'))
    
    # Check if user can vote
    can_vote = verify_voter_eligibility(current_user, election)
    
    if not can_vote:
        flash('You are not eligible to vote in this election', 'error')
        return redirect(url_for('voting.dashboard'))
    
    # Get positions and candidates
    positions = Position.query.filter_by(election_id=election_id).order_by(Position.priority).all()
    
    for position in positions:
        position.candidates = Candidate.query.filter_by(
            position_id=position.id,
            is_active=True
        ).order_by(Candidate.name).all()
    
    return render_template('vote.html', 
                         election=election, 
                         positions=positions,
                         can_vote=can_vote,
                         has_voted=has_voted,
                         now=now)
@voting_bp.route('/cast-vote/<int:election_id>', methods=['POST'])
@login_required
def cast_vote(election_id):
    # Check payment status
    if current_user.payment_status != 'Paid':
        flash('⚠️ Please complete your payment to vote.', 'warning')
        return redirect(url_for('user_mgmt.validate_member'))
    
    election = Election.query.get_or_404(election_id)
    
    # Verify eligibility
    if not verify_voter_eligibility(current_user, election):
        flash('You are not eligible to vote in this election', 'error')
        return redirect(url_for('voting.dashboard'))
    
    # Check if already voted
    existing_vote = Vote.query.filter_by(
        voter_id=current_user.id,
        election_id=election_id
    ).first()
    
    if existing_vote:
        flash('You have already voted in this election', 'error')
        return redirect(url_for('voting.results', election_id=election_id))
    
    # Process votes
    votes_cast = 0
    
    for key, value in request.form.items():
        if key.startswith('position_'):
            position_id = int(key.split('_')[1])
            candidate_id = int(value)
            
            # Verify candidate belongs to position
            candidate = Candidate.query.get(candidate_id)
            if not candidate or candidate.position_id != position_id:
                continue
            
            # Create vote with position_id parameter
            vote = Vote(
                voter_id=current_user.id,
                election_id=election_id,
                candidate_id=candidate_id,
                position_id=position_id,
                ip_address=request.remote_addr
            )
            db.session.add(vote)
            votes_cast += 1
    
    if votes_cast > 0:
        # Mark user as voted
        current_user.has_voted = True
        db.session.commit()
        
        # Log voting activity
        audit = AuditLog(
            user_id=current_user.id,
            action='CAST_VOTE',
            details=f'Voted in election {election_id}',
            ip_address=request.remote_addr
        )
        db.session.add(audit)
        db.session.commit()
        
        # Emit real-time update via Socket.IO
        from app import socketio
        socketio.emit('vote_update', {
            'election_id': election_id,
            'message': f'New vote cast in {election.title}',
            'timestamp': datetime.utcnow().isoformat()
        }, room=f'election_{election_id}')
        
        flash('Your vote has been recorded successfully!', 'success')
    else:
        flash('No valid votes were cast', 'error')
    
    return redirect(url_for('voting.results', election_id=election_id))
@voting_bp.route('/results/<int:election_id>')
def results(election_id):
    election = Election.query.get_or_404(election_id)
    
    # Get results for each position
    positions = Position.query.filter_by(election_id=election_id).order_by(Position.priority).all()
    results = {}
    total_votes = Vote.query.filter_by(election_id=election_id).count()
    
    for position in positions:
        candidates = Candidate.query.filter_by(position_id=position.id, is_active=True).all()
        position_results = []
        
        for candidate in candidates:
            vote_count = Vote.query.filter_by(
                election_id=election_id,
                candidate_id=candidate.id
            ).count()
            
            percentage = (vote_count / total_votes * 100) if total_votes > 0 else 0
            
            position_results.append({
                'id': candidate.id,
                'name': candidate.name,
                'party': candidate.party or 'Independent',
                'photo_url': candidate.photo_url,
                'votes': vote_count,
                'percentage': round(percentage, 2)
            })
        
        # Sort by votes descending
        position_results.sort(key=lambda x: x['votes'], reverse=True)
        results[position.title] = {
            'position_id': position.id,
            'candidates': position_results,
            'total_votes': total_votes
        }
    
    return render_template('results.html', 
                         election=election, 
                         results=results, 
                         total_votes=total_votes,
                         now=datetime.utcnow())
@voting_bp.route('/api/results/<int:election_id>')
def api_results(election_id):
    """API endpoint for real-time results"""
    election = Election.query.get_or_404(election_id)
    
    positions = Position.query.filter_by(election_id=election_id).all()
    results_data = {}
    
    for position in positions:
        candidates = Candidate.query.filter_by(position_id=position.id).all()
        candidates_data = []
        
        for candidate in candidates:
            vote_count = Vote.query.filter_by(
                election_id=election_id,
                candidate_id=candidate.id
            ).count()
            
            candidates_data.append({
                'id': candidate.id,
                'name': candidate.name,
                'party': candidate.party or 'Independent',
                'votes': vote_count
            })
        
        results_data[position.title] = {
            'position_id': position.id,
            'candidates': candidates_data
        }
    
    return jsonify(results_data)

def verify_voter_eligibility(user, election):
    """Check if user is eligible to vote in election"""
    # Check if user is active and verified
    if not user.is_active or not user.is_verified:
        return False
    
    # Check if user has paid
    if user.payment_status != 'Paid':
        return False
    
    # Check if user has already voted
    existing_vote = Vote.query.filter_by(
        voter_id=user.id,
        election_id=election.id
    ).first()
    if existing_vote:
        return False
    
    # Check election timing
    now = datetime.utcnow()
    if now < election.start_date or now > election.end_date:
        return False
    
    return True

# Socket.IO event for joining election room
@socketio.on('join_election')
def handle_join_election(data):
    election_id = data.get('election_id')
    if election_id:
        join_room(f'election_{election_id}')
        print(f"Client joined election_{election_id}")