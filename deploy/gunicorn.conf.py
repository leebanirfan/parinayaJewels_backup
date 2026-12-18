"""
deploy/gunicorn.conf.py - Gunicorn production server settings for AWS EC2.

Beginner note:
Gunicorn runs behind Nginx on localhost (127.0.0.1:8000) so visitors never
talk directly to Python; Nginx handles HTTP connections and forwards app
requests here.
"""

# Listen only on localhost; Nginx reverse-proxies public port 80 traffic here.
bind = "127.0.0.1:8000"

# Suitable default for a small EC2 instance (e.g. t2.micro / t3.micro).
workers = 2
threads = 2

# Restart workers if a request hangs longer than 30 seconds.
timeout = 30

# Send access and error logs to stdout/stderr so systemd journalctl captures them.
accesslog = "-"
errorlog = "-"
loglevel = "info"
