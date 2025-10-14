"""Email service for sending notifications."""

import smtplib
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from typing import Optional
from core.config import get_settings

class EmailService:
    def __init__(self):
        settings = get_settings()
        self.smtp_server = settings.smtp_server
        self.smtp_port = settings.smtp_port
        self.sender_email = settings.sender_email
        self.sender_password = settings.sender_password

    def send_email(self, to_email: str, subject: str, body: str) -> bool:
        """Send an email. Returns True if successful."""
        if not all([self.sender_email, self.sender_password]):
            print("Email credentials not configured. Skipping email send.")
            return False

        try:
            msg = MIMEMultipart()
            msg['From'] = self.sender_email
            msg['To'] = to_email
            msg['Subject'] = subject

            msg.attach(MIMEText(body, 'plain'))

            # Add timeout to prevent hanging
            server = smtplib.SMTP(self.smtp_server, self.smtp_port, timeout=10)
            server.starttls()
            server.login(self.sender_email, self.sender_password)
            text = msg.as_string()
            server.sendmail(self.sender_email, to_email, text)
            server.quit()
            return True
        except Exception as e:
            print(f"Failed to send email: {e}")
            return False

    def send_approval_email(self, user_email: str, first_name: str) -> bool:
        """Send approval notification."""
        subject = "Account Approved - Welcome!"
        body = f"""
        Hi {first_name},

        Your account has been approved by an admin. You can now log in to the application.

        Welcome aboard!

        Best,
        The Team
        """
        return self.send_email(user_email, subject, body.strip())

    def send_rejection_email(self, user_email: str, first_name: str, reason: Optional[str] = None) -> bool:
        """Send rejection notification."""
        subject = "Account Registration Update"
        body = f"""
        Hi {first_name},

        Unfortunately, your account registration has been rejected.
        """
        if reason:
            body += f"\n\nReason: {reason}"
        body += """

        Please contact support if you have questions.

        Best,
        The Team
        """
        return self.send_email(user_email, subject, body.strip())

# Global instance
email_service = EmailService()