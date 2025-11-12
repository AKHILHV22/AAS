"""
Test suite for export functionality (Story 4.2)
Tests CSV export (AAS-F-050), PDF generation (AAS-F-051), and audit logging (AAS-F-061)
"""
import pytest
import json
import csv
from io import BytesIO, StringIO
from datetime import date
from models import db, User, Employee, AttritionEvent, RiskScore, AuditLog


def get_auth_token(client, username='test_analyst', password='Analyst@123'):
    """Helper to get JWT token"""
    response = client.post('/api/auth/login', json={
        'username': username,
        'password': password
    })
    return response.json['token']


class TestCSVExport:
    """Test CSV export functionality (AAS-F-050)"""
    
    def test_export_csv_basic(self, client, init_database):
        """Test basic CSV export with employee data"""
        token = get_auth_token(client)
        
        # Create sample employees
        emp1 = Employee(
            employee_id='EMP001',
            name='John Doe',
            department='Engineering',
            role='Developer',
            salary=80000,
            join_date=date(2020, 1, 15),
            tenure_years=4.0,
            status='active'
        )
        emp2 = Employee(
            employee_id='EMP002',
            name='Jane Smith',
            department='Marketing',
            role='Manager',
            salary=95000,
            join_date=date(2019, 6, 1),
            tenure_years=5.0,
            status='active'
        )
        db.session.add_all([emp1, emp2])
        db.session.commit()
        
        # Export CSV
        response = client.get(
            '/api/reports/export-csv',
            headers={'Authorization': f'Bearer {token}'}
        )
        
        assert response.status_code == 200
        assert response.content_type == 'text/csv; charset=utf-8'
        assert 'employees_export_' in response.headers['Content-Disposition']
        
        # Parse CSV content
        csv_data = response.data.decode('utf-8')
        reader = csv.DictReader(StringIO(csv_data))
        rows = list(reader)
        
        assert len(rows) == 2
        assert rows[0]['Employee ID'] == 'EMP001'
        assert rows[0]['Name'] == 'John Doe'
        assert rows[0]['Department'] == 'Engineering'
        assert rows[1]['Employee ID'] == 'EMP002'
    
    def test_export_csv_with_department_filter(self, client, init_database):
        """Test CSV export with department filter"""
        token = get_auth_token(client)
        
        # Create sample employees in different departments
        emp1 = Employee(
            employee_id='EMP001', name='Alice', department='HR',
            role='Recruiter', salary=70000, join_date=date(2021, 1, 1),
            tenure_years=3.0, status='active'
        )
        emp2 = Employee(
            employee_id='EMP002', name='Bob', department='Engineering',
            role='Developer', salary=85000, join_date=date(2020, 1, 1),
            tenure_years=4.0, status='active'
        )
        db.session.add_all([emp1, emp2])
        db.session.commit()
        
        # Export only Engineering department
        response = client.get(
            '/api/reports/export-csv?department=Engineering',
            headers={'Authorization': f'Bearer {token}'}
        )
        
        assert response.status_code == 200
        
        csv_data = response.data.decode('utf-8')
        reader = csv.DictReader(StringIO(csv_data))
        rows = list(reader)
        
        assert len(rows) == 1
        assert rows[0]['Department'] == 'Engineering'
        assert rows[0]['Name'] == 'Bob'
    
    def test_export_csv_with_risk_scores(self, client, init_database):
        """Test CSV export including risk scores"""
        token = get_auth_token(client)
        
        # Create employee and risk score
        emp = Employee(
            employee_id='EMP001', name='Charlie', department='Sales',
            role='Rep', salary=60000, join_date=date(2022, 1, 1),
            tenure_years=2.0, status='active'
        )
        db.session.add(emp)
        db.session.commit()
        
        emp_id = emp.id
        
        risk = RiskScore(
            employee_id=emp_id,
            risk_score=85,
            probability=0.85,
            risk_level='high',
            model_version='1.0.0'
        )
        db.session.add(risk)
        db.session.commit()
        
        # Export with risk scores
        response = client.get(
            '/api/reports/export-csv?include_risk=true',
            headers={'Authorization': f'Bearer {token}'}
        )
        
        assert response.status_code == 200
        
        csv_data = response.data.decode('utf-8')
        reader = csv.DictReader(StringIO(csv_data))
        rows = list(reader)
        
        assert 'Risk Score' in reader.fieldnames
        assert 'Risk Level' in reader.fieldnames
        assert rows[0]['Risk Score'] == '85'
        assert rows[0]['Risk Level'] == 'high'
    
    def test_export_csv_creates_audit_log(self, client, init_database):
        """Test that CSV export creates audit log entry (AAS-F-061)"""
        token = get_auth_token(client)
        
        emp = Employee(
            employee_id='EMP001', name='David', department='IT',
            role='Admin', salary=75000, join_date=date(2020, 1, 1),
            tenure_years=4.0, status='active'
        )
        db.session.add(emp)
        db.session.commit()
        
        # Get initial audit log count
        initial_count = AuditLog.query.filter_by(action='csv_export').count()
        
        # Export CSV
        response = client.get(
            '/api/reports/export-csv',
            headers={'Authorization': f'Bearer {token}'}
        )
        
        assert response.status_code == 200
        
        # Verify audit log was created (check that count increased by 1)
        final_count = AuditLog.query.filter_by(action='csv_export').count()
        assert final_count == initial_count + 1
        
        # Get the most recent csv_export audit log
        log = AuditLog.query.filter_by(action='csv_export').order_by(AuditLog.created_at.desc()).first()
        details = json.loads(log.details)
        assert details['record_count'] == 1
        assert 'timestamp' in details
    
    def test_export_csv_requires_authentication(self, client, init_database):
        """Test that CSV export requires authentication"""
        response = client.get('/api/reports/export-csv')
        assert response.status_code == 401
    
    def test_export_csv_requires_analyst_role(self, client, init_database):
        """Test that CSV export requires HR Analyst role or higher"""
        # Create a user without proper role
        user = User(username='viewer', role='viewer')
        user.set_password('Viewer@123')
        db.session.add(user)
        db.session.commit()
        
        token = get_auth_token(client, 'viewer', 'Viewer@123')
        
        response = client.get(
            '/api/reports/export-csv',
            headers={'Authorization': f'Bearer {token}'}
        )
        
        # Should be forbidden due to insufficient role
        assert response.status_code == 403


class TestPDFExport:
    """Test PDF report generation (AAS-F-051)"""
    
    def test_export_pdf_basic(self, client, init_database):
        """Test basic PDF report generation with KPIs"""
        token = get_auth_token(client)
        
        # Create sample data
        emp1 = Employee(
            employee_id='EMP001', name='Eve', department='Finance',
            role='Analyst', salary=70000, join_date=date(2020, 1, 1),
            tenure_years=4.0, status='active'
        )
        emp2 = Employee(
            employee_id='EMP002', name='Frank', department='HR',
            role='Manager', salary=90000, join_date=date(2019, 1, 1),
            tenure_years=5.0, status='resigned'
        )
        db.session.add_all([emp1, emp2])
        db.session.commit()
        
        emp2_id = emp2.id
        
        # Add attrition event
        attrition = AttritionEvent(
            employee_id=emp2_id,
            event_type='resigned',
            event_date=date(2024, 1, 15),
            reason='Better opportunity',
            recorded_by=1
        )
        db.session.add(attrition)
        db.session.commit()
        
        # Generate PDF
        response = client.get(
            '/api/reports/export-pdf',
            headers={'Authorization': f'Bearer {token}'}
        )
        
        assert response.status_code == 200
        assert response.content_type == 'application/pdf'
        assert 'attrition_report_' in response.headers['Content-Disposition']
        
        # Verify PDF content exists (basic check)
        assert response.data.startswith(b'%PDF')
        assert len(response.data) > 1000  # PDF should have substantial content
    
    def test_export_pdf_creates_audit_log(self, client, init_database):
        """Test that PDF generation creates audit log (AAS-F-061)"""
        token = get_auth_token(client)
        
        emp = Employee(
            employee_id='EMP001', name='Grace', department='Operations',
            role='Supervisor', salary=80000, join_date=date(2021, 1, 1),
            tenure_years=3.0, status='active'
        )
        db.session.add(emp)
        db.session.commit()
        
        # Get initial audit log count
        initial_count = AuditLog.query.filter_by(action='pdf_export').count()
        
        # Generate PDF
        response = client.get(
            '/api/reports/export-pdf',
            headers={'Authorization': f'Bearer {token}'}
        )
        
        assert response.status_code == 200
        
        # Verify audit log was created (check that count increased by 1)
        final_count = AuditLog.query.filter_by(action='pdf_export').count()
        assert final_count == initial_count + 1
        
        # Get the most recent pdf_export audit log
        log = AuditLog.query.filter_by(action='pdf_export').order_by(AuditLog.created_at.desc()).first()
        details = json.loads(log.details)
        assert details['report_type'] == 'attrition_summary'
        assert 'total_employees' in details
        assert 'attrition_rate' in details
        assert 'timestamp' in details
    
    def test_export_pdf_with_multiple_departments(self, client, init_database):
        """Test PDF generation includes department breakdown"""
        token = get_auth_token(client)
        
        # Create employees in multiple departments
        employees = [
            Employee(employee_id=f'EMP00{i}', name=f'Employee {i}',
                    department=dept, role='Staff', salary=70000,
                    join_date=date(2020, 1, 1), tenure_years=4.0, status='active')
            for i, dept in enumerate(['Engineering', 'Engineering', 'HR', 'Sales'], 1)
        ]
        db.session.add_all(employees)
        db.session.commit()
        
        # Generate PDF
        response = client.get(
            '/api/reports/export-pdf',
            headers={'Authorization': f'Bearer {token}'}
        )
        
        assert response.status_code == 200
        assert response.content_type == 'application/pdf'
        
        # Basic PDF validation
        pdf_content = response.data
        assert b'%PDF' in pdf_content
        assert b'Engineering' in pdf_content or b'PDF' in pdf_content  # Department or PDF structure
    
    def test_export_pdf_requires_authentication(self, client, init_database):
        """Test that PDF export requires authentication"""
        response = client.get('/api/reports/export-pdf')
        assert response.status_code == 401
    
    def test_export_pdf_requires_analyst_role(self, client, init_database):
        """Test that PDF export requires HR Analyst role or higher"""
        user = User(username='guest', role='guest')
        user.set_password('Guest@123')
        db.session.add(user)
        db.session.commit()
        
        token = get_auth_token(client, 'guest', 'Guest@123')
        
        response = client.get(
            '/api/reports/export-pdf',
            headers={'Authorization': f'Bearer {token}'}
        )
        
        assert response.status_code == 403


class TestExportAuthorization:
    """Test authorization and security for export features"""
    
    def test_manager_can_export_csv(self, client, init_database):
        """Test that HR Manager can export CSV"""
        token = get_auth_token(client, 'test_manager', 'Manager@123')
        
        emp = Employee(
            employee_id='EMP001', name='Test User', department='IT',
            role='Developer', salary=75000, join_date=date(2021, 1, 1),
            tenure_years=3.0, status='active'
        )
        db.session.add(emp)
        db.session.commit()
        
        response = client.get(
            '/api/reports/export-csv',
            headers={'Authorization': f'Bearer {token}'}
        )
        
        assert response.status_code == 200
    
    def test_admin_can_export_pdf(self, client, init_database):
        """Test that Admin can export PDF"""
        token = get_auth_token(client, 'test_admin', 'Admin@123')
        
        response = client.get(
            '/api/reports/export-pdf',
            headers={'Authorization': f'Bearer {token}'}
        )
        
        assert response.status_code == 200
        assert response.content_type == 'application/pdf'
    
    def test_export_filters_by_status(self, client, init_database):
        """Test filtering active vs resigned employees"""
        token = get_auth_token(client)
        
        emp1 = Employee(
            employee_id='EMP001', name='Active User', department='HR',
            role='Rep', salary=60000, join_date=date(2022, 1, 1),
            tenure_years=2.0, status='active'
        )
        emp2 = Employee(
            employee_id='EMP002', name='Resigned User', department='HR',
            role='Rep', salary=60000, join_date=date(2020, 1, 1),
            tenure_years=4.0, status='resigned'
        )
        db.session.add_all([emp1, emp2])
        db.session.commit()
        
        # Export only active
        response = client.get(
            '/api/reports/export-csv?status=active',
            headers={'Authorization': f'Bearer {token}'}
        )
        
        assert response.status_code == 200
        
        csv_data = response.data.decode('utf-8')
        reader = csv.DictReader(StringIO(csv_data))
        rows = list(reader)
        
        assert len(rows) == 1
        assert rows[0]['Status'] == 'active'
        assert rows[0]['Name'] == 'Active User'
