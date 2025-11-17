"""
Security Middleware
Story 5.2: Security Headers, Input Validation, XSS/SQL Injection Prevention
Implements Helmet.js-equivalent security headers and comprehensive input sanitization
"""
import re
import html
from functools import wraps
from flask import request, jsonify, g
from security_config import (
    SECURITY_HEADERS,
    CONTENT_SECURITY_POLICY,
    VALIDATION_RULES,
    SQL_DANGEROUS_PATTERNS,
    XSS_DANGEROUS_PATTERNS,
    PII_FIELDS,
    SECURITY_EVENT_TYPES,
    FILE_UPLOAD_CONFIG
)


class SecurityMiddleware:
    """
    Middleware class for security headers and input validation
    """

    @staticmethod
    def add_security_headers(response):
        """
        Add security headers to all responses (Helmet.js equivalent)
        AAS-SR-001: TLS enforcement headers
        """
        # Add all security headers
        for header, value in SECURITY_HEADERS.items():
            response.headers[header] = value

        # Add Content Security Policy
        csp_parts = [f"{key} {value}" for key,
                     value in CONTENT_SECURITY_POLICY.items()]
        response.headers['Content-Security-Policy'] = '; '.join(csp_parts)

        return response

    @staticmethod
    def sanitize_input(value, field_type='text'):
        """
        Sanitize input to prevent XSS and injection attacks
        """
        if value is None:
            return None

        if not isinstance(value, str):
            return value

        # HTML escape to prevent XSS
        sanitized = html.escape(value)

        # Remove null bytes
        sanitized = sanitized.replace('\x00', '')

        # Trim whitespace
        sanitized = sanitized.strip()

        return sanitized

    @staticmethod
    def detect_sql_injection(value):
        """
        Detect potential SQL injection attempts
        Returns True if suspicious pattern found
        """
        if not isinstance(value, str):
            return False

        value_upper = value.upper()

        for pattern in SQL_DANGEROUS_PATTERNS:
            if re.search(pattern, value_upper, re.IGNORECASE):
                return True

        return False

    @staticmethod
    def detect_xss(value):
        """
        Detect potential XSS attempts
        Returns True if suspicious pattern found
        """
        if not isinstance(value, str):
            return False

        for pattern in XSS_DANGEROUS_PATTERNS:
            if re.search(pattern, value, re.IGNORECASE):
                return True

        return False

    @staticmethod
    def validate_field(value, field_name):
        """
        Validate field against predefined rules
        Returns (is_valid, error_message)
        """
        if field_name not in VALIDATION_RULES:
            return True, None

        rules = VALIDATION_RULES[field_name]

        if value is None or value == '':
            return True, None  # Allow empty for optional fields

        # Check min/max length
        if 'min_length' in rules and len(value) < rules['min_length']:
            return False, f"{field_name} must be at least {
                rules['min_length']} characters"

        if 'max_length' in rules and len(value) > rules['max_length']:
            return False, f"{field_name} must not exceed {
                rules['max_length']} characters"

        # Check pattern
        if 'pattern' in rules and not re.match(rules['pattern'], value):
            desc = rules.get('description', 'Invalid format')
            return False, f"{field_name}: {desc}"

        # Password-specific validation
        if field_name == 'password':
            if rules.get('require_uppercase') and not re.search(
                    r'[A-Z]', value):
                return False, "Password must contain at least one uppercase letter"
            if rules.get('require_lowercase') and not re.search(
                    r'[a-z]', value):
                return False, "Password must contain at least one lowercase letter"
            if rules.get('require_digit') and not re.search(r'\d', value):
                return False, "Password must contain at least one digit"
            if rules.get('require_special'):
                special_chars = rules.get('special_chars', '@$!%*?&#')
                if not re.search(f'[{re.escape(special_chars)}]', value):
                    return False, f"Password must contain at least one special character ({special_chars})"

        return True, None

    @staticmethod
    def remove_pii_from_logs(data):
        """
        Remove PII fields from data before logging
        AAS-SR-005: No plaintext PII in logs
        """
        if not isinstance(data, dict):
            return data

        sanitized = data.copy()

        for field in PII_FIELDS:
            if field in sanitized:
                sanitized[field] = '***REDACTED***'

        return sanitized

    @staticmethod
    def validate_file_upload(file):
        """
        Validate uploaded file for security
        Returns (is_valid, error_message)
        """
        if not file:
            return False, "No file provided"

        # Check file size
        file.seek(0, 2)  # Seek to end
        file_size = file.tell()
        file.seek(0)  # Reset to beginning

        if file_size > FILE_UPLOAD_CONFIG['max_file_size']:
            max_mb = FILE_UPLOAD_CONFIG['max_file_size'] / (1024 * 1024)
            return False, f"File size exceeds {max_mb}MB limit"

        # Check file extension
        filename = file.filename.lower()
        ext = filename.rsplit('.', 1)[-1] if '.' in filename else ''

        if ext not in FILE_UPLOAD_CONFIG['allowed_extensions']:
            return False, f"File type .{ext} not allowed. Allowed: {
                ', '.join(
                    FILE_UPLOAD_CONFIG['allowed_extensions'])}"

        # Check MIME type
        content_type = file.content_type
        if content_type not in FILE_UPLOAD_CONFIG['allowed_mime_types']:
            return False, f"Invalid file content type: {content_type}"

        return True, None


def validate_input(required_fields=None, optional_fields=None):
    """
    Decorator to validate and sanitize request input
    Prevents SQL Injection, XSS, and validates against rules
    """
    def decorator(f):
        @wraps(f)
        def wrapper(*args, **kwargs):
            # Get JSON data
            data = request.get_json() if request.is_json else {}

            # Check required fields
            if required_fields:
                missing = [
                    field for field in required_fields if field not in data or data[field] is None]
                if missing:
                    return jsonify(
                        {
                            'error': 'VALIDATION_ERROR', 'message': f'Missing required fields: {
                                ", ".join(missing)}'}), 400

            # Validate and sanitize all fields
            validated_data = {}
            all_fields = (required_fields or []) + (optional_fields or [])

            for field in all_fields:
                if field not in data:
                    continue

                value = data[field]

                # Skip validation for None values in optional fields
                if value is None and field in (optional_fields or []):
                    validated_data[field] = None
                    continue

                # Sanitize string values
                if isinstance(value, str):
                    # Detect SQL injection
                    if SecurityMiddleware.detect_sql_injection(value):
                        # Log security event
                        from models import db, AuditLog
                        try:
                            AuditLog.log_security_event(
                                user_id=getattr(
                                    g,
                                    'current_user_id',
                                    None),
                                event_type=SECURITY_EVENT_TYPES['SQL_INJECTION_ATTEMPT'],
                                details={
                                    'field': field,
                                    'endpoint': request.endpoint})
                            db.session.commit()
                        except BaseException:
                            pass

                        return jsonify({
                            'error': 'SECURITY_VIOLATION',
                            'message': 'Suspicious input detected'
                        }), 400

                    # Detect XSS
                    if SecurityMiddleware.detect_xss(value):
                        # Log security event
                        from models import db, AuditLog
                        try:
                            AuditLog.log_security_event(
                                user_id=getattr(
                                    g,
                                    'current_user_id',
                                    None),
                                event_type=SECURITY_EVENT_TYPES['XSS_ATTEMPT'],
                                details={
                                    'field': field,
                                    'endpoint': request.endpoint})
                            db.session.commit()
                        except BaseException:
                            pass

                        return jsonify({
                            'error': 'SECURITY_VIOLATION',
                            'message': 'Suspicious input detected'
                        }), 400

                    # Validate against rules
                    is_valid, error_msg = SecurityMiddleware.validate_field(
                        value, field)
                    if not is_valid:
                        return jsonify(
                            {'error': 'VALIDATION_ERROR', 'message': error_msg}), 400

                    # Sanitize
                    validated_data[field] = SecurityMiddleware.sanitize_input(
                        value)
                else:
                    validated_data[field] = value

            # Store validated data in Flask's g object
            g.validated_data = validated_data

            return f(*args, **kwargs)

        return wrapper
    return decorator


def rate_limit(limit='60 per minute'):
    """
    Rate limiting decorator (placeholder - requires Flask-Limiter in production)
    """
    def decorator(f):
        @wraps(f)
        def wrapper(*args, **kwargs):
            # In production, use Flask-Limiter
            # For now, this is a placeholder
            return f(*args, **kwargs)
        return wrapper
    return decorator
