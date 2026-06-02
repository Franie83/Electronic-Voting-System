# app/models.py
from datetime import datetime
from flask_login import UserMixin
from flask_sqlalchemy import SQLAlchemy
import hashlib

# We'll define models after db is created
db = None

def init_models(database):
    """Initialize models with database instance"""
    global db
    db = database
    return create_models()

def create_models():
    """Create model classes after db is initialized"""
    
    class User(UserMixin, db.Model):
        __tablename__ = 'users'
        
        id = db.Column(db.Integer, primary_key=True)
        voter_id = db.Column(db.String(50), unique=True, nullable=False)
        email = db.Column(db.String(120), unique=True, nullable=False)
        password_hash = db.Column(db.String(255), nullable=False)
        full_name = db.Column(db.String(100), nullable=False)
        national_id = db.Column(db.String(50), unique=True, nullable=False)
        date_of_birth = db.Column(db.Date, nullable=False)
        constituency = db.Column(db.String(100), nullable=False)
        has_voted = db.Column(db.Boolean, default=False)
        two_factor_secret = db.Column(db.String(255), nullable=True)
        is_active = db.Column(db.Boolean, default=True)
        is_verified = db.Column(db.Boolean, default=True)
        role = db.Column(db.String(20), default='voter')
        created_at = db.Column(db.DateTime, default=datetime.utcnow)
        last_login = db.Column(db.DateTime, nullable=True)
        member_id = db.Column(db.String(50), unique=True, nullable=True)
        payment_status = db.Column(db.String(20), default='Pending')
        payment_date = db.Column(db.DateTime, nullable=True)
        is_first_login = db.Column(db.Boolean, default=True)
        temp_password = db.Column(db.String(255), nullable=True)
        phone_number = db.Column(db.String(20), nullable=True)
        email_otp_enabled = db.Column(db.Boolean, default=True)
        otp_code = db.Column(db.String(10), nullable=True)
        otp_created_at = db.Column(db.DateTime, nullable=True)
        otp_attempts = db.Column(db.Integer, default=0)
        
        def get_id(self):
            return str(self.id)
        
        def __repr__(self):
            return f'<User {self.email}>'
        
        def is_super_admin(self):
            return self.role == 'super_admin'
        
        def is_admin(self):
            return self.role in ['super_admin', 'admin']
        
        def can_delete(self):
            return self.role == 'super_admin'
        
        def can_edit(self):
            return self.role in ['super_admin', 'admin']
        
        def can_create(self):
            return self.role in ['super_admin', 'admin']
    
    class Election(db.Model):
        __tablename__ = 'elections'
        
        id = db.Column(db.Integer, primary_key=True)
        title = db.Column(db.String(200), nullable=False)
        description = db.Column(db.Text, nullable=True)
        election_type = db.Column(db.String(50), default='general')
        start_date = db.Column(db.DateTime, nullable=False)
        end_date = db.Column(db.DateTime, nullable=False)
        is_active = db.Column(db.Boolean, default=True)
        is_multi_level = db.Column(db.Boolean, default=False)
        parent_election_id = db.Column(db.Integer, db.ForeignKey('elections.id'), nullable=True)
        created_by = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=True)
        created_at = db.Column(db.DateTime, default=datetime.utcnow)
        
        positions = db.relationship('Position', backref='election', lazy=True, cascade='all, delete-orphan')
        votes = db.relationship('Vote', backref='election', lazy=True)
    
    class Position(db.Model):
        __tablename__ = 'positions'
        
        id = db.Column(db.Integer, primary_key=True)
        election_id = db.Column(db.Integer, db.ForeignKey('elections.id'), nullable=False)
        title = db.Column(db.String(100), nullable=False)
        description = db.Column(db.Text, nullable=True)
        max_votes = db.Column(db.Integer, default=1)
        priority = db.Column(db.Integer, default=0)
        
        candidates = db.relationship('Candidate', backref='position', lazy=True, cascade='all, delete-orphan')
    
    class Candidate(db.Model):
        __tablename__ = 'candidates'
        
        id = db.Column(db.Integer, primary_key=True)
        position_id = db.Column(db.Integer, db.ForeignKey('positions.id'), nullable=True)
        election_id = db.Column(db.Integer, db.ForeignKey('elections.id'), nullable=False)
        name = db.Column(db.String(100), nullable=False)
        party = db.Column(db.String(100), nullable=True)
        description = db.Column(db.Text, nullable=True)
        biography = db.Column(db.Text, nullable=True)
        manifesto_url = db.Column(db.String(255), nullable=True)
        photo_url = db.Column(db.String(255), nullable=True)
        is_active = db.Column(db.Boolean, default=True)
        created_at = db.Column(db.DateTime, default=datetime.utcnow)
        
        votes = db.relationship('Vote', backref='candidate', lazy=True)
    
    class Vote(db.Model):
        __tablename__ = 'votes'
        
        id = db.Column(db.Integer, primary_key=True)
        voter_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
        election_id = db.Column(db.Integer, db.ForeignKey('elections.id'), nullable=False)
        candidate_id = db.Column(db.Integer, db.ForeignKey('candidates.id'), nullable=False)
        position_id = db.Column(db.Integer, db.ForeignKey('positions.id'), nullable=True)
        vote_hash = db.Column(db.String(256), unique=True, nullable=True)
        timestamp = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)
        ip_address = db.Column(db.String(45), nullable=True)
        device_fingerprint = db.Column(db.String(256), nullable=True)
        
        def __init__(self, voter_id, election_id, candidate_id, position_id=None, ip_address=None):
            self.voter_id = voter_id
            self.election_id = election_id
            self.candidate_id = candidate_id
            self.position_id = position_id
            self.ip_address = ip_address
            self.vote_hash = self.generate_hash(voter_id, election_id, candidate_id, position_id)
        
        @staticmethod
        def generate_hash(voter_id, election_id, candidate_id, position_id):
            data = f"{voter_id}:{election_id}:{candidate_id}:{position_id}:{datetime.utcnow()}"
            return hashlib.sha256(data.encode()).hexdigest()
    
    class AuditLog(db.Model):
        __tablename__ = 'audit_logs'
        
        id = db.Column(db.Integer, primary_key=True)
        user_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=True)
        action = db.Column(db.String(100), nullable=False)
        details = db.Column(db.Text, nullable=True)
        ip_address = db.Column(db.String(45), nullable=True)
        timestamp = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)
    
    class BlockchainHash(db.Model):
        __tablename__ = 'blockchain_hashes'
        
        id = db.Column(db.Integer, primary_key=True)
        election_id = db.Column(db.Integer, db.ForeignKey('elections.id'), nullable=False)
        block_number = db.Column(db.Integer, nullable=True)
        transaction_hash = db.Column(db.String(256), nullable=True)
        vote_batch_hash = db.Column(db.String(256), nullable=False)
        timestamp = db.Column(db.DateTime, default=datetime.utcnow)
    
    class AnomalyDetection(db.Model):
        __tablename__ = 'anomaly_detections'
        
        id = db.Column(db.Integer, primary_key=True)
        election_id = db.Column(db.Integer, db.ForeignKey('elections.id'), nullable=False)
        anomaly_type = db.Column(db.String(100), nullable=True)
        severity = db.Column(db.String(20), default='medium')
        description = db.Column(db.Text, nullable=True)
        detected_at = db.Column(db.DateTime, default=datetime.utcnow)
        resolved = db.Column(db.Boolean, default=False)
        resolution_notes = db.Column(db.Text, nullable=True)
    
    class SystemSettings(db.Model):
        __tablename__ = 'system_settings'
        
        id = db.Column(db.Integer, primary_key=True)
        key = db.Column(db.String(100), unique=True, nullable=False)
        value = db.Column(db.Text, nullable=True)
        updated_at = db.Column(db.DateTime, default=datetime.utcnow)
        
        @staticmethod
        def get(key, default=None):
            setting = SystemSettings.query.filter_by(key=key).first()
            return setting.value if setting else default
        
        @staticmethod
        def set(key, value):
            setting = SystemSettings.query.filter_by(key=key).first()
            if setting:
                setting.value = value
                setting.updated_at = datetime.utcnow()
            else:
                setting = SystemSettings(key=key, value=value)
                db.session.add(setting)
            db.session.commit()
    
    # Return all model classes
    return {
        'User': User,
        'Election': Election,
        'Position': Position,
        'Candidate': Candidate,
        'Vote': Vote,
        'AuditLog': AuditLog,
        'BlockchainHash': BlockchainHash,
        'AnomalyDetection': AnomalyDetection,
        'SystemSettings': SystemSettings
    }