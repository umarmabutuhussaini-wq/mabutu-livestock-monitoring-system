-- ============================================================
-- Seed Data — Smart Livestock Monitoring System
-- Realistic data for cattle, pigs, poultry, goats
-- ============================================================

USE livestock_monitoring;

-- ─── PERMISSIONS ─────────────────────────────────────────────
INSERT INTO permissions (role, module, can_view, can_create, can_edit, can_delete) VALUES
('super_admin','livestock',1,1,1,1),('super_admin','farms',1,1,1,1),
('super_admin','health',1,1,1,1),('super_admin','ml',1,1,1,1),
('super_admin','risk',1,1,1,1),('super_admin','disease',1,1,1,1),
('super_admin','vaccination',1,1,1,1),('super_admin','treatment',1,1,1,1),
('super_admin','alerts',1,1,1,1),('super_admin','reports',1,1,1,1),
('super_admin','analytics',1,1,1,1),('super_admin','settings',1,1,1,1),
('super_admin','users',1,1,1,1),
('farm_admin','livestock',1,1,1,0),('farm_admin','farms',1,1,1,0),
('farm_admin','health',1,1,1,0),('farm_admin','ml',1,0,0,0),
('farm_admin','risk',1,1,0,0),('farm_admin','vaccination',1,1,1,0),
('farm_admin','treatment',1,1,1,0),('farm_admin','alerts',1,1,0,0),
('farm_admin','reports',1,1,0,0),('farm_admin','analytics',1,0,0,0),
('farm_admin','users',1,1,1,0),
('veterinarian','livestock',1,0,1,0),('veterinarian','health',1,1,1,0),
('veterinarian','ml',1,0,0,0),('veterinarian','risk',1,1,0,0),
('veterinarian','disease',1,1,1,0),('veterinarian','vaccination',1,1,1,0),
('veterinarian','treatment',1,1,1,0),('veterinarian','alerts',1,0,0,0),
('veterinarian','reports',1,1,0,0),('veterinarian','analytics',1,0,0,0),
('farm_worker','livestock',1,0,0,0),('farm_worker','health',1,1,0,0),
('farm_worker','alerts',1,0,0,0),('farm_worker','vaccination',1,0,0,0),
('researcher','livestock',1,0,0,0),('researcher','health',1,0,0,0),
('researcher','ml',1,1,1,0),('researcher','risk',1,0,0,0),
('researcher','disease',1,0,0,0),('researcher','reports',1,1,0,0),
('researcher','analytics',1,0,0,0);

-- ─── USERS (Development / Testing Personas — Not Real Credentials) ────────
INSERT INTO users (id, farm_id, full_name, username, email, password_hash, role, phone, department, employee_id, is_active, is_approved) VALUES
(1, NULL, 'Admin User',             'admin',          'admin@farm.test',                 '$2y$12$92IXUNpkjO0rOQ5byMi.Ye4oKoEa3Ro9llC/.og/at2.uheWG/igi', 'super_admin',  '+1-555-010-0001', 'Administration',         'EMP-001', 1, 1),
(2, 1,    'Farm Admin',             'farm_admin',     'farmadmin@farm.test',             '$2y$12$92IXUNpkjO0rOQ5byMi.Ye4oKoEa3Ro9llC/.og/at2.uheWG/igi', 'farm_admin',   '+1-555-010-0002', 'Farm Operations',        'EMP-002', 1, 1),
(3, 1,    'Veterinarian User',      'dr_vet',         'vet@clinic.test',                 '$2y$12$92IXUNpkjO0rOQ5byMi.Ye4oKoEa3Ro9llC/.og/at2.uheWG/igi', 'veterinarian', '+1-555-010-0003', 'Veterinary',             'EMP-003', 1, 1),
(4, 1,    'Farm Worker',            'farm_worker',    'worker@farm.test',                '$2y$12$92IXUNpkjO0rOQ5byMi.Ye4oKoEa3Ro9llC/.og/at2.uheWG/igi', 'farm_worker',  '+1-555-010-0004', 'Farm Operations',        'EMP-004', 1, 1),
(5, 2,    'Research User',          'researcher',     'researcher@institute.test',       '$2y$12$92IXUNpkjO0rOQ5byMi.Ye4oKoEa3Ro9llC/.og/at2.uheWG/igi', 'researcher',   '+1-555-010-0005', 'Research & Development', 'EMP-005', 1, 1),
(6, 2,    'Secondary Admin',        'farm_admin2',    'admin2@farm.test',                '$2y$12$92IXUNpkjO0rOQ5byMi.Ye4oKoEa3Ro9llC/.og/at2.uheWG/igi', 'farm_admin',   '+1-555-010-0006', 'Farm Operations',        'EMP-006', 1, 1),
(7, 3,    'Associate Veterinarian', 'dr_vet2',        'vet2@clinic.test',                '$2y$12$92IXUNpkjO0rOQ5byMi.Ye4oKoEa3Ro9llC/.og/at2.uheWG/igi', 'veterinarian', '+1-555-010-0007', 'Veterinary',             'EMP-007', 1, 1),
(8, 3,    'Livestock Assistant',    'worker2',        'worker2@farm.test',               '$2y$12$92IXUNpkjO0rOQ5byMi.Ye4oKoEa3Ro9llC/.og/at2.uheWG/igi', 'farm_worker',  '+1-555-010-0008', 'Farm Operations',        'EMP-008', 1, 1);


-- ─── FARMS ───────────────────────────────────────────────────
INSERT INTO farms (id, owner_id, farm_name, farm_code, address, gps_lat, gps_lng, farm_size_ha, farm_type, contact_phone, contact_email, license_no, established) VALUES
(1, 2, 'Green Valley Experimental Farm', 'GVF-001', 'Research Farm Station 1, Zone A', 6.8951, 3.7238, 250.50, 'mixed', '+1-555-010-0101', 'contact@greenvalley.test', 'EXP/2019/GVF001', '2019-03-15'),
(2, 6, 'Sunrise Research Ranch',         'SCR-002', 'Research Ranch Station 2, Zone B', 13.0059, 5.2476, 520.00, 'cattle', '+1-555-010-0102', 'contact@sunriseranch.test', 'EXP/2015/SCR002', '2015-07-20'),
(3, 8, 'Horizon Agricultural Station',   'HAS-003', 'Agricultural Research Station 3, Zone C', 6.2088, 6.7368, 85.75, 'mixed', '+1-555-010-0103', 'contact@horizonstation.test', 'EXP/2020/HAS003', '2020-01-10');

-- Update farm_id for admin users
UPDATE users SET farm_id = 1 WHERE id = 2;
UPDATE users SET farm_id = 1 WHERE id = 3;
UPDATE users SET farm_id = 1 WHERE id = 4;
UPDATE users SET farm_id = 2 WHERE id = 5;
UPDATE users SET farm_id = 2 WHERE id = 6;
UPDATE users SET farm_id = 3 WHERE id = 7;
UPDATE users SET farm_id = 3 WHERE id = 8;

-- ─── LIVESTOCK — CATTLE ──────────────────────────────────────
INSERT INTO livestock (id, farm_id, owner_id, animal_id, rfid_number, name, species, breed, sex, date_of_birth, weight_kg, height_cm, body_color, health_status, risk_level, risk_score, pregnancy_status) VALUES
(1, 1, 2, 'CTL-2021-001', 'RFID-001-A', 'Bella',   'cattle', 'Sokoto Gudali',     'female', '2021-03-10', 380.5, 142.0, 'Brown-White',  'healthy',    'low',      12.3, 'pregnant'),
(2, 1, 2, 'CTL-2021-002', 'RFID-002-A', 'Thunder', 'cattle', 'Bunaji',            'male',   '2020-07-15', 520.0, 155.0, 'White',        'healthy',    'low',      8.7,  'not_pregnant'),
(3, 1, 2, 'CTL-2022-003', 'RFID-003-A', 'Rose',    'cattle', 'N\'Dama',           'female', '2022-01-20', 290.0, 128.0, 'Red-Brown',    'sick',       'high',     72.1, 'not_pregnant'),
(4, 2, 6, 'CTL-2020-004', 'RFID-004-B', 'Hercules','cattle', 'Kuri',              'male',   '2020-11-05', 610.0, 162.0, 'Black',        'healthy',    'low',      5.2,  'not_pregnant'),
(5, 2, 6, 'CTL-2021-005', 'RFID-005-B', 'Daisy',   'cattle', 'Sokoto Gudali',     'female', '2021-06-18', 365.0, 138.0, 'Spotted',      'recovering', 'medium',   38.5, 'lactating'),
(6, 2, 6, 'CTL-2019-006', 'RFID-006-B', 'Storm',   'cattle', 'Bunaji',            'male',   '2019-09-22', 580.0, 158.0, 'White-Grey',   'healthy',    'low',      14.8, 'not_pregnant'),
(7, 2, 6, 'CTL-2022-007', 'RFID-007-B', 'Lily',    'cattle', 'Zebu',              'female', '2022-04-12', 255.0, 122.0, 'Light Brown',  'sick',       'critical', 91.4, 'not_pregnant'),
(8, 1, 2, 'CTL-2020-008', 'RFID-008-A', 'Goliath', 'cattle', 'Kuri',              'male',   '2020-02-28', 595.0, 160.0, 'Dark Brown',   'healthy',    'low',      9.1,  'not_pregnant');

-- ─── LIVESTOCK — PIGS ────────────────────────────────────────
INSERT INTO livestock (id, farm_id, owner_id, animal_id, rfid_number, name, species, breed, sex, date_of_birth, weight_kg, height_cm, body_color, health_status, risk_level, risk_score, pregnancy_status) VALUES
(9,  1, 2, 'PIG-2022-001', 'RFID-101-A', 'Pinky',   'pig', 'Large White',  'female', '2022-05-03', 95.0,  72.0, 'Pink',         'healthy',    'low',    11.2, 'pregnant'),
(10, 1, 2, 'PIG-2022-002', 'RFID-102-A', 'Brute',   'pig', 'Landrace',     'male',   '2022-03-14', 120.0, 78.0, 'White',        'healthy',    'low',    7.6,  'not_pregnant'),
(11, 1, 2, 'PIG-2023-003', 'RFID-103-A', 'Sweetie', 'pig', 'Duroc',        'female', '2023-01-25', 68.0,  65.0, 'Reddish-Brown','sick',       'high',   68.9, 'not_pregnant'),
(12, 3, 8, 'PIG-2022-004', 'RFID-104-C', 'Boss',    'pig', 'Large White',  'male',   '2022-07-09', 110.0, 76.0, 'Pink-White',   'healthy',    'low',    6.4,  'not_pregnant'),
(13, 3, 8, 'PIG-2023-005', 'RFID-105-C', 'Mama',    'pig', 'Landrace',     'female', '2021-11-30', 130.0, 80.0, 'White',        'recovering', 'medium', 41.2, 'lactating');

-- ─── LIVESTOCK — POULTRY ─────────────────────────────────────
INSERT INTO livestock (id, farm_id, owner_id, animal_id, rfid_number, name, species, breed, sex, date_of_birth, weight_kg, height_cm, body_color, health_status, risk_level, risk_score) VALUES
(14, 3, 8, 'PLT-2023-001', 'RFID-201-C', 'Hen-01',  'poultry', 'ISA Brown',        'female', '2023-02-10', 1.85, 28.0, 'Brown',        'healthy',    'low',    9.3),
(15, 3, 8, 'PLT-2023-002', 'RFID-202-C', 'Hen-02',  'poultry', 'ISA Brown',        'female', '2023-02-10', 1.72, 27.0, 'Brown',        'sick',       'high',   74.8),
(16, 3, 8, 'PLT-2023-003', 'RFID-203-C', 'Rooster', 'poultry', 'Rhode Island Red', 'male',   '2022-12-15', 3.10, 35.0, 'Dark Red',     'healthy',    'low',    5.1),
(17, 1, 2, 'PLT-2022-004', 'RFID-204-A', 'Broiler1','poultry', 'Cobb 500',         'male',   '2024-01-05', 2.20, 30.0, 'White',        'healthy',    'low',    8.9),
(18, 1, 2, 'PLT-2023-005', 'RFID-205-A', 'Layer-01','poultry', 'Lohmann Brown',    'female', '2023-08-20', 1.95, 29.0, 'Brown-White',  'healthy',    'medium', 32.7);

-- ─── LIVESTOCK — GOATS ───────────────────────────────────────
INSERT INTO livestock (id, farm_id, owner_id, animal_id, rfid_number, name, species, breed, sex, date_of_birth, weight_kg, height_cm, body_color, health_status, risk_level, risk_score, pregnancy_status) VALUES
(19, 3, 8, 'GT-2023-001', 'RFID-301-C', 'Nanny',   'goat', 'West African Dwarf', 'female', '2023-01-18', 22.5, 58.0, 'Black-White',  'healthy',    'low',    10.5, 'pregnant'),
(20, 3, 8, 'GT-2022-002', 'RFID-302-C', 'Billy',   'goat', 'Red Sokoto',         'male',   '2022-09-05', 35.0, 68.0, 'Reddish',      'healthy',    'low',    7.8,  'not_pregnant'),
(21, 1, 2, 'GT-2023-003', 'RFID-303-A', 'Spotty',  'goat', 'Saanen',             'female', '2023-03-22', 28.0, 62.0, 'White',        'sick',       'medium', 45.3, 'lactating'),
(22, 1, 2, 'GT-2022-004', 'RFID-304-A', 'Jumbo',   'goat', 'Boer',               'male',   '2022-06-14', 48.0, 75.0, 'White-Brown',  'healthy',    'low',    6.2,  'not_pregnant'),
(23, 2, 6, 'GT-2021-005', 'RFID-305-B', 'Flora',   'goat', 'West African Dwarf', 'female', '2021-12-01', 19.0, 54.0, 'Brown',        'recovering', 'high',   65.8, 'not_pregnant');

-- ─── DISEASES ─────────────────────────────────────────────────
INSERT INTO diseases (id, name, code, species_affected, category, description, symptoms, treatment, prevention, is_zoonotic, is_notifiable) VALUES
(1, 'Foot-and-Mouth Disease', 'FMD', 'cattle,pig,goat,sheep', 'viral',
 'Highly contagious viral disease affecting cloven-hoofed animals.',
 'Fever, vesicles on tongue/feet, lameness, excessive salivation, loss of appetite, reduced milk production',
 'Supportive therapy, wound cleaning, antibiotics for secondary infections',
 'Vaccination, strict biosecurity, movement controls',
 0, 1),
(2, 'Mastitis', 'MAST', 'cattle,goat,sheep', 'bacterial',
 'Inflammation of the mammary gland, primarily in dairy animals.',
 'Swollen udder, abnormal milk, pain, fever, reduced production, hard quarters',
 'Intramammary antibiotics, anti-inflammatory drugs, supportive care',
 'Regular milking hygiene, pre/post-dip teat disinfection, dry cow therapy',
 0, 0),
(3, 'Lumpy Skin Disease', 'LSD', 'cattle', 'viral',
 'Infectious viral disease of cattle causing skin nodules.',
 'Nodular skin lesions (2-5cm), fever, nasal discharge, lacrimation, lameness',
 'Supportive care, anti-inflammatory drugs, antibiotics for secondary infections',
 'Vaccination, vector control, movement restrictions',
 0, 1),
(4, 'Tick-Borne Diseases', 'TBD', 'cattle,goat,sheep', 'parasitic',
 'Group of diseases transmitted by ticks including East Coast Fever, Anaplasmosis.',
 'Fever, anemia, jaundice, weakness, nasal discharge, respiratory distress',
 'Specific antiparasitics (imidocarb, tetracyclines), supportive care',
 'Regular acaricide dipping, pasture management, tick control',
 1, 0),
(5, 'Respiratory Infection', 'RI', 'cattle,pig,poultry,goat,sheep', 'bacterial',
 'Bacterial or viral respiratory disease complex.',
 'Coughing, nasal discharge, dyspnea, fever, reduced appetite, lethargy',
 'Antibiotics, bronchodilators, anti-inflammatory, supportive care',
 'Vaccination, good ventilation, stress reduction, biosecurity',
 0, 0),
(6, 'Newcastle Disease', 'ND', 'poultry', 'viral',
 'Highly contagious viral disease of poultry with high mortality.',
 'Twisted neck, loss of coordination, respiratory distress, greenish diarrhea, drop in egg production',
 'No specific treatment; supportive care; culling infected flocks',
 'Vaccination (La Sota, Clone 30), biosecurity, disinfection',
 1, 1),
(7, 'African Swine Fever', 'ASF', 'pig', 'viral',
 'Severe hemorrhagic fever with high mortality in pigs.',
 'High fever, hemorrhages, cyanosis, vomiting, diarrhea, sudden death',
 'No approved vaccine or treatment; immediate culling and quarantine',
 'Strict biosecurity, no feeding of swill, movement controls',
 0, 1),
(8, 'Ketosis / Milk Fever', 'KET', 'cattle,goat', 'metabolic',
 'Metabolic disorder due to energy deficit in high-producing animals.',
 'Reduced milk yield, loss of appetite, ketone smell in breath, dull appearance, staggering',
 'Glucose IV infusion, propylene glycol oral drenching, B-vitamins',
 'Proper nutrition and energy balance during transition period',
 0, 0),
(9, 'Heat Stress', 'HS', 'cattle,pig,poultry,goat,sheep', 'other',
 'Physiological distress due to high environmental temperatures.',
 'Elevated body temperature, panting, reduced feed intake, increased water consumption, reduced production',
 'Provide shade, cooling systems, electrolytes, reduce stocking density',
 'Shade provision, cooling systems, water availability, dietary adjustments',
 0, 0),
(10, 'Parasitic Infection (Helminthiasis)', 'HLM', 'cattle,pig,goat,sheep', 'parasitic',
 'Internal parasite infections causing production losses.',
 'Weight loss, anemia, bottle jaw, diarrhea, poor coat condition, weakness',
 'Anthelmintics (ivermectin, albendazole, levamisole), strategic deworming',
 'Rotational grazing, strategic deworming, pasture hygiene, FAMACHA scoring',
 0, 0);

-- ─── HEALTH RECORDS ──────────────────────────────────────────
INSERT INTO health_records (livestock_id, recorded_by, record_date, body_temp_c, heart_rate_bpm, respiratory_rate, weight_kg, body_condition, appetite, water_intake_l, feed_intake_kg, milk_production_l, movement_score, stress_level, symptoms, clinical_notes, is_abnormal) VALUES
-- Bella (CTL-001) - Healthy pregnant cow
(1, 4, CURDATE(), 38.6, 68, 22, 382.0, 4, 'good', 45.0, 12.5, 15.2, 4, 'none', NULL, 'Normal pregnancy check, fetus active, 7 months pregnant', 0),
(1, 4, DATE_SUB(CURDATE(),INTERVAL 7 DAY), 38.4, 70, 20, 378.5, 4, 'excellent', 44.0, 13.0, 16.0, 5, 'none', NULL, 'Routine check - all good', 0),
-- Rose (CTL-003) - Sick cow, high risk
(3, 3, CURDATE(), 40.2, 88, 36, 285.0, 2, 'poor', 15.0, 4.5, 2.1, 1, 'severe', 'Fever, nasal discharge, lameness in left front limb, vesicular lesions observed on tongue and interdigital space', 'Suspected FMD. Isolated from herd. Culture samples sent to lab. Started on supportive therapy.', 1),
(3, 3, DATE_SUB(CURDATE(),INTERVAL 3 DAY), 40.8, 95, 42, 287.5, 2, 'poor', 12.0, 3.0, 1.5, 1, 'severe', 'High fever, severe lameness, not eating', 'Condition worsening. IV fluids started. FMD confirmed.', 1),
-- Daisy (CTL-005) - Recovering
(5, 3, CURDATE(), 38.9, 74, 24, 367.0, 3, 'fair', 35.0, 9.5, 10.5, 3, 'low', 'Slight coughing', 'Recovering from mastitis. Udder improving, milk returning to normal.', 0),
-- Lily (CTL-007) - Critical
(7, 7, CURDATE(), 41.5, 102, 48, 250.0, 1, 'none', 5.0, 0.5, 0.0, 1, 'severe', 'Extremely high fever, not drinking, not eating, skin nodules, severe lameness, nasal discharge, difficulty breathing', 'CRITICAL: Suspected LSD + secondary respiratory infection. Emergency treatment initiated. Owner notified.', 1),
-- Sweetie (PIG-003) - Sick pig
(11, 3, CURDATE(), 40.5, 92, 38, 66.0, 2, 'poor', 4.0, 1.0, NULL, 2, 'high', 'Diarrhea, vomiting, lethargy, bluish skin discoloration on ears', 'Suspected ASF exposure. Isolated. Lab tests ordered. Report filed to veterinary authority.', 1),
-- Hen-02 (PLT-002) - Sick poultry
(15, 8, CURDATE(), 42.1, 320, 45, 1.65, 1, 'none', 0.1, 0.05, NULL, 1, 'severe', 'Twisted neck, respiratory distress, greenish diarrhea, completely off feed', 'Newcastle Disease suspected. All birds in same pen under observation. Vaccination status reviewed.', 1),
-- Nanny (GT-001) - Healthy pregnant goat
(19, 8, CURDATE(), 38.8, 85, 26, 23.0, 4, 'good', 4.5, 1.8, 1.2, 4, 'none', NULL, 'Routine check. Pregnancy progressing well. 2 months to due date.', 0),
-- Spotty (GT-003) - Sick goat
(21, 3, CURDATE(), 39.8, 95, 32, 27.5, 2, 'fair', 2.5, 0.8, 0.5, 2, 'moderate', 'Reduced milk production, swollen right rear quarter, abnormal milk - watery with clots', 'Mastitis in right rear quarter. Culture pending. Started on intramammary antibiotics.', 1),
-- Flora (GT-005) - High risk recovering
(23, 3, CURDATE(), 40.1, 90, 30, 18.5, 2, 'poor', 2.0, 0.5, NULL, 2, 'high', 'Pale mucous membranes, bottle jaw, weight loss, soft diarrhea', 'Severe helminthiasis. Ivermectin administered. B-vitamin supplement started.', 1);

-- ─── RISK ASSESSMENTS ────────────────────────────────────────
INSERT INTO risk_assessments (livestock_id, assessed_by, risk_level, risk_score, risk_percentage, contributing_factors, explanation, recommended_action) VALUES
(1,  'Random Forest v2.1', 'low',      12.3, 12.3, '{"temp_score":2,"heart_rate_score":1,"appetite_score":0,"movement_score":1}', 'Animal is healthy. Vital signs within normal range. Pregnancy progressing normally.', 'Continue routine monitoring. Next health check in 7 days.'),
(3,  'Random Forest v2.1', 'high',     72.1, 72.1, '{"temp_score":8,"heart_rate_score":7,"respiratory_score":9,"appetite_score":10,"movement_score":9,"symptoms_score":9}', 'High fever (40.2°C), rapid heart rate, severe respiratory distress, complete appetite loss, and suspicious lesions strongly indicate active disease.', 'URGENT: Continue isolation. Confirm FMD diagnosis. Contact state veterinary authority. Start full herd monitoring.'),
(5,  'Random Forest v2.1', 'medium',   38.5, 38.5, '{"temp_score":3,"milk_score":5,"movement_score":3}', 'Slight temperature elevation. Milk production below baseline. Movement score reduced. Under recovery from mastitis.', 'Continue antibiotic treatment. Monitor udder health daily. Recheck in 3 days.'),
(7,  'Random Forest v2.1', 'critical', 91.4, 91.4, '{"temp_score":10,"heart_rate_score":10,"respiratory_score":10,"appetite_score":10,"movement_score":10,"symptoms_score":10}', 'CRITICAL: Fever at 41.5°C, extreme tachycardia, severe respiratory distress, complete anorexia. Multiple disease indicators present. Emergency intervention required.', 'EMERGENCY: Isolate immediately. Full supportive care. Emergency veterinary consult. Report to authorities if notifiable disease confirmed.'),
(11, 'Random Forest v2.1', 'high',     68.9, 68.9, '{"temp_score":8,"digestive_score":9,"skin_score":7,"appetite_score":8}', 'Elevated temperature with GI symptoms and skin discoloration raise serious concern for viral hemorrhagic disease.', 'URGENT: Keep isolated. Await lab results. Prepare for culling protocol if ASF confirmed.'),
(15, 'Random Forest v2.1', 'high',     74.8, 74.8, '{"neurological_score":9,"respiratory_score":9,"appetite_score":10,"mortality_risk":8}', 'Neurological signs plus severe respiratory distress with high fever in poultry strongly indicates Newcastle Disease or similar viral infection.', 'Immediate isolation of affected birds. Evaluate all flock. Contact poultry veterinarian urgently. Vaccination status audit.'),
(19, 'Random Forest v2.1', 'low',      10.5, 10.5, '{"temp_score":1,"heart_rate_score":1,"appetite_score":0,"movement_score":0}', 'All vital signs normal. Pregnancy progressing well. No concerning symptoms.', 'Routine monitoring. Schedule prenatal check in 2 weeks.'),
(21, 'Random Forest v2.1', 'medium',   45.3, 45.3, '{"milk_score":6,"udder_score":7,"temp_score":4}', 'Mastitis confirmed in one quarter. Temperature slightly elevated. Appetite maintained.', 'Continue mastitis treatment. Monitor other quarters. Recheck milk culture results.'),
(23, 'Random Forest v2.1', 'high',     65.8, 65.8, '{"anemia_score":9,"weight_loss_score":8,"appetite_score":7,"fecal_score":7}', 'Severe anemia with bottle jaw and significant weight loss indicates heavy parasitic burden.', 'Administer anthelmintics immediately. Nutritional support. Isolate to prevent pasture contamination.');

-- ─── VACCINATIONS ─────────────────────────────────────────────
INSERT INTO vaccinations (livestock_id, administered_by, vaccine_name, disease_target, date_given, next_due_date, status, dose_ml, route) VALUES
(1,  3, 'Multivax FMD Type O+A+SAT', 'Foot-and-Mouth Disease', '2024-10-15', '2025-04-15', 'completed', 5.0, 'subcutaneous'),
(1,  3, 'LSD Vaccine (Neethling strain)', 'Lumpy Skin Disease', '2024-09-01', '2025-09-01', 'completed', 1.0, 'subcutaneous'),
(2,  3, 'Multivax FMD Type O+A+SAT', 'Foot-and-Mouth Disease', '2024-10-15', '2025-04-15', 'completed', 5.0, 'subcutaneous'),
(4,  7, 'HS Vaccine (Pasteurella multocida)', 'Haemorrhagic Septicaemia', '2024-11-20', '2025-11-20', 'completed', 2.0, 'intramuscular'),
(6,  7, 'Anthrax Spore Vaccine', 'Anthrax', '2024-08-10', '2025-08-10', 'completed', 1.0, 'subcutaneous'),
(9,  3, 'PRRS Vaccine', 'PRRS Virus', '2024-12-01', '2025-06-01', 'completed', 2.0, 'intramuscular'),
(10, 3, 'FMD Pig Vaccine', 'Foot-and-Mouth Disease', '2024-10-20', '2025-04-20', 'completed', 3.0, 'intramuscular'),
(14, 7, 'Newcastle Disease Vaccine (La Sota)', 'Newcastle Disease', '2024-11-15', DATE_ADD(CURDATE(), INTERVAL 7 DAY), 'completed', 0.03, 'intranasal'),
(15, 7, 'Newcastle Disease Vaccine (La Sota)', 'Newcastle Disease', '2024-08-01', DATE_SUB(CURDATE(), INTERVAL 30 DAY), 'overdue', 0.03, 'intranasal'),
(16, 7, 'Marek''s Disease Vaccine', 'Marek''s Disease', '2024-12-20', DATE_ADD(CURDATE(), INTERVAL 14 DAY), 'completed', 0.2, 'subcutaneous'),
(19, 7, 'PPR Vaccine (Homeopathic)', 'Peste des Petits Ruminants', '2024-09-15', '2025-09-15', 'completed', 1.0, 'subcutaneous'),
(20, 7, 'FMD Goat Vaccine', 'Foot-and-Mouth Disease', '2024-10-01', '2025-04-01', 'completed', 2.0, 'subcutaneous'),
(22, 3, 'Brucellosis Vaccine (Rev 1)', 'Brucellosis', '2024-07-25', '2025-07-25', 'completed', 1.0, 'subcutaneous');

-- ─── TREATMENTS ──────────────────────────────────────────────
INSERT INTO treatments (livestock_id, vet_id, diagnosis, medication, dosage, route, frequency, duration_days, start_date, end_date, status, recovery_score, vet_notes) VALUES
(3,  3, 'Suspected Foot-and-Mouth Disease with secondary bacterial infection',
 'Oxytetracycline 20% + Flunixin Meglumine + Zinc Sulphate Spray', '5mg/kg BW IM + 2.2mg/kg BW IV', 'intramuscular', 'Once daily', 7,
 CURDATE(), DATE_ADD(CURDATE(), INTERVAL 7 DAY), 'active', 20, 'Animal isolated. Full supportive care. Disinfecting lesions daily. FMD PCR test pending.'),
(5,  3, 'Mastitis — Streptococcus agalactiae (culture confirmed)',
 'Intramammary Cefapirin Benzathine + Systemic Gentamicin', 'Intramammary: 1 tube/affected quarter. Gentamicin 3mg/kg IV', 'intramuscular', 'Twice daily', 5,
 DATE_SUB(CURDATE(), INTERVAL 4 DAY), CURDATE(), 'active', 65, 'Culture positive Strep agalactiae. Good response to treatment. Milk improving. CMT score reducing.'),
(7,  7, 'Lumpy Skin Disease with severe secondary respiratory infection',
 'Florfenicol 30% + Ketoprofen + Dexamethasone', '20mg/kg BW SC + 3mg/kg BW + 0.06mg/kg BW IV', 'subcutaneous', 'Once daily', 10,
 CURDATE(), DATE_ADD(CURDATE(), INTERVAL 10 DAY), 'active', 5, 'CRITICAL animal. Emergency treatment initiated. Owner on notice. State vet notified.'),
(11, 3, 'Suspected African Swine Fever (pending confirmation)',
 'Supportive: IV fluids + electrolytes + multivitamins', 'IV fluids 10ml/kg/hr + Vitamin C 10mg/kg', 'intravenous', 'Continuous IV', 3,
 CURDATE(), DATE_ADD(CURDATE(), INTERVAL 3 DAY), 'active', 10, 'Awaiting ASF test. If confirmed, culling protocol will be activated per national policy.'),
(21, 3, 'Mastitis — Staphylococcus aureus (suspected)',
 'Intramammary Cloxacillin + Systemic Ampicillin', '1 tube affected quarter + 10mg/kg IV twice daily', 'intramuscular', 'Twice daily', 5,
 CURDATE(), DATE_ADD(CURDATE(), INTERVAL 5 DAY), 'active', 30, 'Early stage mastitis. Good chance of recovery. Monitor closely.'),
(23, 3, 'Severe Helminthiasis (Haemonchus contortus + Bunostomum spp.)',
 'Ivermectin 1% + Albendazole + Iron Dextran', 'Ivermectin 0.2mg/kg SC + Albendazole 7.5mg/kg oral + Iron 200mg IM', 'subcutaneous', 'Single dose then review', 14,
 DATE_SUB(CURDATE(), INTERVAL 2 DAY), DATE_ADD(CURDATE(), INTERVAL 12 DAY), 'active', 35, 'Heavy worm burden. FAMACHA score 5. Nutritional support critical. Liver fluke also suspected.');

-- ─── ALERTS ──────────────────────────────────────────────────
INSERT INTO alerts (livestock_id, farm_id, created_by, alert_type, severity, title, message) VALUES
(7,  2, 1, 'emergency',          'critical', '🚨 CRITICAL: Emergency Case — Lily (CTL-007)', 'Animal Lily at Sunrise Cattle Ranch is in critical condition with risk score 91.4. Immediate veterinary intervention required. Suspected Lumpy Skin Disease.'),
(3,  1, 1, 'disease',            'danger',   '⚠️ Disease Alert — FMD Suspected in Rose (CTL-003)', 'Foot-and-Mouth Disease suspected in Rose at Green Valley Farm. Animal isolated. Herd at risk. State veterinary authority notification pending.'),
(11, 1, 1, 'high_risk',          'danger',   '🔴 High Risk: Sweetie (PIG-003) — ASF Suspected', 'Pig Sweetie shows symptoms consistent with African Swine Fever. Immediate isolation in place. Lab results pending. All farm movement suspended.'),
(15, 3, 7, 'disease',            'danger',   '⚠️ Newcastle Disease Alert — Hen-02 (PLT-002)', 'Newcastle Disease suspected in Hen-02 at Hope Poultry Farm. All birds in affected pen under observation. Vaccination audit in progress.'),
(15, 3, 1, 'vaccination_due',    'warning',  '💉 Overdue Vaccination — Hen-02 (PLT-002)', 'Newcastle Disease vaccination for Hen-02 is 30 days overdue. Schedule immediately.'),
(14, 3, 1, 'vaccination_due',    'info',     '📅 Vaccination Due in 7 Days — Hen-01 (PLT-001)', 'Newcastle Disease vaccination for Hen-01 is due in 7 days. Please schedule with veterinarian.'),
(1,  1, 1, 'health',             'info',     '🐄 Pregnancy Alert — Bella (CTL-001)', 'Bella is 7 months pregnant. Expected calving in approximately 2 months. Ensure proper nutrition and prenatal care.'),
(23, 2, 3, 'high_risk',          'danger',   '🔴 High Risk: Flora (GT-005) — Severe Helminthiasis', 'Goat Flora at Sunrise Ranch has critical parasitic burden. FAMACHA score 5. Treatment started. Close monitoring required.');

-- ─── ML MODELS ───────────────────────────────────────────────
INSERT INTO ml_models (model_name, algorithm, target, species_scope, accuracy, precision_score, recall_score, f1_score, auc_roc, training_samples, test_samples, version, status, trained_at, deployed_at) VALUES
('Risk Stratification RF v2.1', 'random_forest', 'risk_level', NULL, 0.9342, 0.9218, 0.9187, 0.9202, 0.9756, 3200, 800, '2.1.0', 'deployed', DATE_SUB(NOW(), INTERVAL 30 DAY), DATE_SUB(NOW(), INTERVAL 25 DAY)),
('Disease Prediction RF v1.8', 'random_forest', 'disease', NULL, 0.8876, 0.8654, 0.8721, 0.8687, 0.9421, 2800, 700, '1.8.0', 'deployed', DATE_SUB(NOW(), INTERVAL 45 DAY), DATE_SUB(NOW(), INTERVAL 40 DAY)),
('Risk Gradient Boost v1.5', 'gradient_boosting', 'risk_level', 'cattle', 0.9511, 0.9387, 0.9298, 0.9342, 0.9812, 1800, 450, '1.5.0', 'deployed', DATE_SUB(NOW(), INTERVAL 60 DAY), DATE_SUB(NOW(), INTERVAL 55 DAY)),
('Risk SVM v1.2', 'svm', 'risk_level', NULL, 0.8734, 0.8612, 0.8589, 0.8600, 0.9234, 3200, 800, '1.2.0', 'archived', DATE_SUB(NOW(), INTERVAL 90 DAY), NULL),
('Decision Tree v1.0', 'decision_tree', 'risk_level', NULL, 0.8123, 0.7987, 0.8034, 0.8010, 0.8756, 3200, 800, '1.0.0', 'archived', DATE_SUB(NOW(), INTERVAL 120 DAY), NULL),
('Logistic Regression v1.3', 'logistic_regression', 'health_status', NULL, 0.8456, 0.8312, 0.8278, 0.8295, 0.9012, 3000, 750, '1.3.0', 'ready', DATE_SUB(NOW(), INTERVAL 15 DAY), NULL);

-- ─── WEATHER DATA ────────────────────────────────────────────
INSERT INTO weather_data (farm_id, recorded_at, temp_c, humidity_pct, rainfall_mm, wind_speed_kmh, heat_index, weather_condition) VALUES
(1, NOW(), 33.5, 78.0, 0.0, 12.0, 41.2, 'Partly Cloudy'),
(1, DATE_SUB(NOW(), INTERVAL 1 DAY), 31.2, 82.0, 5.5, 8.0, 38.7, 'Rainy'),
(1, DATE_SUB(NOW(), INTERVAL 2 DAY), 35.0, 65.0, 0.0, 15.0, 43.5, 'Sunny'),
(2, NOW(), 38.2, 42.0, 0.0, 20.0, 44.8, 'Hot & Dry'),
(2, DATE_SUB(NOW(), INTERVAL 1 DAY), 36.8, 45.0, 0.0, 18.0, 43.2, 'Sunny'),
(3, NOW(), 29.5, 88.0, 12.0, 5.0, 34.5, 'Rainy');
