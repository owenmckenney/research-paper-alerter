import smtplib
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText

import config


def send_email(subject: str, html_body: str):
    if not (config.SMTP_HOST and config.SMTP_PORT and config.SMTP_USER and config.SMTP_PASS and config.EMAIL_TO):
        raise ValueError("missing SMTP settings in .env (need SMTP_HOST, SMTP_PORT, SMTP_USER, SMTP_PASS, EMAIL_TO)")

    message = MIMEMultipart("alternative")
    message["Subject"] = subject
    message["From"] = config.SMTP_USER
    message["To"] = config.EMAIL_TO
    message.attach(MIMEText(html_body, "html"))

    with smtplib.SMTP(config.SMTP_HOST, int(config.SMTP_PORT)) as server:
        server.starttls()
        server.login(config.SMTP_USER, config.SMTP_PASS)
        server.sendmail(config.SMTP_USER, config.EMAIL_TO, message.as_string())
