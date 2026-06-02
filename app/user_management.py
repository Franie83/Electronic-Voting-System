from flask import Blueprint, render_template, request, flash, redirect, url_for, jsonify, Response
from flask_login import login_required, current_user
from werkzeug.security import generate_password_hash
from app import db
from app.models import User, AuditLog
from app.decorators import admin_required, super_admin_required, delete_permission_required
from datetime import datetime
import pandas as pd
import io
import csv
import secrets
import string

# Create blueprint
user_mgmt_bp = Blueprint('user_mgmt', __name__)

@user_mgmt_bp.route('/manage')
@login_required
@admin_required
def manage_users():
    users = User.query.all()
    return render_template('manage_users.html', users=users, current_user=current_user)

@user_mgmt_bp.route('/validate-member', methods=['GET', 'POST'])
def validate_member():
    if request.method == 'POST':
        member_id = request.form.get('member_id')
        
        # Check if member exists
        user = User.query.filter_by(member_id=member_id).first()
        
        if not user:
            flash('❌ Member ID not found. Please check your Member ID and try again.', 'error')
            return redirect(url_for('user_mgmt.validate_member'))
        
        # Check payment status with specific messages
        if user.payment_status == 'Pending':
            flash('⚠️ PAYMENT PENDING! Your payment has not been confirmed. Please complete your payment and try again. Contact support if you have already paid.', 'warning')
            return redirect(url_for('user_mgmt.validate_member'))
        elif user.payment_status == 'Failed':
            flash('❌ PAYMENT FAILED! Your payment could not be processed. Please try making the payment again or contact support for assistance.', 'error')
            return redirect(url_for('user_mgmt.validate_member'))
        elif user.payment_status != 'Paid':
            flash(f'❌ Invalid payment status: {user.payment_status}. Please contact support.', 'error')
            return redirect(url_for('user_mgmt.validate_member'))
        
        # Check if user already has a password (is_verified)
        if user.is_verified:
            flash('✅ Your account is already set up. Please login directly.', 'info')
            return redirect(url_for('auth.login'))
        
        # If payment is paid and not verified, redirect to setup password
        flash('✅ Payment confirmed! Please create your account password.', 'success')
        return redirect(url_for('user_mgmt.setup_password', member_id=member_id))
    
    return render_template('validate_member.html')

@user_mgmt_bp.route('/setup-password/<member_id>', methods=['GET', 'POST'])
def setup_password(member_id):
    user = User.query.filter_by(member_id=member_id).first()
    
    if not user:
        flash('❌ Invalid Member ID. Please validate your member ID first.', 'error')
        return redirect(url_for('user_mgmt.validate_member'))
    
    if user.payment_status != 'Paid':
        flash(f'⚠️ PAYMENT {user.payment_status.upper()}! Please complete your payment before setting up your account.', 'warning')
        return redirect(url_for('user_mgmt.validate_member'))
    
    if user.is_verified:
        flash('✅ Your account is already set up. Please login directly.', 'info')
        return redirect(url_for('auth.login'))
    
    if request.method == 'POST':
        password = request.form.get('password')
        confirm_password = request.form.get('confirm_password')
        
        if password != confirm_password:
            flash('❌ Passwords do not match! Please try again.', 'error')
            return render_template('setup_password.html', user=user)
        
        if len(password) < 6:
            flash('❌ Password must be at least 6 characters long!', 'error')
            return render_template('setup_password.html', user=user)
        
        # Set the password and mark as verified
        user.password_hash = generate_password_hash(password)
        user.is_verified = True
        user.is_first_login = False
        user.temp_password = None
        db.session.commit()
        
        # Log the password setup
        audit = AuditLog(
            user_id=user.id,
            action='PASSWORD_SETUP',
            details=f'User {user.email} set up their password',
            ip_address=request.remote_addr
        )
        db.session.add(audit)
        db.session.commit()
        
        flash('✅ Password created successfully! You can now login with your email and password.', 'success')
        return redirect(url_for('auth.login'))
    
    return render_template('setup_password.html', user=user)

@user_mgmt_bp.route('/create-user', methods=['GET', 'POST'])
@login_required
@admin_required
def create_user():
    if request.method == 'POST':
        # Get form data
        email = request.form.get('email')
        full_name = request.form.get('full_name')
        member_id = request.form.get('member_id')
        national_id = request.form.get('national_id')
        constituency = request.form.get('constituency')
        voter_id = request.form.get('voter_id')
        date_of_birth = request.form.get('date_of_birth')
        payment_status = request.form.get('payment_status')
        
        # Check if member_id exists
        if User.query.filter_by(member_id=member_id).first():
            flash('Member ID already exists!', 'error')
            return redirect(url_for('user_mgmt.create_user'))
        
        if User.query.filter_by(email=email).first():
            flash('Email already exists!', 'error')
            return redirect(url_for('user_mgmt.create_user'))
        
        if User.query.filter_by(voter_id=voter_id).first():
            flash('Voter ID already exists!', 'error')
            return redirect(url_for('user_mgmt.create_user'))
        
        if User.query.filter_by(national_id=national_id).first():
            flash('National ID already exists!', 'error')
            return redirect(url_for('user_mgmt.create_user'))
        
        # Determine role based on creator's permissions
        role = 'voter'
        if current_user.is_super_admin():
            role = request.form.get('role', 'voter')
        elif current_user.role == 'admin':
            role = 'voter'  # Admin can only create voters
        
        # Create user with temporary password
        user = User(
            email=email,
            password_hash=generate_password_hash('temporary123'),
            full_name=full_name,
            voter_id=voter_id,
            national_id=national_id,
            constituency=constituency,
            date_of_birth=datetime.strptime(date_of_birth, '%Y-%m-%d'),
            member_id=member_id,
            payment_status=payment_status,
            is_verified=False,
            is_first_login=True,
            role=role
        )
        
        db.session.add(user)
        db.session.commit()
        
        # Log user creation
        audit = AuditLog(
            user_id=current_user.id,
            action='CREATE_USER',
            details=f'{current_user.role} created user: {email} with Member ID: {member_id}, Role: {role}',
            ip_address=request.remote_addr
        )
        db.session.add(audit)
        db.session.commit()
        
        flash(f'✅ User {full_name} created successfully as {role}!', 'success')
        return redirect(url_for('user_mgmt.manage_users'))
    
    return render_template('create_user.html', current_user=current_user)

@user_mgmt_bp.route('/edit-user/<int:user_id>', methods=['GET', 'POST'])
@login_required
@admin_required
def edit_user(user_id):
    user = User.query.get_or_404(user_id)
    
    # Admin cannot edit Super Admin
    if current_user.role == 'admin' and user.role == 'super_admin':
        flash('❌ Admin cannot edit Super Admin account', 'error')
        return redirect(url_for('user_mgmt.manage_users'))
    
    # Don't allow editing own account through this route
    if user.id == current_user.id:
        flash('Use Profile Settings to edit your own account', 'warning')
        return redirect(url_for('user_mgmt.manage_users'))
    
    if request.method == 'POST':
        # Only super admin can change roles
        if current_user.is_super_admin():
            user.role = request.form.get('role')
        
        # Update basic information
        user.full_name = request.form.get('full_name')
        user.email = request.form.get('email')
        user.member_id = request.form.get('member_id')
        user.voter_id = request.form.get('voter_id')
        user.national_id = request.form.get('national_id')
        user.constituency = request.form.get('constituency')
        user.payment_status = request.form.get('payment_status')
        user.is_active = request.form.get('is_active') == 'on'
        user.is_verified = request.form.get('is_verified') == 'on'
        
        # Update date of birth
        date_of_birth = request.form.get('date_of_birth')
        if date_of_birth:
            user.date_of_birth = datetime.strptime(date_of_birth, '%Y-%m-%d')
        
        # Reset password if requested
        reset_password = request.form.get('reset_password')
        if reset_password:
            new_password = request.form.get('new_password')
            if new_password and len(new_password) >= 6:
                user.password_hash = generate_password_hash(new_password)
                user.is_first_login = True
                user.is_verified = False
                flash(f'Password reset for {user.email}. User will need to set up new password.', 'info')
            elif new_password:
                flash('Password must be at least 6 characters', 'error')
                return redirect(url_for('user_mgmt.edit_user', user_id=user_id))
        
        db.session.commit()
        
        # Log the edit
        audit = AuditLog(
            user_id=current_user.id,
            action='EDIT_USER',
            details=f'{current_user.role} edited user: {user.email}',
            ip_address=request.remote_addr
        )
        db.session.add(audit)
        db.session.commit()
        
        flash(f'✅ User {user.full_name} updated successfully!', 'success')
        return redirect(url_for('user_mgmt.manage_users'))
    
    return render_template('edit_user.html', user=user, current_user=current_user)

@user_mgmt_bp.route('/bulk-upload', methods=['GET', 'POST'])
@login_required
@admin_required
def bulk_upload():
    if request.method == 'POST':
        if 'file' not in request.files:
            flash('No file uploaded', 'error')
            return redirect(url_for('user_mgmt.bulk_upload'))
        
        file = request.files['file']
        
        if file.filename == '':
            flash('No file selected', 'error')
            return redirect(url_for('user_mgmt.bulk_upload'))
        
        if file and (file.filename.endswith('.csv') or file.filename.endswith('.xlsx')):
            try:
                # Read the file
                if file.filename.endswith('.csv'):
                    df = pd.read_csv(file)
                else:
                    df = pd.read_excel(file)
                
                # Expected columns
                required_columns = ['email', 'full_name', 'member_id', 'national_id', 
                                   'constituency', 'voter_id', 'date_of_birth', 'payment_status']
                
                # Check if all required columns exist
                for col in required_columns:
                    if col not in df.columns:
                        flash(f'Missing required column: {col}', 'error')
                        return redirect(url_for('user_mgmt.bulk_upload'))
                
                success_count = 0
                error_count = 0
                errors = []
                
                # Define date formats to try
                date_formats = [
                    '%Y-%m-%d', '%m/%d/%Y', '%d/%m/%Y', '%m-%d-%Y', 
                    '%d-%m-%Y', '%Y/%m/%d', '%b %d, %Y', '%B %d, %Y'
                ]
                
                for index, row in df.iterrows():
                    try:
                        # Check if member_id already exists
                        if User.query.filter_by(member_id=str(row['member_id'])).first():
                            errors.append(f"Row {index+2}: Member ID {row['member_id']} already exists")
                            error_count += 1
                            continue
                        
                        if User.query.filter_by(email=row['email']).first():
                            errors.append(f"Row {index+2}: Email {row['email']} already exists")
                            error_count += 1
                            continue
                        
                        if User.query.filter_by(voter_id=str(row['voter_id'])).first():
                            errors.append(f"Row {index+2}: Voter ID {row['voter_id']} already exists")
                            error_count += 1
                            continue
                        
                        if User.query.filter_by(national_id=str(row['national_id'])).first():
                            errors.append(f"Row {index+2}: National ID {row['national_id']} already exists")
                            error_count += 1
                            continue
                        
                        # Parse date with multiple formats
                        date_str = str(row['date_of_birth']).strip()
                        date_of_birth = None
                        
                        for fmt in date_formats:
                            try:
                                date_of_birth = datetime.strptime(date_str, fmt)
                                break
                            except ValueError:
                                continue
                        
                        if not date_of_birth:
                            errors.append(f"Row {index+2}: Could not parse date '{date_str}'. Please use YYYY-MM-DD format")
                            error_count += 1
                            continue
                        
                        # Determine role - only super admin can set roles in bulk upload
                        role = 'voter'
                        if current_user.is_super_admin() and 'role' in df.columns:
                            role = row.get('role', 'voter')
                        
                        # Create user
                        user = User(
                            email=row['email'],
                            password_hash=generate_password_hash('temporary123'),
                            full_name=row['full_name'],
                            voter_id=str(row['voter_id']),
                            national_id=str(row['national_id']),
                            constituency=row['constituency'],
                            date_of_birth=date_of_birth,
                            member_id=str(row['member_id']),
                            payment_status=row['payment_status'],
                            is_verified=False,
                            is_first_login=True,
                            role=role
                        )
                        db.session.add(user)
                        success_count += 1
                        
                    except Exception as e:
                        errors.append(f"Row {index+2}: {str(e)}")
                        error_count += 1
                
                db.session.commit()
                
                # Log bulk upload
                audit = AuditLog(
                    user_id=current_user.id,
                    action='BULK_UPLOAD',
                    details=f'{current_user.role} bulk uploaded {success_count} users. Errors: {error_count}',
                    ip_address=request.remote_addr
                )
                db.session.add(audit)
                db.session.commit()
                
                flash(f'✅ Upload complete! Success: {success_count}, Errors: {error_count}', 'success')
                if errors:
                    for error in errors[:5]:
                        flash(error, 'error')
                
                return redirect(url_for('user_mgmt.manage_users'))
                
            except Exception as e:
                flash(f'Error processing file: {str(e)}', 'error')
                return redirect(url_for('user_mgmt.bulk_upload'))
    
    return render_template('bulk_upload.html')

@user_mgmt_bp.route('/update-payment/<int:user_id>', methods=['POST'])
@login_required
@admin_required
def update_payment(user_id):
    user = User.query.get_or_404(user_id)
    payment_status = request.json.get('payment_status')
    
    user.payment_status = payment_status
    if payment_status == 'Paid':
        user.payment_date = datetime.utcnow()
    
    db.session.commit()
    
    # Log payment update
    audit = AuditLog(
        user_id=current_user.id,
        action='UPDATE_PAYMENT',
        details=f'{current_user.role} updated payment status for {user.email} to {payment_status}',
        ip_address=request.remote_addr
    )
    db.session.add(audit)
    db.session.commit()
    
    return jsonify({'success': True, 'message': f'Payment status updated to {payment_status}'})

@user_mgmt_bp.route('/delete-user/<int:user_id>')
@login_required
@delete_permission_required
def delete_user(user_id):
    user = User.query.get_or_404(user_id)
    
    if user.id == current_user.id:
        flash('You cannot delete your own account!', 'error')
        return redirect(url_for('user_mgmt.manage_users'))
    
    # Prevent admin from deleting super admin
    if current_user.role == 'admin' and user.role == 'super_admin':
        flash('❌ Admin cannot delete Super Admin account', 'error')
        return redirect(url_for('user_mgmt.manage_users'))
    
    db.session.delete(user)
    db.session.commit()
    
    flash(f'User {user.email} has been deleted.', 'success')
    return redirect(url_for('user_mgmt.manage_users'))

@user_mgmt_bp.route('/reset-password/<int:user_id>', methods=['POST'])
@login_required
@admin_required
def reset_password(user_id):
    user = User.query.get_or_404(user_id)
    
    # Admin cannot reset Super Admin password
    if current_user.role == 'admin' and user.role == 'super_admin':
        return jsonify({'error': 'Admin cannot reset Super Admin password'}), 403
    
    # Generate a temporary password
    alphabet = string.ascii_letters + string.digits
    temp_password = ''.join(secrets.choice(alphabet) for i in range(10))
    
    user.password_hash = generate_password_hash(temp_password)
    user.is_verified = False
    user.is_first_login = True
    db.session.commit()
    
    # Log the password reset
    audit = AuditLog(
        user_id=current_user.id,
        action='RESET_PASSWORD',
        details=f'{current_user.role} reset password for user: {user.email}',
        ip_address=request.remote_addr
    )
    db.session.add(audit)
    db.session.commit()
    
    return jsonify({
        'success': True, 
        'temp_password': temp_password,
        'message': f'Temporary password generated for {user.email}'
    })

@user_mgmt_bp.route('/toggle-status/<int:user_id>', methods=['POST'])
@login_required
@admin_required
def toggle_status(user_id):
    user = User.query.get_or_404(user_id)
    
    if user.id == current_user.id:
        return jsonify({'error': 'Cannot deactivate your own account'}), 400
    
    # Admin cannot deactivate Super Admin
    if current_user.role == 'admin' and user.role == 'super_admin':
        return jsonify({'error': 'Admin cannot deactivate Super Admin account'}), 403
    
    user.is_active = not user.is_active
    db.session.commit()
    
    status = "activated" if user.is_active else "deactivated"
    
    # Log the status change
    audit = AuditLog(
        user_id=current_user.id,
        action='TOGGLE_STATUS',
        details=f'{current_user.role} {status} user: {user.email}',
        ip_address=request.remote_addr
    )
    db.session.add(audit)
    db.session.commit()
    
    return jsonify({'success': True, 'is_active': user.is_active, 'message': f'User {status}'})

@user_mgmt_bp.route('/download-template')
@login_required
@admin_required
def download_template():
    # Create CSV template
    output = io.StringIO()
    writer = csv.writer(output)
    
    # Write headers
    headers = ['email', 'full_name', 'member_id', 'national_id', 
               'constituency', 'voter_id', 'date_of_birth', 'payment_status']
    
    # Add role column only for super admin
    if current_user.is_super_admin():
        headers.append('role')
    
    writer.writerow(headers)
    
    # Write example rows
    writer.writerow([
        'john.doe@example.com',
        'John Doe',
        'MEMBER001',
        'NAT123456789',
        'North Constituency',
        'VOTER001',
        '1990-01-15',
        'Pending'
    ])
    
    writer.writerow([
        'jane.smith@example.com',
        'Jane Smith',
        'MEMBER002',
        'NAT987654321',
        'South Constituency',
        'VOTER002',
        '1985-05-20',
        'Paid'
    ])
    
    output.seek(0)
    
    return Response(
        output.getvalue(),
        mimetype='text/csv',
        headers={'Content-Disposition': 'attachment;filename=user_upload_template.csv'}
    )