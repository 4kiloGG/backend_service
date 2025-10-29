"""Email service for sending notifications."""

import smtplib
import ssl
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from email.header import Header
from typing import Optional

from core.config import get_settings

class EmailService:
    def __init__(self):
        settings = get_settings()
        self.smtp_server = settings.smtp_server
        self.smtp_port = settings.smtp_port
        self.smtp_timeout = max(5, settings.smtp_timeout)
        self.smtp_use_ssl = bool(getattr(settings, "smtp_use_ssl", False))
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
            # Ensure unicode subjects (emojis, non-latin) are encoded correctly
            try:
                msg['Subject'] = Header(subject, 'utf-8')
            except Exception:
                msg['Subject'] = subject

            # Use UTF-8 for body to ensure non-ascii content renders
            try:
                msg.attach(MIMEText(body, 'plain', 'utf-8'))
            except Exception:
                msg.attach(MIMEText(body, 'plain'))

            # Try the configured method first, then fall back to the alternative method/port.
            strategies = self._build_strategies()
            last_err: Exception | None = None
            for strat in strategies:
                method = strat["method"]  # 'starttls' or 'ssl'
                host = strat["host"]
                port = strat["port"]
                try:
                    if method == "ssl":
                        context = ssl.create_default_context()
                        with smtplib.SMTP_SSL(host, port, timeout=self.smtp_timeout, context=context) as server:
                            server.login(self.sender_email, self.sender_password)
                            server.sendmail(self.sender_email, to_email, msg.as_string())
                    else:
                        context = ssl.create_default_context()
                        with smtplib.SMTP(host, port, timeout=self.smtp_timeout) as server:
                            server.ehlo()
                            server.starttls(context=context)
                            server.ehlo()
                            server.login(self.sender_email, self.sender_password)
                            server.sendmail(self.sender_email, to_email, msg.as_string())
                    return True
                except Exception as e:
                    last_err = e
                    # Try next strategy
                    continue
            print(f"Failed to send email: {last_err}")
            return False
        except Exception as e:
            # Catch any unexpected failure outside per-strategy attempts (e.g., building message/strategies)
            print(f"Failed to send email: {e}")
            return False

    def _build_strategies(self):
        host_candidates = []
        # Prefer configured host first
        if self.smtp_server:
            host_candidates.append(self.smtp_server)
        # Add common Gmail hostnames as fallbacks if not already present
        for h in ("smtp.gmail.com", "smtp.googlemail.com"):
            if h not in host_candidates:
                host_candidates.append(h)

        strategies = []
        # Primary based on config
        if self.smtp_use_ssl or self.smtp_port == 465:
            strategies.append({"method": "ssl", "host": host_candidates[0], "port": self.smtp_port or 465})
            strategies.append({"method": "starttls", "host": host_candidates[0], "port": 587})
        else:
            strategies.append({"method": "starttls", "host": host_candidates[0], "port": self.smtp_port or 587})
            strategies.append({"method": "ssl", "host": host_candidates[0], "port": 465})

        # Finally, try alternate hostnames with standard ports
        for alt in host_candidates[1:]:
            strategies.append({"method": "starttls", "host": alt, "port": 587})
            strategies.append({"method": "ssl", "host": alt, "port": 465})
        return strategies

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