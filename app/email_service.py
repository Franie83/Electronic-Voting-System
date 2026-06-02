# app/email_service.py
import smtplib
import random
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from datetime import datetime, timedelta

class EmailOTPService:
    def __init__(self):
        self.otp_length = 6
        self.otp_expiry_minutes = 5
        self.max_attempts = 3
        
        # Email configuration - Update these with your actual email settings
        self.smtp_server = "smtp.gmail.com"  # Change to your SMTP server
        self.smtp_port = 587
        self.sender_email = "your-email@gmail.com"  # Change to your email
        self.sender_password = "your-app-password"  # Use App Password for Gmail
    
    def generate_otp(self):
        """Generate a 6-digit OTP"""
        return ''.join([str(random.randint(0, 9)) for _ in range(self.otp_length)])
    
    def send_otp_email(self, recipient_email, otp_code):
        """Send OTP via email using SMTP"""
        try:
            message = MIMEMultipart()
            message["From"] = self.sender_email
            message["To"] = recipient_email
            message["Subject"] = "🔐 Your ICAN Voting System Login OTP"
            
            # HTML Email Body
            html_body = f"""
            <!DOCTYPE html>
            <html>
            <head>
                <style>
                    body {{ font-family: Arial, sans-serif; }}
                    .container {{ max-width: 600px; margin: 0 auto; padding: 20px; }}
                    .header {{ background-color: #2c3e50; color: white; padding: 20px; text-align: center; }}
                    .otp-code {{ font-size: 48px; font-weight: bold; letter-spacing: 5px; 
                                 background-color: #f0f0f0; padding: 20px; text-align: center; 
                                 border-radius: 10px; margin: 20px 0; }}
                    .footer {{ font-size: 12px; color: #666; text-align: center; margin-top: 20px; }}
                    .warning {{ color: #e74c3c; font-size: 12px; }}
                </style>
            </head>
            <body>
                <div class="container">
                    <div class="header">
                        <h2>ICAN Electronic Voting System</h2>
                    </div>
                    <div style="padding: 20px;">
                        <h3>Your Login Verification Code</h3>
                        <p>Please use the following code to complete your login:</p>
                        <div class="otp-code">
                            {otp_code}
                        </div>
                        <p>This code will expire in <strong>5 minutes</strong>.</p>
                        <p>If you didn't request this code, please ignore this email.</p>
                        <div class="warning">
                            ⚠️ Never share this code with anyone. Our support team will never ask for it.
                        </div>
                    </div>
                    <div class="footer">
                        <p>This is an automated message. Please do not reply to this email.</p>
                        <p>&copy; 2024 ICAN Electronic Voting System. All rights reserved.</p>
                    </div>
                </div>
            </body>
            </html>
            """
            
            message.attach(MIMEText(html_body, "html"))
            
            # Send email
            server = smtplib.SMTP(self.smtp_server, self.smtp_port)
            server.starttls()
            server.login(self.sender_email, self.sender_password)
            server.send_message(message)
            server.quit()
            
            return True
        except Exception as e:
            print(f"Email sending failed: {e}")
            return False
    
    def send_otp(self, user):
        """Generate and send OTP to user's email"""
        from app import db
        
        otp = self.generate_otp()
        
        # Update user with OTP info
        user.otp_code = otp
        user.otp_created_at = datetime.utcnow()
        user.otp_attempts = 0
        db.session.commit()
        
        # Send email
        success = self.send_otp_email(user.email, otp)
        
        if success:
            return otp
        return None
    
    def verify_otp(self, user, entered_otp):
        """Verify the entered OTP"""
        from app import db
        
        if not user.otp_code or not user.otp_created_at:
            return False, "No OTP found. Please request a new code."
        
        # Check attempts
        if user.otp_attempts >= self.max_attempts:
            return False, "Too many failed attempts. Please request a new code."
        
        # Check expiry (5 minutes)
        expiry_time = user.otp_created_at + timedelta(minutes=self.otp_expiry_minutes)
        if datetime.utcnow() > expiry_time:
            return False, "OTP has expired. Please request a new code."
        
        # Verify OTP
        if user.otp_code != entered_otp:
            user.otp_attempts += 1
            db.session.commit()
            remaining = self.max_attempts - user.otp_attempts
            return False, f"Invalid OTP. {remaining} attempts remaining."
        
        # Clear OTP after successful verification
        user.otp_code = None
        user.otp_created_at = None
        user.otp_attempts = 0
        db.session.commit()
        
        return True, "OTP verified successfully"
    
    def resend_otp(self, user):
        """Resend OTP to user's email"""
        from app import db
        
        # Clear existing OTP
        user.otp_code = None
        user.otp_created_at = None
        user.otp_attempts = 0
        db.session.commit()
        
        # Send new OTP
        return self.send_otp(user)


# Create singleton instance
email_otp_service = EmailOTPService()