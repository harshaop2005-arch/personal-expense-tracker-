"""All settings, read from environment variables (or a local .env file)."""
import os

from dotenv import load_dotenv

load_dotenv()  # copies values from the .env file into environment variables


class Config:
    SECRET_KEY = os.getenv("SECRET_KEY")

    DB_HOST = os.getenv("DB_HOST", "localhost")
    DB_PORT = int(os.getenv("DB_PORT", "3306"))
    DB_USER = os.getenv("DB_USER", "expense_user")
    DB_PASSWORD = os.getenv("DB_PASSWORD", "")
    DB_NAME = os.getenv("DB_NAME", "expense_tracker")

    CURRENCY = os.getenv("CURRENCY", "₹")
    DEBUG = os.getenv("FLASK_DEBUG", "0") == "1"

    # Safer session cookie settings
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"
