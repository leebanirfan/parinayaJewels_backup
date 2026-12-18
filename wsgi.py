"""
wsgi.py - Production WSGI entry point for Gunicorn on AWS EC2.

Beginner note:
Flask's built-in server (`python app.py`) is only meant for local testing.
In production on EC2, Gunicorn imports `app` from this file to handle
real visitor traffic reliably:
    gunicorn -c deploy/gunicorn.conf.py wsgi:app
"""

from app import create_app

app = create_app()
