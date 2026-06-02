from flask import Blueprint, render_template, request, flash, redirect, url_for, jsonify
from flask_login import login_required, current_user
from datetime import datetime
import pytz
from apscheduler.schedulers.background import BackgroundScheduler
import atexit
import os
from werkzeug.utils import secure_filename

# Create blueprint
election_bp = Blueprint('election', __name__)

# Set timezone (Africa/Lagos - West African Time)
LOCAL_TIMEZONE = pytz.timezone('Africa/Lagos')

# Configure upload settings
UPLOAD_FOLDER = 'static/uploads/candidates'
ALLOWED_EXTENSIONS = {'png', 'jpg', 'jpeg', 'gif'}

def allowed_file(filename):
    """Check if file has an allowed extension"""
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS

def get_local_time():
    """Get current local time as naive datetime for database storage"""
    return datetime.now(LOCAL_TIMEZONE).replace(tzinfo=None)

def make_naive(dt):
    """Convert timezone-aware datetime to naive"""
    if dt is None:
        return None
    if dt.tzinfo is not None:
        return dt.replace(tzinfo=None)
    return dt

# Background task to check and update election status
def check_and_update_election_status():
    """Background task to check and update election status based on end date"""
    try:
        from app import db
        from app.models import Election
        
        now_local = get_local_time()
        
        # Find active elections that have ended
        ended_elections = Election.query.filter(
            Election.is_active == True,
            Election.end_date <= now_local
        ).all()
        
        for election in ended_elections:
            election.is_active = False
            print(f"📢 Election '{election.title}' automatically deactivated (ended at {election.end_date})")
        
        if ended_elections:
            db.session.commit()
            print(f"✅ Deactivated {len(ended_elections)} expired elections")
    except Exception as e:
        print(f"Error checking elections: {e}")

# Run scheduled check with app context
def run_scheduled_check():
    """Run the election status check with proper app context"""
    try:
        from app import create_app
        app = create_app()
        with app.app_context():
            check_and_update_election_status()
    except Exception as e:
        print(f"Scheduler error: {e}")

# Initialize scheduler
scheduler = BackgroundScheduler()
scheduler.add_job(func=run_scheduled_check, trigger="interval", minutes=1)
scheduler.start()
atexit.register(lambda: scheduler.shutdown())
print("✅ Election status checker started (runs every minute)")

@election_bp.route('/manage')
@login_required
def manage_elections():
    from app import db
    from app.models import Election
    
    if current_user.role not in ['super_admin', 'admin']:
        flash('Access denied. Admin privileges required.', 'error')
        return redirect(url_for('voting.dashboard'))
    
    # Get current local time as naive
    now_local = get_local_time()
    
    # IMMEDIATE CHECK: Update expired elections before displaying
    expired_elections = Election.query.filter(
        Election.is_active == True,
        Election.end_date <= now_local
    ).all()
    
    for election in expired_elections:
        election.is_active = False
        print(f"📢 Election '{election.title}' automatically deactivated on page load")
    
    if expired_elections:
        db.session.commit()
        flash(f"✅ {len(expired_elections)} expired election(s) have been deactivated", 'info')
    
    elections = Election.query.order_by(Election.created_at.desc()).all()
    
    # Convert to local time for display
    for election in elections:
        if election.start_date:
            election.start_date = election.start_date.replace(tzinfo=None)
        if election.end_date:
            election.end_date = election.end_date.replace(tzinfo=None)
    
    return render_template('manage_elections.html', elections=elections, now=now_local)

@election_bp.route('/create', methods=['GET', 'POST'])
@login_required
def create_election():
    from app import db
    from app.models import Election
    
    if current_user.role not in ['super_admin', 'admin']:
        flash('Access denied. Admin privileges required.', 'error')
        return redirect(url_for('voting.dashboard'))
    
    if request.method == 'POST':
        title = request.form.get('title')
        description = request.form.get('description')
        election_type = request.form.get('election_type')
        start_date_str = request.form.get('start_date')
        end_date_str = request.form.get('end_date')
        
        # Parse dates as naive (from form input)
        start_date = datetime.strptime(start_date_str, '%Y-%m-%dT%H:%M')
        end_date = datetime.strptime(end_date_str, '%Y-%m-%dT%H:%M')
        
        if start_date >= end_date:
            flash('End date must be after start date', 'error')
            return redirect(url_for('election.create_election'))
        
        election = Election(
            title=title,
            description=description,
            election_type=election_type,
            start_date=start_date,
            end_date=end_date,
            is_active=True,
            created_by=current_user.id
        )
        
        db.session.add(election)
        db.session.commit()
        
        flash(f'✅ Election "{title}" created successfully!', 'success')
        return redirect(url_for('election.manage_elections'))
    
    return render_template('create_election.html')

@election_bp.route('/edit/<int:election_id>', methods=['GET', 'POST'])
@login_required
def edit_election(election_id):
    from app import db
    from app.models import Election
    
    if current_user.role not in ['super_admin', 'admin']:
        flash('Access denied. Admin privileges required.', 'error')
        return redirect(url_for('voting.dashboard'))
    
    election = Election.query.get_or_404(election_id)
    
    if request.method == 'POST':
        election.title = request.form.get('title')
        election.description = request.form.get('description')
        election.election_type = request.form.get('election_type')
        
        start_date = datetime.strptime(request.form.get('start_date'), '%Y-%m-%dT%H:%M')
        end_date = datetime.strptime(request.form.get('end_date'), '%Y-%m-%dT%H:%M')
        
        election.start_date = start_date
        election.end_date = end_date
        election.is_active = request.form.get('is_active') == 'on'
        
        db.session.commit()
        flash('✅ Election updated successfully!', 'success')
        return redirect(url_for('election.manage_elections'))
    
    # Convert to naive for display
    if election.start_date and election.start_date.tzinfo:
        election.start_date = election.start_date.replace(tzinfo=None)
    if election.end_date and election.end_date.tzinfo:
        election.end_date = election.end_date.replace(tzinfo=None)
    
    return render_template('edit_election.html', election=election)

@election_bp.route('/delete/<int:election_id>')
@login_required
def delete_election(election_id):
    from app import db
    from app.models import Election
    
    if current_user.role != 'super_admin':
        flash('Only Super Admin can delete elections', 'error')
        return redirect(url_for('election.manage_elections'))
    
    election = Election.query.get_or_404(election_id)
    title = election.title
    
    db.session.delete(election)
    db.session.commit()
    
    flash(f'✅ Election "{title}" deleted successfully!', 'success')
    return redirect(url_for('election.manage_elections'))

@election_bp.route('/<int:election_id>/positions')
@login_required
def manage_positions(election_id):
    from app import db
    from app.models import Election, Position
    
    if current_user.role not in ['super_admin', 'admin']:
        flash('Access denied. Admin privileges required.', 'error')
        return redirect(url_for('voting.dashboard'))
    
    election = Election.query.get_or_404(election_id)
    if election.start_date and election.start_date.tzinfo:
        election.start_date = election.start_date.replace(tzinfo=None)
    if election.end_date and election.end_date.tzinfo:
        election.end_date = election.end_date.replace(tzinfo=None)
    
    positions = Position.query.filter_by(election_id=election_id).order_by(Position.priority).all()
    return render_template('manage_positions.html', election=election, positions=positions)

@election_bp.route('/<int:election_id>/add-position', methods=['POST'])
@login_required
def add_position(election_id):
    from app import db
    from app.models import Position
    
    if current_user.role not in ['super_admin', 'admin']:
        flash('Access denied. Admin privileges required.', 'error')
        return redirect(url_for('voting.dashboard'))
    
    title = request.form.get('title')
    description = request.form.get('description')
    max_votes = request.form.get('max_votes', 1, type=int)
    priority = request.form.get('priority', 0, type=int)
    
    position = Position(
        election_id=election_id,
        title=title,
        description=description,
        max_votes=max_votes,
        priority=priority
    )
    
    db.session.add(position)
    db.session.commit()
    
    flash(f'✅ Position "{title}" added successfully!', 'success')
    return redirect(url_for('election.manage_positions', election_id=election_id))

@election_bp.route('/edit-position/<int:position_id>', methods=['POST'])
@login_required
def edit_position(position_id):
    from app import db
    from app.models import Position
    
    if current_user.role not in ['super_admin', 'admin']:
        flash('Access denied. Admin privileges required.', 'error')
        return redirect(url_for('voting.dashboard'))
    
    position = Position.query.get_or_404(position_id)
    
    position.title = request.form.get('title')
    position.description = request.form.get('description')
    position.max_votes = request.form.get('max_votes', 1, type=int)
    position.priority = request.form.get('priority', 0, type=int)
    
    db.session.commit()
    flash('✅ Position updated successfully!', 'success')
    return redirect(url_for('election.manage_positions', election_id=position.election_id))

@election_bp.route('/delete-position/<int:position_id>')
@login_required
def delete_position(position_id):
    from app import db
    from app.models import Position
    
    if current_user.role != 'super_admin':
        flash('Only Super Admin can delete positions', 'error')
        return redirect(url_for('election.manage_elections'))
    
    position = Position.query.get_or_404(position_id)
    election_id = position.election_id
    
    db.session.delete(position)
    db.session.commit()
    
    flash('✅ Position deleted successfully!', 'success')
    return redirect(url_for('election.manage_positions', election_id=election_id))

@election_bp.route('/<int:election_id>/candidates')
@login_required
def manage_candidates(election_id):
    from app import db
    from app.models import Election, Position, Candidate, User
    
    if current_user.role not in ['super_admin', 'admin']:
        flash('Access denied. Admin privileges required.', 'error')
        return redirect(url_for('voting.dashboard'))
    
    election = Election.query.get_or_404(election_id)
    
    positions = Position.query.filter_by(election_id=election_id).all()
    
    candidates_by_position = {}
    for position in positions:
        candidates_by_position[position] = Candidate.query.filter_by(
            position_id=position.id, 
            election_id=election_id
        ).all()
    
    # Get all active users for the dropdown
    all_users = User.query.filter_by(is_active=True).order_by(User.full_name).all()
    
    return render_template('manage_candidates.html', 
                         election=election, 
                         positions=positions,
                         candidates_by_position=candidates_by_position,
                         all_users=all_users)

@election_bp.route('/add-candidate', methods=['POST'])
@login_required
def add_candidate():
    from app import db
    from app.models import Candidate, Position, User
    
    if current_user.role not in ['super_admin', 'admin']:
        flash('Access denied. Admin privileges required.', 'error')
        return redirect(url_for('voting.dashboard'))
    
    position_id = request.form.get('position_id', type=int)
    user_id = request.form.get('user_id', type=int)
    party = request.form.get('party')
    biography = request.form.get('biography')
    manifesto_url = request.form.get('manifesto_url')
    is_active = request.form.get('is_active') == 'true'
    
    position = Position.query.get_or_404(position_id)
    
    # Get user name from database if user_id is provided
    name = None
    if user_id:
        user = User.query.get(user_id)
        if user:
            name = user.full_name
    
    if not name:
        flash('Please select a valid user from the dropdown', 'error')
        return redirect(url_for('election.manage_candidates', election_id=position.election_id))
    
    candidate = Candidate(
        position_id=position_id,
        election_id=position.election_id,
        name=name,
        party=party,
        biography=biography,
        manifesto_url=manifesto_url,
        is_active=is_active
    )
    
    db.session.add(candidate)
    db.session.commit()
    
    # Handle photo upload
    if 'photo' in request.files:
        photo = request.files['photo']
        if photo and photo.filename != '' and allowed_file(photo.filename):
            # Create upload directory if it doesn't exist
            os.makedirs(UPLOAD_FOLDER, exist_ok=True)
            
            # Secure the filename and save
            filename = secure_filename(f"candidate_{candidate.id}_{photo.filename}")
            filepath = os.path.join(UPLOAD_FOLDER, filename)
            photo.save(filepath)
            
            # Update candidate with photo URL
            candidate.photo_url = f'/{UPLOAD_FOLDER}/{filename}'
            db.session.commit()
    
    flash(f'✅ Candidate "{name}" added successfully!', 'success')
    return redirect(url_for('election.manage_candidates', election_id=position.election_id))

@election_bp.route('/edit-candidate/<int:candidate_id>', methods=['POST'])
@login_required
def edit_candidate(candidate_id):
    from app import db
    from app.models import Candidate
    
    if current_user.role not in ['super_admin', 'admin']:
        flash('Access denied. Admin privileges required.', 'error')
        return redirect(url_for('voting.dashboard'))
    
    candidate = Candidate.query.get_or_404(candidate_id)
    
    candidate.party = request.form.get('party')
    candidate.biography = request.form.get('biography')
    candidate.manifesto_url = request.form.get('manifesto_url')
    candidate.is_active = request.form.get('is_active') == 'on'
    
    # Handle photo upload
    if 'photo' in request.files:
        photo = request.files['photo']
        if photo and photo.filename != '' and allowed_file(photo.filename):
            # Delete old photo if exists
            if candidate.photo_url:
                old_photo_path = candidate.photo_url.lstrip('/')
                if os.path.exists(old_photo_path):
                    os.remove(old_photo_path)
            
            # Create upload directory if it doesn't exist
            os.makedirs(UPLOAD_FOLDER, exist_ok=True)
            
            # Secure the filename and save
            filename = secure_filename(f"candidate_{candidate.id}_{photo.filename}")
            filepath = os.path.join(UPLOAD_FOLDER, filename)
            photo.save(filepath)
            
            # Update candidate with photo URL
            candidate.photo_url = f'/{UPLOAD_FOLDER}/{filename}'
    
    db.session.commit()
    flash('✅ Candidate updated successfully!', 'success')
    return redirect(url_for('election.manage_candidates', election_id=candidate.election_id))

@election_bp.route('/delete-candidate/<int:candidate_id>')
@login_required
def delete_candidate(candidate_id):
    from app import db
    from app.models import Candidate
    import os
    
    if current_user.role != 'super_admin':
        flash('Only Super Admin can delete candidates', 'error')
        return redirect(url_for('election.manage_elections'))
    
    candidate = Candidate.query.get_or_404(candidate_id)
    election_id = candidate.election_id
    
    # Delete candidate photo if exists
    if candidate.photo_url:
        photo_path = candidate.photo_url.lstrip('/')
        if os.path.exists(photo_path):
            os.remove(photo_path)
    
    db.session.delete(candidate)
    db.session.commit()
    
    flash('✅ Candidate deleted successfully!', 'success')
    return redirect(url_for('election.manage_candidates', election_id=election_id))

@election_bp.route('/toggle-status/<int:election_id>')
@login_required
def toggle_status(election_id):
    from app import db
    from app.models import Election
    
    if current_user.role not in ['super_admin', 'admin']:
        flash('Access denied. Admin privileges required.', 'error')
        return redirect(url_for('voting.dashboard'))
    
    election = Election.query.get_or_404(election_id)
    election.is_active = not election.is_active
    db.session.commit()
    
    status = "activated" if election.is_active else "deactivated"
    flash(f'Election {status}!', 'success')
    return redirect(url_for('election.manage_elections'))

@election_bp.route('/check-status')
@login_required
def check_status():
    """Manually check and update election status"""
    from app import db
    from app.models import Election
    
    if current_user.role not in ['super_admin', 'admin']:
        flash('Access denied', 'error')
        return redirect(url_for('voting.dashboard'))
    
    now_local = get_local_time()
    
    # Find active elections that have ended
    ended_elections = Election.query.filter(
        Election.is_active == True,
        Election.end_date <= now_local
    ).all()
    
    count = 0
    for election in ended_elections:
        election.is_active = False
        count += 1
    
    if count > 0:
        db.session.commit()
        flash(f'✅ {count} expired election(s) have been deactivated', 'success')
    else:
        flash('No expired elections found', 'info')
    
    return redirect(url_for('election.manage_elections'))

@election_bp.route('/search-users')
@login_required
def search_users():
    """Search for users to add as candidates"""
    from app.models import User
    
    if current_user.role not in ['super_admin', 'admin']:
        return jsonify({'error': 'Access denied'}), 403
    
    search_term = request.args.get('q', '')
    
    if len(search_term) < 2:
        return jsonify({'users': []})
    
    # Search users by various fields
    users = User.query.filter(
        (User.full_name.ilike(f'%{search_term}%')) |
        (User.email.ilike(f'%{search_term}%')) |
        (User.member_id.ilike(f'%{search_term}%')) |
        (User.voter_id.ilike(f'%{search_term}%'))
    ).limit(10).all()
    
    results = []
    for user in users:
        results.append({
            'id': user.id,
            'full_name': user.full_name,
            'email': user.email,
            'member_id': user.member_id,
            'voter_id': user.voter_id
        })
    
    return jsonify({'users': results})

@election_bp.route('/test')
def test():
    return "Election blueprint is working!"