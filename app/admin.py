from flask import Blueprint, render_template, request
from flask_login import login_required, current_user
from app import db
from app.models import User, Election, Vote, AuditLog, SystemSettings
from datetime import datetime

admin_bp = Blueprint('admin', __name__)

@admin_bp.route('/dashboard')
@login_required
def dashboard():
    # Check if user is admin or super admin
    if current_user.role not in ['super_admin', 'admin']:
        return "Access Denied. Admin privileges required.", 403
    
    # Get statistics for dashboard
    total_users = User.query.count()
    total_voters = User.query.filter_by(role='voter').count()
    total_admins = User.query.filter_by(role='admin').count()
    total_super_admins = User.query.filter_by(role='super_admin').count()
    
    # Payment statistics
    paid_users = User.query.filter_by(payment_status='Paid').count()
    pending_payment = User.query.filter_by(payment_status='Pending').count()
    
    # Election statistics
    active_elections = Election.query.filter(
        Election.start_date <= datetime.utcnow(),
        Election.end_date >= datetime.utcnow(),
        Election.is_active == True
    ).count()
    
    total_elections = Election.query.count()
    total_votes = Vote.query.count()
    
    # Verified vs unverified users
    verified_users = User.query.filter_by(is_verified=True).count()
    unverified_users = total_users - verified_users
    
    # OTP Statistics
    otp_enabled_users = User.query.filter_by(email_otp_enabled=True).count()
    otp_disabled_users = total_users - otp_enabled_users
    
    # Recent activities
    recent_activities = AuditLog.query.order_by(AuditLog.timestamp.desc()).limit(10).all()
    
    # Recent registrations
    recent_users = User.query.order_by(User.created_at.desc()).limit(5).all()
    
    # Vote turnout by election
    elections_with_turnout = []
    elections = Election.query.all()
    for election in elections:
        vote_count = Vote.query.filter_by(election_id=election.id).count()
        total_eligible = User.query.count()
        turnout_percentage = (vote_count / total_eligible * 100) if total_eligible > 0 else 0
        elections_with_turnout.append({
            'title': election.title,
            'vote_count': vote_count,
            'turnout': round(turnout_percentage, 2)
        })
    
    # Get system OTP setting
    system_otp_enabled = SystemSettings.get('email_otp_enabled', 'true') == 'true'
    
    return render_template('admin.html',
                         total_users=total_users,
                         total_voters=total_voters,
                         total_admins=total_admins,
                         total_super_admins=total_super_admins,
                         paid_users=paid_users,
                         pending_payment=pending_payment,
                         active_elections=active_elections,
                         total_elections=total_elections,
                         total_votes=total_votes,
                         verified_users=verified_users,
                         unverified_users=unverified_users,
                         otp_enabled_users=otp_enabled_users,
                         otp_disabled_users=otp_disabled_users,
                         system_otp_enabled=system_otp_enabled,
                         recent_activities=recent_activities,
                         recent_users=recent_users,
                         elections_with_turnout=elections_with_turnout)

@admin_bp.route('/system-stats')
@login_required
def system_stats():
    if current_user.role not in ['super_admin', 'admin']:
        return "Access Denied", 403
    
    # Get detailed statistics
    stats = {
        'users': {
            'total': User.query.count(),
            'verified': User.query.filter_by(is_verified=True).count(),
            'unverified': User.query.filter_by(is_verified=False).count(),
            'voters': User.query.filter_by(role='voter').count(),
            'admins': User.query.filter_by(role='admin').count(),
            'super_admins': User.query.filter_by(role='super_admin').count(),
            'otp_enabled': User.query.filter_by(email_otp_enabled=True).count(),
            'otp_disabled': User.query.filter_by(email_otp_enabled=False).count()
        },
        'payments': {
            'paid': User.query.filter_by(payment_status='Paid').count(),
            'pending': User.query.filter_by(payment_status='Pending').count(),
            'failed': User.query.filter_by(payment_status='Failed').count()
        },
        'elections': {
            'total': Election.query.count(),
            'active': Election.query.filter_by(is_active=True).count(),
            'completed': Election.query.filter(Election.end_date < datetime.utcnow()).count(),
            'upcoming': Election.query.filter(Election.start_date > datetime.utcnow()).count()
        },
        'voting': {
            'total_votes': Vote.query.count(),
            'unique_voters': db.session.query(Vote.voter_id).distinct().count()
        }
    }
    
    return render_template('admin_stats.html', stats=stats)

@admin_bp.route('/audit-logs')
@login_required
def audit_logs():
    if current_user.role not in ['super_admin', 'admin']:
        return "Access Denied", 403
    
    page = request.args.get('page', 1, type=int)
    per_page = 50
    
    logs = AuditLog.query.order_by(AuditLog.timestamp.desc()).paginate(page=page, per_page=per_page)
    
    return render_template('audit_logs.html', logs=logs)