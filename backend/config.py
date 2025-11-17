"""
Configuration settings for AAS Backend
Implements security requirements: AAS-SR-001, AAS-SR-002, AAS-SR-003
"""
import os
from datetime import timedelta


class Config:
    """Base configuration class"""

    # Security: Strong secret key for JWT tokens (AAS-SR-001)
    SECRET_KEY = os.environ.get('SECRET_KEY',
                                'dev-secret-key-change-in-production')

    # JWT Configuration (AAS-SR-003: 15-minute session timeout)
    JWT_SECRET_KEY = os.environ.get('JWT_SECRET_KEY', SECRET_KEY)
    JWT_ACCESS_TOKEN_EXPIRES = timedelta(minutes=15)
    JWT_ALGORITHM = 'HS256'

    # Database Configuration (SQLite)
    SQLALCHEMY_DATABASE_URI = os.environ.get(
        'DATABASE_URL', 'sqlite:///aas.db')
    SQLALCHEMY_TRACK_MODIFICATIONS = False

    # Account Lockout Settings (AAS-F-003)
    MAX_LOGIN_ATTEMPTS = 5
    ACCOUNT_LOCKOUT_DURATION = timedelta(minutes=30)

    # CORS Settings
    CORS_ORIGINS = os.environ.get(
        'CORS_ORIGINS',
        'http://localhost:3000').split(',')

    # Security Headers (AAS-SR-001: TLS enforcement in production)
    # Note: TLS 1.2+ should be configured at reverse proxy/load balancer level
    SESSION_COOKIE_SECURE = os.environ.get('FLASK_ENV') == 'production'
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = 'Lax'
