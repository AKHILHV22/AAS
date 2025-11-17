"""
Authentication routes for AAS - Story 1.1 & Story 5.1
Implements: Login (AAS-F-001), RBAC (AAS-F-002), Account lockout (AAS-F-003)
Story 5.1: Added comprehensive audit logging for authentication events
"""
from middleware.rbac import admin_required, hr_manager_required, hr_analyst_required
from datetime import datetime, timedelta
from flask import Blueprint, request, jsonify
from flask_jwt_extended import create_access_token, jwt_required, get_jwt_identity
from models import db, User, AuditLog
from config import Config
import json

auth_bp = Blueprint('auth', __name__)


@auth_bp.route('/login', methods=['POST'])
def login():
    """
    User login endpoint (AAS-F-001)
    Returns JWT token on successful authentication
    Implements account lockout after 5 failed attempts (AAS-F-003)
    """
    data = request.get_json()

    # Validate input
    if not data or not data.get('username') or not data.get('password'):
        return jsonify({
            'error': 'MissingCredentials',
            'message': 'Username and password are required'
        }), 400

    username = data.get('username')
    password = data.get('password')

    # Find user
    user = User.query.filter_by(username=username).first()

    if not user:
        return jsonify({
            'error': 'InvalidCredentials',
            'message': 'Invalid username or password'
        }), 401

    # Check if account is locked (AAS-F-003)
    if user.is_locked():
        return jsonify({
            'error': 'AccountLocked',
            'message': 'Account is locked due to multiple failed login attempts. Please try again later.'
        }), 423

    # Verify password (AAS-SR-002: bcrypt hashing)
    if not user.check_password(password):
        # Increment failed attempts
        user.increment_failed_attempts()

        # Lock account if threshold reached
        if user.failed_login_attempts >= Config.MAX_LOGIN_ATTEMPTS:
            user.locked_until = datetime.utcnow() + Config.ACCOUNT_LOCKOUT_DURATION
            db.session.commit()
            return jsonify({
                'error': 'AccountLocked',
                'message': f'Account locked due to {Config.MAX_LOGIN_ATTEMPTS} failed login attempts'
            }), 423

        db.session.commit()

        remaining_attempts = Config.MAX_LOGIN_ATTEMPTS - user.failed_login_attempts
        return jsonify({
            'error': 'InvalidCredentials',
            'message': f'Invalid username or password. {remaining_attempts} attempts remaining.'
        }), 401

    # Successful login
    user.reset_failed_attempts()
    user.update_last_activity()
    db.session.commit()

    # Log successful login (AAS-F-061) - Story 5.1
    try:
        audit_log = AuditLog(
            user_id=user.id,
            action='user_login',
            details=json.dumps({
                'username': user.username,
                'role': user.role,
                'timestamp': datetime.utcnow().isoformat()
            })
        )
        db.session.add(audit_log)
        db.session.commit()
    except Exception as e:
        # Don't fail login if audit log fails
        db.session.rollback()

    # Generate JWT token (AAS-SR-003: 15-minute expiry)
    access_token = create_access_token(
        identity=str(user.id),  # Convert to string for JWT compatibility
        additional_claims={'role': user.role}
    )

    return jsonify({
        'token': access_token,
        'role': user.role,
        'username': user.username,
        'message': 'Login successful'
    }), 200


@auth_bp.route('/verify', methods=['GET'])
@jwt_required()
def verify_token():
    """
    Verify JWT token and return user info
    Used for session validation and activity tracking (AAS-SR-003)
    """
    user_id = get_jwt_identity()
    user = User.query.get(user_id)

    if not user:
        return jsonify({
            'error': 'UserNotFound',
            'message': 'User not found'
        }), 404

    # Update last activity (AAS-SR-003: session timeout tracking)
    user.update_last_activity()
    db.session.commit()

    return jsonify({
        'user': user.to_dict(),
        'message': 'Token is valid'
    }), 200


@auth_bp.route('/logout', methods=['POST'])
@jwt_required()
def logout():
    """
    Logout endpoint (for audit logging purposes) - Story 5.1
    Client should discard the JWT token
    Logs logout event for security auditing (AAS-F-061)
    """
    user_id = get_jwt_identity()
    user = User.query.get(user_id)

    if user:
        # Log logout event (AAS-F-061) - Story 5.1
        try:
            audit_log = AuditLog(
                user_id=user.id,
                action='user_logout',
                details=json.dumps({
                    'username': user.username,
                    'timestamp': datetime.utcnow().isoformat()
                })
            )
            db.session.add(audit_log)
            db.session.commit()
        except Exception as e:
            # Don't fail logout if audit log fails
            db.session.rollback()

        # Update last activity timestamp
        user.update_last_activity()
        db.session.commit()

    return jsonify({
        'message': 'Logout successful'
    }), 200


# Test endpoints for RBAC middleware coverage


@auth_bp.route('/test/admin', methods=['GET'])
@admin_required
def test_admin_only():
    """Test endpoint - admin only"""
    return jsonify({'message': 'Admin access granted'}), 200


@auth_bp.route('/test/manager', methods=['GET'])
@hr_manager_required
def test_manager_access():
    """Test endpoint - manager and admin"""
    return jsonify({'message': 'Manager access granted'}), 200


@auth_bp.route('/test/analyst', methods=['GET'])
@hr_analyst_required
def test_analyst_access():
    """Test endpoint - any HR role"""
    return jsonify({'message': 'Analyst access granted'}), 200
