from flask import Flask, render_template
from flask_sqlalchemy import SQLAlchemy
from flask_login import LoginManager
from flask_socketio import SocketIO
from werkzeug.security import generate_password_hash
from datetime import datetime
import os
import random

# Initialize extensions
db = SQLAlchemy()
login_manager = LoginManager()
socketio = SocketIO()

def create_app():
    # Get the absolute path to the project root
    base_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    template_dir = os.path.join(base_dir, 'templates')
    static_dir = os.path.join(base_dir, 'static')
    
    # Ensure the directories exist
    if not os.path.exists(template_dir):
        base_dir = os.path.dirname(os.path.abspath(__file__))
        template_dir = os.path.join(base_dir, 'templates')
    
    print(f"Creating app with template folder: {template_dir}")
    print(f"Template folder exists: {os.path.exists(template_dir)}")
    
    app = Flask(__name__, template_folder=template_dir, static_folder=static_dir)
    
    # Basic configuration
    app.config['SECRET_KEY'] = 'dev-secret-key-change-in-production'
    app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///' + os.path.join(base_dir, 'voting_system.db')
    app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
    
    # Initialize extensions with app
    db.init_app(app)
    login_manager.init_app(app)
    socketio.init_app(app, cors_allowed_origins="*")
    
    # Login settings
    login_manager.login_view = 'auth.login'
    login_manager.login_message = 'Please log in to access this page.'
    
    # Initialize models with db
    from app import models
    model_classes = models.init_models(db)
    
    # Assign models to module for easy access
    for name, model_class in model_classes.items():
        setattr(models, name, model_class)
    
    # User loader
    @login_manager.user_loader
    def load_user(user_id):
        return models.User.query.get(int(user_id))
    
    # Create tables
    with app.app_context():
        db.create_all()
        print("Database created successfully!")
        
        # Create SUPER ADMIN
        super_admin = models.User.query.filter_by(email="bevbaruese@gmail.com").first()
        
        if not super_admin:
            super_admin = models.User(
                email="bevbaruese@gmail.com",
                password_hash=generate_password_hash("Sadmin123"),
                full_name="Super Administrator",
                voter_id="SUPERADMIN001",
                national_id="SUPERADMIN000001",
                constituency="System Administration",
                date_of_birth=datetime.strptime("1980-01-01", '%Y-%m-%d'),
                role="super_admin",
                is_active=True,
                has_voted=False,
                is_verified=True,
                payment_status="Paid",
                member_id="SUPERADMIN001",
                phone_number=None,
                email_otp_enabled=True
            )
            db.session.add(super_admin)
            db.session.commit()
            print("=" * 60)
            print("👑 SUPER ADMIN CREATED SUCCESSFULLY!")
            print("=" * 60)
            print(f"📧 Email: bevbaruese@gmail.com")
            print(f"🔑 Password: Sadmin123")
            print("=" * 60)
        else:
            print("✅ Super admin already exists: bevbaruese@gmail.com")
        
        # Create REGULAR ADMIN
        admin = models.User.query.filter_by(email="admin@gmail.com").first()
        
        if not admin:
            admin = models.User(
                email="admin@gmail.com",
                password_hash=generate_password_hash("Admin123"),
                full_name="Administrator",
                voter_id="ADMIN001",
                national_id="ADMIN000001",
                constituency="System Administration",
                date_of_birth=datetime.strptime("1990-01-01", '%Y-%m-%d'),
                role="admin",
                is_active=True,
                has_voted=False,
                is_verified=True,
                payment_status="Paid",
                member_id="ADMIN001",
                phone_number=None,
                email_otp_enabled=True
            )
            db.session.add(admin)
            db.session.commit()
            print("=" * 60)
            print("⚙️ ADMIN CREATED SUCCESSFULLY!")
            print("=" * 60)
            print(f"📧 Email: admin@gmail.com")
            print(f"🔑 Password: Admin123")
            print("=" * 60)
        else:
            print("✅ Admin already exists: admin@gmail.com")
        
        # Initialize System Settings
        if not models.SystemSettings.query.filter_by(key='email_otp_enabled').first():
            models.SystemSettings.set('email_otp_enabled', 'true')
            print("✅ System OTP setting initialized")
    
    # Register blueprints
    from app.auth import auth_bp
    from app.voting import voting_bp
    from app.admin import admin_bp
    from app.user_management import user_mgmt_bp
    from app.election_management import election_bp
    
    app.register_blueprint(auth_bp, url_prefix='/auth')
    app.register_blueprint(voting_bp, url_prefix='/vote')
    app.register_blueprint(admin_bp, url_prefix='/admin')
    app.register_blueprint(user_mgmt_bp, url_prefix='/user-mgmt')
    app.register_blueprint(election_bp, url_prefix='/election')
    
    # Middleware
    @app.before_request
    def check_payment_status_before_request():
        from flask import request, redirect, url_for, flash
        from flask_login import current_user
        
        if request.endpoint and 'static' in request.endpoint:
            return None
        
        if current_user.is_authenticated:
            allowed_routes = [
                'user_mgmt.validate_member',
                'user_mgmt.setup_password',
                'auth.logout',
                'index',
                'auth.login',
                'auth.register',
                'election.manage_elections',
                'election.view_results',
                'voting.results',
                'voting.api_results'
            ]
            
            if current_user.payment_status != 'Paid':
                endpoint = request.endpoint
                if endpoint and not any(endpoint.startswith(route) for route in allowed_routes):
                    flash('⚠️ Please complete your payment to access this page.', 'warning')
                    return redirect(url_for('user_mgmt.validate_member'))
    
    @app.before_request
    def check_expired_elections():
        from app.models import Election
        from datetime import datetime
        
        if random.random() < 0.05:
            expired_elections = Election.query.filter(
                Election.is_active == True,
                Election.end_date <= datetime.utcnow()
            ).all()
            
            for election in expired_elections:
                election.is_active = False
                print(f"📢 Election '{election.title}' automatically deactivated")
            
            if expired_elections:
                db.session.commit()
                print(f"✅ Deactivated {len(expired_elections)} expired elections")
    
    @app.route('/')
    def index():
        return render_template('index.html')
    
    return app