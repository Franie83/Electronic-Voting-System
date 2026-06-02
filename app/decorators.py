# app/decorators.py
from functools import wraps
from flask import flash, redirect, url_for
from flask_login import current_user

def super_admin_required(f):
    """Decorator for routes that only super admin can access"""
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if not current_user.is_authenticated:
            flash('Please login to access this page.', 'warning')
            return redirect(url_for('auth.login'))
        
        # Check if user has super_admin role using the model method
        if not current_user.is_super_admin():
            flash('Access denied. Super Admin privileges required.', 'error')
            return redirect(url_for('voting.dashboard'))
        
        return f(*args, **kwargs)
    return decorated_function

def admin_required(f):
    """Decorator for routes that admins and super admins can access"""
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if not current_user.is_authenticated:
            flash('Please login to access this page.', 'warning')
            return redirect(url_for('auth.login'))
        
        # Check if user has admin or super_admin role using the model method
        if not current_user.is_admin():
            flash('Access denied. Admin privileges required.', 'error')
            return redirect(url_for('voting.dashboard'))
        
        return f(*args, **kwargs)
    return decorated_function

def delete_permission_required(f):
    """Decorator for delete operations - only super admin"""
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if not current_user.is_authenticated:
            flash('Please login to access this page.', 'warning')
            return redirect(url_for('auth.login'))
        
        # Check if user has delete permission using the model method
        if not current_user.can_delete():
            flash('Access denied. Only Super Admin can delete records.', 'error')
            return redirect(url_for('voting.dashboard'))
        
        return f(*args, **kwargs)
    return decorated_function

def voter_required(f):
    """Decorator for routes that any authenticated user can access"""
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if not current_user.is_authenticated:
            flash('Please login to access this page.', 'warning')
            return redirect(url_for('auth.login'))
        
        if not current_user.is_active:
            flash('Your account is inactive. Please contact support.', 'error')
            return redirect(url_for('auth.login'))
        
        return f(*args, **kwargs)
    return decorated_function