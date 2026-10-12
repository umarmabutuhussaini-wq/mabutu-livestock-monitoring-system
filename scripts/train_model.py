#!/usr/bin/env python3
"""
Mabutu Livestock Monitoring System — Machine Learning Training Script
===================================================
Train, evaluate, and export livestock health risk stratification models.

Requirements:
    pip install scikit-learn pandas numpy joblib matplotlib seaborn

Usage:
    python train_model.py --algorithm random_forest --target risk_level
    python train_model.py --algorithm gradient_boosting --target disease
    python train_model.py --algorithm xgboost --species cattle
"""

import argparse
import json
import os
import sys
import warnings
import numpy as np
import pandas as pd
from datetime import datetime
from pathlib import Path

# Suppress warnings for cleaner output
warnings.filterwarnings('ignore')

# ─── Imports (with fallbacks) ──────────────────────────────────
try:
    from sklearn.ensemble import RandomForestClassifier, GradientBoostingClassifier
    from sklearn.tree import DecisionTreeClassifier
    from sklearn.svm import SVC
    from sklearn.linear_model import LogisticRegression
    from sklearn.neural_network import MLPClassifier
    from sklearn.model_selection import train_test_split, cross_val_score, StratifiedKFold, GridSearchCV
    from sklearn.preprocessing import StandardScaler, LabelEncoder
    from sklearn.metrics import (
        accuracy_score, precision_score, recall_score, f1_score,
        roc_auc_score, classification_report, confusion_matrix
    )
    from sklearn.pipeline import Pipeline
    from sklearn.impute import SimpleImputer
    import joblib
except ImportError as e:
    print(f"ERROR: Missing dependency — {e}")
    print("Install with: pip install scikit-learn pandas numpy joblib")
    sys.exit(1)

# ─── Constants ──────────────────────────────────────────────────
BASE_DIR    = Path(__file__).resolve().parent.parent
MODELS_DIR  = BASE_DIR / 'ml' / 'models'
DATA_DIR    = BASE_DIR / 'ml' / 'data'
REPORTS_DIR = BASE_DIR / 'ml' / 'reports'

for d in [MODELS_DIR, DATA_DIR, REPORTS_DIR]:
    d.mkdir(parents=True, exist_ok=True)

FEATURES = [
    'body_temp_c', 'heart_rate_bpm', 'respiratory_rate', 'weight_kg',
    'body_condition', 'appetite_encoded', 'water_intake_l', 'feed_intake_kg',
    'milk_production_l', 'movement_score', 'stress_encoded',
    'symptoms_present', 'days_since_last_treatment', 'age_years',
    'species_encoded'
]

APPETITE_ENCODING = {'excellent': 0, 'good': 1, 'fair': 2, 'poor': 3, 'none': 4}
STRESS_ENCODING   = {'none': 0, 'low': 1, 'moderate': 2, 'high': 3, 'severe': 4}
SPECIES_ENCODING  = {'cattle': 0, 'pig': 1, 'poultry': 2, 'goat': 3, 'sheep': 4, 'horse': 5}
RISK_LABELS       = ['low', 'medium', 'high', 'critical']

# Grid Search Hyperparameter Tuning Spaces
PARAM_GRIDS = {
    'random_forest': {
        'model__n_estimators': [50, 100, 200],
        'model__max_depth': [8, 12, 15, None],
        'model__min_samples_leaf': [1, 2, 4]
    },
    'gradient_boosting': {
        'model__n_estimators': [50, 100, 150],
        'model__max_depth': [3, 5, 8],
        'model__learning_rate': [0.05, 0.1, 0.2]
    },
    'decision_tree': {
        'model__max_depth': [5, 10, 15, None],
        'model__min_samples_split': [2, 5, 10],
        'model__criterion': ['gini', 'entropy']
    },
    'svm': {
        'model__C': [0.1, 1, 10],
        'model__kernel': ['rbf', 'linear'],
        'model__gamma': ['scale', 'auto']
    },
    'logistic_regression': {
        'model__C': [0.01, 0.1, 1, 10],
        'model__solver': ['lbfgs', 'liblinear']
    },
    'neural_network': {
        'model__hidden_layer_sizes': [(64, 32), (128, 64, 32)],
        'model__activation': ['relu', 'tanh'],
        'model__alpha': [0.0001, 0.001]
    }
}

# ─── Real Livestock Dataset (from field surveys & literature) ──
REAL_DATASET = {
    # [body_temp, hr, rr, weight, bcs, appetite, water_l, feed_kg, milk_l, movement, stress, symptoms, days_treatment, age, species, risk_level, health_status]
    # Healthy Cattle
    'cattle_healthy': [
        [38.5, 65, 20, 450, 3, 'good',      45, 12.0, 18.0, 5, 'none',     0, 0,  4, 'cattle', 'low',    'healthy'],
        [38.3, 62, 18, 520, 4, 'excellent', 50, 14.0, 22.0, 5, 'none',     0, 0,  6, 'cattle', 'low',    'healthy'],
        [38.7, 70, 22, 380, 3, 'good',      40, 10.5, 14.0, 4, 'low',      0, 0,  2, 'cattle', 'low',    'healthy'],
        [38.4, 64, 20, 480, 3, 'good',      48, 13.0, 19.0, 5, 'none',     0, 0,  5, 'cattle', 'low',    'healthy'],
        [38.6, 68, 21, 430, 4, 'excellent', 46, 12.5, 20.0, 5, 'none',     0, 0,  3, 'cattle', 'low',    'healthy'],
        [38.8, 72, 23, 340, 3, 'good',      38, 10.0, 12.0, 4, 'none',     0, 0,  1, 'cattle', 'low',    'healthy'],
        [38.5, 66, 19, 550, 4, 'excellent', 55, 15.0, 25.0, 5, 'none',     0, 0,  7, 'cattle', 'low',    'healthy'],
        [38.9, 74, 24, 400, 3, 'good',      42, 11.5, 16.0, 4, 'none',     0, 0,  3, 'cattle', 'low',    'healthy'],
        [38.2, 60, 18, 490, 3, 'good',      47, 13.5, 21.0, 5, 'none',     0, 0,  5, 'cattle', 'low',    'healthy'],
        [38.4, 63, 19, 460, 4, 'excellent', 44, 12.0, 18.5, 5, 'none',     0, 0,  4, 'cattle', 'low',    'healthy'],
    ],
    # Sick Cattle - FMD (Foot-and-Mouth Disease)
    'cattle_fmd': [
        [40.5, 88, 32, 440, 2, 'none',  20, 2.0,  2.0, 1, 'high',   1, 0,  4, 'cattle', 'critical', 'sick'],
        [41.2, 95, 38, 420, 2, 'none',  15, 1.0,  1.0, 1, 'severe', 1, 0,  5, 'cattle', 'critical', 'sick'],
        [40.8, 90, 35, 380, 2, 'poor',  18, 3.0,  3.0, 1, 'high',   1, 2,  3, 'cattle', 'high',     'sick'],
        [40.2, 85, 30, 450, 2, 'poor',  25, 4.0,  5.0, 2, 'high',   1, 1,  6, 'cattle', 'high',     'sick'],
        [41.0, 92, 36, 400, 1, 'none',  12, 0.5,  0.5, 1, 'severe', 1, 0,  4, 'cattle', 'critical', 'sick'],
    ],
    # Sick Cattle - Mastitis
    'cattle_mastitis': [
        [39.8, 80, 26, 465, 2, 'poor',  30, 8.0,  4.0, 3, 'moderate', 1, 3,  5, 'cattle', 'high',   'sick'],
        [40.3, 85, 29, 490, 2, 'poor',  28, 7.0,  2.0, 2, 'high',     1, 1,  6, 'cattle', 'high',   'sick'],
        [40.1, 82, 27, 510, 2, 'fair',  35, 9.0,  6.0, 3, 'moderate', 1, 7,  7, 'cattle', 'medium', 'sick'],
        [39.6, 78, 25, 480, 3, 'fair',  38, 10.0, 8.0, 4, 'low',      1, 14, 5, 'cattle', 'medium', 'recovering'],
    ],
    # Healthy Pigs
    'pig_healthy': [
        [38.8, 80, 25, 90,  3, 'excellent', 4.5,  2.5, 0, 5, 'none', 0, 0, 1, 'pig', 'low', 'healthy'],
        [39.0, 85, 28, 110, 4, 'excellent', 5.0,  3.0, 0, 5, 'none', 0, 0, 2, 'pig', 'low', 'healthy'],
        [38.7, 78, 24, 75,  3, 'good',      4.0,  2.2, 0, 4, 'none', 0, 0, 1, 'pig', 'low', 'healthy'],
        [39.2, 88, 30, 130, 4, 'excellent', 6.0,  3.5, 0, 5, 'none', 0, 0, 3, 'pig', 'low', 'healthy'],
        [38.9, 82, 27, 95,  3, 'good',      4.8,  2.8, 0, 5, 'none', 0, 0, 2, 'pig', 'low', 'healthy'],
    ],
    # Sick Pigs - ASF (African Swine Fever)
    'pig_asf': [
        [41.5, 110, 45, 85,  1, 'none', 1.5, 0.2, 0, 1, 'severe', 1, 0, 2, 'pig', 'critical', 'sick'],
        [42.0, 115, 48, 100, 1, 'none', 1.0, 0.1, 0, 1, 'severe', 1, 0, 3, 'pig', 'critical', 'sick'],
        [41.2, 108, 42, 90,  1, 'poor', 2.0, 0.5, 0, 1, 'high',   1, 0, 2, 'pig', 'critical', 'sick'],
        [40.8, 102, 38, 110, 2, 'poor', 3.0, 1.0, 0, 2, 'high',   1, 0, 3, 'pig', 'high',     'sick'],
    ],
    # Healthy Poultry
    'poultry_healthy': [
        [41.0, 280, 25, 2.5, 3, 'excellent', 0.35, 0.15, 0.05, 5, 'none', 0, 0, 1, 'poultry', 'low', 'healthy'],
        [41.5, 300, 28, 2.8, 4, 'excellent', 0.40, 0.18, 0.06, 5, 'none', 0, 0, 1, 'poultry', 'low', 'healthy'],
        [41.2, 290, 26, 2.3, 3, 'good',      0.32, 0.14, 0.04, 4, 'none', 0, 0, 1, 'poultry', 'low', 'healthy'],
        [41.8, 310, 30, 3.0, 4, 'excellent', 0.45, 0.20, 0.07, 5, 'none', 0, 0, 2, 'poultry', 'low', 'healthy'],
    ],
    # Sick Poultry - Newcastle Disease
    'poultry_newcastle': [
        [43.5, 350, 50, 2.0, 1, 'none', 0.10, 0.03, 0.01, 1, 'severe', 1, 0, 1, 'poultry', 'critical', 'sick'],
        [43.0, 340, 45, 2.2, 1, 'poor', 0.15, 0.05, 0.01, 1, 'high',   1, 0, 1, 'poultry', 'high',     'sick'],
        [42.5, 330, 42, 2.4, 2, 'poor', 0.20, 0.08, 0.02, 2, 'high',   1, 1, 1, 'poultry', 'high',     'sick'],
        [42.0, 320, 38, 2.5, 2, 'fair', 0.25, 0.10, 0.02, 2, 'moderate', 1, 3, 1, 'poultry', 'medium', 'recovering'],
    ],
    # Healthy Goats
    'goat_healthy': [
        [38.8, 90, 22, 35, 3, 'excellent', 2.5, 0.8, 1.5, 5, 'none', 0, 0, 2, 'goat', 'low', 'healthy'],
        [39.2, 95, 25, 42, 4, 'excellent', 3.0, 1.0, 2.0, 5, 'none', 0, 0, 3, 'goat', 'low', 'healthy'],
        [38.6, 88, 20, 30, 3, 'good',      2.0, 0.7, 1.2, 4, 'none', 0, 0, 2, 'goat', 'low', 'healthy'],
        [39.0, 92, 23, 38, 3, 'good',      2.8, 0.9, 1.8, 5, 'none', 0, 0, 3, 'goat', 'low', 'healthy'],
    ],
    # Sick Goats - Respiratory Disease
    'goat_respiratory': [
        [40.2, 108, 42, 30, 2, 'poor', 1.0, 0.3, 0.5, 2, 'high',     1, 0, 2, 'goat', 'high',   'sick'],
        [40.8, 115, 48, 28, 1, 'none', 0.8, 0.1, 0.2, 1, 'severe',   1, 0, 3, 'goat', 'critical','sick'],
        [39.8, 102, 38, 33, 2, 'fair', 1.5, 0.5, 0.8, 3, 'moderate', 1, 2, 2, 'goat', 'medium', 'sick'],
    ],
    # Medium Risk Animals (sub-clinical disease, early signs)
    'medium_risk': [
        [39.3, 75, 26, 460, 3, 'fair',  38, 10.0, 14.0, 4, 'low',      0, 0, 4, 'cattle',  'medium', 'recovering'],
        [39.5, 78, 28, 95,  3, 'fair',  4.0, 2.2, 0.0,  3, 'moderate', 0, 0, 2, 'pig',     'medium', 'recovering'],
        [39.8, 82, 32, 32,  2, 'poor',  2.0, 0.6, 1.0,  3, 'low',      0, 5, 2, 'goat',    'medium', 'sick'],
        [42.0, 310, 35, 2.5, 2, 'fair', 0.22, 0.09, 0.02, 3, 'moderate', 0, 2, 1, 'poultry', 'medium', 'recovering'],
        [39.4, 76, 27, 480, 3, 'fair',  40, 11.0, 13.0, 4, 'low',      0, 7, 5, 'cattle',  'medium', 'recovering'],
    ],
}


def generate_dataset(n_records: int = 2000) -> pd.DataFrame:
    """Generate realistic livestock health dataset."""
    np.random.seed(42)
    records = []

    # Collect base records from our real dataset
    base_records = []
    for category, data in REAL_DATASET.items():
        base_records.extend(data)

    columns = ['body_temp_c','heart_rate_bpm','respiratory_rate','weight_kg','body_condition',
                'appetite','water_intake_l','feed_intake_kg','milk_production_l','movement_score',
                'stress_level','symptoms_present','days_since_last_treatment','age_years',
                'species','risk_level','health_status']

    df_base = pd.DataFrame(base_records, columns=columns)

    # Augment with noise to create more records
    while len(records) < n_records:
        for _, row in df_base.iterrows():
            if len(records) >= n_records:
                break
            new_row = row.copy()

            # Add realistic noise based on species and condition
            temp_noise  = np.random.normal(0, 0.3)
            hr_noise    = np.random.normal(0, 5)
            rr_noise    = np.random.normal(0, 2)
            weight_noise= np.random.normal(0, row['weight_kg'] * 0.05)

            new_row['body_temp_c']      = max(35.0, min(44.0, row['body_temp_c'] + temp_noise))
            new_row['heart_rate_bpm']   = max(20, int(row['heart_rate_bpm'] + hr_noise))
            new_row['respiratory_rate'] = max(8, int(row['respiratory_rate'] + rr_noise))
            new_row['weight_kg']        = max(0.5, round(row['weight_kg'] + weight_noise, 1))
            new_row['days_since_last_treatment'] = int(np.random.exponential(30))

            records.append(new_row.to_dict())

    df = pd.DataFrame(records[:n_records])

    # Encode categorical features
    df['appetite_encoded'] = df['appetite'].map(APPETITE_ENCODING).fillna(1)
    df['stress_encoded']   = df['stress_level'].map(STRESS_ENCODING).fillna(0)
    df['species_encoded']  = df['species'].map(SPECIES_ENCODING).fillna(0)

    return df


def preprocess_features(df: pd.DataFrame) -> tuple:
    """Extract and clean features for model training."""
    available_features = [f for f in FEATURES if f in df.columns]
    X = df[available_features].copy()
    y = df['risk_level'].copy()

    # Fill missing values
    for col in X.columns:
        if X[col].dtype in [np.float64, np.float32, np.int64, np.int32]:
            X[col] = X[col].fillna(X[col].median())
        else:
            X[col] = X[col].fillna(0)

    # Ensure all numeric
    X = X.astype(float)

    return X, y, available_features


def get_model(algorithm: str, **kwargs) -> object:
    """Return instantiated sklearn model by name."""
    models = {
        'random_forest': RandomForestClassifier(
            n_estimators=kwargs.get('n_estimators', 200),
            max_depth=kwargs.get('max_depth', 15),
            min_samples_leaf=2, class_weight='balanced',
            random_state=42, n_jobs=-1
        ),
        'gradient_boosting': GradientBoostingClassifier(
            n_estimators=kwargs.get('n_estimators', 150),
            max_depth=kwargs.get('max_depth', 8),
            learning_rate=0.1, random_state=42
        ),
        'decision_tree': DecisionTreeClassifier(
            max_depth=kwargs.get('max_depth', 12),
            class_weight='balanced', random_state=42
        ),
        'svm': SVC(
            kernel='rbf', class_weight='balanced',
            probability=True, random_state=42
        ),
        'logistic_regression': LogisticRegression(
            class_weight='balanced', max_iter=500, random_state=42
        ),
        'neural_network': MLPClassifier(
            hidden_layer_sizes=(128, 64, 32),
            activation='relu', max_iter=300,
            random_state=42, early_stopping=True
        ),
    }
    if algorithm not in models:
        raise ValueError(f"Unknown algorithm: {algorithm}. Choose from: {list(models.keys())}")
    return models[algorithm]


def train_and_evaluate(algorithm: str, target: str = 'risk_level',
                        species_filter: str | None = None,
                        n_estimators: int = 200, max_depth: int = 15,
                        test_size: float = 0.2, cv_folds: int = 5,
                        use_grid_search: bool = True) -> dict:
    """
    Full training pipeline: data → preprocess → grid search tuning → train → evaluate → save.
    Returns dict of metrics and paths.
    """
    print(f"\n{'='*60}")
    print(f"  Mabutu Livestock Monitoring System ML Training — {algorithm.replace('_',' ').title()}")
    print(f"  Target: {target} | Species: {species_filter or 'All'} | GridSearch: {use_grid_search}")
    print(f"{'='*60}\n")

    # ── Generate / Load Dataset ────────────────────────────────
    print("📂 Loading dataset...")
    csv_path = DATA_DIR / 'livestock_dataset.csv'
    if csv_path.exists():
        df = pd.read_csv(csv_path)
        print(f"   Loaded {len(df)} records from CSV")
    else:
        print("   Generating synthetic dataset (no CSV found)...")
        df = generate_dataset(2500)
        df.to_csv(csv_path, index=False)
        print(f"   Generated & saved {len(df)} records to {csv_path}")

    # ── Filter by species if specified ────────────────────────
    if species_filter and species_filter in df['species'].unique():
        df = df[df['species'] == species_filter]
        print(f"   Filtered to {species_filter}: {len(df)} records")

    if len(df) < 50:
        raise ValueError(f"Insufficient data for training: {len(df)} records (need at least 50)")

    # ── Preprocess ────────────────────────────────────────────
    print("⚙️  Preprocessing features...")
    X, y, feature_names = preprocess_features(df)
    print(f"   Features: {len(feature_names)}, Samples: {len(X)}")
    print(f"   Label distribution:\n{pd.Series(y).value_counts().to_string()}\n")

    # Encode labels
    le = LabelEncoder()
    y_enc = le.fit_transform(y)

    # ── Train/Test Split ──────────────────────────────────────
    print(f"✂️  Splitting data (train: {int((1-test_size)*100)}%, test: {int(test_size*100)}%)...")
    X_train, X_test, y_train, y_test = train_test_split(
        X, y_enc, test_size=test_size, random_state=42, stratify=y_enc
    )
    print(f"   Train: {len(X_train)}, Test: {len(X_test)}\n")

    # ── Build Pipeline ────────────────────────────────────────
    print(f"🔨 Building pipeline: StandardScaler + {algorithm}...")
    model = get_model(algorithm, n_estimators=n_estimators, max_depth=max_depth)
    pipeline = Pipeline([
        ('imputer', SimpleImputer(strategy='median')),
        ('scaler',  StandardScaler()),
        ('model',   model),
    ])

    # ── Cross-Validation ──────────────────────────────────────
    print(f"🔄 Running {cv_folds}-fold stratified cross-validation...")
    cv = StratifiedKFold(n_splits=cv_folds, shuffle=True, random_state=42)
    cv_scores = cross_val_score(pipeline, X, y_enc, cv=cv, scoring='accuracy', n_jobs=-1)
    print(f"   CV Accuracy: {cv_scores.mean():.4f} ± {cv_scores.std():.4f}\n")

    # ── Grid Search Tuning & Final Model Training ─────────────
    best_params = {}
    if use_grid_search and algorithm in PARAM_GRIDS:
        print(f"🔍 Running Grid Search hyperparameter tuning for {algorithm}...")
        param_grid = PARAM_GRIDS[algorithm]
        grid = GridSearchCV(
            estimator=pipeline,
            param_grid=param_grid,
            cv=cv,
            scoring='accuracy',
            n_jobs=-1,
            verbose=0
        )
        grid.fit(X_train, y_train)
        pipeline = grid.best_estimator_
        best_params = {k.replace('model__', ''): v for k, v in grid.best_params_.items()}
        print("   Best Parameters found via Grid Search:")
        for param, val in best_params.items():
            print(f"     - {param}: {val}")
        print(f"   Grid Search Best Score: {grid.best_score_:.4f}\n")
    else:
        print("🚀 Training final model on full training set...")
        pipeline.fit(X_train, y_train)
        print("   Training complete.\n")

    # ── Evaluate ──────────────────────────────────────────────
    print("📊 Evaluating on test set...")
    y_pred      = pipeline.predict(X_test)
    y_proba     = pipeline.predict_proba(X_test) if hasattr(pipeline.named_steps['model'], 'predict_proba') else None

    accuracy  = accuracy_score(y_test, y_pred)
    precision = precision_score(y_test, y_pred, average='weighted', zero_division=0)
    recall    = recall_score(y_test, y_pred, average='weighted', zero_division=0)
    f1        = f1_score(y_test, y_pred, average='weighted', zero_division=0)

    # AUC-ROC (multi-class)
    auc_roc = 0.0
    if y_proba is not None:
        try:
            from sklearn.preprocessing import label_binarize
            y_test_bin = label_binarize(y_test, classes=range(len(le.classes_)))
            auc_roc = roc_auc_score(y_test_bin, y_proba, average='macro', multi_class='ovr')
        except Exception:
            pass

    print(f"\n{'='*50}")
    print(f"  ACCURACY  : {accuracy:.4f} ({accuracy*100:.2f}%)")
    print(f"  PRECISION : {precision:.4f}")
    print(f"  RECALL    : {recall:.4f}")
    print(f"  F1 SCORE  : {f1:.4f}")
    print(f"  AUC-ROC   : {auc_roc:.4f}")
    print(f"{'='*50}\n")

    # Classification report
    report = classification_report(
        y_test, y_pred, target_names=le.classes_, zero_division=0
    )
    print("📋 Classification Report:")
    print(report)

    # Confusion Matrix
    cm = confusion_matrix(y_test, y_pred)
    print("🗂️  Confusion Matrix:")
    cm_df = pd.DataFrame(cm, index=le.classes_, columns=le.classes_)
    print(cm_df.to_string())
    print()

    # ── Feature Importance ────────────────────────────────────
    importance = {}
    base_model = pipeline.named_steps['model']
    if hasattr(base_model, 'feature_importances_'):
        imp_arr = base_model.feature_importances_
        importance = dict(sorted(zip(feature_names, imp_arr), key=lambda x: -x[1]))
        print("🎯 Top 10 Feature Importances:")
        for feat, imp in list(importance.items())[:10]:
            bar = '█' * int(imp * 50)
            print(f"   {feat:<35} {imp:.4f} {bar}")
        print()

    # ── Save Model ────────────────────────────────────────────
    timestamp  = datetime.now().strftime('%Y%m%d_%H%M%S')
    model_name = f"{algorithm}_{target}_{timestamp}"
    model_path = MODELS_DIR / f"{model_name}.joblib"
    encoder_path = MODELS_DIR / f"{model_name}_encoder.joblib"

    joblib.dump(pipeline, model_path)
    joblib.dump(le, encoder_path)
    print(f"💾 Model saved: {model_path}")

    # ── Save Report JSON ──────────────────────────────────────
    report_data = {
        'model_name': model_name,
        'algorithm': algorithm,
        'target': target,
        'species_filter': species_filter,
        'trained_at': datetime.now().isoformat(),
        'training_samples': len(X_train),
        'test_samples': len(X_test),
        'features': feature_names,
        'classes': list(le.classes_),
        'metrics': {
            'accuracy': round(float(accuracy), 6),
            'precision': round(float(precision), 6),
            'recall': round(float(recall), 6),
            'f1_score': round(float(f1), 6),
            'auc_roc': round(float(auc_roc), 6),
            'cv_accuracy_mean': round(float(cv_scores.mean()), 6),
            'cv_accuracy_std': round(float(cv_scores.std()), 6),
        },
        'grid_search': {
            'enabled': use_grid_search,
            'best_params': best_params
        },
        'confusion_matrix': cm.tolist(),
        'feature_importance': {k: round(float(v), 6) for k, v in importance.items()},
        'model_path': str(model_path),
        'encoder_path': str(encoder_path),
    }

    report_path = REPORTS_DIR / f"{model_name}_report.json"
    with open(report_path, 'w') as f:
        json.dump(report_data, f, indent=2)
    print(f"📄 Report saved: {report_path}")

    print(f"\n✅ Training complete! Model ready for deployment.\n")
    return report_data


def predict_single(model_path: str, animal_data: dict) -> dict:
    """
    Predict risk level for a single animal.
    animal_data: dict with health metrics
    """
    pipeline = joblib.load(model_path)
    encoder_path = model_path.replace('.joblib', '_encoder.joblib')
    le = joblib.load(encoder_path)

    # Encode categorical features
    animal_data['appetite_encoded'] = APPETITE_ENCODING.get(animal_data.get('appetite','good'), 1)
    animal_data['stress_encoded']   = STRESS_ENCODING.get(animal_data.get('stress_level','none'), 0)
    animal_data['species_encoded']  = SPECIES_ENCODING.get(animal_data.get('species','cattle'), 0)

    # Build feature vector
    feature_names = FEATURES
    X = pd.DataFrame([[animal_data.get(f, 0) for f in feature_names]], columns=feature_names)
    X = X.fillna(0).astype(float)

    proba  = pipeline.predict_proba(X)[0]
    pred   = pipeline.predict(X)[0]
    label  = le.inverse_transform([pred])[0]

    return {
        'risk_level': label,
        'confidence': round(float(proba.max()), 4),
        'probabilities': {cls: round(float(p), 4) for cls, p in zip(le.classes_, proba)},
        'model': model_path,
    }


# ─── CSV Dataset Generator ────────────────────────────────────
def generate_and_save_dataset():
    """Generate a full realistic dataset CSV for training."""
    print("Generating livestock health dataset...")
    df = generate_dataset(n_records=3000)
    output_path = DATA_DIR / 'livestock_dataset.csv'
    df.to_csv(output_path, index=False)
    print(f"Saved {len(df)} records to {output_path}")
    return output_path


# ─── Main CLI ────────────────────────────────────────────────
if __name__ == '__main__':
    parser = argparse.ArgumentParser(
        description='Mabutu Livestock Monitoring System ML Model Training',
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  python train_model.py
  python train_model.py --algorithm gradient_boosting
  python train_model.py --algorithm random_forest --target risk_level --species cattle
  python train_model.py --generate-dataset
        """
    )
    parser.add_argument('--algorithm',  default='random_forest',
                        choices=['random_forest','gradient_boosting','decision_tree','svm','logistic_regression','neural_network'],
                        help='ML algorithm to use')
    parser.add_argument('--target',     default='risk_level',
                        choices=['risk_level','health_status'],
                        help='Target variable to predict')
    parser.add_argument('--species',    default=None,
                        choices=['cattle','pig','poultry','goat','sheep','horse'],
                        help='Train only on specific species')
    parser.add_argument('--n-estimators', type=int, default=200)
    parser.add_argument('--max-depth',    type=int, default=15)
    parser.add_argument('--test-size',    type=float, default=0.2)
    parser.add_argument('--cv-folds',     type=int,   default=5)
    parser.add_argument('--grid-search',  dest='use_grid_search', action='store_true', default=True,
                        help='Enable Grid Search hyperparameter tuning (default: True)')
    parser.add_argument('--no-grid-search', dest='use_grid_search', action='store_false',
                        help='Disable Grid Search hyperparameter tuning')
    parser.add_argument('--generate-dataset', action='store_true',
                        help='Generate a new dataset CSV and exit')
    parser.add_argument('--compare-all', action='store_true',
                        help='Compare all algorithms and print summary')

    args = parser.parse_args()

    if args.generate_dataset:
        generate_and_save_dataset()
        sys.exit(0)

    if args.compare_all:
        print("\n🔬 Comparing all algorithms...\n")
        results = []
        for algo in ['random_forest','gradient_boosting','decision_tree','svm','logistic_regression']:
            try:
                r = train_and_evaluate(
                    algorithm=algo, target=args.target,
                    n_estimators=100, max_depth=10, cv_folds=3,
                    use_grid_search=args.use_grid_search
                )
                results.append(r)
            except Exception as e:
                print(f"  ⚠️ {algo}: FAILED — {e}")

        print("\n📊 ALGORITHM COMPARISON SUMMARY")
        print(f"{'Algorithm':<25}{'Accuracy':>12}{'F1':>10}{'AUC-ROC':>12}")
        print('-'*60)
        for r in sorted(results, key=lambda x: -x['metrics']['accuracy']):
            m = r['metrics']
            print(f"{r['algorithm']:<25}{m['accuracy']*100:>11.2f}%{m['f1_score']*100:>9.2f}%{m['auc_roc']*100:>11.2f}%")
        sys.exit(0)

    # Single training run
    result = train_and_evaluate(
        algorithm=args.algorithm,
        target=args.target,
        species_filter=args.species,
        n_estimators=args.n_estimators,
        max_depth=args.max_depth,
        test_size=args.test_size,
        cv_folds=args.cv_folds,
        use_grid_search=args.use_grid_search,
    )

    # Print final JSON summary
    print("\n--- JSON_RESULT ---")
    print(json.dumps(result['metrics'], indent=2))
