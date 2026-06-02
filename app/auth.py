from flask import Blueprint, render_template, redirect, url_for, flash, request, session
from flask_login import login_user, logout_user, login_required, current_user
from werkzeug.security import generate_password_hash, check_password_hash
from app import db
from app.models import User, AuditLog, SystemSettings
from datetime import datetime, timedelta
from functools import wraps
import re

auth_bp = Blueprint('auth', __name__)

def payment_verified_required(f):
    """Decorator to check if user has paid before accessing protected routes"""
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if current_user.is_authenticated:
            if current_user.payment_status != 'Paid':
                flash('⚠️ Please complete your payment before accessing this page.', 'warning')
                return redirect(url_for('user_mgmt.validate_member'))
        return f(*args, **kwargs)
    return decorated_function

@auth_bp.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        email = request.form.get('email')
        password = request.form.get('password')
        
        user = User.query.filter_by(email=email).first()
        
        # Check if user exists
        if not user:
            flash('Invalid email or password', 'error')
            return render_template('login.html')
        
        # Check if user is active
        if not user.is_active:
            flash('Your account is deactivated. Please contact support.', 'error')
            return render_template('login.html')
        
        # CHECK PAYMENT STATUS FIRST - Before checking password
        if user.payment_status == 'Pending':
            flash('⚠️ PAYMENT PENDING! Please complete your payment before logging in.', 'warning')
            return redirect(url_for('user_mgmt.validate_member'))
        elif user.payment_status == 'Failed':
            flash('❌ PAYMENT FAILED! Please complete your payment before logging in.', 'error')
            return redirect(url_for('user_mgmt.validate_member'))
        elif user.payment_status != 'Paid':
            flash(f'❌ Invalid payment status: {user.payment_status}. Please contact support.', 'error')
            return redirect(url_for('user_mgmt.validate_member'))
        
        # Check password
        if check_password_hash(user.password_hash, password):
            # Login directly - NO OTP
            login_user(user)
            user.last_login = datetime.utcnow()
            db.session.commit()
            
            # Log the login
            audit = AuditLog(
                user_id=user.id,
                action='LOGIN',
                details=f'User logged in from {request.remote_addr}',
                ip_address=request.remote_addr
            )
            db.session.add(audit)
            db.session.commit()
            
            flash('Logged in successfully!', 'success')
            next_page = request.args.get('next')
            if next_page:
                return redirect(next_page)
            return redirect(url_for('voting.dashboard'))
        else:
            flash('Invalid email or password', 'error')
    
    return render_template('login.html')

# OTP routes - kept but disabled (will never be called)
@auth_bp.route('/verify-otp', methods=['GET', 'POST'])
def verify_otp():
    # OTP is disabled - redirect to login
    flash('OTP verification is disabled. Please login directly.', 'info')
    return redirect(url_for('auth.login'))

@auth_bp.route('/resend-otp')
def resend_otp():
    # OTP is disabled - redirect to login
    flash('OTP verification is disabled. Please login directly.', 'info')
    return redirect(url_for('auth.login'))

@auth_bp.route('/toggle-otp')
@login_required
def toggle_otp():
    # OTP is disabled - inform user
    flash('OTP feature is currently disabled system-wide.', 'info')
    return redirect(url_for('voting.dashboard'))

@auth_bp.route('/admin/toggle-system-otp')
@login_required
def admin_toggle_system_otp():
    # OTP is disabled - inform user
    if current_user.role != 'super_admin':
        flash('Access denied. Super Admin only.', 'error')
        return redirect(url_for('voting.dashboard'))
    
    flash('OTP feature is currently disabled. Enable email configuration first.', 'warning')
    return redirect(url_for('admin.dashboard'))

@auth_bp.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == 'POST':
        email = request.form.get('email')
        password = request.form.get('password')
        full_name = request.form.get('full_name')
        voter_id = request.form.get('voter_id')
        national_id = request.form.get('national_id')
        constituency = request.form.get('constituency')
        date_of_birth = request.form.get('date_of_birth')
        phone_number = request.form.get('phone_number')
        
        # Check if user exists
        if User.query.filter_by(email=email).first():
            flash('Email already registered', 'error')
            return render_template('register.html')
        
        if User.query.filter_by(voter_id=voter_id).first():
            flash('Voter ID already registered', 'error')
            return render_template('register.html')
        
        if User.query.filter_by(national_id=national_id).first():
            flash('National ID already registered', 'error')
            return render_template('register.html')
        
        if phone_number and User.query.filter_by(phone_number=phone_number).first():
            flash('Phone number already registered', 'error')
            return render_template('register.html')
        
        # Validate phone number if provided
        if phone_number:
            phone_pattern = re.compile(r'^\+?[0-9]{10,15}$')
            if not phone_pattern.match(phone_number):
                flash('Please enter a valid phone number (10-15 digits, optional + prefix)', 'error')
                return render_template('register.html')
        
        # Create new user - OTP disabled by default
        user = User(
            email=email,
            password_hash=generate_password_hash(password),
            full_name=full_name,
            voter_id=voter_id,
            national_id=national_id,
            constituency=constituency,
            date_of_birth=datetime.strptime(date_of_birth, '%Y-%m-%d'),
            phone_number=phone_number,
            payment_status='Pending',
            is_verified=False,
            is_first_login=True,
            email_otp_enabled=False  # OTP disabled for new users
        )
        
        db.session.add(user)
        db.session.commit()
        
        # Log registration
        audit = AuditLog(
            user_id=user.id,
            action='REGISTER',
            details=f'New user registered: {email}',
            ip_address=request.remote_addr
        )
        db.session.add(audit)
        db.session.commit()
        
        flash('Registration successful! Please complete your payment and validate your Member ID.', 'success')
        return redirect(url_for('user_mgmt.validate_member'))
    
    return render_template('register.html')

@auth_bp.route('/logout')
@login_required
def logout():
    # Log logout
    audit = AuditLog(
        user_id=current_user.id,
        action='LOGOUT',
        details='User logged out',
        ip_address=request.remote_addr
    )
    db.session.add(audit)
    db.session.commit()
    
    logout_user()
    flash('You have been logged out.', 'info')
    return redirect(url_for('index'))