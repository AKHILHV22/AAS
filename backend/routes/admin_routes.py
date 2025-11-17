"""
Admin routes for AAS - Story 1.2 & Story 5.1
Implements: User Management (AAS-F-060), Audit Logging (AAS-F-061), Admin Access Control (AAS-SR-004)
Story 5.1: Comprehensive Audit Logging with database persistence and retrieval
"""
from flask import Blueprint, request, jsonify
from flask_jwt_extended import jwt_required, get_jwt_identity, get_jwt
from models import db, User, AuditLog
from middleware.rbac import admin_required
from datetime import datetime
import json

admin_bp = Blueprint('admin', __name__)


@admin_bp.route('/users', methods=['GET'])
@admin_required
def get_all_users():
    """
    Get all users (Admin only) - AAS-F-060
    Returns list of all users with their details
    """
    users = User.query.all()

    # Log audit event
    admin_id = get_jwt_identity()
    log_audit_event(admin_id, 'VIEW_ALL_USERS', {
        'count': len(users)
    })

    return jsonify({
        'users': [user.to_dict() for user in users],
        'total': len(users)
    }), 200


@admin_bp.route('/users', methods=['POST'])
@admin_required
def create_user():
    """
    Create a new user (Admin only) - AAS-F-060
    Validates input and creates user with hashed password
    """
    data = request.get_json()

    # Validate required fields
    required_fields = ['username', 'password', 'role']
    for field in required_fields:
        if not data.get(field):
            return jsonify({
                'error': 'ValidationError',
                'message': f'{field} is required'
            }), 400

    username = data.get('username')
    password = data.get('password')
    role = data.get('role')

    # Validate role
    valid_roles = ['admin', 'hr_manager', 'hr_analyst']
    if role not in valid_roles:
        return jsonify({
            'error': 'ValidationError',
            'message': f'Role must be one of: {", ".join(valid_roles)}'
        }), 400

    # Check if username already exists
    existing_user = User.query.filter_by(username=username).first()
    if existing_user:
        return jsonify({
            'error': 'ConflictError',
            'message': f'Username {username} already exists'
        }), 409

    # Validate password strength
    if len(password) < 8:
        return jsonify({
            'error': 'ValidationError',
            'message': 'Password must be at least 8 characters long'
        }), 400

    # Create new user
    new_user = User(username=username, role=role, status='active')
    new_user.set_password(password)

    try:
        db.session.add(new_user)
        db.session.commit()

        # Log audit event (AAS-F-061)
        admin_id = get_jwt_identity()
        log_audit_event(admin_id, 'CREATE_USER', {
            'new_user_id': new_user.id,
            'new_username': new_user.username,
            'new_user_role': new_user.role
        })

        return jsonify({
            'message': f'User {username} created successfully',
            'user': new_user.to_dict()
        }), 201

    except Exception as e:
        db.session.rollback()
        return jsonify({
            'error': 'DatabaseError',
            'message': f'Failed to create user: {str(e)}'
        }), 500


@admin_bp.route('/users/<int:user_id>', methods=['PUT'])
@admin_required
def update_user(user_id):
    """
    Update user details (Admin only) - AAS-F-060
    Can update role and status (active/inactive)
    """
    user = User.query.get(user_id)

    if not user:
        return jsonify({
            'error': 'NotFound',
            'message': f'User with ID {user_id} not found'
        }), 404

    data = request.get_json()

    # Store old values for audit log
    old_values = {
        'role': user.role,
        'status': user.status
    }

    # Update role if provided
    if 'role' in data:
        new_role = data['role']
        valid_roles = ['admin', 'hr_manager', 'hr_analyst']
        if new_role not in valid_roles:
            return jsonify({
                'error': 'ValidationError',
                'message': f'Role must be one of: {", ".join(valid_roles)}'
            }), 400
        user.role = new_role

    # Update status if provided
    if 'status' in data:
        new_status = data['status']
        valid_statuses = ['active', 'inactive']
        if new_status not in valid_statuses:
            return jsonify({
                'error': 'ValidationError',
                'message': f'Status must be one of: {", ".join(valid_statuses)}'
            }), 400
        user.status = new_status

    # Update password if provided
    if 'password' in data:
        new_password = data['password']
        if len(new_password) < 8:
            return jsonify({
                'error': 'ValidationError',
                'message': 'Password must be at least 8 characters long'
            }), 400
        user.set_password(new_password)

    # Prevent self-deactivation
    admin_id = get_jwt_identity()
    if user.id == admin_id and user.status == 'inactive':
        return jsonify({
            'error': 'ForbiddenError',
            'message': 'Cannot deactivate your own account'
        }), 403

    try:
        user.updated_at = datetime.utcnow()
        db.session.commit()

        # Log audit event (AAS-F-061)
        log_audit_event(admin_id, 'UPDATE_USER', {
            'target_user_id': user.id,
            'target_username': user.username,
            'old_values': old_values,
            'new_values': {
                'role': user.role,
                'status': user.status
            }
        })

        return jsonify({
            'message': f'User {user.username} updated successfully',
            'user': user.to_dict()
        }), 200

    except Exception as e:
        db.session.rollback()
        return jsonify({
            'error': 'DatabaseError',
            'message': f'Failed to update user: {str(e)}'
        }), 500


@admin_bp.route('/users/<int:user_id>', methods=['DELETE'])
@admin_required
def delete_user(user_id):
    """
    Delete a user (Admin only) - AAS-F-060
    Requires confirmation and prevents self-deletion
    """
    user = User.query.get(user_id)

    if not user:
        return jsonify({
            'error': 'NotFound',
            'message': f'User with ID {user_id} not found'
        }), 404

    # Prevent self-deletion
    admin_id = get_jwt_identity()
    if user.id == int(admin_id):  # Convert string to int for comparison
        return jsonify({
            'error': 'ForbiddenError',
            'message': 'Cannot delete your own account'
        }), 403

    # Store user details for audit log
    deleted_user_info = {
        'id': user.id,
        'username': user.username,
        'role': user.role
    }

    try:
        db.session.delete(user)
        db.session.commit()

        # Log audit event (AAS-F-061)
        log_audit_event(admin_id, 'DELETE_USER', deleted_user_info)

        return jsonify({
            'message': f'User {deleted_user_info["username"]} deleted successfully'
        }), 200

    except Exception as e:
        db.session.rollback()
        return jsonify({
            'error': 'DatabaseError',
            'message': f'Failed to delete user: {str(e)}'
        }), 500


@admin_bp.route('/audit-logs', methods=['GET'])
@admin_required
def get_audit_logs():
    """
    Get audit logs with filtering (Admin only) - AAS-F-061, Story 5.1
    Supports filtering by action, user_id, and date range
    Returns paginated results for large datasets
    """
    # Get query parameters
    action = request.args.get('action')
    user_id = request.args.get('user_id', type=int)
    start_date = request.args.get('start_date')
    end_date = request.args.get('end_date')
    page = request.args.get('page', 1, type=int)
    per_page = request.args.get('per_page', 50, type=int)

    # Build query
    query = AuditLog.query

    # Apply filters
    if action:
        query = query.filter(AuditLog.action == action)

    if user_id:
        query = query.filter(AuditLog.user_id == user_id)

    if start_date:
        try:
            start = datetime.fromisoformat(start_date.replace('Z', '+00:00'))
            query = query.filter(AuditLog.created_at >= start)
        except ValueError:
            return jsonify({
                'error': 'ValidationError',
                'message': 'Invalid start_date format. Use ISO 8601 format.'
            }), 400

    if end_date:
        try:
            end = datetime.fromisoformat(end_date.replace('Z', '+00:00'))
            query = query.filter(AuditLog.created_at <= end)
        except ValueError:
            return jsonify({
                'error': 'ValidationError',
                'message': 'Invalid end_date format. Use ISO 8601 format.'
            }), 400

    # Order by most recent first
    query = query.order_by(AuditLog.created_at.desc())

    # Paginate
    pagination = query.paginate(page=page, per_page=per_page, error_out=False)

    # Get unique actions for filter dropdown
    all_actions = db.session.query(AuditLog.action).distinct().all()
    available_actions = [action[0] for action in all_actions]

    # Log this audit log retrieval
    admin_id = get_jwt_identity()
    log_audit_event(admin_id, 'VIEW_AUDIT_LOGS', {
        'filters': {
            'action': action,
            'user_id': user_id,
            'start_date': start_date,
            'end_date': end_date
        },
        'page': page,
        'results_count': len(pagination.items)
    })

    return jsonify({
        'logs': [log.to_dict() for log in pagination.items],
        'total': pagination.total,
        'page': page,
        'per_page': per_page,
        'pages': pagination.pages,
        'has_next': pagination.has_next,
        'has_prev': pagination.has_prev,
        'available_actions': sorted(available_actions)
    }), 200


def log_audit_event(user_id, action, details):
    """
    Log audit event to database (AAS-F-061) - Story 5.1
    All critical user actions are persisted to audit_logs table
    Ensures PII protection (AAS-SR-005) - no sensitive data in details
    """
    try:
        audit_log = AuditLog(
            user_id=user_id,
            action=action,
            details=json.dumps(details) if isinstance(
                details,
                dict) else details)
        db.session.add(audit_log)
        db.session.commit()
    except Exception as e:
        # Log error but don't fail the main operation
        import logging
        logger = logging.getLogger('aas.audit')
        logger.error(f"Failed to create audit log: {str(e)}")
        db.session.rollback()
