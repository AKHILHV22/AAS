"""
Model Training Script for Attrition Prediction
Trains a Logistic Regression model using synthetic data
"""
import numpy as np
import pickle
import os
from sklearn.linear_model import LogisticRegression
from sklearn.preprocessing import StandardScaler
from sklearn.model_selection import train_test_split
from sklearn.metrics import classification_report, roc_auc_score
import logging

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


def generate_synthetic_data(n_samples=1000):
    """
    Generate synthetic employee data for training

    Features:
    - tenure_years: 0-10 years
    - salary_normalized: 0-2 (salary / 100000)
    - performance_score: 0-100
    - department_risk: 0 or 1 (high-risk departments)
    - is_senior: 0 or 1
    - is_remote: 0 or 1

    Target: attrition (0 = stayed, 1 = left)
    """
    np.random.seed(42)

    # Generate features
    tenure_years = np.random.uniform(0, 10, n_samples)
    salary_normalized = np.random.uniform(0.3, 2.0, n_samples)
    performance_score = np.random.uniform(20, 100, n_samples)
    department_risk = np.random.binomial(1, 0.4, n_samples)
    is_senior = np.random.binomial(1, 0.3, n_samples)
    is_remote = np.random.binomial(1, 0.2, n_samples)

    # Create feature matrix
    X = np.column_stack([
        tenure_years,
        salary_normalized,
        performance_score,
        department_risk,
        is_senior,
        is_remote
    ])

    # Generate target based on realistic attrition patterns
    # Higher risk if:
    # - Low tenure (< 1 year or 3-5 years)
    # - Low performance
    # - High-risk department
    # - Not senior
    # - Low salary

    attrition_prob = np.zeros(n_samples)

    for i in range(n_samples):
        prob = 0.1  # Base probability

        # Tenure effect (U-shaped: new employees and 3-5 year veterans at risk)
        if tenure_years[i] < 1:
            prob += 0.3
        elif 3 <= tenure_years[i] <= 5:
            prob += 0.2
        elif tenure_years[i] > 8:
            prob -= 0.1

        # Performance effect
        if performance_score[i] < 40:
            prob += 0.3
        elif performance_score[i] > 80:
            prob -= 0.2

        # Department risk
        if department_risk[i] == 1:
            prob += 0.15

        # Seniority (senior employees less likely to leave)
        if is_senior[i] == 1:
            prob -= 0.2

        # Salary effect
        if salary_normalized[i] < 0.5:
            prob += 0.2
        elif salary_normalized[i] > 1.5:
            prob -= 0.15

        # Remote work (slightly lower attrition)
        if is_remote[i] == 1:
            prob -= 0.05

        # Clamp probability between 0 and 1
        attrition_prob[i] = np.clip(prob, 0, 1)

    # Generate binary outcomes
    y = np.random.binomial(1, attrition_prob)

    return X, y


def train_model():
    """
    Train Logistic Regression model and save to disk
    """
    logger.info("Generating synthetic training data...")
    X, y = generate_synthetic_data(n_samples=2000)

    logger.info(f"Dataset size: {len(X)} samples")
    logger.info(f"Attrition rate: {y.mean():.2%}")

    # Split data
    X_train, X_test, y_train, y_test = train_test_split(
        X, y, test_size=0.2, random_state=42, stratify=y
    )

    # Scale features
    logger.info("Scaling features...")
    scaler = StandardScaler()
    X_train_scaled = scaler.fit_transform(X_train)
    X_test_scaled = scaler.transform(X_test)

    # Train model
    logger.info("Training Logistic Regression model...")
    model = LogisticRegression(
        random_state=42,
        max_iter=1000,
        class_weight='balanced'  # Handle class imbalance
    )
    model.fit(X_train_scaled, y_train)

    # Evaluate
    train_score = model.score(X_train_scaled, y_train)
    test_score = model.score(X_test_scaled, y_test)

    y_pred = model.predict(X_test_scaled)
    y_pred_proba = model.predict_proba(X_test_scaled)[:, 1]

    auc_score = roc_auc_score(y_test, y_pred_proba)

    logger.info(f"Training accuracy: {train_score:.4f}")
    logger.info(f"Test accuracy: {test_score:.4f}")
    logger.info(f"AUC-ROC: {auc_score:.4f}")
    logger.info("\nClassification Report:")
    logger.info(classification_report(y_test, y_pred))

    # Feature importance
    feature_names = [
        'tenure_years',
        'salary_normalized',
        'performance_score',
        'department_risk',
        'is_senior',
        'is_remote'
    ]

    logger.info("\nFeature Coefficients:")
    for name, coef in zip(feature_names, model.coef_[0]):
        logger.info(f"  {name}: {coef:.4f}")

    # Save model and scaler
    models_dir = os.path.join(os.path.dirname(__file__), 'models')
    os.makedirs(models_dir, exist_ok=True)

    model_path = os.path.join(models_dir, 'attrition_model.pkl')
    scaler_path = os.path.join(models_dir, 'scaler.pkl')

    with open(model_path, 'wb') as f:
        pickle.dump(model, f)

    with open(scaler_path, 'wb') as f:
        pickle.dump(scaler, f)

    logger.info(f"\nModel saved to: {model_path}")
    logger.info(f"Scaler saved to: {scaler_path}")

    return model, scaler


if __name__ == '__main__':
    train_model()
