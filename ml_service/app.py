"""
ML Service for Attrition Risk Scoring (Story 3.2: AAS-F-032)
Standalone Flask service that provides risk score predictions using Logistic Regression
"""
from flask import Flask, request, jsonify
from flask_cors import CORS
import numpy as np
import pickle
import os
from datetime import datetime
import logging

app = Flask(__name__)
CORS(app)

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Model configuration
MODEL_VERSION = "1.0.0"
MODEL_PATH = os.path.join(
    os.path.dirname(__file__),
    'models',
    'attrition_model.pkl')
SCALER_PATH = os.path.join(os.path.dirname(__file__), 'models', 'scaler.pkl')

# Load model and scaler on startup
try:
    with open(MODEL_PATH, 'rb') as f:
        model = pickle.load(f)
    with open(SCALER_PATH, 'rb') as f:
        scaler = pickle.load(f)
    logger.info(f"Model loaded successfully: {MODEL_VERSION}")
except FileNotFoundError:
    logger.warning("Model files not found. Will train on first request.")
    model = None
    scaler = None


def extract_features(employee_data):
    """
    Extract and compute features from employee data for prediction

    Features used:
    1. tenure_years: Years since join_date
    2. salary_normalized: Salary / 100000
    3. performance_score: Performance score (0-100)
    4. department_encoded: One-hot encoded department
    5. role_encoded: One-hot encoded role
    """
    from datetime import datetime

    # Calculate tenure
    join_date = datetime.strptime(
        employee_data.get(
            'join_date',
            '2020-01-01'),
        '%Y-%m-%d')
    tenure_years = (datetime.now() - join_date).days / 365.25

    # Normalize salary
    salary = employee_data.get('salary', 50000)
    salary_normalized = salary / 100000

    # Performance score
    performance = employee_data.get('performance_score', 50)

    # Department encoding (simple binary: high-risk departments)
    high_risk_depts = ['Sales', 'Customer Service', 'IT']
    department = employee_data.get('department', 'Unknown')
    dept_risk = 1 if department in high_risk_depts else 0

    # Role encoding (senior roles = lower risk)
    role = employee_data.get('role', 'Unknown')
    is_senior = 1 if 'Senior' in role or 'Manager' in role or 'Lead' in role else 0

    # Location (remote workers may have different risk)
    location = employee_data.get('location', '')
    is_remote = 1 if 'Remote' in location or location == '' else 0

    # Build feature vector
    features = [
        tenure_years,
        salary_normalized,
        performance,
        dept_risk,
        is_senior,
        is_remote
    ]

    return np.array(features).reshape(1, -1)


def calculate_risk_score(probability):
    """
    Convert probability (0-1) to risk score (0-100)
    """
    return int(round(probability * 100))


@app.route('/health', methods=['GET'])
def health_check():
    """Health check endpoint"""
    return jsonify({
        'status': 'healthy',
        'model_loaded': model is not None,
        'model_version': MODEL_VERSION,
        'timestamp': datetime.now().isoformat()
    }), 200


@app.route('/api/predict', methods=['POST'])
def predict():
    """
    Predict attrition risk score for employee(s)

    Request body:
    {
        "employees": [
            {
                "id": 1,
                "join_date": "2020-01-15",
                "salary": 75000,
                "performance_score": 65,
                "department": "Sales",
                "role": "Sales Representative",
                "location": "New York"
            }
        ]
    }

    Response:
    {
        "predictions": [
            {
                "employee_id": 1,
                "risk_score": 78,
                "probability": 0.78,
                "risk_level": "high"
            }
        ],
        "model_version": "1.0.0"
    }
    """
    try:
        data = request.get_json()

        if not data or 'employees' not in data:
            return jsonify(
                {'error': 'Invalid request. "employees" array required'}), 400

        employees = data['employees']

        if not isinstance(employees, list) or len(employees) == 0:
            return jsonify(
                {'error': 'employees must be a non-empty array'}), 400

        # Initialize model if not loaded
        if model is None:
            return jsonify(
                {'error': 'Model not loaded. Please train the model first.'}), 503

        predictions = []

        for emp in employees:
            try:
                # Extract features
                features = extract_features(emp)

                # Scale features
                if scaler is not None:
                    features = scaler.transform(features)

                # Predict probability
                probability = model.predict_proba(
                    features)[0][1]  # Probability of attrition

                # Calculate risk score (0-100)
                risk_score = calculate_risk_score(probability)

                # Determine risk level
                if risk_score >= 75:
                    risk_level = 'high'
                elif risk_score >= 50:
                    risk_level = 'medium'
                else:
                    risk_level = 'low'

                predictions.append({
                    'employee_id': emp.get('id'),
                    'risk_score': risk_score,
                    'probability': round(probability, 4),
                    'risk_level': risk_level
                })

            except Exception as e:
                logger.error(
                    f"Error predicting for employee {
                        emp.get('id')}: {
                        str(e)}")
                predictions.append({
                    'employee_id': emp.get('id'),
                    'error': str(e)
                })

        return jsonify({
            'predictions': predictions,
            'model_version': MODEL_VERSION,
            'timestamp': datetime.now().isoformat()
        }), 200

    except Exception as e:
        logger.error(f"Prediction error: {str(e)}")
        return jsonify({'error': str(e)}), 500


@app.route('/api/batch-predict', methods=['POST'])
def batch_predict():
    """
    Batch prediction endpoint for large datasets
    Optimized for processing many employees at once
    """
    try:
        data = request.get_json()

        if not data or 'employees' not in data:
            return jsonify(
                {'error': 'Invalid request. "employees" array required'}), 400

        employees = data['employees']

        if not isinstance(employees, list):
            return jsonify({'error': 'employees must be an array'}), 400

        # Initialize model if not loaded
        if model is None:
            return jsonify(
                {'error': 'Model not loaded. Please train the model first.'}), 503

        # Extract all features at once for batch processing
        all_features = []
        employee_ids = []

        for emp in employees:
            try:
                features = extract_features(emp)
                all_features.append(features[0])
                employee_ids.append(emp.get('id'))
            except Exception as e:
                logger.warning(f"Skipping employee {emp.get('id')}: {str(e)}")

        if len(all_features) == 0:
            return jsonify({'error': 'No valid employee data to process'}), 400

        # Batch prediction
        features_array = np.array(all_features)

        if scaler is not None:
            features_array = scaler.transform(features_array)

        probabilities = model.predict_proba(features_array)[:, 1]

        # Build predictions
        predictions = []
        for emp_id, prob in zip(employee_ids, probabilities):
            risk_score = calculate_risk_score(prob)

            if risk_score >= 75:
                risk_level = 'high'
            elif risk_score >= 50:
                risk_level = 'medium'
            else:
                risk_level = 'low'

            predictions.append({
                'employee_id': emp_id,
                'risk_score': risk_score,
                'probability': round(float(prob), 4),
                'risk_level': risk_level
            })

        return jsonify({
            'predictions': predictions,
            'total_processed': len(predictions),
            'model_version': MODEL_VERSION,
            'timestamp': datetime.now().isoformat()
        }), 200

    except Exception as e:
        logger.error(f"Batch prediction error: {str(e)}")
        return jsonify({'error': str(e)}), 500


@app.route('/api/model-info', methods=['GET'])
def model_info():
    """
    Get information about the loaded model
    """
    if model is None:
        return jsonify({'error': 'Model not loaded'}), 503

    return jsonify({
        'model_version': MODEL_VERSION,
        'model_type': 'Logistic Regression',
        'features': [
            'tenure_years',
            'salary_normalized',
            'performance_score',
            'department_risk',
            'is_senior_role',
            'is_remote'
        ],
        'risk_thresholds': {
            'high': 75,
            'medium': 50,
            'low': 0
        },
        'model_loaded': True
    }), 200


if __name__ == '__main__':
    port = int(os.environ.get('ML_SERVICE_PORT', 5001))
    app.run(host='0.0.0.0', port=port, debug=False)
