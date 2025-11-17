"""
Analytics routes for KPI calculations and dashboard data (Story 3.1: AAS-F-030, AAS-F-031)
Handles attrition rate calculations, trend analysis, and department-wise breakdowns
"""
import logging
from datetime import datetime, timedelta
from flask import Blueprint, request, jsonify
from flask_jwt_extended import jwt_required, get_jwt_identity
from sqlalchemy import func, extract, case
from models import db, Employee, AttritionEvent, User
from middleware.rbac import hr_analyst_required

analytics_bp = Blueprint('analytics', __name__)
logger = logging.getLogger(__name__)


@analytics_bp.route('/api/analytics/kpis', methods=['GET'])
@jwt_required()
@hr_analyst_required
def get_kpis():
    """
    Get key attrition KPIs (AAS-F-030)

    Query Parameters:
        department (optional): Filter by department
        start_date (optional): Start date for attrition events (YYYY-MM-DD)
        end_date (optional): End date for attrition events (YYYY-MM-DD)

    Returns:
        JSON with:
        - total_headcount: Current total number of employees
        - active_headcount: Number of active employees
        - attrition_count: Total attrition events in period
        - attrition_rate: Attrition rate as percentage
        - voluntary_attrition: Number of resignations
        - involuntary_attrition: Number of terminations
        - departments: List of unique departments
    """
    try:
        # Get query parameters
        department = request.args.get('department')
        start_date_str = request.args.get('start_date')
        end_date_str = request.args.get('end_date')

        # Build employee query
        employee_query = db.session.query(Employee)
        if department:
            employee_query = employee_query.filter(
                Employee.department == department)

        # Get headcount
        total_headcount = employee_query.count()
        active_headcount = employee_query.filter(
            Employee.status == 'active').count()

        # Build attrition events query
        attrition_query = db.session.query(AttritionEvent).join(Employee)

        if department:
            attrition_query = attrition_query.filter(
                Employee.department == department)

        # Apply date filters
        if start_date_str:
            try:
                start_date = datetime.strptime(
                    start_date_str, '%Y-%m-%d').date()
                attrition_query = attrition_query.filter(
                    AttritionEvent.event_date >= start_date)
            except ValueError:
                return jsonify(
                    {'message': 'Invalid start_date format. Use YYYY-MM-DD'}), 400

        if end_date_str:
            try:
                end_date = datetime.strptime(end_date_str, '%Y-%m-%d').date()
                attrition_query = attrition_query.filter(
                    AttritionEvent.event_date <= end_date)
            except ValueError:
                return jsonify(
                    {'message': 'Invalid end_date format. Use YYYY-MM-DD'}), 400

        # Count attrition events by type
        attrition_count = attrition_query.count()
        voluntary_attrition = attrition_query.filter(
            AttritionEvent.event_type == 'resigned').count()
        involuntary_attrition = attrition_query.filter(
            AttritionEvent.event_type == 'terminated').count()

        # Calculate attrition rate
        # Formula: (Total Attrition / Average Headcount) * 100
        # Using current headcount as approximation
        if total_headcount > 0:
            attrition_rate = round(
                (attrition_count / total_headcount) * 100, 2)
        else:
            attrition_rate = 0.0

        # Get list of departments
        departments = db.session.query(Employee.department).distinct().all()
        department_list = [dept[0] for dept in departments]

        kpis = {
            'total_headcount': total_headcount,
            'active_headcount': active_headcount,
            'attrition_count': attrition_count,
            'attrition_rate': attrition_rate,
            'voluntary_attrition': voluntary_attrition,
            'involuntary_attrition': involuntary_attrition,
            'departments': sorted(department_list),
            'filters': {
                'department': department,
                'start_date': start_date_str,
                'end_date': end_date_str
            }
        }

        logger.info(
            f"KPIs retrieved: attrition_rate={attrition_rate}%, headcount={total_headcount}, department={department}")
        return jsonify(kpis), 200

    except Exception as e:
        logger.error(f"Error calculating KPIs: {str(e)}")
        return jsonify(
            {'message': 'Internal server error', 'error': str(e)}), 500


@analytics_bp.route('/api/analytics/trends', methods=['GET'])
@jwt_required()
@hr_analyst_required
def get_attrition_trends():
    """
    Get attrition trends over time (AAS-F-031)

    Query Parameters:
        department (optional): Filter by department
        start_date (optional): Start date (YYYY-MM-DD), defaults to 12 months ago
        end_date (optional): End date (YYYY-MM-DD), defaults to today
        granularity (optional): 'monthly' or 'weekly', defaults to 'monthly'

    Returns:
        JSON with time-series data:
        - trends: List of {period, attrition_count, voluntary, involuntary}
        - total_periods: Number of periods in the result
    """
    try:
        # Get query parameters
        department = request.args.get('department')
        start_date_str = request.args.get('start_date')
        end_date_str = request.args.get('end_date')
        granularity = request.args.get('granularity', 'monthly')

        # Default date range: last 12 months
        if not end_date_str:
            end_date = datetime.now().date()
        else:
            try:
                end_date = datetime.strptime(end_date_str, '%Y-%m-%d').date()
            except ValueError:
                return jsonify(
                    {'message': 'Invalid end_date format. Use YYYY-MM-DD'}), 400

        if not start_date_str:
            start_date = end_date - timedelta(days=365)
        else:
            try:
                start_date = datetime.strptime(
                    start_date_str, '%Y-%m-%d').date()
            except ValueError:
                return jsonify(
                    {'message': 'Invalid start_date format. Use YYYY-MM-DD'}), 400

        # Build query
        query = db.session.query(
            extract('year', AttritionEvent.event_date).label('year'),
            extract('month', AttritionEvent.event_date).label('month'),
            func.count(AttritionEvent.id).label('total_count'),
            func.sum(case((AttritionEvent.event_type == 'resigned', 1), else_=0)).label('voluntary'),
            func.sum(case((AttritionEvent.event_type == 'terminated', 1), else_=0)).label('involuntary')
        ).join(Employee).filter(
            AttritionEvent.event_date >= start_date,
            AttritionEvent.event_date <= end_date
        )

        if department:
            query = query.filter(Employee.department == department)

        # Group by year and month
        query = query.group_by('year', 'month').order_by('year', 'month')

        results = query.all()

        # Format results
        trends = []
        for row in results:
            period_str = f"{int(row.year)}-{int(row.month):02d}"
            trends.append({
                'period': period_str,
                'attrition_count': row.total_count,
                'voluntary': row.voluntary or 0,
                'involuntary': row.involuntary or 0
            })

        logger.info(
            f"Trends retrieved: {
                len(trends)} periods from {start_date} to {end_date}, department={department}")

        return jsonify({
            'trends': trends,
            'total_periods': len(trends),
            'filters': {
                'department': department,
                'start_date': start_date.isoformat(),
                'end_date': end_date.isoformat(),
                'granularity': granularity
            }
        }), 200

    except Exception as e:
        logger.error(f"Error calculating trends: {str(e)}")
        return jsonify(
            {'message': 'Internal server error', 'error': str(e)}), 500


@analytics_bp.route('/api/analytics/department-breakdown', methods=['GET'])
@jwt_required()
@hr_analyst_required
def get_department_breakdown():
    """
    Get attrition breakdown by department

    Query Parameters:
        start_date (optional): Start date for attrition events (YYYY-MM-DD)
        end_date (optional): End date for attrition events (YYYY-MM-DD)

    Returns:
        JSON with department-wise attrition data:
        - departments: List of {department, total_employees, attrition_count, attrition_rate}
    """
    try:
        # Get query parameters
        start_date_str = request.args.get('start_date')
        end_date_str = request.args.get('end_date')

        # Get all departments with employee counts
        dept_counts = db.session.query(
            Employee.department,
            func.count(Employee.id).label('total_employees')
        ).group_by(Employee.department).all()

        # Build attrition query
        attrition_query = db.session.query(
            Employee.department,
            func.count(AttritionEvent.id).label('attrition_count')
        ).join(AttritionEvent)

        # Apply date filters
        if start_date_str:
            try:
                start_date = datetime.strptime(
                    start_date_str, '%Y-%m-%d').date()
                attrition_query = attrition_query.filter(
                    AttritionEvent.event_date >= start_date)
            except ValueError:
                return jsonify(
                    {'message': 'Invalid start_date format. Use YYYY-MM-DD'}), 400

        if end_date_str:
            try:
                end_date = datetime.strptime(end_date_str, '%Y-%m-%d').date()
                attrition_query = attrition_query.filter(
                    AttritionEvent.event_date <= end_date)
            except ValueError:
                return jsonify(
                    {'message': 'Invalid end_date format. Use YYYY-MM-DD'}), 400

        attrition_counts = dict(
            attrition_query.group_by(
                Employee.department).all())

        # Combine data
        departments = []
        for dept, total in dept_counts:
            attrition = attrition_counts.get(dept, 0)
            rate = round((attrition / total) * 100, 2) if total > 0 else 0.0

            departments.append({
                'department': dept,
                'total_employees': total,
                'attrition_count': attrition,
                'attrition_rate': rate
            })

        # Sort by attrition rate (highest first)
        departments.sort(key=lambda x: x['attrition_rate'], reverse=True)

        logger.info(
            f"Department breakdown retrieved: {
                len(departments)} departments")

        return jsonify({
            'departments': departments,
            'total_departments': len(departments),
            'filters': {
                'start_date': start_date_str,
                'end_date': end_date_str
            }
        }), 200

    except Exception as e:
        logger.error(f"Error calculating department breakdown: {str(e)}")
        return jsonify(
            {'message': 'Internal server error', 'error': str(e)}), 500


@analytics_bp.route('/api/analytics/summary', methods=['GET'])
@jwt_required()
@hr_analyst_required
def get_analytics_summary():
    """
    Get comprehensive analytics summary (all KPIs + trends in one call for dashboard performance)
    Optimized to load in <3 seconds (AAS-NF-001)

    Query Parameters:
        department (optional): Filter by department
        months (optional): Number of months to look back, default 12

    Returns:
        JSON with complete dashboard data:
        - kpis: All key metrics
        - trends: Monthly trends
        - department_breakdown: Top departments by attrition
    """
    try:
        department = request.args.get('department')
        months = int(request.args.get('months', 12))

        # Calculate date range
        end_date = datetime.now().date()
        start_date = end_date - timedelta(days=months * 30)

        # Get KPIs
        employee_query = db.session.query(Employee)
        if department:
            employee_query = employee_query.filter(
                Employee.department == department)

        total_headcount = employee_query.count()
        active_headcount = employee_query.filter(
            Employee.status == 'active').count()

        # Get attrition events
        attrition_query = db.session.query(AttritionEvent).join(Employee).filter(
            AttritionEvent.event_date >= start_date,
            AttritionEvent.event_date <= end_date
        )

        if department:
            attrition_query = attrition_query.filter(
                Employee.department == department)

        attrition_count = attrition_query.count()
        voluntary = attrition_query.filter(
            AttritionEvent.event_type == 'resigned').count()
        involuntary = attrition_query.filter(
            AttritionEvent.event_type == 'terminated').count()

        attrition_rate = round(
            (attrition_count / total_headcount) * 100,
            2) if total_headcount > 0 else 0.0

        # Get monthly trends (optimized single query)
        trends_data = db.session.query(
            extract('year', AttritionEvent.event_date).label('year'),
            extract('month', AttritionEvent.event_date).label('month'),
            func.count(AttritionEvent.id).label('total_count'),
            func.sum(case((AttritionEvent.event_type == 'resigned', 1), else_=0)).label('voluntary'),
            func.sum(case((AttritionEvent.event_type == 'terminated', 1), else_=0)).label('involuntary')
        ).join(Employee).filter(
            AttritionEvent.event_date >= start_date,
            AttritionEvent.event_date <= end_date
        )

        if department:
            trends_data = trends_data.filter(Employee.department == department)

        trends_data = trends_data.group_by(
            'year', 'month').order_by(
            'year', 'month').all()

        trends = []
        for row in trends_data:
            trends.append({
                'period': f"{int(row.year)}-{int(row.month):02d}",
                'attrition_count': row.total_count,
                'voluntary': row.voluntary or 0,
                'involuntary': row.involuntary or 0
            })

        # Get department breakdown (top 10)
        dept_data = db.session.query(
            Employee.department,
            func.count(Employee.id).label('total_employees'),
            func.count(AttritionEvent.id).label('attrition_count')
        ).outerjoin(AttritionEvent).filter(
            db.or_(
                AttritionEvent.event_date >= start_date,
                AttritionEvent.event_date is None
            )
        ).group_by(Employee.department).all()

        departments = []
        for dept, total, attrition in dept_data:
            attrition = attrition or 0
            rate = round((attrition / total) * 100, 2) if total > 0 else 0.0
            departments.append({
                'department': dept,
                'total_employees': total,
                'attrition_count': attrition,
                'attrition_rate': rate
            })

        departments.sort(key=lambda x: x['attrition_rate'], reverse=True)

        summary = {
            'kpis': {
                'total_headcount': total_headcount,
                'active_headcount': active_headcount,
                'attrition_count': attrition_count,
                'attrition_rate': attrition_rate,
                'voluntary_attrition': voluntary,
                'involuntary_attrition': involuntary
            },
            'trends': trends[:12],  # Last 12 months
            'department_breakdown': departments[:10],  # Top 10 departments
            'timestamp': datetime.now().isoformat(),
            'filters': {
                'department': department,
                'months': months,
                'start_date': start_date.isoformat(),
                'end_date': end_date.isoformat()
            }
        }

        logger.info(
            f"Analytics summary retrieved for dashboard (headcount={total_headcount}, attrition_rate={attrition_rate}%)")

        return jsonify(summary), 200

    except Exception as e:
        logger.error(f"Error generating analytics summary: {str(e)}")
        return jsonify(
            {'message': 'Internal server error', 'error': str(e)}), 500
