"""
Export routes for AAS (Story 4.2: AAS-F-050, AAS-F-051)
Provides CSV and PDF export functionality with audit logging
"""
from datetime import datetime
from io import BytesIO, StringIO
import csv
import json
from flask import Blueprint, request, jsonify, send_file
from flask_jwt_extended import jwt_required, get_jwt_identity
from reportlab.lib.pagesizes import letter
from reportlab.lib import colors
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer
from models import db, Employee, AttritionEvent, RiskScore, AuditLog, User
from middleware.rbac import hr_analyst_required

export_bp = Blueprint('export', __name__)


@export_bp.route('/api/reports/export-csv', methods=['GET'])
@jwt_required()
@hr_analyst_required
def export_employees_csv():
    """
    Export filtered employee data to CSV (Story 4.2: AAS-F-050)
    Authorization: HR Analyst or higher
    Audit: AAS-F-061 - Logs export action
    """
    try:
        user_id = get_jwt_identity()

        # Get query parameters for filtering
        department = request.args.get('department')
        status = request.args.get('status', 'active')
        include_risk = request.args.get(
            'include_risk', 'false').lower() == 'true'

        # Build query
        query = Employee.query

        if department:
            query = query.filter_by(department=department)

        if status:
            query = query.filter_by(status=status)

        employees = query.all()

        # Create CSV in memory
        output = StringIO()
        writer = csv.writer(output)

        # CSV headers (excluding sensitive PII unless authorized)
        if include_risk:
            headers = ['Employee ID', 'Name', 'Department', 'Role', 'Status',
                       'Join Date', 'Tenure Years', 'Risk Score', 'Risk Level']
        else:
            headers = ['Employee ID', 'Name', 'Department', 'Role', 'Status',
                       'Join Date', 'Tenure Years']

        writer.writerow(headers)

        # Write employee data
        for emp in employees:
            row = [
                emp.employee_id,
                emp.name,
                emp.department,
                emp.role,
                emp.status,
                emp.join_date.isoformat() if emp.join_date else '',
                emp.tenure_years
            ]

            if include_risk:
                # Get latest risk score for this employee
                risk_score = RiskScore.query.filter_by(employee_id=emp.id)\
                    .order_by(RiskScore.calculated_at.desc()).first()

                if risk_score:
                    row.extend([risk_score.risk_score, risk_score.risk_level])
                else:
                    row.extend(['N/A', 'N/A'])

            writer.writerow(row)

        # Create audit log entry (AAS-F-061)
        audit_log = AuditLog(
            user_id=user_id,
            action='csv_export',
            details=json.dumps({
                'record_count': len(employees),
                'department_filter': department,
                'status_filter': status,
                'include_risk_scores': include_risk,
                'timestamp': datetime.utcnow().isoformat()
            })
        )
        db.session.add(audit_log)
        db.session.commit()

        # Prepare file for download
        output.seek(0)
        filename = f"employees_export_{
            datetime.utcnow().strftime('%Y%m%d_%H%M%S')}.csv"

        return send_file(
            BytesIO(output.getvalue().encode('utf-8')),
            mimetype='text/csv',
            as_attachment=True,
            download_name=filename
        )

    except Exception as e:
        return jsonify({'error': str(e)}), 500


@export_bp.route('/api/reports/export-pdf', methods=['GET'])
@jwt_required()
@hr_analyst_required
def export_attrition_pdf():
    """
    Generate PDF summary report of attrition KPIs (Story 4.2: AAS-F-051)
    Authorization: HR Analyst or higher
    Audit: AAS-F-061 - Logs PDF generation
    """
    try:
        user_id = get_jwt_identity()

        # Calculate KPIs
        total_employees = Employee.query.filter_by(status='active').count()
        total_attrition_events = AttritionEvent.query.count()

        voluntary_count = AttritionEvent.query.filter_by(
            event_type='resigned').count()
        involuntary_count = AttritionEvent.query.filter_by(
            event_type='terminated').count()

        # Calculate attrition rate
        all_employees_ever = Employee.query.count()
        attrition_rate = (
            total_attrition_events /
            all_employees_ever *
            100) if all_employees_ever > 0 else 0

        # Get high-risk employees count
        high_risk_count = RiskScore.query.filter(
            RiskScore.risk_score >= 75).count()

        # Department breakdown
        departments = db.session.query(
            Employee.department,
            db.func.count(Employee.id)
        ).filter_by(status='active').group_by(Employee.department).all()

        # Create PDF in memory
        buffer = BytesIO()
        doc = SimpleDocTemplate(buffer, pagesize=letter)
        elements = []
        styles = getSampleStyleSheet()

        # Title
        title = Paragraph(
            "<b>Attrition Analysis System - Summary Report</b>",
            styles['Title'])
        elements.append(title)
        elements.append(Spacer(1, 20))

        # Report metadata
        report_date = Paragraph(
            f"<b>Generated:</b> {datetime.utcnow().strftime('%Y-%m-%d %H:%M:%S UTC')}", styles['Normal'])
        elements.append(report_date)
        elements.append(Spacer(1, 20))

        # KPIs Summary Table
        kpi_data = [
            ['Key Performance Indicator', 'Value'],
            ['Total Active Employees', str(total_employees)],
            ['Attrition Rate', f'{attrition_rate:.2f}%'],
            ['Total Attrition Events', str(total_attrition_events)],
            ['Voluntary Attrition', str(voluntary_count)],
            ['Involuntary Attrition', str(involuntary_count)],
            ['High-Risk Employees (Score ≥75)', str(high_risk_count)]
        ]

        kpi_table = Table(kpi_data, colWidths=[300, 150])
        kpi_table.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, 0), colors.grey),
            ('TEXTCOLOR', (0, 0), (-1, 0), colors.whitesmoke),
            ('ALIGN', (0, 0), (-1, -1), 'LEFT'),
            ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
            ('FONTSIZE', (0, 0), (-1, 0), 12),
            ('BOTTOMPADDING', (0, 0), (-1, 0), 12),
            ('BACKGROUND', (0, 1), (-1, -1), colors.beige),
            ('GRID', (0, 0), (-1, -1), 1, colors.black)
        ]))

        elements.append(kpi_table)
        elements.append(Spacer(1, 30))

        # Department Breakdown
        dept_title = Paragraph(
            "<b>Active Employees by Department</b>",
            styles['Heading2'])
        elements.append(dept_title)
        elements.append(Spacer(1, 10))

        dept_data = [['Department', 'Employee Count']]
        for dept, count in departments:
            dept_data.append([dept or 'Not Specified', str(count)])

        if len(dept_data) > 1:
            dept_table = Table(dept_data, colWidths=[300, 150])
            dept_table.setStyle(TableStyle([
                ('BACKGROUND', (0, 0), (-1, 0), colors.grey),
                ('TEXTCOLOR', (0, 0), (-1, 0), colors.whitesmoke),
                ('ALIGN', (0, 0), (-1, -1), 'LEFT'),
                ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
                ('FONTSIZE', (0, 0), (-1, 0), 11),
                ('BOTTOMPADDING', (0, 0), (-1, 0), 10),
                ('BACKGROUND', (0, 1), (-1, -1), colors.lightblue),
                ('GRID', (0, 0), (-1, -1), 1, colors.black)
            ]))
            elements.append(dept_table)

        # Build PDF
        doc.build(elements)
        buffer.seek(0)

        # Create audit log entry (AAS-F-061)
        audit_log = AuditLog(
            user_id=user_id,
            action='pdf_export',
            details=json.dumps({
                'report_type': 'attrition_summary',
                'total_employees': total_employees,
                'attrition_rate': round(attrition_rate, 2),
                'timestamp': datetime.utcnow().isoformat()
            })
        )
        db.session.add(audit_log)
        db.session.commit()

        # Send PDF file
        filename = f"attrition_report_{
            datetime.utcnow().strftime('%Y%m%d_%H%M%S')}.pdf"

        return send_file(
            buffer,
            mimetype='application/pdf',
            as_attachment=True,
            download_name=filename
        )

    except Exception as e:
        return jsonify({'error': str(e)}), 500
