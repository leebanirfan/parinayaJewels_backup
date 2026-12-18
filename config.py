"""
config.py - Central configuration for the South Indian Wedding Jewellery app.

Beginner note:
Settings are loaded from environment variables (or a local .env file) so
secrets and AWS configuration never have to be hardcoded in Python code.
On AWS EC2, boto3 automatically uses the EC2 instance's IAM Role credentials.
"""

import os
from dotenv import load_dotenv
from werkzeug.security import generate_password_hash

# Load variables from a local ".env" file if one exists.
load_dotenv()

BASE_DIR = os.path.dirname(os.path.abspath(__file__))

# The traditional bridal jewellery categories for this project.
CATEGORIES = [
    "Necklaces",
    "Earrings",
    "Bangles",
    "Rings",
    "Maang Tikka",
    "Waist Belts",
    "Mangalasutra",
]


def _resolve_admin_password_hash():
    """
    Return the hashed admin password from environment variables.
    """
    password_hash = os.environ.get("ADMIN_PASSWORD_HASH", "").strip()
    if password_hash:
        return password_hash

    raw_password = os.environ.get("ADMIN_PASSWORD", "")
    if raw_password:
        return generate_password_hash(raw_password)

    return ""


class Config:
    """Application settings."""

    # Storage mode: json or dynamodb
    STORAGE_MODE = os.environ.get("STORAGE_MODE", "json").strip().lower()

    # Jewellery products JSON file
    JSON_DATA_FILE = os.environ.get(
        "JSON_DATA_FILE",
        os.path.join(BASE_DIR, "data", "jewellery.json"),
    )

    # AWS DynamoDB settings for jewellery products
    AWS_REGION = os.environ.get("AWS_REGION", "ap-south-1").strip()
    DYNAMODB_TABLE = os.environ.get(
        "DYNAMODB_TABLE",
        "SouthIndianJewellery"
    ).strip()

    # NEW: Separate DynamoDB table for customer orders
    ORDERS_TABLE = os.environ.get(
        "ORDERS_TABLE",
        "ParinayaJewelsOrders"
    ).strip()

    # NEW: Separate JSON file for customer orders
    ORDERS_JSON_FILE = os.environ.get(
        "ORDERS_JSON_FILE",
        os.path.join(BASE_DIR, "data", "orders.json")
    )

    # Optional DynamoDB Local endpoint
    DYNAMODB_ENDPOINT = os.environ.get("DYNAMODB_ENDPOINT", "").strip() or None

    # Flask secret key
    SECRET_KEY = os.environ.get(
        "SECRET_KEY",
        "local-dev-secret-change-before-ec2"
    )

    # Admin password hash
    ADMIN_PASSWORD_HASH = _resolve_admin_password_hash()

    # Session cookie security
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"