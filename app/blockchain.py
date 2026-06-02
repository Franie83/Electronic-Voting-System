from web3 import Web3
from app import db
from app.models import BlockchainHash, Vote
import json
import hashlib
from datetime import datetime
from flask import current_app

class BlockchainVoting:
    def __init__(self):
        self.w3 = None
        self.contract = None
        self.contract_address = None
        self.is_enabled = False
    
    def initialize(self):
        """Initialize blockchain connection"""
        if not current_app.config.get('BLOCKCHAIN_ENABLED'):
            return
        
        try:
            self.w3 = Web3(Web3.HTTPProvider(current_app.config['WEB3_PROVIDER_URL']))
            
            if self.w3.is_connected():
                self.is_enabled = True
                self.contract_address = current_app.config['CONTRACT_ADDRESS']
                
                # Load contract ABI (simplified for demo)
                contract_abi = [
                    {
                        "inputs": [{"name": "voteHash", "type": "string"}],
                        "name": "recordVote",
                        "outputs": [],
                        "stateMutability": "nonpayable",
                        "type": "function"
                    }
                ]
                
                self.contract = self.w3.eth.contract(
                    address=self.contract_address,
                    abi=contract_abi
                )
        except Exception as e:
            current_app.logger.error(f"Blockchain initialization failed: {e}")
            self.is_enabled = False
    
    def record_vote_batch(self, votes, election_id):
        """Record a batch of votes on the blockchain"""
        if not self.is_enabled:
            return None
        
        # Create combined hash for the batch
        vote_hashes = [vote.vote_hash for vote in votes]
        batch_hash = hashlib.sha256(''.join(vote_hashes).encode()).hexdigest()
        
        try:
            # Record on blockchain (simulated for demo)
            tx_hash = self.simulate_blockchain_transaction(batch_hash)
            
            # Store blockchain reference
            blockchain_record = BlockchainHash(
                election_id=election_id,
                transaction_hash=tx_hash,
                vote_batch_hash=batch_hash,
                timestamp=datetime.utcnow()
            )
            db.session.add(blockchain_record)
            db.session.commit()
            
            return tx_hash
        except Exception as e:
            current_app.logger.error(f"Blockchain recording failed: {e}")
            return None
    
    def simulate_blockchain_transaction(self, batch_hash):
        """Simulate blockchain transaction for demo"""
        # In production, this would call the actual smart contract
        tx_hash = hashlib.sha256(f"{batch_hash}{datetime.utcnow()}".encode()).hexdigest()
        return f"0x{tx_hash[:64]}"
    
    def verify_blockchain_integrity(self, election_id):
        """Verify that votes match blockchain records"""
        blockchain_records = BlockchainHash.query.filter_by(election_id=election_id).all()
        
        if not blockchain_records:
            return {'verified': False, 'message': 'No blockchain records found'}
        
        for record in blockchain_records:
            # Get votes for this batch (in production, track batch membership)
            votes = Vote.query.filter_by(election_id=election_id).all()
            vote_hashes = [vote.vote_hash for vote in votes]
            
            computed_hash = hashlib.sha256(''.join(vote_hashes).encode()).hexdigest()
            
            if computed_hash != record.vote_batch_hash:
                return {
                    'verified': False, 
                    'message': f'Hash mismatch for block {record.block_number}'
                }
        
        return {'verified': True, 'message': 'All votes verified on blockchain'}

# Initialize blockchain instance
blockchain_voting = BlockchainVoting()

def record_vote_blockchain(votes):
    """Wrapper function to record votes on blockchain"""
    if votes:
        election_id = votes[0].election_id
        blockchain_voting.record_vote_batch(votes, election_id)

def verify_election_integrity(election_id):
    """Verify election integrity using blockchain"""
    return blockchain_voting.verify_blockchain_integrity(election_id)