-- ============================================================
-- Smart Livestock Monitoring & Health Management System
-- Database Schema v2.0 — MySQL 8.0 / MariaDB 10.4+
-- Full 29-Table Schema
-- ============================================================

CREATE DATABASE IF NOT EXISTS livestock_monitoring
  CHARACTER SET utf8mb4
  COLLATE utf8mb4_unicode_ci;

USE livestock_monitoring;

-- ─── 1. USERS & AUTHENTICATION ──────────────────────────────
CREATE TABLE IF NOT EXISTS users (
    id                 INT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    farm_id            INT UNSIGNED NULL,
    full_name          VARCHAR(120) NOT NULL,
    username           VARCHAR(60)  NOT NULL UNIQUE,
    email              VARCHAR(160) NOT NULL UNIQUE,
    password_hash      VARCHAR(255) NOT NULL,
    role               ENUM('super_admin','farm_admin','veterinarian','farm_worker','researcher') NOT NULL DEFAULT 'farm_worker',
    phone              VARCHAR(30)  NULL,
    avatar             VARCHAR(255) NULL,
    otp_code           VARCHAR(10)  NULL,
    otp_expires        DATETIME     NULL,
    otp_verified       TINYINT(1)   NOT NULL DEFAULT 0,
    reset_token        VARCHAR(128) NULL,
    reset_expires      DATETIME     NULL,
    login_attempts     TINYINT UNSIGNED NOT NULL DEFAULT 0,
    locked_until       DATETIME     NULL,
    remember_token     VARCHAR(128) NULL,
    last_login         DATETIME     NULL,
    is_active          TINYINT(1)   NOT NULL DEFAULT 1,
    is_approved        TINYINT(1)   NOT NULL DEFAULT 0 COMMENT '0=pending, 1=approved',
    is_suspended       TINYINT(1)   NOT NULL DEFAULT 0,
    suspension_reason  VARCHAR(255) NULL,
    suspended_at       DATETIME     NULL,
    approved_by        INT UNSIGNED NULL,
    approved_at        DATETIME     NULL,
    department         VARCHAR(80)  NULL COMMENT 'e.g. Veterinary, Farm Operations, Research',
    employee_id        VARCHAR(30)  NULL UNIQUE,
    notes              TEXT         NULL,
    created_at         DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at         DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    INDEX idx_role     (role),
    INDEX idx_farm     (farm_id),
    INDEX idx_approved (is_approved),
    INDEX idx_active   (is_active)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- ─── 2. FARMS ───────────────────────────────────────────────
CREATE TABLE IF NOT EXISTS farms (
    id             INT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    owner_id       INT UNSIGNED NOT NULL,
    farm_name      VARCHAR(120) NOT NULL,
    farm_code      VARCHAR(30)  NOT NULL UNIQUE,
    address        TEXT         NULL,
    gps_lat        DECIMAL(10,7) NULL,
    gps_lng        DECIMAL(10,7) NULL,
    farm_size_ha   DECIMAL(10,2) NULL COMMENT 'Size in hectares',
    farm_type      ENUM('cattle','pig','poultry','goat','sheep','mixed','dairy','research') NOT NULL DEFAULT 'mixed',
    capacity_head  INT UNSIGNED NULL COMMENT 'Max animal capacity',
    contact_phone  VARCHAR(30)  NULL,
    contact_email  VARCHAR(160) NULL,
    license_no     VARCHAR(60)  NULL,
    established    DATE         NULL,
    description    TEXT         NULL,
    photo_main     VARCHAR(255) NULL COMMENT 'Main cover photo path',
    photos_gallery TEXT         NULL COMMENT 'JSON array of additional photo paths',
    is_active      TINYINT(1)   NOT NULL DEFAULT 1,
    notes          TEXT         NULL,
    created_at     DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at     DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    INDEX idx_owner (owner_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- ─── 3. LIVESTOCK REGISTRY ──────────────────────────────────
CREATE TABLE IF NOT EXISTS livestock (
    id                     INT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    farm_id                INT UNSIGNED NOT NULL,
    owner_id               INT UNSIGNED NOT NULL,
    animal_id              VARCHAR(30)  NOT NULL UNIQUE COMMENT 'Unique tag/ear number',
    rfid_number            VARCHAR(60)  NULL UNIQUE,
    ear_tag                VARCHAR(60)  NULL,
    qr_code                VARCHAR(120) NULL UNIQUE,
    name                   VARCHAR(80)  NULL,
    species                ENUM('cattle','pig','poultry','goat','sheep','horse') NOT NULL,
    breed                  VARCHAR(80)  NOT NULL,
    sex                    ENUM('male','female') NOT NULL,
    date_of_birth          DATE         NULL,
    weight_kg              DECIMAL(8,2) NULL,
    height_cm              DECIMAL(6,2) NULL,
    body_color             VARCHAR(60)  NULL,
    health_status          ENUM('healthy','sick','recovering','quarantine','deceased') NOT NULL DEFAULT 'healthy',
    risk_level             ENUM('low','medium','high','critical') NOT NULL DEFAULT 'low',
    risk_score             DECIMAL(5,2) NULL DEFAULT 0.00,
    pregnancy_status       ENUM('not_pregnant','pregnant','lactating','unknown') NOT NULL DEFAULT 'unknown',
    expected_delivery_date DATE         NULL,
    pregnancy_due          DATE         NULL,
    dam_id                 INT UNSIGNED NULL COMMENT 'Mother',
    sire_id                INT UNSIGNED NULL COMMENT 'Father',
    purchase_date          DATE         NULL,
    purchase_cost          DECIMAL(10,2) NULL,
    purpose                VARCHAR(60)  NULL,
    source                 VARCHAR(120) NULL,
    photo                  VARCHAR(255) NULL,
    notes                  TEXT         NULL,
    is_active              TINYINT(1)   NOT NULL DEFAULT 1,
    created_at             DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at             DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    FOREIGN KEY (farm_id)  REFERENCES farms(id)    ON DELETE RESTRICT,
    FOREIGN KEY (owner_id) REFERENCES users(id)    ON DELETE RESTRICT,
    FOREIGN KEY (dam_id)   REFERENCES livestock(id) ON DELETE SET NULL,
    FOREIGN KEY (sire_id)  REFERENCES livestock(id) ON DELETE SET NULL,
    INDEX idx_farm    (farm_id),
    INDEX idx_species (species),
    INDEX idx_risk    (risk_level),
    INDEX idx_status  (health_status)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- ─── 4. HEALTH RECORDS ──────────────────────────────────────
CREATE TABLE IF NOT EXISTS health_records (
    id                 INT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    livestock_id       INT UNSIGNED NOT NULL,
    recorded_by        INT UNSIGNED NOT NULL,
    record_date        DATE         NOT NULL,
    body_temp_c        DECIMAL(5,2) NULL COMMENT 'Temperature in Celsius',
    heart_rate_bpm     SMALLINT     NULL,
    respiratory_rate   SMALLINT     NULL COMMENT 'Breaths per minute',
    weight_kg          DECIMAL(8,2) NULL,
    height_cm          DECIMAL(6,2) NULL,
    body_condition     TINYINT      NULL COMMENT '1-5 BCS scale',
    appetite           ENUM('excellent','good','fair','poor','none') NULL,
    water_intake_l     DECIMAL(6,2) NULL COMMENT 'Liters per day',
    feed_intake_kg     DECIMAL(6,2) NULL COMMENT 'Kg per day',
    milk_production_l  DECIMAL(6,2) NULL,
    movement_score     TINYINT      NULL COMMENT '1-5 movement scale',
    rest_time_h        DECIMAL(4,1) NULL COMMENT 'Rest/lying time in hours per day',
    rumination_min     SMALLINT     NULL COMMENT 'Rumination time in minutes per day',
    activity_level     ENUM('very_low','low','normal','high','very_high') NULL,
    growth_rate_kg     DECIMAL(6,3) NULL COMMENT 'Daily weight gain/loss in kg',
    daily_health_score TINYINT      NULL COMMENT 'Composite 0-100 daily health score',
    stress_level       ENUM('none','low','moderate','high','severe') NULL DEFAULT 'none',
    symptoms           TEXT         NULL,
    diagnosis          VARCHAR(255) NULL COMMENT 'Preliminary or confirmed diagnosis',
    clinical_notes     TEXT         NULL,
    lab_results        JSON         NULL,
    is_abnormal        TINYINT(1)   NOT NULL DEFAULT 0,
    created_at         DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (livestock_id) REFERENCES livestock(id) ON DELETE CASCADE,
    FOREIGN KEY (recorded_by)  REFERENCES users(id)     ON DELETE RESTRICT,
    INDEX idx_livestock (livestock_id),
    INDEX idx_date      (record_date),
    INDEX idx_abnormal  (is_abnormal)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- ─── 5. MEDICAL ATTACHMENTS ─────────────────────────────────
CREATE TABLE IF NOT EXISTS medical_attachments (
    id               INT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    livestock_id     INT UNSIGNED NOT NULL,
    health_record_id INT UNSIGNED NULL,
    uploaded_by      INT UNSIGNED NOT NULL,
    file_name        VARCHAR(255) NOT NULL,
    file_path        VARCHAR(500) NOT NULL,
    file_type        ENUM('image','pdf','lab_report','xray','ultrasound','document','other') NOT NULL DEFAULT 'document',
    file_size_kb     INT UNSIGNED NULL,
    description      TEXT         NULL,
    upload_date      DATE         NOT NULL,
    created_at       DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (livestock_id)     REFERENCES livestock(id)      ON DELETE CASCADE,
    FOREIGN KEY (health_record_id) REFERENCES health_records(id) ON DELETE SET NULL,
    FOREIGN KEY (uploaded_by)      REFERENCES users(id)          ON DELETE RESTRICT,
    INDEX idx_livestock (livestock_id),
    INDEX idx_record    (health_record_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- ─── 6. DISEASES DIRECTORY ──────────────────────────────────
CREATE TABLE IF NOT EXISTS diseases (
    id               INT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    name             VARCHAR(120) NOT NULL,
    code             VARCHAR(30)  NULL UNIQUE,
    species_affected SET('cattle','pig','poultry','goat','sheep','horse') NOT NULL,
    category         ENUM('viral','bacterial','parasitic','fungal','metabolic','other') NOT NULL,
    description      TEXT         NULL,
    symptoms         TEXT         NULL,
    treatment        TEXT         NULL,
    prevention       TEXT         NULL,
    is_zoonotic      TINYINT(1)   NOT NULL DEFAULT 0,
    is_notifiable    TINYINT(1)   NOT NULL DEFAULT 0,
    created_at       DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- ─── 7. DISEASE PREDICTIONS ─────────────────────────────────
CREATE TABLE IF NOT EXISTS disease_predictions (
    id               INT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    livestock_id     INT UNSIGNED NOT NULL,
    health_record_id INT UNSIGNED NULL,
    disease_id       INT UNSIGNED NOT NULL,
    model_name       VARCHAR(80)  NOT NULL,
    probability      DECIMAL(5,4) NOT NULL COMMENT '0.0000 to 1.0000',
    confidence       DECIMAL(5,4) NOT NULL,
    risk_level       ENUM('low','medium','high','critical') NOT NULL,
    features_used    JSON         NULL,
    explanation      TEXT         NULL,
    is_confirmed     TINYINT(1)   NOT NULL DEFAULT 0,
    prediction_date  DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (livestock_id)     REFERENCES livestock(id)      ON DELETE CASCADE,
    FOREIGN KEY (health_record_id) REFERENCES health_records(id) ON DELETE SET NULL,
    FOREIGN KEY (disease_id)       REFERENCES diseases(id)       ON DELETE RESTRICT,
    INDEX idx_livestock (livestock_id),
    INDEX idx_disease   (disease_id),
    INDEX idx_date      (prediction_date)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- ─── 8. RISK ASSESSMENTS ────────────────────────────────────
CREATE TABLE IF NOT EXISTS risk_assessments (
    id                   INT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    livestock_id         INT UNSIGNED NOT NULL,
    health_record_id     INT UNSIGNED NULL,
    assessed_by          VARCHAR(80)  NULL COMMENT 'ML model name or user',
    risk_level           ENUM('low','medium','high','critical') NOT NULL DEFAULT 'low',
    risk_score           DECIMAL(5,2) NOT NULL DEFAULT 0.00 COMMENT '0-100',
    previous_risk_level  ENUM('low','medium','high','critical') NULL,
    previous_risk_score  DECIMAL(5,2) NULL,
    trend                ENUM('improving','stable','worsening') NOT NULL DEFAULT 'stable',
    risk_percentage      DECIMAL(5,2) NULL,
    contributing_factors JSON         NULL COMMENT 'Array of factor strings',
    explanation          TEXT         NULL COMMENT 'AI-generated explanation',
    recommended_action   TEXT         NULL COMMENT 'Suggested intervention',
    is_auto              TINYINT(1)   NOT NULL DEFAULT 1 COMMENT '1=ML, 0=Manual',
    assessed_at          DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (livestock_id)     REFERENCES livestock(id)      ON DELETE CASCADE,
    FOREIGN KEY (health_record_id) REFERENCES health_records(id) ON DELETE SET NULL,
    INDEX idx_livestock (livestock_id),
    INDEX idx_assessed  (assessed_at),
    INDEX idx_risk      (risk_level)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- ─── 9. VACCINATIONS ────────────────────────────────────────
CREATE TABLE IF NOT EXISTS vaccinations (
    id              INT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    livestock_id    INT UNSIGNED NOT NULL,
    administered_by INT UNSIGNED NOT NULL,
    vaccine_name    VARCHAR(120) NOT NULL,
    vaccine_brand   VARCHAR(120) NULL,
    disease_target  VARCHAR(120) NULL,
    batch_number    VARCHAR(60)  NULL,
    dose_ml         DECIMAL(6,2) NULL,
    route           ENUM('intramuscular','subcutaneous','intranasal','oral','intravenous') NULL,
    date_given      DATE         NOT NULL,
    next_due_date   DATE         NULL,
    status          ENUM('scheduled','completed','missed','overdue') NOT NULL DEFAULT 'completed',
    site            VARCHAR(80)  NULL COMMENT 'Injection site',
    reaction        TEXT         NULL,
    certificate_no  VARCHAR(60)  NULL,
    notes           TEXT         NULL,
    created_at      DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (livestock_id)    REFERENCES livestock(id) ON DELETE CASCADE,
    FOREIGN KEY (administered_by) REFERENCES users(id)    ON DELETE RESTRICT,
    INDEX idx_livestock (livestock_id),
    INDEX idx_due       (next_due_date),
    INDEX idx_status    (status)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- ─── 10. TREATMENTS ─────────────────────────────────────────
CREATE TABLE IF NOT EXISTS treatments (
    id              INT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    livestock_id    INT UNSIGNED NOT NULL,
    vet_id          INT UNSIGNED NOT NULL,
    diagnosis       TEXT         NOT NULL,
    medication      VARCHAR(200) NOT NULL,
    dosage          VARCHAR(120) NOT NULL,
    route           VARCHAR(60)  NULL,
    frequency       VARCHAR(80)  NULL,
    duration_days   SMALLINT     NULL,
    start_date      DATE         NOT NULL,
    end_date        DATE         NULL,
    withdrawal_days SMALLINT     NULL COMMENT 'Withdrawal period for food safety',
    status          ENUM('active','completed','discontinued') NOT NULL DEFAULT 'active',
    recovery_score  TINYINT      NULL COMMENT '0-100',
    vet_notes       TEXT         NULL,
    follow_up_date  DATE         NULL,
    cost            DECIMAL(10,2) NULL,
    created_at      DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at      DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    FOREIGN KEY (livestock_id) REFERENCES livestock(id) ON DELETE CASCADE,
    FOREIGN KEY (vet_id)       REFERENCES users(id)    ON DELETE RESTRICT,
    INDEX idx_livestock (livestock_id),
    INDEX idx_status    (status),
    INDEX idx_dates     (start_date, end_date)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- ─── 11. ALERTS & NOTIFICATIONS ─────────────────────────────
CREATE TABLE IF NOT EXISTS alerts (
    id              INT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    livestock_id    INT UNSIGNED NULL,
    farm_id         INT UNSIGNED NULL,
    created_by      INT UNSIGNED NULL,
    alert_type      ENUM('health','disease','high_risk','vaccination_due','treatment_reminder','emergency','system','high_temperature','missed_medication','mortality') NOT NULL DEFAULT 'health',
    severity        ENUM('info','warning','danger','critical') NOT NULL DEFAULT 'info',
    title           VARCHAR(200) NOT NULL,
    message         TEXT         NOT NULL,
    action_url      VARCHAR(255) NULL,
    is_read         TINYINT(1)   NOT NULL DEFAULT 0,
    read_by         INT UNSIGNED NULL,
    read_at         DATETIME     NULL,
    is_resolved     TINYINT(1)   NOT NULL DEFAULT 0,
    resolved_by     INT UNSIGNED NULL,
    resolved_at     DATETIME     NULL,
    expires_at      DATETIME     NULL,
    created_at      DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (livestock_id) REFERENCES livestock(id) ON DELETE CASCADE,
    FOREIGN KEY (farm_id)      REFERENCES farms(id)     ON DELETE CASCADE,
    INDEX idx_farm     (farm_id),
    INDEX idx_type     (alert_type),
    INDEX idx_severity (severity),
    INDEX idx_unread   (is_read),
    INDEX idx_created  (created_at)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- ─── 12. ML MODELS REGISTRY ─────────────────────────────────
CREATE TABLE IF NOT EXISTS ml_models (
    id               INT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    model_name       VARCHAR(120) NOT NULL,
    algorithm        ENUM('random_forest','decision_tree','svm','logistic_regression','gradient_boosting','xgboost','neural_network') NOT NULL,
    target           ENUM('risk_level','disease','health_status') NOT NULL,
    species_scope    VARCHAR(60)  NULL COMMENT 'null = all species',
    accuracy         DECIMAL(7,4) NULL,
    precision_score  DECIMAL(7,4) NULL,
    recall_score     DECIMAL(7,4) NULL,
    f1_score         DECIMAL(7,4) NULL,
    auc_roc          DECIMAL(7,4) NULL,
    training_samples INT UNSIGNED NULL,
    test_samples     INT UNSIGNED NULL,
    features         JSON         NULL,
    hyperparameters  JSON         NULL,
    confusion_matrix JSON         NULL,
    model_file       VARCHAR(255) NULL,
    version          VARCHAR(20)  NOT NULL DEFAULT '1.0.0',
    status           ENUM('training','ready','deployed','archived') NOT NULL DEFAULT 'ready',
    trained_by       INT UNSIGNED NULL,
    trained_at       DATETIME     NULL,
    deployed_at      DATETIME     NULL,
    created_at       DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (trained_by) REFERENCES users(id) ON DELETE SET NULL,
    INDEX idx_algorithm (algorithm),
    INDEX idx_status    (status)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- ─── 13. ACTIVITY LOGS ──────────────────────────────────────
CREATE TABLE IF NOT EXISTS activity_logs (
    id            BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    user_id       INT UNSIGNED NULL,
    action        VARCHAR(200) NOT NULL,
    entity_type   VARCHAR(80)  NULL,
    entity_id     INT UNSIGNED NULL,
    old_values    JSON         NULL,
    new_values    JSON         NULL,
    ip_address    VARCHAR(45)  NULL,
    user_agent    VARCHAR(255) NULL,
    created_at    DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP,
    INDEX idx_user    (user_id),
    INDEX idx_entity  (entity_type, entity_id),
    INDEX idx_created (created_at)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- ─── 14. LOGIN HISTORY ──────────────────────────────────────
CREATE TABLE IF NOT EXISTS login_history (
    id             BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    user_id        INT UNSIGNED NULL,
    username       VARCHAR(100) NULL COMMENT 'Attempted username even if user not found',
    status         ENUM('success','failed','locked') NOT NULL DEFAULT 'success',
    ip_address     VARCHAR(45)  NULL,
    user_agent     VARCHAR(255) NULL,
    browser        VARCHAR(80)  NULL,
    os             VARCHAR(80)  NULL,
    device         ENUM('desktop','mobile','tablet','bot','unknown') DEFAULT 'unknown',
    failure_reason VARCHAR(120) NULL,
    created_at     DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP,
    INDEX idx_user    (user_id),
    INDEX idx_status  (status),
    INDEX idx_ip      (ip_address),
    INDEX idx_created (created_at)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- ─── 15. ROLE PERMISSIONS MATRIX ───────────────────────────
CREATE TABLE IF NOT EXISTS permissions (
    id         INT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    role       ENUM('super_admin','farm_admin','veterinarian','farm_worker','researcher') NOT NULL,
    module     VARCHAR(60)  NOT NULL,
    can_view   TINYINT(1)   NOT NULL DEFAULT 0,
    can_create TINYINT(1)   NOT NULL DEFAULT 0,
    can_edit   TINYINT(1)   NOT NULL DEFAULT 0,
    can_delete TINYINT(1)   NOT NULL DEFAULT 0,
    UNIQUE KEY uq_role_module (role, module)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- ─── 16. PRODUCTION RECORDS ─────────────────────────────────
CREATE TABLE IF NOT EXISTS production_records (
    id               INT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    livestock_id     INT UNSIGNED NOT NULL,
    recorded_by      INT UNSIGNED NOT NULL,
    record_date      DATE         NOT NULL,
    milk_yield_l     DECIMAL(8,3) NULL,
    egg_count        SMALLINT     NULL,
    wool_kg          DECIMAL(6,2) NULL,
    weight_gain_kg   DECIMAL(6,2) NULL,
    feed_consumed_kg DECIMAL(6,2) NULL,
    notes            TEXT         NULL,
    created_at       DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (livestock_id) REFERENCES livestock(id) ON DELETE CASCADE,
    FOREIGN KEY (recorded_by)  REFERENCES users(id)     ON DELETE RESTRICT,
    INDEX idx_livestock (livestock_id),
    INDEX idx_date      (record_date)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- ─── 17. WEATHER DATA ───────────────────────────────────────
CREATE TABLE IF NOT EXISTS weather_data (
    id                INT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    farm_id           INT UNSIGNED NOT NULL,
    recorded_at       DATETIME     NOT NULL,
    temp_c            DECIMAL(5,2) NULL,
    humidity_pct      DECIMAL(5,2) NULL,
    rainfall_mm       DECIMAL(6,2) NULL,
    wind_speed_kmh    DECIMAL(6,2) NULL,
    heat_index        DECIMAL(5,2) NULL,
    weather_condition VARCHAR(60)  NULL,
    FOREIGN KEY (farm_id) REFERENCES farms(id) ON DELETE CASCADE,
    INDEX idx_farm (farm_id),
    INDEX idx_date (recorded_at)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- ─── 18. API KEYS ───────────────────────────────────────────
CREATE TABLE IF NOT EXISTS api_keys (
    id           INT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    user_id      INT UNSIGNED NOT NULL,
    name         VARCHAR(100) NOT NULL,
    api_key      VARCHAR(64)  NOT NULL UNIQUE,
    permissions  VARCHAR(255) DEFAULT 'read_only',
    rate_limit   INT UNSIGNED DEFAULT 1000 COMMENT 'Requests per hour',
    is_active    TINYINT(1)   NOT NULL DEFAULT 1,
    last_used_at DATETIME     NULL,
    created_at   DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- ─── 19. SYSTEM SETTINGS ────────────────────────────────────
CREATE TABLE IF NOT EXISTS system_settings (
    setting_key   VARCHAR(100) PRIMARY KEY,
    setting_value TEXT         NULL,
    setting_group VARCHAR(50)  NOT NULL DEFAULT 'system',
    updated_at    DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- ─── 20. BREEDING RECORDS ───────────────────────────────────
CREATE TABLE IF NOT EXISTS breeding_records (
    id                     INT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    farm_id                INT UNSIGNED NOT NULL,
    dam_id                 INT UNSIGNED NOT NULL,
    sire_id                INT UNSIGNED NULL,
    mating_type            ENUM('natural','artificial_insemination') DEFAULT 'natural',
    mating_date            DATE         NOT NULL,
    gestation_days         SMALLINT UNSIGNED DEFAULT 283,
    expected_delivery_date DATE         NOT NULL,
    actual_delivery_date   DATE         NULL,
    pregnancy_check_date   DATE         NULL,
    status                 ENUM('pending','confirmed_pregnant','delivered','failed','aborted') DEFAULT 'pending',
    notes                  TEXT         NULL,
    vet_id                 INT UNSIGNED NULL,
    created_at             DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- ─── 21. BIRTH RECORDS ──────────────────────────────────────
CREATE TABLE IF NOT EXISTS birth_records (
    id                 INT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    breeding_record_id INT UNSIGNED NULL,
    dam_id             INT UNSIGNED NOT NULL,
    birth_date         DATE         NOT NULL,
    total_born         SMALLINT UNSIGNED DEFAULT 1,
    born_alive         SMALLINT UNSIGNED DEFAULT 1,
    stillborn          SMALLINT UNSIGNED DEFAULT 0,
    birth_type         ENUM('single','twin','triplet','litter') DEFAULT 'single',
    delivery_ease      ENUM('easy','assisted','dystocia','c_section') DEFAULT 'easy',
    vet_id             INT UNSIGNED NULL,
    notes              TEXT         NULL,
    created_at         DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- ─── 22. FEED TYPES ─────────────────────────────────────────
CREATE TABLE IF NOT EXISTS feed_types (
    id            INT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    farm_id       INT UNSIGNED NOT NULL,
    name          VARCHAR(120) NOT NULL,
    category      ENUM('roughage','concentrate','supplement','mineral','silage','hay','grain','mixed') NOT NULL DEFAULT 'concentrate',
    species       VARCHAR(120) NULL COMMENT 'Target species (CSV or All)',
    protein_pct   DECIMAL(5,2) NULL,
    energy_mj     DECIMAL(6,2) NULL COMMENT 'Metabolisable energy MJ/kg',
    unit          ENUM('kg','g','L','bag') NOT NULL DEFAULT 'kg',
    cost_per_unit DECIMAL(10,2) NOT NULL DEFAULT 0.00,
    notes         TEXT         NULL,
    is_active     TINYINT(1)   NOT NULL DEFAULT 1,
    created_at    DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- ─── 23. FEED SCHEDULES ─────────────────────────────────────
CREATE TABLE IF NOT EXISTS feed_schedules (
    id             INT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    farm_id        INT UNSIGNED NOT NULL,
    livestock_id   INT UNSIGNED NULL COMMENT 'NULL = applies to whole farm/species group',
    feed_type_id   INT UNSIGNED NOT NULL,
    species_target VARCHAR(60)  NULL,
    morning_kg     DECIMAL(8,3) NULL,
    midday_kg      DECIMAL(8,3) NULL,
    evening_kg     DECIMAL(8,3) NULL,
    daily_total_kg DECIMAL(8,3) NULL,
    frequency      VARCHAR(80)  NULL,
    valid_from     DATE         NOT NULL,
    valid_to       DATE         NULL,
    notes          TEXT         NULL,
    created_by     INT UNSIGNED NULL,
    created_at     DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- ─── 24. FEED CONSUMPTION ───────────────────────────────────
CREATE TABLE IF NOT EXISTS feed_consumption (
    id           INT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    livestock_id INT UNSIGNED NOT NULL,
    feed_type_id INT UNSIGNED NOT NULL,
    recorded_by  INT UNSIGNED NOT NULL,
    record_date  DATE         NOT NULL,
    quantity_kg  DECIMAL(8,3) NOT NULL,
    refused_kg   DECIMAL(8,3) DEFAULT 0.000,
    consumed_pct DECIMAL(5,2) NULL COMMENT 'Percentage actually consumed',
    meal_time    ENUM('morning','midday','evening','ad_libitum') NOT NULL DEFAULT 'morning',
    notes        TEXT         NULL,
    created_at   DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- ─── 25. WATER INTAKE ───────────────────────────────────────
CREATE TABLE IF NOT EXISTS water_intake (
    id           INT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    livestock_id INT UNSIGNED NOT NULL,
    recorded_by  INT UNSIGNED NOT NULL,
    record_date  DATE         NOT NULL,
    volume_l     DECIMAL(6,2) NOT NULL,
    source       VARCHAR(80)  NULL,
    quality      ENUM('excellent','good','fair','poor') DEFAULT 'good',
    notes        TEXT         NULL,
    created_at   DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- ─── 26. GROWTH RECORDS ─────────────────────────────────────
CREATE TABLE IF NOT EXISTS growth_records (
    id             INT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    livestock_id   INT UNSIGNED NOT NULL,
    recorded_by    INT UNSIGNED NOT NULL,
    record_date    DATE         NOT NULL,
    weight_kg      DECIMAL(8,2) NULL,
    height_cm      DECIMAL(6,2) NULL,
    body_condition TINYINT      NULL,
    notes          TEXT         NULL,
    created_at     DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- ─── 27. VET EXAMINATIONS ───────────────────────────────────
CREATE TABLE IF NOT EXISTS vet_examinations (
    id                  INT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    livestock_id        INT UNSIGNED NOT NULL,
    vet_id              INT UNSIGNED NOT NULL,
    exam_date           DATE         NOT NULL,
    body_temp_c         DECIMAL(5,2) NULL,
    heart_rate_bpm      SMALLINT     NULL,
    respiratory_rate    SMALLINT     NULL,
    mucous_membranes    VARCHAR(60)  NULL,
    lymph_nodes         VARCHAR(60)  NULL,
    rumen_motility      VARCHAR(60)  NULL,
    hydration_pct       DECIMAL(5,2) NULL,
    body_systems_notes  TEXT         NULL,
    primary_diagnosis   VARCHAR(255) NULL,
    clinical_findings   TEXT         NULL,
    recommendation      TEXT         NULL,
    created_at          DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- ─── 28. VET REFERRALS ──────────────────────────────────────
CREATE TABLE IF NOT EXISTS vet_referrals (
    id                 INT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    livestock_id       INT UNSIGNED NOT NULL,
    referring_vet_id   INT UNSIGNED NOT NULL,
    referral_facility  VARCHAR(120) NOT NULL,
    specialist_name    VARCHAR(100) NULL,
    reason             TEXT         NOT NULL,
    priority           ENUM('routine','urgent','emergency') DEFAULT 'routine',
    status             ENUM('pending','accepted','completed','cancelled') DEFAULT 'pending',
    notes              TEXT         NULL,
    outcome            TEXT         NULL,
    referral_date      DATE         NOT NULL,
    created_at         DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- ─── 29. LAB RESULTS ────────────────────────────────────────
CREATE TABLE IF NOT EXISTS lab_results (
    id           INT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    livestock_id INT UNSIGNED NOT NULL,
    vet_id       INT UNSIGNED NOT NULL,
    test_type    VARCHAR(80)  NOT NULL,
    test_name    VARCHAR(120) NOT NULL,
    sample_type  VARCHAR(60)  NULL,
    sample_date  DATE         NOT NULL,
    result_date  DATE         NULL,
    results_data JSON         NULL,
    interpretation TEXT       NULL,
    lab_name     VARCHAR(120) NULL,
    status       ENUM('pending','in_progress','completed','cancelled') DEFAULT 'completed',
    created_at   DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
