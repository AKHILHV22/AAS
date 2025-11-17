"""
Role-Based Access Control (RBAC) middleware
Implements: AAS-F-002, AAS-SR-004
"""
from functools import wraps
from flask import jsonify
from flask_jwt_extended import get_jwt, verify_jwt_in_request


def role_required(*allowed_roles):
    """
    Decorator to enforce role-based access control (AAS-F-002)
    Usage: @role_required('admin', 'hr_manager')
    """
    def decorator(fn):
        @wraps(fn)
        def wrapper(*args, **kwargs):
            # Verify JWT token is present
            verify_jwt_in_request()

            # Get claims from JWT
            claims = get_jwt()
            user_role = claims.get('role')

            # Check if user role is in allowed roles
            if user_role not in allowed_roles:
                return jsonify({
                    'error': 'Forbidden',
                    'message': 'You do not have permission to access this resource'
                }), 403

            return fn(*args, **kwargs)
        return wrapper
    return decorator


def admin_required(fn):
    """
    Decorator to require admin role (AAS-SR-004)
    """
    return role_required('admin')(fn)


def hr_manager_required(fn):
    """
    Decorator to require hr_manager or admin role
    """
    return role_required('admin', 'hr_manager')(fn)


def hr_analyst_required(fn):
    """
    Decorator to require any HR role (analyst, manager, or admin)
    """
    return role_required('admin', 'hr_manager', 'hr_analyst')(fn)
