"""
Risk Score API Routes (Story 3.2: AAS-F-032, AAS-F-033)
Provides endpoints for calculating and retrieving employee attrition risk scores
"""
from flask import Blueprint, request, jsonify
from flask_jwt_extended import jwt_required, get_jwt_identity
from models import db, Employee, RiskScore, User, AlertSetting, AuditLog
from middleware.rbac import hr_analyst_required, hr_manager_required
import requests
import os
from datetime import datetime
import logging
import smtplib
from email.message import EmailMessage
import json

risk_bp = Blueprint('risk', __name__)
logger = logging.getLogger(__name__)


def send_alert_email(subject: str, body: str, recipients: list):
    """Send a simple plaintext email to recipients using SMTP settings from env vars.
    Returns (True, None) on success or (False, error_message) on failure.
    """
    smtp_host = os.environ.get('SMTP_HOST', 'localhost')
    smtp_port = int(os.environ.get('SMTP_PORT', 1025))
    smtp_user = os.environ.get('SMTP_USER')
    smtp_pass = os.environ.get('SMTP_PASS')
    from_email = os.environ.get('FROM_EMAIL', 'alerts@example.com')

    msg = EmailMessage()
    msg['Subject'] = subject
    msg['From'] = from_email
    msg['To'] = ', '.join(recipients)
    msg.set_content(body)

    try:
        with smtplib.SMTP(smtp_host, smtp_port, timeout=10) as server:
            # If credentials provided, try STARTTLS + login
            if smtp_user and smtp_pass:
                try:
                    server.starttls()
                except Exception:
                    # Some test SMTP servers (like local dev servers) may not
                    # support STARTTLS
                    pass
                server.login(smtp_user, smtp_pass)
            server.send_message(msg)
        return True, None
    except Exception as e:
        logger.error(f"Failed to send alert email: {e}")
        return False, str(e)


# ML Service configuration
ML_SERVICE_URL = os.environ.get('ML_SERVICE_URL', 'http://localhost:5001')


@risk_bp.route('/api/risk-scores/calculate', methods=['POST'])
@jwt_required()
@hr_analyst_required
def calculate_risk_scores():
    """
    Calculate risk scores for all active employees or specific employees
    Calls ML Service for predictions and saves to database (AAS-F-032)

    Request body (optional):
    {
        "employee_ids": [1, 2, 3]  // If omitted, calculates for all active employees
    }

    Response:
    {
        "message": "Risk scores calculated successfully",
        "processed": 150,
        "saved": 150,
        "failed": 0,
        "high_risk_count": 23
    }
    """
    try:
        data = request.get_json() or {}
        employee_ids = data.get('employee_ids', None)

        # Get employees to process
        if employee_ids:
            employees = Employee.query.filter(
                Employee.id.in_(employee_ids),
                Employee.status == 'active'
            ).all()
        else:
            employees = Employee.query.filter_by(status='active').all()

        if not employees:
            return jsonify({'error': 'No active employees found'}), 404

        # Prepare employee data for ML service
        employee_data = []
        for emp in employees:
            employee_data.append({
                'id': emp.id,
                'join_date': emp.join_date.isoformat() if emp.join_date else '2020-01-01',
                'salary': emp.salary,
                'performance_score': emp.performance_score or 50,
                'department': emp.department,
                'role': emp.role,
                'location': emp.location or ''
            })

        # Call ML Service
        try:
            response = requests.post(
                f'{ML_SERVICE_URL}/api/batch-predict',
                json={'employees': employee_data},
                timeout=30
            )

            if response.status_code != 200:
                logger.error(f"ML Service error: {response.text}")
                return jsonify({
                    'error': 'ML Service returned an error',
                    'details': response.text
                }), 503

            predictions = response.json()['predictions']

        except requests.exceptions.ConnectionError:
            return jsonify({
                'error': 'Cannot connect to ML Service. Please ensure it is running.',
                'ml_service_url': ML_SERVICE_URL
            }), 503
        except requests.exceptions.Timeout:
            return jsonify({'error': 'ML Service request timed out'}), 504
        except Exception as e:
            logger.error(f"ML Service request failed: {str(e)}")
            return jsonify(
                {'error': f'Failed to get predictions: {str(e)}'}), 500

        # Save predictions to database
        saved_count = 0
        failed_count = 0
        high_risk_count = 0

        for prediction in predictions:
            try:
                employee_id = prediction['employee_id']
                risk_score = prediction['risk_score']
                probability = prediction['probability']
                risk_level = prediction['risk_level']

                # Delete old risk score for this employee (keep only latest)
                RiskScore.query.filter_by(employee_id=employee_id).delete()

                # Create new risk score record
                new_risk_score = RiskScore(
                    employee_id=employee_id,
                    risk_score=risk_score,
                    probability=probability,
                    risk_level=risk_level,
                    model_version=response.json().get('model_version', '1.0.0')
                )

                db.session.add(new_risk_score)
                saved_count += 1

                if risk_score >= 75:
                    high_risk_count += 1

            except Exception as e:
                logger.error(
                    f"Failed to save risk score for employee {
                        prediction.get('employee_id')}: {
                        str(e)}")
                failed_count += 1

        db.session.commit()

        # --- Automated Alerting (Story 4.1 integration) ---
        try:
            settings = AlertSetting.query.first()
            if settings and settings.recipients:
                # Respect configured threshold (fallback to 75)
                threshold = settings.threshold or 75
                recipients = [
                    r.strip() for r in settings.recipients.split(',') if r.strip()]

                if recipients:
                    # Find current high-risk records (based on threshold)
                    high_records = RiskScore.query.join(Employee).filter(
                        RiskScore.risk_score >= threshold,
                        Employee.status == 'active'
                    ).all()

                    if high_records:
                        body_lines = [
                            f"Automated High Risk Alert - {len(high_records)} employees exceeded threshold {threshold}",
                            '',
                            'Employee Name (Employee ID) - Score - Department'
                        ]

                        for rec in high_records:
                            emp = rec.employee
                            body_lines.append(
                                f"{emp.name} ({emp.employee_id}) - {rec.risk_score} - {emp.department}"
                            )

                        body = "\n".join(body_lines)
                        subject = f"High Risk Employees Alert - {
                            len(high_records)}"

                        success, err = send_alert_email(
                            subject, body, recipients)

                        # Record audit log for alert attempt
                        audit = AuditLog(
                            user_id=get_jwt_identity(),
                            action='alert_sent' if success else 'alert_failed',
                            details=json.dumps({
                                'recipients': recipients,
                                'count': len(high_records),
                                'threshold': threshold,
                                'error': err
                            })
                        )
                        db.session.add(audit)
                        db.session.commit()

        except Exception as alert_exc:
            # Do not fail main operation if alerts fail
            logger.error(f"Alerting pipeline failed: {alert_exc}")

        return jsonify({
            'message': 'Risk scores calculated successfully',
            'processed': len(predictions),
            'saved': saved_count,
            'failed': failed_count,
            'high_risk_count': high_risk_count,
            'timestamp': datetime.utcnow().isoformat()
        }), 200

    except Exception as e:
        db.session.rollback()
        logger.error(f"Error calculating risk scores: {str(e)}")
        return jsonify({'error': str(e)}), 500


@risk_bp.route('/api/risk-scores', methods=['GET'])
@jwt_required()
@hr_analyst_required
def get_risk_scores():
    """
    Get all risk scores with optional filtering

    Query parameters:
    - risk_level: low, medium, high
    - department: Department name
    - min_score: Minimum risk score (0-100)
    - max_score: Maximum risk score (0-100)
    - limit: Number of records to return (default: 100)
    - offset: Pagination offset (default: 0)

    Response:
    {
        "risk_scores": [...],
        "total": 150,
        "limit": 100,
        "offset": 0
    }
    """
    try:
        # Get query parameters
        risk_level = request.args.get('risk_level', None)
        department = request.args.get('department', None)
        min_score = request.args.get('min_score', type=int)
        max_score = request.args.get('max_score', type=int)
        limit = request.args.get('limit', 100, type=int)
        offset = request.args.get('offset', 0, type=int)

        # Build query
        query = RiskScore.query.join(Employee)

        if risk_level:
            query = query.filter(RiskScore.risk_level == risk_level)

        if department:
            query = query.filter(Employee.department == department)

        if min_score is not None:
            query = query.filter(RiskScore.risk_score >= min_score)

        if max_score is not None:
            query = query.filter(RiskScore.risk_score <= max_score)

        # Filter only active employees
        query = query.filter(Employee.status == 'active')

        # Order by risk score (highest first)
        query = query.order_by(RiskScore.risk_score.desc())

        # Get total count
        total = query.count()

        # Apply pagination
        risk_scores = query.limit(limit).offset(offset).all()

        return jsonify({
            'risk_scores': [rs.to_dict() for rs in risk_scores],
            'total': total,
            'limit': limit,
            'offset': offset
        }), 200

    except Exception as e:
        logger.error(f"Error fetching risk scores: {str(e)}")
        return jsonify({'error': str(e)}), 500


@risk_bp.route('/api/risk-scores/high-risk', methods=['GET'])
@jwt_required()
@hr_analyst_required
def get_high_risk_employees():
    """
    Get list of high-risk employees (score >= 75) (AAS-F-033)

    Query parameters:
    - threshold: Risk score threshold (default: 75)
    - department: Filter by department
    - limit: Number of records to return (default: 50)

    Response:
    {
        "high_risk_employees": [...],
        "total": 23,
        "threshold": 75
    }
    """
    try:
        threshold = request.args.get('threshold', 75, type=int)
        department = request.args.get('department', None)
        limit = request.args.get('limit', 50, type=int)

        # Build query
        query = RiskScore.query.join(Employee).filter(
            RiskScore.risk_score >= threshold,
            Employee.status == 'active'
        )

        if department:
            query = query.filter(Employee.department == department)

        # Order by risk score (highest first)
        query = query.order_by(RiskScore.risk_score.desc())

        # Get total count
        total = query.count()

        # Apply limit
        high_risk = query.limit(limit).all()

        return jsonify({
            'high_risk_employees': [rs.to_dict() for rs in high_risk],
            'total': total,
            'threshold': threshold,
            'timestamp': datetime.utcnow().isoformat()
        }), 200

    except Exception as e:
        logger.error(f"Error fetching high-risk employees: {str(e)}")
        return jsonify({'error': str(e)}), 500


@risk_bp.route('/api/risk-scores/employee/<int:employee_id>', methods=['GET'])
@jwt_required()
@hr_analyst_required
def get_employee_risk_score(employee_id):
    """
    Get risk score for a specific employee

    Response:
    {
        "employee_id": 1,
        "employee_name": "John Doe",
        "risk_score": 78,
        "risk_level": "high",
        "probability": 0.78,
        "calculated_at": "2025-11-10T10:30:00"
    }
    """
    try:
        employee = Employee.query.get(employee_id)

        if not employee:
            return jsonify({
                'error': 'Employee not found',
                'employee_id': employee_id
            }), 404

        # Get latest risk score
        risk_score = RiskScore.query.filter_by(
            employee_id=employee_id).order_by(
            RiskScore.calculated_at.desc()).first()

        if not risk_score:
            return jsonify({
                'message': 'No risk score calculated for this employee',
                'employee_id': employee_id,
                'employee_name': employee.name
            }), 404

        return jsonify(risk_score.to_dict()), 200

    except Exception as e:
        logger.error(
            f"Error fetching risk score for employee {employee_id}: {
                str(e)}")
        return jsonify({'error': str(e)}), 500


@risk_bp.route('/api/risk-scores/statistics', methods=['GET'])
@jwt_required()
@hr_analyst_required
def get_risk_statistics():
    """
    Get risk score statistics and distribution

    Response:
    {
        "total_employees": 150,
        "employees_scored": 150,
        "high_risk": 23,
        "medium_risk": 67,
        "low_risk": 60,
        "average_score": 52.3,
        "by_department": {...}
    }
    """
    try:
        # Get all active employees
        total_employees = Employee.query.filter_by(status='active').count()

        # Get all risk scores
        all_scores = RiskScore.query.join(Employee).filter(
            Employee.status == 'active'
        ).all()

        employees_scored = len(all_scores)

        if employees_scored == 0:
            return jsonify({
                'total_employees': total_employees,
                'employees_scored': 0,
                'message': 'No risk scores calculated yet'
            }), 200

        # Calculate statistics
        high_risk = sum(1 for s in all_scores if s.risk_score >= 75)
        medium_risk = sum(1 for s in all_scores if 50 <= s.risk_score < 75)
        low_risk = sum(1 for s in all_scores if s.risk_score < 50)

        average_score = sum(
            s.risk_score for s in all_scores) / employees_scored

        # Department breakdown
        from sqlalchemy import func
        dept_stats = db.session.query(
            Employee.department,
            func.count(RiskScore.id).label('count'),
            func.avg(RiskScore.risk_score).label('avg_score'),
            func.max(RiskScore.risk_score).label('max_score')
        ).join(RiskScore).filter(
            Employee.status == 'active'
        ).group_by(Employee.department).all()

        by_department = {}
        for dept, count, avg, max_score in dept_stats:
            by_department[dept] = {
                'count': count,
                'average_score': round(float(avg), 2),
                'max_score': int(max_score)
            }

        return jsonify({
            'total_employees': total_employees,
            'employees_scored': employees_scored,
            'high_risk': high_risk,
            'medium_risk': medium_risk,
            'low_risk': low_risk,
            'average_score': round(average_score, 2),
            'by_department': by_department,
            'timestamp': datetime.utcnow().isoformat()
        }), 200

    except Exception as e:
        logger.error(f"Error fetching risk statistics: {str(e)}")
        return jsonify({'error': str(e)}), 500


@risk_bp.route('/api/alerts/settings', methods=['GET', 'POST'])
@jwt_required()
@hr_manager_required
def manage_alert_settings():
    """Get or update alert settings. Protected to HR managers and admins (Story 4.1)

    GET -> returns current settings
    POST -> update or create settings with JSON body { "threshold": 75, "recipients": ["a@b.com"] }
    """
    try:
        if request.method == 'GET':
            settings = AlertSetting.query.first()
            if not settings:
                return jsonify({'threshold': 75, 'recipients': []}), 200
            return jsonify(settings.to_dict()), 200

        # POST -> update/create
        data = request.get_json() or {}
        threshold = int(data.get('threshold', 75))
        recipients = data.get('recipients', [])
        if isinstance(recipients, str):
            # Accept comma-separated string as well
            recipients = [r.strip()
                          for r in recipients.split(',') if r.strip()]

        recipients_str = ','.join([r for r in recipients if r])

        settings = AlertSetting.query.first()
        if not settings:
            settings = AlertSetting(
                threshold=threshold,
                recipients=recipients_str)
            db.session.add(settings)
        else:
            settings.threshold = threshold
            settings.recipients = recipients_str

        # Audit the change
        audit = AuditLog(
            user_id=get_jwt_identity(),
            action='alert_settings_updated',
            details=json.dumps({'threshold': threshold, 'recipients': recipients})
        )
        db.session.add(audit)
        db.session.commit()

        return jsonify(settings.to_dict()), 200

    except Exception as e:
        logger.error(f"Error managing alert settings: {e}")
        db.session.rollback()
        return jsonify({'error': str(e)}), 500


@risk_bp.route('/api/ml-service/health', methods=['GET'])
@jwt_required()
@hr_analyst_required
def check_ml_service():
    """
    Check ML Service health status

    Response:
    {
        "ml_service_url": "http://localhost:5001",
        "status": "healthy",
        "model_loaded": true,
        "model_version": "1.0.0"
    }
    """
    try:
        response = requests.get(f'{ML_SERVICE_URL}/health', timeout=5)

        if response.status_code == 200:
            health_data = response.json()
            return jsonify({
                'ml_service_url': ML_SERVICE_URL,
                'status': 'healthy',
                'model_loaded': health_data.get('model_loaded', False),
                'model_version': health_data.get('model_version', 'unknown')
            }), 200
        else:
            return jsonify({
                'ml_service_url': ML_SERVICE_URL,
                'status': 'unhealthy',
                'error': response.text
            }), 503

    except requests.exceptions.ConnectionError:
        return jsonify({
            'ml_service_url': ML_SERVICE_URL,
            'status': 'unreachable',
            'error': 'Cannot connect to ML Service'
        }), 503
    except Exception as e:
        return jsonify({
            'ml_service_url': ML_SERVICE_URL,
            'status': 'error',
            'error': str(e)
        }), 500
