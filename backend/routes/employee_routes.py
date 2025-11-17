"""
Employee routes for CSV data ingestion (Story 2.1: AAS-F-010, AAS-F-011)
Story 2.2: Added employee editing and attrition recording (AAS-F-012, AAS-F-020, AAS-F-021)
Handles CSV file upload, validation, storage, employee edits, and attrition events
"""
import logging
from datetime import datetime, date
from flask import Blueprint, request, jsonify
from flask_jwt_extended import jwt_required, get_jwt_identity
from werkzeug.utils import secure_filename
from models import db, Employee, EmployeeUpload, User, AttritionEvent, EmployeeEdit
from middleware.rbac import hr_analyst_required
from utils.csv_validator import parse_and_validate_csv

employee_bp = Blueprint('employee', __name__)
logger = logging.getLogger(__name__)

# Allowed file extensions
ALLOWED_EXTENSIONS = {'csv'}


def allowed_file(filename):
    """Check if file has allowed extension"""
    return '.' in filename and filename.rsplit(
        '.', 1)[1].lower() in ALLOWED_EXTENSIONS


def log_upload_event(
        user_id,
        filename,
        records_count,
        success_count,
        error_count,
        status,
        error_message=None):
    """
    Log CSV upload event to audit log (AAS-F-061)

    Args:
        user_id: ID of user who uploaded the file
        filename: Name of the uploaded file
        records_count: Total number of records in CSV
        success_count: Number of successfully imported records
        error_count: Number of failed records
        status: Status of upload (success, failed, partial)
        error_message: Error message if upload failed
    """
    try:
        upload_log = EmployeeUpload(
            user_id=user_id,
            filename=filename,
            records_count=records_count,
            success_count=success_count,
            error_count=error_count,
            status=status,
            error_message=error_message
        )
        db.session.add(upload_log)
        db.session.commit()

        logger.info(
            f"Upload event logged: user={user_id}, file={filename}, status={status}, success={success_count}, errors={error_count}")
    except Exception as e:
        logger.error(f"Failed to log upload event: {str(e)}")
        db.session.rollback()


@employee_bp.route('/api/employees/upload', methods=['POST'])
@jwt_required()
@hr_analyst_required
def upload_csv():
    """
    Upload and process CSV file with employee data (AAS-F-010, AAS-F-011)

    Expected CSV format:
    employee_id,name,department,role,salary,join_date,performance_score,location,status

    Returns:
        JSON response with upload results
    """
    user_id = get_jwt_identity()

    # Check if file is present in request
    if 'file' not in request.files:
        logger.warning(f"Upload attempt without file by user {user_id}")
        return jsonify({'message': 'No file provided'}), 400

    file = request.files['file']

    # Check if file was selected
    if file.filename == '':
        logger.warning(f"Upload attempt with empty filename by user {user_id}")
        return jsonify({'message': 'No file selected'}), 400

    # Check file extension
    if not allowed_file(file.filename):
        logger.warning(
            f"Upload attempt with invalid file type by user {user_id}: {
                file.filename}")
        return jsonify(
            {'message': 'Invalid file type. Only CSV files are allowed'}), 400

    # Secure the filename
    filename = secure_filename(file.filename)

    try:
        # Read file content
        file_content = file.read()

        # Validate and parse CSV
        is_valid, validated_rows, errors = parse_and_validate_csv(file_content)

        if not is_valid:
            # Log failed upload
            log_upload_event(
                user_id=int(user_id),
                filename=filename,
                records_count=0,
                success_count=0,
                error_count=len(errors),
                status='failed',
                error_message='; '.join(errors[:5])  # Store first 5 errors
            )

            logger.warning(
                f"CSV validation failed for user {user_id}, file {filename}: {
                    errors[0]}")
            return jsonify({
                'message': 'CSV validation failed',
                'errors': errors
            }), 400

        # Import validated rows into database
        success_count = 0
        error_count = 0
        duplicate_ids = []
        import_errors = []

        for row_data in validated_rows:
            try:
                # Check if employee_id already exists
                existing_employee = Employee.query.filter_by(
                    employee_id=row_data['employee_id']
                ).first()

                if existing_employee:
                    duplicate_ids.append(row_data['employee_id'])
                    error_count += 1
                    continue

                # Create new employee record
                employee = Employee(
                    employee_id=row_data['employee_id'],
                    name=row_data['name'],
                    department=row_data['department'],
                    role=row_data['role'],
                    salary=row_data['salary'],
                    join_date=row_data['join_date'].date(),
                    tenure_years=row_data['tenure_years'],
                    performance_score=row_data.get('performance_score'),
                    location=row_data.get('location'),
                    status=row_data.get('status', 'active')
                )

                db.session.add(employee)
                success_count += 1

            except Exception as e:
                error_count += 1
                import_errors.append(
                    f"Error importing employee {
                        row_data.get(
                            'employee_id',
                            'unknown')}: {
                        str(e)}")
                logger.error(f"Error importing employee: {str(e)}")

        # Commit all successful imports
        try:
            db.session.commit()
        except Exception as e:
            db.session.rollback()
            logger.error(f"Database commit failed: {str(e)}")

            # Log failed upload
            log_upload_event(
                user_id=int(user_id),
                filename=filename,
                records_count=len(validated_rows),
                success_count=0,
                error_count=len(validated_rows),
                status='failed',
                error_message=f"Database error: {str(e)}"
            )

            return jsonify({
                'message': 'Failed to save employee data to database',
                'error': str(e)
            }), 500

        # Determine upload status
        if success_count == len(validated_rows):
            status = 'success'
        elif success_count > 0:
            status = 'partial'
        else:
            status = 'failed'

        # Prepare error message for log
        error_message = None
        if duplicate_ids:
            error_message = f"Duplicate employee IDs: {', '.join(duplicate_ids[:10])}"
            if len(duplicate_ids) > 10:
                error_message += f" and {len(duplicate_ids) - 10} more"
        if import_errors:
            if error_message:
                error_message += "; " + '; '.join(import_errors[:3])
            else:
                error_message = '; '.join(import_errors[:3])

        # Log successful upload
        log_upload_event(
            user_id=int(user_id),
            filename=filename,
            records_count=len(validated_rows),
            success_count=success_count,
            error_count=error_count,
            status=status,
            error_message=error_message
        )

        logger.info(
            f"CSV upload completed: user={user_id}, file={filename}, success={success_count}, errors={error_count}")

        # Prepare response
        response = {
            'message': f'Successfully imported {success_count} employee records',
            'total_records': len(validated_rows),
            'success_count': success_count,
            'error_count': error_count,
            'status': status}

        if duplicate_ids:
            response['duplicate_ids'] = duplicate_ids
            response['message'] += f'. {
                len(duplicate_ids)} duplicate employee IDs were skipped.'

        if import_errors:
            response['import_errors'] = import_errors

        # 207 = Multi-Status for partial success
        return jsonify(response), 200 if status == 'success' else 207

    except Exception as e:
        logger.error(f"Unexpected error during CSV upload: {str(e)}")

        # Log failed upload
        log_upload_event(
            user_id=int(user_id),
            filename=filename,
            records_count=0,
            success_count=0,
            error_count=1,
            status='failed',
            error_message=str(e)
        )

        return jsonify({
            'message': 'An error occurred while processing the file',
            'error': str(e)
        }), 500


@employee_bp.route('/api/employees', methods=['GET'])
@jwt_required()
@hr_analyst_required
def get_employees():
    """
    Get all employees with optional filtering

    Query Parameters:
        department: Filter by department
        status: Filter by status (active, resigned, terminated)
        limit: Maximum number of records to return
        offset: Number of records to skip (for pagination)

    Returns:
        JSON response with employee list
    """
    try:
        # Get query parameters
        department = request.args.get('department')
        status = request.args.get('status')
        limit = request.args.get('limit', 100, type=int)
        offset = request.args.get('offset', 0, type=int)

        # Build query
        query = Employee.query

        if department:
            query = query.filter(Employee.department == department)
        if status:
            query = query.filter(Employee.status == status)

        # Get total count
        total_count = query.count()

        # Apply pagination
        employees = query.order_by(
            Employee.created_at.desc()).limit(limit).offset(offset).all()

        return jsonify({
            'employees': [emp.to_dict() for emp in employees],
            'total_count': total_count,
            'returned_count': len(employees)
        }), 200

    except Exception as e:
        logger.error(f"Error fetching employees: {str(e)}")
        return jsonify({
            'message': 'Failed to fetch employees',
            'error': str(e)
        }), 500


@employee_bp.route('/api/employees/upload-history', methods=['GET'])
@jwt_required()
@hr_analyst_required
def get_upload_history():
    """
    Get CSV upload history for audit purposes (AAS-F-061)

    Returns:
        JSON response with upload history
    """
    try:
        user_id = get_jwt_identity()

        # Get uploads (admin sees all, others see only their own)
        user = User.query.get(int(user_id))

        if user and user.role == 'admin':
            uploads = EmployeeUpload.query.order_by(
                EmployeeUpload.uploaded_at.desc()).limit(50).all()
        else:
            uploads = EmployeeUpload.query.filter_by(
                user_id=int(user_id)).order_by(
                EmployeeUpload.uploaded_at.desc()).limit(50).all()

        return jsonify({
            'uploads': [upload.to_dict() for upload in uploads],
            'count': len(uploads)
        }), 200

    except Exception as e:
        logger.error(f"Error fetching upload history: {str(e)}")
        return jsonify({
            'message': 'Failed to fetch upload history',
            'error': str(e)
        }), 500


# ============================================
# STORY 2.2: EMPLOYEE EDITING & ATTRITION RECORDING
# ============================================

@employee_bp.route('/api/employees/<int:employee_id>', methods=['PUT'])
@jwt_required()
@hr_analyst_required
def update_employee(employee_id):
    """
    Update employee record (Story 2.2: AAS-F-012)
    Records all changes in audit log (AAS-F-061)

    Args:
        employee_id: ID of employee to update

    Request body: JSON with fields to update
    {
        "name": "string",
        "department": "string",
        "role": "string",
        "salary": float,
        "location": "string",
        "performance_score": float,
        "status": "active|resigned|terminated"
    }

    Returns:
        JSON response with updated employee data
    """
    user_id = get_jwt_identity()

    try:
        # Get employee
        employee = Employee.query.get(employee_id)
        if not employee:
            return jsonify({'message': 'Employee not found'}), 404

        # Get update data
        try:
            data = request.get_json()
        except Exception:
            data = None

        if not data:
            return jsonify({'message': 'No data provided'}), 400

        # Track changes for audit log
        changes = []

        # Updatable fields
        updatable_fields = [
            'name',
            'department',
            'role',
            'salary',
            'location',
            'performance_score',
            'status']

        for field in updatable_fields:
            if field in data:
                old_value = getattr(employee, field)
                new_value = data[field]

                # Convert to string for comparison
                old_str = str(old_value) if old_value is not None else ''
                new_str = str(new_value) if new_value is not None else ''

                # Only update if changed
                if old_str != new_str:
                    # Log the change
                    edit_log = EmployeeEdit(
                        employee_id=employee_id,
                        field_name=field,
                        old_value=old_str,
                        new_value=new_str,
                        edited_by=int(user_id)
                    )
                    db.session.add(edit_log)
                    changes.append({
                        'field': field,
                        'old_value': old_value,
                        'new_value': new_value
                    })

                    # Update employee record
                    setattr(employee, field, new_value)

        if not changes:
            return jsonify({
                'message': 'No changes detected',
                'employee': employee.to_dict()
            }), 200

        # Update timestamp
        employee.updated_at = datetime.utcnow()

        # Commit changes
        db.session.commit()

        logger.info(
            f"Employee {employee_id} updated by user {user_id}: {
                len(changes)} changes")

        return jsonify({
            'message': 'Employee updated successfully',
            'employee': employee.to_dict(),
            'changes': changes
        }), 200

    except Exception as e:
        db.session.rollback()
        logger.error(f"Error updating employee {employee_id}: {str(e)}")
        return jsonify({
            'message': 'Failed to update employee',
            'error': str(e)
        }), 500


@employee_bp.route('/api/employees/<int:employee_id>/attrition',
                   methods=['POST'])
@jwt_required()
@hr_analyst_required
def record_attrition(employee_id):
    """
    Record attrition event for an employee (Story 2.2: AAS-F-020, AAS-F-021)
    Updates employee status and captures exit interview notes

    Args:
        employee_id: ID of employee who is leaving

    Request body:
    {
        "event_type": "resigned|terminated",
        "event_date": "YYYY-MM-DD",
        "reason": "string (optional)",
        "exit_interview_notes": "string (optional)"
    }

    Returns:
        JSON response with attrition event details
    """
    user_id = get_jwt_identity()

    try:
        # Get employee
        employee = Employee.query.get(employee_id)
        if not employee:
            return jsonify({'message': 'Employee not found'}), 404

        # Check if employee is already marked as left
        if employee.status in ['resigned', 'terminated']:
            return jsonify({
                'message': f'Employee already marked as {employee.status}'
            }), 400

        # Get attrition data
        data = request.get_json()
        if not data:
            return jsonify({'message': 'No data provided'}), 400

        # Validate required fields
        event_type = data.get('event_type')
        event_date_str = data.get('event_date')

        if not event_type or event_type not in ['resigned', 'terminated']:
            return jsonify({
                'message': 'Invalid event_type. Must be "resigned" or "terminated"'
            }), 400

        if not event_date_str:
            return jsonify({'message': 'event_date is required'}), 400

        # Parse event date
        try:
            event_date = datetime.strptime(event_date_str, '%Y-%m-%d').date()
        except ValueError:
            return jsonify({
                'message': 'Invalid date format. Use YYYY-MM-DD'
            }), 400

        # Validate event date is not in future
        if event_date > date.today():
            return jsonify({
                'message': 'Event date cannot be in the future'
            }), 400

        # Create attrition event
        attrition_event = AttritionEvent(
            employee_id=employee_id,
            event_type=event_type,
            event_date=event_date,
            reason=data.get('reason'),
            exit_interview_notes=data.get('exit_interview_notes'),
            recorded_by=int(user_id)
        )

        # Update employee status
        old_status = employee.status
        employee.status = event_type
        employee.updated_at = datetime.utcnow()

        # Log status change in audit
        edit_log = EmployeeEdit(
            employee_id=employee_id,
            field_name='status',
            old_value=old_status,
            new_value=event_type,
            edited_by=int(user_id)
        )

        db.session.add(attrition_event)
        db.session.add(edit_log)
        db.session.commit()

        logger.info(
            f"Attrition event recorded for employee {employee_id} by user {user_id}: {event_type}")

        return jsonify({
            'message': 'Attrition event recorded successfully',
            'attrition_event': attrition_event.to_dict(),
            'employee': employee.to_dict()
        }), 201

    except Exception as e:
        db.session.rollback()
        logger.error(
            f"Error recording attrition for employee {employee_id}: {
                str(e)}")
        return jsonify({
            'message': 'Failed to record attrition event',
            'error': str(e)
        }), 500


@employee_bp.route('/api/attrition-events', methods=['GET'])
@jwt_required()
@hr_analyst_required
def get_attrition_events():
    """
    Get all attrition events (Story 2.2)
    Supports filtering by event type and date range

    Query parameters:
        - event_type: Filter by event type (resigned/terminated)
        - start_date: Filter events from this date (YYYY-MM-DD)
        - end_date: Filter events until this date (YYYY-MM-DD)
        - limit: Number of records to return (default: 100)
        - offset: Number of records to skip (default: 0)

    Returns:
        JSON list of attrition events
    """
    try:
        # Build query
        query = AttritionEvent.query

        # Apply filters
        event_type = request.args.get('event_type')
        if event_type and event_type in ['resigned', 'terminated']:
            query = query.filter_by(event_type=event_type)

        start_date = request.args.get('start_date')
        if start_date:
            try:
                start = datetime.strptime(start_date, '%Y-%m-%d').date()
                query = query.filter(AttritionEvent.event_date >= start)
            except ValueError:
                pass

        end_date = request.args.get('end_date')
        if end_date:
            try:
                end = datetime.strptime(end_date, '%Y-%m-%d').date()
                query = query.filter(AttritionEvent.event_date <= end)
            except ValueError:
                pass

        # Get total count
        total = query.count()

        # Apply pagination
        limit = int(request.args.get('limit', 100))
        offset = int(request.args.get('offset', 0))

        events = query.order_by(AttritionEvent.event_date.desc())\
            .limit(limit)\
            .offset(offset)\
            .all()

        return jsonify({
            'attrition_events': [event.to_dict() for event in events],
            'total': total,
            'limit': limit,
            'offset': offset
        }), 200

    except Exception as e:
        logger.error(f"Error fetching attrition events: {str(e)}")
        return jsonify({
            'message': 'Failed to fetch attrition events',
            'error': str(e)
        }), 500


@employee_bp.route('/api/employees/<int:employee_id>/edit-history',
                   methods=['GET'])
@jwt_required()
@hr_analyst_required
def get_employee_edit_history(employee_id):
    """
    Get edit history for an employee (Story 2.2: AAS-F-061)
    Shows all changes made to employee record for audit purposes

    Args:
        employee_id: ID of employee

    Returns:
        JSON list of edit history
    """
    try:
        # Check if employee exists
        employee = Employee.query.get(employee_id)
        if not employee:
            return jsonify({'message': 'Employee not found'}), 404

        # Get edit history
        edits = EmployeeEdit.query.filter_by(employee_id=employee_id)\
                                  .order_by(EmployeeEdit.edited_at.desc())\
                                  .all()

        return jsonify({
            'employee': employee.to_dict(),
            'edit_history': [edit.to_dict() for edit in edits],
            'total_edits': len(edits)
        }), 200

    except Exception as e:
        logger.error(
            f"Error fetching edit history for employee {employee_id}: {
                str(e)}")
        return jsonify({
            'message': 'Failed to fetch edit history',
            'error': str(e)
        }), 500
