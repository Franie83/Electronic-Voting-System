from functools import wraps
from flask import flash, redirect, url_for, current_app
from flask_login import current_user
from reportlab.pdfgen import canvas
from reportlab.lib.pagesizes import letter
from reportlab.lib import colors
from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph
from reportlab.lib.styles import getSampleStyleSheet
import qrcode
import io
import base64
from app import db
from app.models import Vote, Candidate, Position, User
from datetime import datetime
import smtplib
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart

def require_admin(f):
    """Decorator to require admin privileges"""
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if not current_user.is_authenticated or current_user.role != 'admin':
            flash('Admin access required', 'error')
            return redirect(url_for('voting.dashboard'))
        return f(*args, **kwargs)
    return decorated_function

def verify_voter_eligibility(user, election):
    """Check if user is eligible to vote in election"""
    # Check age requirement
    from datetime import date
    age = (date.today() - user.date_of_birth).days // 365
    if age < 18:
        return False
    
    # Check if user is active
    if not user.is_active or not user.is_verified:
        return False
    
    # Check election timing
    now = datetime.utcnow()
    if now < election.start_date or now > election.end_date:
        return False
    
    return True

def generate_vote_token():
    """Generate unique vote token"""
    import secrets
    return secrets.token_urlsafe(32)

def send_email(to_email, subject, body):
    """Send email notification"""
    msg = MIMEMultipart()
    msg['From'] = current_app.config['MAIL_USERNAME']
    msg['To'] = to_email
    msg['Subject'] = subject
    
    msg.attach(MIMEText(body, 'html'))
    
    try:
        server = smtplib.SMTP(
            current_app.config['MAIL_SERVER'], 
            current_app.config['MAIL_PORT']
        )
        server.starttls()
        server.login(
            current_app.config['MAIL_USERNAME'], 
            current_app.config['MAIL_PASSWORD']
        )
        server.send_message(msg)
        server.quit()
        return True
    except Exception as e:
        print(f"Email error: {e}")
        return False

def create_qr_code(data):
    """Generate QR code as base64 string"""
    qr = qrcode.QRCode(version=1, box_size=10, border=5)
    qr.add_data(data)
    qr.make(fit=True)
    
    img = qr.make_image(fill_color="black", back_color="white")
    
    # Convert to base64
    buffered = io.BytesIO()
    img.save(buffered, format="PNG")
    img_str = base64.b64encode(buffered.getvalue()).decode()
    
    return f"data:image/png;base64,{img_str}"

def generate_otp():
    """Generate 6-digit OTP"""
    import random
    return ''.join([str(random.randint(0, 9)) for _ in range(6)])

def compute_election_results(election_id):
    """Compute and return election results"""
    results = {}
    
    positions = Position.query.filter_by(election_id=election_id).all()
    
    for position in positions:
        candidates = Candidate.query.filter_by(position_id=position.id).all()
        position_results = []
        total_votes = 0
        
        for candidate in candidates:
            vote_count = Vote.query.filter_by(
                election_id=election_id,
                candidate_id=candidate.id
            ).count()
            total_votes += vote_count
            
            position_results.append({
                'candidate_id': candidate.id,
                'candidate_name': candidate.full_name,
                'party': candidate.party,
                'votes': vote_count,
                'percentage': 0  # Will calculate after total is known
            })
        
        # Calculate percentages
        for result in position_results:
            if total_votes > 0:
                result['percentage'] = (result['votes'] / total_votes) * 100
            else:
                result['percentage'] = 0
        
        # Sort by votes
        position_results.sort(key=lambda x: x['votes'], reverse=True)
        
        results[position.title] = {
            'total_votes': total_votes,
            'candidates': position_results
        }
    
    return results

def export_results_pdf(election, results):
    """Export election results to PDF"""
    filename = f"election_results_{election.id}_{datetime.now().strftime('%Y%m%d_%H%M%S')}.pdf"
    doc = SimpleDocTemplate(filename, pagesize=letter)
    story = []
    styles = getSampleStyleSheet()
    
    # Title
    title = Paragraph(f"Election Results: {election.title}", styles['Title'])
    story.append(title)
    story.append(Paragraph(f"Date: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}", styles['Normal']))
    story.append(Paragraph("<br/><br/>", styles['Normal']))
    
    # Results for each position
    for position_title, position_data in results.items():
        story.append(Paragraph(f"<b>{position_title}</b>", styles['Heading2']))
        story.append(Paragraph(f"Total Votes: {position_data['total_votes']}", styles['Normal']))
        
        # Create table
        table_data = [['Candidate', 'Party', 'Votes', 'Percentage']]
        for candidate in position_data['candidates']:
            table_data.append([
                candidate['candidate_name'],
                candidate['party'] or 'Independent',
                str(candidate['votes']),
                f"{candidate['percentage']:.2f}%"
            ])
        
        table = Table(table_data)
        table.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, 0), colors.grey),
            ('TEXTCOLOR', (0, 0), (-1, 0), colors.whitesmoke),
            ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
            ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
            ('FONTSIZE', (0, 0), (-1, 0), 12),
            ('BOTTOMPADDING', (0, 0), (-1, 0), 12),
            ('BACKGROUND', (0, 1), (-1, -1), colors.beige),
            ('GRID', (0, 0), (-1, -1), 1, colors.black)
        ]))
        
        story.append(table)
        story.append(Paragraph("<br/><br/>", styles['Normal']))
    
    doc.build(story)
    return filename