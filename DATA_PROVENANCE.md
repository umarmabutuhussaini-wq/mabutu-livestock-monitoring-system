# Data Provenance & Scientific Methodology

**Dataset:** Data on cow activity in relation to health and welfare (INRAE Dataset 4)  
**Academic Authority:** Institut National de Recherche pour l'Agriculture, l'Alimentation et l'Environnement (INRAE), France  

---

## 1. Official Dataset Citation & Identifiers

| Attribute | Specification |
|---|---|
| **Official Title** | *Data on cow activity in relation to health and welfare (Version 1.1)* |
| **Publishing Body** | INRAE (French National Research Institute for Agriculture, Food and Environment) |
| **Persistent Identifier / DOI** | [`10.15454/52J8YS`](https://doi.org/10.15454/52J8YS) |
| **Dataverse Handle** | `doi:10.15454/52J8YS/M6YTNA` |
| **Release Version** | Version 1.1 (2024 update with verified clinical annotation integrity) |
| **Repository Host** | Recherche Data Gouv (French National Research Data Repository) |
| **License** | Open Database License (ODbL) / Creative Commons Attribution 4.0 International (CC BY 4.0) |
| **Original File Name** | `dataset4-1.csv` |
| **Local File Path** | `datasets/inrae_52J8YS_v1.1/original/dataset4-1.csv` |
| **File Size (Bytes)** | 168,135,595 bytes |
| **Official MD5 Checksum** | `e103f487afed8703ce1926912b46951c` |
| **SHA-256 Checksum** | `c30aa971770c6179091a85691dd655989b1fb6eea7815bd4db31e08ab62f3d8f` |

### BibTeX Citation
```bibtex
@dataset{inrae_cow_activity_2024,
  author       = {{INRAE UMR Herbivores}},
  title        = {Data on cow activity in relation to health and welfare (Version 1.1)},
  year         = {2024},
  month        = {jan},
  publisher    = {Recherche Data Gouv},
  version      = {V1.1},
  doi          = {10.15454/52J8YS},
  url          = {https://doi.org/10.15454/52J8YS}
}
```

---

## 2. Experimental Design & Animal Cohort

The primary empirical observations were gathered across commercial and experimental dairy facilities operated under standard European Union welfare regulations:

- **Cohort Size:** 300 adult Prim'Holstein (Holstein-Friesian) dairy cows.
- **Facilities:** 3 commercial and research dairy herds located in France.
- **Telemetry Device:** Collar-mounted triaxial accelerometer units capturing continuous micro-movements, head orientation, and body acceleration vectors.
- **Raw Sampling Frequency:** High-frequency accelerometry onboard the tag, pre-aggregated and transmitted via radio frequency to on-farm base stations at 1-hour epochs.
- **Observation Period:** Multi-month longitudinal surveillance tracking complete lactation cycles, dry periods, and seasonal variations.

---

## 3. Raw Feature Dictionary & Sensor Modalities

The raw primary file (`dataset4-1.csv`) contains 10 canonical columns:

| Column Name | Data Type | Units / Range | Physiological Interpretation |
|---|---|---|---|
| `cow` | Integer / String | Categorical ID | Unique animal identifier assigned during the trial. |
| `date` | Date (`YYYY-MM-DD`) | Calendar Date | Date of observation. |
| `hour` | Integer | **1 to 24** | **Hour of the day.** *Note: INRAE records hours as 1..24, where 24 corresponds to 23:00–24:00.* |
| `IN_ALLEYS` | Float | Minutes or Duration | Duration spent standing, walking, or idling in concrete alleyways. |
| `REST` | Float | Minutes or Duration | Duration spent lying down in cubicles or straw beds (rumination/sleep). |
| `EAT` | Float | Minutes or Duration | Duration spent feeding at feed bunks or troughs with head down. |
| `ACTIVITY_LEVEL` | Float | Continuous Index | Composite activity and mobility intensity score computed from 3D acceleration. |
| `lameness` | Binary (`0` or `1`) | Indicator | Daily clinical veterinarian diagnosis of locomotion disorder / pododermatitis. |
| `mastitis` | Binary (`0` or `1`) | Indicator | Daily clinical veterinarian diagnosis of intramammary infection. |
| `other_disease` | Binary (`0` or `1`) | Indicator | Daily clinical diagnosis of metabolic, reproductive, or respiratory disorder. |

---

## 4. Fundamental Engineering & Hygiene Constraints

### 1. Hourly Numbering Convention (1..24)
INRAE Dataset 4 adheres strictly to a **1-to-24 hour numbering system** rather than 0-to-23. The ingestion schemas, API validators, database storage columns, and aggregation functions preserve this canonical convention natively without performing lossy or confusing timezone/zero-hour transformations.

### 2. Provenance-Based Identity
Because accelerometer telemetry originates from external IoT collars and farm gateway systems, raw observations cannot assume an existing local database ID. Data integrity and deduplication rely on a 5-tuple natural identity key:
$$\text{Natural Identity} = (\text{source\_system}, \text{source\_dataset}, \text{source\_cow\_id}, \text{observation\_date}, \text{observation\_hour})$$
Any subsequent ingestion of the identical 5-tuple updates existing observations idempotently rather than duplicating rows.

### 3. Prospective Target Formulation (7-Day Risk)
The machine learning objective is early warning: predicting clinical onset before symptoms manifest. The binary classification target is defined as:
$$\text{future\_health\_event\_7d}_t = \begin{cases} 1 & \text{if } \exists \, k \in [t+1, t+7] \text{ such that } \text{event}_k = 1 \\ 0 & \text{otherwise} \end{cases}$$
Where $\text{event}_k = (\text{lameness}_k \lor \text{mastitis}_k \lor \text{other\_disease}_k)$.

### 4. Post-Event Censoring Protocol
When a cow is diagnosed with a clinical health event, veterinary treatments (antibiotics, anti-inflammatories, hoof trimming) and convalescent isolation alter natural activity patterns for several days. Including these days in training sets would teach algorithms to detect post-treatment illness rather than pre-clinical risk.

Therefore, **all observations occurring within 7 days immediately following an event are strictly censored (excluded from training and evaluation).**

---

## 5. Derived 24-Feature Contract

The continuous aggregation pipeline converts hourly telemetry into a normalized 24-feature cow-day representation:

### Feature Definitions

| Feature Index | Feature Name | Description | Window / Mathematical Logic |
|---|---|---|---|
| 0 | `in_alleys_daily_mean` | Daily mean duration in alleys | Mean of hours 1..24 on date $t$ |
| 1 | `rest_daily_mean` | Daily mean resting duration | Mean of hours 1..24 on date $t$ |
| 2 | `eat_daily_mean` | Daily mean eating duration | Mean of hours 1..24 on date $t$ |
| 3 | `activity_level_daily_mean` | Daily mean activity level | Mean of hours 1..24 on date $t$ |
| 4 | `in_alleys_rolling_mean_7d` | 7-day retrospective alley mean | `.shift(1).rolling(7, min_periods=3).mean()` |
| 5 | `rest_rolling_mean_7d` | 7-day retrospective rest mean | `.shift(1).rolling(7, min_periods=3).mean()` |
| 6 | `eat_rolling_mean_7d` | 7-day retrospective eat mean | `.shift(1).rolling(7, min_periods=3).mean()` |
| 7 | `activity_level_rolling_mean_7d` | 7-day retrospective activity mean | `.shift(1).rolling(7, min_periods=3).mean()` |
| 8 | `in_alleys_rolling_std_7d` | 7-day retrospective alley std | `.shift(1).rolling(7, min_periods=3).std(ddof=0)` |
| 9 | `rest_rolling_std_7d` | 7-day retrospective rest std | `.shift(1).rolling(7, min_periods=3).std(ddof=0)` |
| 10 | `eat_rolling_std_7d` | 7-day retrospective eat std | `.shift(1).rolling(7, min_periods=3).std(ddof=0)` |
| 11 | `activity_level_rolling_std_7d` | 7-day retrospective activity std | `.shift(1).rolling(7, min_periods=3).std(ddof=0)` |
| 12 | `in_alleys_rolling_min_7d` | 7-day retrospective alley min | `.shift(1).rolling(7, min_periods=3).min()` |
| 13 | `rest_rolling_min_7d` | 7-day retrospective rest min | `.shift(1).rolling(7, min_periods=3).min()` |
| 14 | `eat_rolling_min_7d` | 7-day retrospective eat min | `.shift(1).rolling(7, min_periods=3).min()` |
| 15 | `activity_level_rolling_min_7d` | 7-day retrospective activity min | `.shift(1).rolling(7, min_periods=3).min()` |
| 16 | `in_alleys_rolling_max_7d` | 7-day retrospective alley max | `.shift(1).rolling(7, min_periods=3).max()` |
| 17 | `rest_rolling_max_7d` | 7-day retrospective rest max | `.shift(1).rolling(7, min_periods=3).max()` |
| 18 | `eat_rolling_max_7d` | 7-day retrospective eat max | `.shift(1).rolling(7, min_periods=3).max()` |
| 19 | `activity_level_rolling_max_7d` | 7-day retrospective activity max | `.shift(1).rolling(7, min_periods=3).max()` |
| 20 | `in_alleys_diff_from_rolling` | Current alley deviation from baseline | $\text{mean}_{t} - \text{rolling\_mean}_{7d}$ |
| 21 | `rest_diff_from_rolling` | Current rest deviation from baseline | $\text{mean}_{t} - \text{rolling\_mean}_{7d}$ |
| 22 | `eat_diff_from_rolling` | Current eat deviation from baseline | $\text{mean}_{t} - \text{rolling\_mean}_{7d}$ |
| 23 | `activity_level_diff_from_rolling` | Current activity deviation | $\text{mean}_{t} - \text{rolling\_mean}_{7d}$ |

---

## 6. Derived Dataset Artifact Summary

- **File Path:** `datasets/inrae_52J8YS_v1.1/derived/inrae_cow_day_features_v1.1.csv`
- **File Size:** 36,630,641 bytes
- **SHA-256 Checksum:** `76ebdbd5aebcb88c96e45d2a67bfe3ed68e6da51d4ad305c51bc579a2f6fd550`
- **Total Generated Rows:** 90,717 cow-days
- **Clean Labeled Training/Test Rows:** 88,632 cow-days
- **Censored Post-Event Rows:** 2,085 cow-days
- **Animal Split Partitions:**
  - `train`: 53,607 cow-days across 180 animals (60%)
  - `validation`: 17,998 cow-days across 60 animals (20%)
  - `test`: 17,027 cow-days across 60 animals (20%)

---

## 7. Ethical Considerations & Welfare Standards

The empirical data utilized in this system reflects non-invasive accelerometry monitoring conducted in full alignment with the guidelines of the European Directive 2010/63/EU on the protection of animals used for scientific purposes. Collar attachments caused no pain, distress, or lasting harm to the subjects. Clinical diagnoses and veterinary treatments were executed solely for therapeutic animal care under licensed veterinary supervision.
