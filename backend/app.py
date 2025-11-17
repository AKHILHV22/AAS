"""
Main Flask application for Attrition Analysis System
Implements User Authentication & Authorization (Story 1.1)
Implements Admin User Management (Story 1.2)
Story 5.2: Added Security Hardening & OWASP Compliance
"""
from flask import Flask
from flask_cors import CORS
from flask_jwt_extended import JWTManager
from config import Config
from models import db, init_db
from routes.auth_routes import auth_bp
from routes.admin_routes import admin_bp
from routes.employee_routes import employee_bp
from routes.analytics_routes import analytics_bp
from routes.risk_routes import risk_bp
from routes.export_routes import export_bp
from middleware.security import SecurityMiddleware
from security_config import CORS_SETTINGS

app = Flask(__name__)
app.config.from_object(Config)

# Initialize CORS with security settings (Story 5.2)
CORS(app,
     origins=CORS_SETTINGS['origins'],
     methods=CORS_SETTINGS['methods'],
     allowed_headers=CORS_SETTINGS['allowed_headers'],
     expose_headers=CORS_SETTINGS['expose_headers'],
     supports_credentials=CORS_SETTINGS['supports_credentials'],
     max_age=CORS_SETTINGS['max_age'])

jwt = JWTManager(app)
db.init_app(app)

# Apply security headers to all responses (Story 5.2: Helmet.js equivalent)


@app.after_request
def add_security_headers(response):
    """Add security headers to all responses (AAS-SR-001)"""
    return SecurityMiddleware.add_security_headers(response)


# Register blueprints
app.register_blueprint(auth_bp, url_prefix='/api/auth')
app.register_blueprint(admin_bp, url_prefix='/api/admin')  # Story 1.2
app.register_blueprint(employee_bp)  # Story 2.1 - CSV Upload
app.register_blueprint(analytics_bp)  # Story 3.1 - Analytics Dashboard
app.register_blueprint(risk_bp)  # Story 3.2 - Risk Scoring
app.register_blueprint(export_bp)  # Story 4.2 - Export & Reporting

# Initialize database
with app.app_context():
    init_db()


@app.route('/health', methods=['GET'])
def health_check():
    """Health check endpoint"""
    return {'status': 'healthy', 'service': 'AAS Backend'}, 200


if __name__ == '__main__':
    # In production, use proper WSGI server with TLS configuration
    # This is for development only
    app.run(host='0.0.0.0', port=5000, debug=False)
