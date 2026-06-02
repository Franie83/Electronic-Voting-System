import numpy as np
import pandas as pd
from sklearn.ensemble import IsolationForest
from sklearn.preprocessing import StandardScaler
from app import db
from app.models import Vote, AnomalyDetection
from datetime import datetime, timedelta
import json

class VotingAnomalyDetector:
    def __init__(self):
        self.model = IsolationForest(contamination=0.1, random_state=42)
        self.scaler = StandardScaler()
        self.is_trained = False
    
    def extract_features(self, votes_data):
        """Extract features for anomaly detection"""
        features = []
        
        for vote in votes_data:
            # Time-based features
            hour = vote.timestamp.hour
            day_of_week = vote.timestamp.weekday()
            
            # Calculate time since election start
            election_start = vote.election.start_date
            time_diff = (vote.timestamp - election_start).total_seconds() / 3600
            
            # Get voter metadata
            voter_age = (datetime.now() - vote.voter.date_of_birth).days // 365
            
            features.append([
                hour,
                day_of_week,
                time_diff,
                voter_age,
                1 if vote.voter.has_voted else 0
            ])
        
        return np.array(features)
    
    def train_model(self, historical_votes):
        """Train anomaly detection model"""
        if len(historical_votes) < 10:
            return
        
        features = self.extract_features(historical_votes)
        scaled_features = self.scaler.fit_transform(features)
        self.model.fit(scaled_features)
        self.is_trained = True
    
    def detect_anomalies(self, recent_votes):
        """Detect anomalies in recent votes"""
        if not self.is_trained or len(recent_votes) < 5:
            return []
        
        features = self.extract_features(recent_votes)
        scaled_features = self.scaler.transform(features)
        predictions = self.model.predict(scaled_features)
        
        anomalies = []
        for i, pred in enumerate(predictions):
            if pred == -1:  # Anomaly detected
                anomalies.append(recent_votes[i])
        
        return anomalies

detector = VotingAnomalyDetector()

def analyze_voting_pattern(election_id):
    """Analyze voting patterns for anomalies"""
    
    # Get all votes for this election
    votes = Vote.query.filter_by(election_id=election_id).order_by(Vote.timestamp).all()
    
    if len(votes) < 10:
        return
    
    # Train model if not trained
    if not detector.is_trained:
        detector.train_model(votes[:100])
    
    # Check for anomalies in recent votes
    recent_votes = votes[-20:] if len(votes) > 20 else votes
    anomalies = detector.detect_anomalies(recent_votes)
    
    for anomaly_vote in anomalies:
        # Check if anomaly already recorded
        existing = AnomalyDetection.query.filter_by(
            election_id=election_id,
            description=f"Anomalous vote detected from voter {anomaly_vote.voter_id}"
        ).first()
        
        if not existing:
            anomaly = AnomalyDetection(
                election_id=election_id,
                anomaly_type='VOTING_PATTERN',
                severity='medium',
                description=f"Anomalous vote detected from voter {anomaly_vote.voter_id} at {anomaly_vote.timestamp}",
                detected_at=datetime.utcnow()
            )
            db.session.add(anomaly)
            db.session.commit()
    
    # Detect rapid voting (potential bot activity)
    detect_rapid_voting(election_id, votes)
    
    # Detect vote stuffing
    detect_vote_stuffing(election_id, votes)

def detect_rapid_voting(election_id, votes):
    """Detect unusually rapid voting patterns"""
    if len(votes) < 5:
        return
    
    # Calculate time differences between consecutive votes
    time_diffs = []
    for i in range(1, len(votes)):
        diff = (votes[i].timestamp - votes[i-1].timestamp).total_seconds()
        time_diffs.append(diff)
    
    avg_diff = np.mean(time_diffs)
    std_diff = np.std(time_diffs)
    
    # Check for unusually fast voting (3+ standard deviations below mean)
    rapid_threshold = avg_diff - (3 * std_diff)
    
    for i, diff in enumerate(time_diffs):
        if diff < rapid_threshold and diff < 1.0:  # Less than 1 second between votes
            anomaly = AnomalyDetection(
                election_id=election_id,
                anomaly_type='RAPID_VOTING',
                severity='high',
                description=f"Rapid voting detected: {diff:.2f} seconds between votes {votes[i].id} and {votes[i+1].id}",
                detected_at=datetime.utcnow()
            )
            db.session.add(anomaly)
            db.session.commit()

def detect_vote_stuffing(election_id, votes):
    """Detect potential vote stuffing from same IP or device"""
    ip_counts = {}
    device_counts = {}
    
    for vote in votes:
        ip_counts[vote.ip_address] = ip_counts.get(vote.ip_address, 0) + 1
        device_counts[vote.device_fingerprint] = device_counts.get(vote.device_fingerprint, 0) + 1
    
    # Check for suspicious IP activity
    for ip, count in ip_counts.items():
        if count > 10:  # More than 10 votes from same IP
            anomaly = AnomalyDetection(
                election_id=election_id,
                anomaly_type='VOTE_STUFFING',
                severity='critical',
                description=f"Suspicious activity from IP {ip}: {count} votes",
                detected_at=datetime.utcnow()
            )
            db.session.add(anomaly)
            db.session.commit()
    
    # Check for suspicious device fingerprint
    for device, count in device_counts.items():
        if count > 5 and device:
            anomaly = AnomalyDetection(
                election_id=election_id,
                anomaly_type='DEVICE_ANOMALY',
                severity='high',
                description=f"Suspicious device fingerprint {device[:20]}...: {count} votes",
                detected_at=datetime.utcnow()
            )
            db.session.add(anomaly)
            db.session.commit()