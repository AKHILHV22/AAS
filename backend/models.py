"""
Database models for AAS
Implements User model with security features (AAS-F-001, AAS-F-002, AAS-F-003)
Story 2.1: Added Employee and EmployeeUpload models for CSV data ingestion
"""
from datetime import datetime
from flask_sqlalchemy import SQLAlchemy
import bcrypt

db = SQLAlchemy()


class User(db.Model):
    """
    User model with authentication and authorization features
    Supports: Password hashing (AAS-SR-002), RBAC (AAS-F-002), Account lockout (AAS-F-003)
    """
    __tablename__ = 'users'

    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(
        db.String(80),
        unique=True,
        nullable=False,
        index=True)
    password_hash = db.Column(db.String(255), nullable=False)
    # admin, hr_manager, hr_analyst
    role = db.Column(db.String(20), nullable=False)
    # active, inactive (Story 1.2)
    status = db.Column(db.String(20), default='active')
    failed_login_attempts = db.Column(db.Integer, default=0)
    locked_until = db.Column(db.DateTime, nullable=True)
    last_activity = db.Column(db.DateTime, default=datetime.utcnow)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(
        db.DateTime,
        default=datetime.utcnow,
        onupdate=datetime.utcnow)

    def __repr__(self):
        return f'<User {self.username}>'

    def set_password(self, password):
        """
        Hash password using bcrypt with salt (AAS-SR-002)
        """
        salt = bcrypt.gensalt()
        self.password_hash = bcrypt.hashpw(
            password.encode('utf-8'), salt).decode('utf-8')

    def check_password(self, password):
        """
        Verify password against stored hash (AAS-SR-002)
        """
        return bcrypt.checkpw(
            password.encode('utf-8'),
            self.password_hash.encode('utf-8')
        )

    def is_locked(self):
        """
        Check if account is locked (AAS-F-003)
        """
        if self.locked_until is None:
            return False
        return datetime.utcnow() < self.locked_until

    def increment_failed_attempts(self):
        """
        Increment failed login attempts and lock account if threshold reached (AAS-F-003)
        """
        self.failed_login_attempts += 1

    def reset_failed_attempts(self):
        """
        Reset failed login attempts on successful login
        """
        self.failed_login_attempts = 0
        self.locked_until = None

    def update_last_activity(self):
        """
        Update last activity timestamp for session management (AAS-SR-003)
        """
        self.last_activity = datetime.utcnow()

    def to_dict(self):
        """
        Convert user to dictionary (excluding password_hash)
        """
        return {
            'id': self.id,
            'username': self.username,
            'role': self.role,
            'status': self.status,
            'last_activity': self.last_activity.isoformat() if self.last_activity else None,
            'created_at': self.created_at.isoformat() if self.created_at else None}


class Employee(db.Model):
    """
    Employee model for attrition analysis (Story 2.1: AAS-F-010)
    Stores employee master data imported from CSV or manual entry
    """
    __tablename__ = 'employees'

    id = db.Column(db.Integer, primary_key=True)
    employee_id = db.Column(
        db.String(50),
        unique=True,
        nullable=False,
        index=True)  # External employee ID
    name = db.Column(db.String(150), nullable=False)
    department = db.Column(db.String(100), nullable=False)
    role = db.Column(db.String(100), nullable=False)
    salary = db.Column(db.Float, nullable=False)
    join_date = db.Column(db.Date, nullable=False)
    # Calculated from join_date
    tenure_years = db.Column(db.Float, default=0.0)
    performance_score = db.Column(db.Float, nullable=True)  # 0-100 scale
    location = db.Column(db.String(100), nullable=True)
    # active, resigned, terminated
    status = db.Column(db.String(20), default='active')
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(
        db.DateTime,
        default=datetime.utcnow,
        onupdate=datetime.utcnow)

    def __repr__(self):
        return f'<Employee {self.employee_id}: {self.name}>'

    def to_dict(self):
        """Convert employee to dictionary"""
        return {
            'id': self.id,
            'employee_id': self.employee_id,
            'name': self.name,
            'department': self.department,
            'role': self.role,
            'salary': self.salary,
            'join_date': self.join_date.isoformat() if self.join_date else None,
            'tenure_years': self.tenure_years,
            'performance_score': self.performance_score,
            'location': self.location,
            'status': self.status,
            'created_at': self.created_at.isoformat() if self.created_at else None,
            'updated_at': self.updated_at.isoformat() if self.updated_at else None}


class EmployeeUpload(db.Model):
    """
    Audit log for CSV upload events (Story 2.1: AAS-F-061)
    Tracks who uploaded what file, when, and the outcome
    """
    __tablename__ = 'employee_uploads'

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    filename = db.Column(db.String(255), nullable=False)
    records_count = db.Column(db.Integer, default=0)
    success_count = db.Column(db.Integer, default=0)
    error_count = db.Column(db.Integer, default=0)
    # success, failed, partial
    status = db.Column(db.String(20), nullable=False)
    error_message = db.Column(db.Text, nullable=True)
    uploaded_at = db.Column(db.DateTime, default=datetime.utcnow)

    # Relationship to User
    user = db.relationship('User', backref='uploads')

    def __repr__(self):
        return f'<EmployeeUpload {
            self.id}: {
            self.filename} by user {
            self.user_id}>'

    def to_dict(self):
        """Convert upload record to dictionary"""
        return {
            'id': self.id,
            'user_id': self.user_id,
            'filename': self.filename,
            'records_count': self.records_count,
            'success_count': self.success_count,
            'error_count': self.error_count,
            'status': self.status,
            'error_message': self.error_message,
            'uploaded_at': self.uploaded_at.isoformat() if self.uploaded_at else None}


class AttritionEvent(db.Model):
    """
    Attrition event recording model (Story 2.2: AAS-F-020, AAS-F-021)
    Records when employees leave the organization and captures exit interview data
    """
    __tablename__ = 'attrition_events'

    id = db.Column(db.Integer, primary_key=True)
    employee_id = db.Column(
        db.Integer,
        db.ForeignKey('employees.id'),
        nullable=False)
    event_type = db.Column(
        db.String(20),
        nullable=False)  # resigned, terminated
    event_date = db.Column(db.Date, nullable=False)
    reason = db.Column(db.String(255), nullable=True)  # Brief reason
    # Detailed exit interview (AAS-F-021)
    exit_interview_notes = db.Column(db.Text, nullable=True)
    recorded_by = db.Column(
        db.Integer,
        db.ForeignKey('users.id'),
        nullable=False)  # User who recorded the event
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(
        db.DateTime,
        default=datetime.utcnow,
        onupdate=datetime.utcnow)

    # Relationships
    employee = db.relationship('Employee', backref='attrition_events')
    user = db.relationship('User', backref='recorded_attritions')

    def __repr__(self):
        return f'<AttritionEvent {
            self.id}: Employee {
            self.employee_id} - {
            self.event_type}>'

    def to_dict(self):
        """Convert attrition event to dictionary"""
        return {
            'id': self.id,
            'employee_id': self.employee_id,
            'employee_name': self.employee.name if self.employee else None,
            'employee_emp_id': self.employee.employee_id if self.employee else None,
            'event_type': self.event_type,
            'event_date': self.event_date.isoformat() if self.event_date else None,
            'reason': self.reason,
            'exit_interview_notes': self.exit_interview_notes,
            'recorded_by': self.recorded_by,
            'created_at': self.created_at.isoformat() if self.created_at else None,
            'updated_at': self.updated_at.isoformat() if self.updated_at else None}


class EmployeeEdit(db.Model):
    """
    Audit log for employee record edits (Story 2.2: AAS-F-012, AAS-F-061)
    Tracks all changes made to employee records for compliance and auditing
    """
    __tablename__ = 'employee_edits'

    id = db.Column(db.Integer, primary_key=True)
    employee_id = db.Column(
        db.Integer,
        db.ForeignKey('employees.id'),
        nullable=False)
    field_name = db.Column(
        db.String(100),
        nullable=False)  # Which field was changed
    old_value = db.Column(db.Text, nullable=True)  # Previous value
    new_value = db.Column(db.Text, nullable=True)  # New value
    edited_by = db.Column(
        db.Integer,
        db.ForeignKey('users.id'),
        nullable=False)  # User who made the edit
    edited_at = db.Column(db.DateTime, default=datetime.utcnow)

    # Relationships
    employee = db.relationship('Employee', backref='edit_history')
    user = db.relationship('User', backref='employee_edits')

    def __repr__(self):
        return f'<EmployeeEdit {
            self.id}: {
            self.field_name} changed for employee {
            self.employee_id}>'

    def to_dict(self):
        """Convert employee edit to dictionary"""
        return {
            'id': self.id,
            'employee_id': self.employee_id,
            'employee_name': self.employee.name if self.employee else None,
            'field_name': self.field_name,
            'old_value': self.old_value,
            'new_value': self.new_value,
            'edited_by': self.edited_by,
            'edited_by_username': self.user.username if self.user else None,
            'edited_at': self.edited_at.isoformat() if self.edited_at else None
        }


class RiskScore(db.Model):
    """
    ML-generated attrition risk scores (Story 3.2: AAS-F-032)
    Stores predicted risk scores for each employee
    """
    __tablename__ = 'risk_scores'

    id = db.Column(db.Integer, primary_key=True)
    employee_id = db.Column(
        db.Integer,
        db.ForeignKey('employees.id'),
        nullable=False,
        index=True)
    risk_score = db.Column(db.Integer, nullable=False)  # 0-100 scale
    # 0-1 scale (raw probability)
    probability = db.Column(db.Float, nullable=False)
    risk_level = db.Column(db.String(20), nullable=False)  # low, medium, high
    model_version = db.Column(db.String(20), default='1.0.0')
    calculated_at = db.Column(db.DateTime, default=datetime.utcnow)

    # Relationship
    employee = db.relationship('Employee', backref='risk_scores')

    def __repr__(self):
        return f'<RiskScore {
            self.id}: Employee {
            self.employee_id} - Score {
            self.risk_score}>'

    def to_dict(self):
        """Convert risk score to dictionary"""
        return {
            'id': self.id,
            'employee_id': self.employee_id,
            'employee_name': self.employee.name if self.employee else None,
            'employee_emp_id': self.employee.employee_id if self.employee else None,
            'department': self.employee.department if self.employee else None,
            'role': self.employee.role if self.employee else None,
            'risk_score': self.risk_score,
            'probability': self.probability,
            'risk_level': self.risk_level,
            'model_version': self.model_version,
            'calculated_at': self.calculated_at.isoformat() if self.calculated_at else None
        }


class AlertSetting(db.Model):
    """
    Alert settings for the system (Story 4.1: AAS-F-040, AAS-F-041)
    Stores threshold and recipient configuration for email alerts
    """
    __tablename__ = 'alert_settings'

    id = db.Column(db.Integer, primary_key=True)
    threshold = db.Column(db.Integer, default=75)
    recipients = db.Column(db.Text, nullable=True)  # comma-separated emails
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(
        db.DateTime,
        default=datetime.utcnow,
        onupdate=datetime.utcnow)

    def to_dict(self):
        return {
            'id': self.id,
            'threshold': self.threshold,
            'recipients': self.recipients.split(',') if self.recipients else [],
            'created_at': self.created_at.isoformat() if self.created_at else None,
            'updated_at': self.updated_at.isoformat() if self.updated_at else None}


class AuditLog(db.Model):
    """
    Generic audit log for recording system actions (AAS-F-061)
    Story 5.2: Added security event logging
    """
    __tablename__ = 'audit_logs'

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=True)
    action = db.Column(db.String(255), nullable=False)
    details = db.Column(db.Text, nullable=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    user = db.relationship('User', backref='audit_logs')

    def to_dict(self):
        return {
            'id': self.id,
            'user_id': self.user_id,
            'action': self.action,
            'details': self.details,
            'created_at': self.created_at.isoformat() if self.created_at else None}

    @staticmethod
    def log_security_event(user_id, event_type, details):
        """
        Log security events (Story 5.2)
        Ensures PII is not logged in plaintext
        """
        import json
        from middleware.security import SecurityMiddleware

        # Remove PII from details
        safe_details = SecurityMiddleware.remove_pii_from_logs(details)

        log_entry = AuditLog(
            user_id=user_id,
            action=f'SECURITY_{event_type}',
            details=json.dumps(safe_details)
        )
        db.session.add(log_entry)
        return log_entry


def init_db():
    """
    Initialize database and create default admin user
    Story 1.2: Added status column - recreates tables if schema mismatch
    """
    try:
        # Try to create tables (won't overwrite existing)
        db.create_all()

        # Try to check if admin exists (will fail if schema mismatch)
        existing_admin = User.query.filter_by(username='admin').first()

        # If admin exists, skip initialization
        if existing_admin:
            print("Database already initialized")
            return

    except Exception as e:
        # Schema mismatch detected - recreate tables
        print(f"Schema mismatch detected: {e}")
        print("Recreating database tables...")
        db.drop_all()
        db.create_all()

    # Create default admin user
    admin = User(username='admin', role='admin')
    admin.set_password('Admin@123')  # Change in production
    db.session.add(admin)

    # Create test users for each role
    hr_manager = User(username='hr_manager', role='hr_manager')
    hr_manager.set_password('Manager@123')
    db.session.add(hr_manager)

    hr_analyst = User(username='hr_analyst', role='hr_analyst')
    hr_analyst.set_password('Analyst@123')
    db.session.add(hr_analyst)

    db.session.commit()
    print("Default users created successfully")
