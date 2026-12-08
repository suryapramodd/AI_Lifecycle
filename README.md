# Self-Learning Database Management Framework for AI Model Lifecycle Management

<p align="center">

  **An Oracle DBMS-powered platform for environmental quality monitoring, machine learning model management, and intelligent model lifecycle automation.**

  ![Python](https://img.shields.io/badge/Python-3.10%2B-blue)
  ![Flask](https://img.shields.io/badge/Flask-3.x-black)
  ![Oracle](https://img.shields.io/badge/Database-Oracle%20DB-orange)
  ![Machine Learning](https://img.shields.io/badge/ML-Scikit--learn-blueviolet)
  ![JavaScript](https://img.shields.io/badge/Frontend-JavaScript-yellow)
  ![Status](https://img.shields.io/badge/Status-Completed-success)

</p>

---

## 1. Overview

The **Self-Learning Database Management Framework for AI Model Lifecycle Management** is a database-driven application designed to manage environmental quality data and automate the lifecycle of machine learning models.

The system integrates Oracle Database with Python-based machine learning algorithms to provide a centralized platform for dataset management, model training, experimentation, deployment, performance monitoring, and automated retraining.

The framework supports three environmental monitoring domains:

- **Air Quality Monitoring**
- **Water Quality Monitoring**
- **Soil Quality Monitoring**

Unlike a conventional machine learning application that focuses only on model training and prediction, this project emphasizes the role of a Database Management System in managing the complete machine learning lifecycle.

Oracle Database acts as the central storage and management layer, maintaining datasets, dataset versions, model metadata, experiment results, model versions, deployments, monitoring records, recommendations, and audit logs.

The framework also incorporates a self-learning recommendation mechanism that uses historical experiment results to suggest promising model configurations and dataset versions.

### Key Objectives

- Develop a centralized Oracle-based database framework for managing AI model lifecycles.
- Implement structured dataset storage and version control.
- Support multiple machine learning algorithms and performance comparisons.
- Maintain model registries and deployment histories.
- Detect model performance degradation and data drift.
- Enable automatic model retraining when critical drift is detected.
- Implement database-level automation using PL/SQL procedures and triggers.
- Maintain audit trails for important model lifecycle operations.
- Use historical experiment data to generate intelligent recommendations.

---

## 2. Key Features

### 2.1 Multi-Domain Environmental Monitoring

The platform supports three independent monitoring domains:

| Domain | Parameters |
|---|---|
| Air Quality | PM2.5, PM10, temperature, humidity, wind speed and timestamp |
| Water Quality | pH, turbidity, dissolved oxygen, TDS, temperature and conductivity |
| Soil Quality | pH, nitrogen, phosphorus, potassium, moisture and temperature |

Each domain supports its own projects, datasets, models, deployments, monitoring records, and recommendations.

### 2.2 Project and Dataset Management

- Create and manage multiple environmental monitoring projects.
- Upload custom datasets through CSV files.
- Generate and store synthetic datasets.
- Maintain multiple versions of datasets.
- Track dataset records and version information.
- Associate experiments and models with their corresponding datasets.
- Rank dataset versions based on historical model performance.

### 2.3 Machine Learning Model Training

The framework supports training and comparing five baseline machine learning algorithms:

- Logistic Regression
- Decision Tree
- Random Forest
- Support Vector Machine (SVM)
- K-Nearest Neighbors (KNN)

The platform evaluates models using:

- Accuracy
- Precision
- Recall
- F1-score
- Training time

Users can train individual algorithms or execute all five baseline experiments and compare their performance before deployment.

### 2.4 Model Registry and Version Management

- Maintain a centralized model registry.
- Store algorithm names, hyperparameters, performance metrics, and model artifacts.
- Track model versions.
- Maintain model lifecycle statuses.
- Deploy selected models.
- Archive or retire previous models.
- Preserve historical model and deployment information.

Model artifacts are serialized and stored in Oracle Database using BLOB columns.

### 2.5 Self-Learning Recommendation Engine

The recommendation engine analyzes historical experiments to identify promising model configurations.

It uses an exploration-based approach during the initial experiments and subsequently trains a Random Forest Regressor using accumulated experiment results.

The recommendation mechanism considers:

- Machine learning algorithm
- Hyperparameter configuration
- Historical F1-scores
- Previously evaluated configurations

It also recommends dataset versions by calculating and ranking their average historical F1-scores.

### 2.6 Model Performance Monitoring and Drift Detection

The monitoring module evaluates deployed models against incoming data batches.

It considers two important indicators:

1. **Error Rate:** Measures the prediction error of the deployed model on incoming data.
2. **Data Drift:** Measures changes in incoming feature distributions compared with the training data statistics stored alongside the model.

The system calculates the largest standardized mean shift across the monitored features.

Monitoring results are classified into three levels:

| Alert Level | Condition |
|---|---|
| NORMAL | No warning or critical condition |
| WARNING | Error increases by at least 7 percentage points or drift reaches 0.5 standard deviations |
| CRITICAL | Error increases by at least 25 percentage points or drift reaches 1.0 standard deviation |

### 2.7 Automatic Model Retraining

When critical drift is detected and automatic retraining is enabled:

1. The system identifies the affected deployed model.
2. Previous training data and incoming data are merged within Oracle Database.
3. The existing algorithm is retrained using the updated dataset.
4. A new model version is registered.
5. The newly trained model is deployed.
6. The previous model is archived.
7. The lifecycle history is preserved.

This enables the platform to respond to changing environmental data patterns without manually restarting the entire model management process.

### 2.8 Database Automation and Audit Management

The project uses Oracle PL/SQL to implement database-level operations.

Important database capabilities include:

- Stored procedures
- Database functions
- Triggers
- Sequences
- Views
- Primary and foreign keys
- Unique constraints
- Check constraints
- Transaction management
- Audit logging

Database triggers automatically classify environmental measurements and record important model lifecycle changes.

---

## 3. Technology Stack

| Layer | Technologies |
|---|---|
| Programming Language | Python |
| Backend Framework | Flask |
| Database | Oracle Database 11g XE or newer |
| Database Connectivity | Python-oracledb |
| Database Programming | SQL, PL/SQL |
| Machine Learning | Scikit-learn |
| Data Processing | Pandas, NumPy |
| Frontend | HTML5, CSS3, JavaScript |
| Model Serialization | Pickle |
| Data Input | CSV |

### Libraries Used

- `Flask` – Backend application and API development.
- `oracledb` – Python connectivity with Oracle Database.
- `pandas` – Dataset processing and manipulation.
- `numpy` – Numerical computations.
- `scikit-learn` – Machine learning model training, evaluation, and recommendations.

---

## 4. System Architecture

The framework follows a modular architecture that separates the user interface, application logic, machine learning operations, and database management.

```mermaid
flowchart TD
    A[User] --> B[Web Dashboard]
    B --> C[Flask Backend]

    C --> D[Application Services]

    D --> E[Dataset Management]
    D --> F[ML Training Engine]
    D --> G[Recommendation Engine]
    D --> H[Drift Monitoring]
    D --> I[Model Deployment]

    E --> J[(Oracle Database)]
    F --> J
    G --> J
    H --> J
    I --> J

    J --> K[PL/SQL Procedures]
    J --> L[Database Triggers]
    J --> M[Views and Audit Logs]

    H --> N{Critical Drift?}
    N -->|Yes, Auto-retrain enabled| F
    N -->|No| O[Continue Monitoring]
    F --> I
```

### Architecture Components

**1. Presentation Layer**

Provides the web dashboard through HTML, CSS, and JavaScript.

Users can interact with the platform to:

- View environmental monitoring dashboards.
- Create projects and upload datasets.
- Train and compare models.
- Manage model deployments.
- Generate recommendations.
- Monitor drift and performance.
- View historical records and audit logs.

**2. Application Layer**

The Flask backend coordinates the application workflow.

It communicates with the database layer and invokes the appropriate services for dataset management, machine learning, recommendations, deployment, and monitoring.

**3. Machine Learning Layer**

Handles model training, evaluation, prediction, recommendation generation, and retraining.

**4. Database Layer**

Oracle Database provides persistent storage and manages relational integrity, model metadata, experiment history, deployment records, and monitoring information.

**5. Database Automation Layer**

PL/SQL procedures and triggers implement database-level business logic, automated classification, deployment operations, and audit logging.

---

## 5. Project Structure

```text
ai_lifecycle/
│
├── app.py
├── config.py
├── db.py
│
├── init_db.py
├── migrate_quality.py
│
├── services.py
├── ml_engine.py
├── recommender.py
├── monitor.py
├── quality.py
├── data_io.py
│
├── generate_quality_datasets.py
│
├── sql/
│   ├── schema.sql
│   ├── create_user.sql
│   └── quality_migration.sql
│
├── data/
│   ├── dataset_v1_baseline_2024.csv
│   ├── dataset_v2_more_2024.csv
│   ├── dataset_v3_2025_stable.csv
│   ├── dataset_v4_mild_drift.csv
│   └── dataset_v5_strong_drift.csv
│
├── static/
│   ├── app.js
│   ├── quality.js
│   └── style.css
│
├── templates/
│   └── index.html
│
├── requirements.txt
├── .gitignore
└── README.md
```

### Important Files

| File | Responsibility |
|---|---|
| `app.py` | Flask application and API endpoints |
| `config.py` | Oracle database configuration |
| `db.py` | Database connection pooling and query execution |
| `init_db.py` | Initializes the main Oracle database schema |
| `migrate_quality.py` | Applies the Water and Soil database migration |
| `services.py` | Core application services |
| `ml_engine.py` | Machine learning training and prediction |
| `recommender.py` | Model configuration recommendations |
| `monitor.py` | Model performance and drift monitoring |
| `quality.py` | Water and Soil quality lifecycle operations |
| `data_io.py` | Dataset loading and CSV processing |
| `generate_quality_datasets.py` | Generates synthetic Water and Soil datasets |
| `sql/schema.sql` | Main database schema and PL/SQL objects |
| `sql/quality_migration.sql` | Additional database objects for Water and Soil |
| `sql/create_user.sql` | Creates the Oracle schema owner |
| `static/` | Frontend JavaScript and CSS |
| `templates/` | HTML dashboard |

---

## 6. Database Design

Oracle Database is the central component of the framework.

The database is responsible for maintaining data consistency, relationships between entities, model lifecycle records, and automated database operations.

The system uses separate table groups for Air Quality and Water/Soil Quality.

### 6.1 Air Quality Database Tables

| Table | Description |
|---|---|
| `ai_projects` | Stores environmental monitoring projects |
| `datasets` | Maintains dataset metadata |
| `dataset_versions` | Tracks different versions of datasets |
| `env_measurements` | Stores individual environmental measurements |
| `ml_models` | Maintains registered ML models |
| `experiments` | Stores model training experiments and evaluation results |
| `model_versions` | Maintains model versions and serialized artifacts |
| `deployments` | Tracks model deployment information |
| `monitoring_logs` | Stores monitoring results and alerts |
| `recommendations` | Stores generated model recommendations |
| `audit_log` | Maintains database audit records |

**View:**

`v_model_registry` provides a consolidated view of model registry information.

### 6.2 Water and Soil Quality Database Tables

| Table | Description |
|---|---|
| `quality_projects` | Maintains Water and Soil monitoring projects |
| `quality_datasets` | Stores dataset version information |
| `quality_samples` | Stores environmental sample records |
| `quality_models` | Maintains model experiments and registry information |
| `quality_deployments` | Tracks deployment history |
| `quality_checks` | Stores monitoring results and drift alerts |
| `quality_recommendations` | Maintains model recommendations |
| `quality_audit` | Records model lifecycle audit information |

### 6.3 Database Relationships

The database uses relational constraints to maintain consistency between projects, datasets, experiments, models, deployments, and monitoring records.

The major relationships include:

- A project can contain multiple datasets.
- A dataset can have multiple versions.
- Dataset versions can contain multiple environmental measurements.
- Models can be evaluated through multiple experiments.
- Models can have multiple versions.
- Model versions can be associated with deployment records.
- Deployments can have associated monitoring records.
- Recommendations are maintained with their corresponding project and lifecycle information.

Foreign keys, primary keys, unique constraints, and check constraints enforce database integrity.

---

## 7. SQL and PL/SQL Implementation

A major objective of this project is demonstrating the use of advanced DBMS concepts in a practical application.

### 7.1 Stored Procedures

The main Oracle stored procedures include:

| Procedure | Functionality |
|---|---|
| `sp_create_dataset_version` | Creates a new dataset version |
| `sp_refresh_row_count` | Updates dataset version row counts |
| `sp_deploy_model` | Handles transactional model deployment |
| `sp_retire_model` | Retires an existing model version |

The deployment procedure uses transaction management and a savepoint to manage deployment operations.

### 7.2 Database Functions

**`fn_pollution_level`**

Determines the pollution classification using PM2.5 measurements.

| PM2.5 Value | Classification |
|---|---|
| Up to 30 | GOOD |
| Above 30 and up to 60 | MODERATE |
| Above 60 | POOR |

### 7.3 Database Triggers

| Trigger | Purpose |
|---|---|
| `trg_ai_projects_id` | Generates project identifiers |
| `trg_datasets_id` | Generates dataset identifiers |
| `trg_dataset_versions_id` | Generates dataset version identifiers |
| `trg_env_measurements_id` | Generates measurement identifiers |
| `trg_ml_models_id` | Generates model identifiers |
| `trg_experiments_id` | Generates experiment identifiers |
| `trg_model_versions_id` | Generates model version identifiers |
| `trg_deployments_id` | Generates deployment identifiers |
| `trg_monitoring_logs_id` | Generates monitoring identifiers |
| `trg_recommendations_id` | Generates recommendation identifiers |
| `trg_audit_log_id` | Generates audit identifiers |
| `trg_env_level` | Automatically classifies air pollution levels |
| `trg_model_audit` | Records model registration and status changes |
| `trg_monitor_alert` | Classifies monitoring alerts |

The Water and Soil modules also use sequences and triggers for identifier generation and model audit logging.

### 7.4 Database Integrity

The project implements:

- Primary key constraints.
- Foreign key constraints.
- Unique constraints.
- Check constraints.
- Sequence-based identifier generation.
- Transaction handling.
- Cascading relationships where defined.

These mechanisms help maintain data consistency and reliability throughout the application.

---

## 8. Machine Learning Workflow

The framework follows a complete model lifecycle.

### Step 1: Dataset Upload

Users can upload environmental datasets in CSV format.

The dataset is associated with a project and stored with version information.

### Step 2: Model Training

The framework trains five baseline algorithms:

1. Logistic Regression
2. Decision Tree
3. Random Forest
4. Support Vector Machine
5. K-Nearest Neighbors

### Step 3: Model Evaluation

Each experiment is evaluated using:

- Accuracy
- Precision
- Recall
- F1-score
- Training time

The experiment results are stored in Oracle Database.

### Step 4: Model Comparison

Users can compare the performance of different algorithms and select an appropriate model for deployment.

### Step 5: Model Deployment

The selected model is registered and deployed.

The deployment history is maintained in Oracle Database.

### Step 6: Model Monitoring

The deployed model is evaluated against new incoming batches.

The system monitors prediction error and feature distribution changes.

### Step 7: Automatic Retraining

If critical drift is detected and automatic retraining is enabled, the framework merges the old and new data, retrains the existing algorithm, deploys the updated model, and archives the previous version.

---

## 9. Self-Learning Recommendation Engine

The framework incorporates a recommendation mechanism that improves its suggestions using historical machine learning experiment results.

### Initial Exploration

When fewer than six experiments are available, the recommender:

- Explores algorithms that have not been tried.
- Examines configurations near the best-performing configuration.
- Uses historical results to guide subsequent suggestions.

### Learning-Based Recommendations

After six or more experiments, the system trains a `RandomForestRegressor` using historical experiment data.

The input features include:

- Algorithm selection.
- Hyperparameter values.

The target variable is the achieved F1-score.

The recommender uses the learned model to rank previously untried configurations.

### Dataset Version Recommendation

The platform also evaluates dataset versions using their historical experiment performance.

The `/api/version-ranking` functionality groups experiments by dataset version and calculates their average F1-score.

The highest-ranked dataset version is identified as the recommended version.

---

## 10. Drift Detection and Monitoring

Data drift occurs when incoming data distributions change compared with the data used to train the deployed model.

The framework uses standardized mean shift to identify changes in environmental features.

### Drift Calculation

The monitoring module compares incoming feature statistics with the training statistics stored alongside the deployed model.

It calculates the standardized mean shift for each feature and identifies the largest shift.

The largest standardized shift is used as the overall drift score.

### Alert Classification

| Condition | Alert |
|---|---|
| Drift below 0.5 and error increase below 7 percentage points | NORMAL |
| Drift reaches 0.5 or error increases by at least 7 percentage points | WARNING |
| Drift reaches 1.0 or error increases by at least 25 percentage points | CRITICAL |

The system records monitoring results, error rates, drift scores, affected features, and alert classifications.

### Automatic Retraining Workflow

```mermaid
flowchart TD
    A[Receive New Data Batch] --> B[Evaluate Deployed Model]
    B --> C[Calculate Error Rate]
    B --> D[Calculate Feature Drift]
    C --> E[Classify Monitoring Result]
    D --> E

    E --> F{Alert Level}
    F -->|NORMAL| G[Continue Monitoring]
    F -->|WARNING| H[Store Warning]
    F -->|CRITICAL| I{Auto-Retrain Enabled?}

    I -->|No| J[Store Critical Alert]
    I -->|Yes| K[Merge Old and New Data]
    K --> L[Retrain Existing Algorithm]
    L --> M[Register New Model Version]
    M --> N[Deploy Updated Model]
    N --> O[Archive Previous Model]
    O --> P[Record Lifecycle History]
```

---

## 11. Dataset Information

The project includes five sample Air Quality dataset versions.

| Dataset | Records | Description |
|---|---:|---|
| `dataset_v1_baseline_2024.csv` | 3,000 | Baseline dataset |
| `dataset_v2_more_2024.csv` | 2,000 | Additional environmental data |
| `dataset_v3_2025_stable.csv` | 1,500 | Stable data distribution |
| `dataset_v4_mild_drift.csv` | 1,500 | Mild data drift |
| `dataset_v5_strong_drift.csv` | 1,500 | Strong data drift |

These datasets are designed to demonstrate dataset versioning, model comparison, monitoring, and drift detection.

### Water and Soil Synthetic Datasets

The project also includes a generator for Water and Soil sample datasets.

Run:

```bash
python generate_quality_datasets.py
```

By default, it generates six CSV files inside:

```text
data/quality/
```

The generated files include:

- `water_baseline.csv`
- `water_mild_drift.csv`
- `water_strong_drift.csv`
- `soil_baseline.csv`
- `soil_mild_drift.csv`
- `soil_strong_drift.csv`

Each dataset contains 600 synthetic records by default.

You can change the number of records using:

```bash
python generate_quality_datasets.py --rows 1000
```

**Important:** The Water and Soil datasets are synthetic and use illustrative labels. They are intended for demonstrating the framework, not for real environmental assessment or regulatory decisions.

---

## 12. Installation and Setup

### Prerequisites

Make sure the following are installed:

- Python 3.10 or newer.
- Oracle Database 11g XE or newer.
- Oracle Client libraries when using Oracle 11g Thick mode.
- Git.
- A code editor such as Visual Studio Code.

### Step 1: Clone the Repository

```bash
git clone https://github.com/YOUR_USERNAME/AI-Lifecycle-Management.git
```

Navigate into the project directory:

```bash
cd AI-Lifecycle-Management
```

### Step 2: Create a Virtual Environment

```bash
python -m venv venv
```

Activate it.

**Windows:**

```powershell
venv\Scripts\activate
```

**Linux / macOS:**

```bash
source venv/bin/activate
```

### Step 3: Install Dependencies

```bash
pip install -r requirements.txt
```

### Step 4: Configure Oracle Database

Start your Oracle Database instance.

Connect as the `SYSTEM` user and execute:

```sql
CREATE USER ai_lifecycle IDENTIFIED BY ai_lifecycle
DEFAULT TABLESPACE USERS
QUOTA UNLIMITED ON USERS;

GRANT CREATE SESSION,
      CREATE TABLE,
      CREATE VIEW,
      CREATE SEQUENCE,
      CREATE PROCEDURE,
      CREATE TRIGGER
TO ai_lifecycle;
```

Alternatively, execute the supplied SQL script:

```sql
@sql/create_user.sql
```

### Step 5: Configure Database Connection

The application reads Oracle connection details from environment variables.

**Windows PowerShell:**

```powershell
$env:ORACLE_USER="ai_lifecycle"
$env:ORACLE_PASSWORD="your_password"
$env:ORACLE_DSN="localhost:1521/XE"
```

For Oracle 11g XE, Thick mode is required:

```powershell
$env:ORACLE_THICK="1"
```

If Oracle Client libraries are not in the default location, configure:

```powershell
$env:ORACLE_CLIENT_DIR="C:\path\to\oracle\client"
```

For compatible newer Oracle Database installations using Thin mode:

```powershell
$env:ORACLE_THICK="0"
```

Use the appropriate Oracle service name and connection configuration for your installation.

### Step 6: Initialize the Database

From the project root directory, execute:

```bash
python init_db.py
```

This initializes the main database schema, including tables, sequences, views, stored procedures, functions, and triggers.

### Step 7: Apply Water and Soil Migration

Execute:

```bash
python migrate_quality.py
```

This creates the additional Water and Soil database objects and project structures.

The migration is additive and designed to be safe to rerun.

**Important:** Do not run `python init_db.py --reset` on an existing database containing data unless you intentionally want to rebuild the original schema. The reset operation drops existing Air Quality database objects.

### Step 8: Start the Application

```bash
python app.py
```

Open your browser and navigate to:

**http://127.0.0.1:5000**

The application dashboard should now be accessible.

---

## 13. Application Demonstration Workflow

The following workflow demonstrates the major functionalities of the platform.

### Air Quality Workflow

1. Open the Dashboard.
2. Select Air Quality.
3. Load the sample project.
4. Navigate to Projects & Data.
5. Upload or select a dataset version.
6. Open Train & Compare.
7. Train all five baseline algorithms.
8. Compare their evaluation metrics.
9. Deploy the best-performing model.
10. Navigate to Recommendations and generate recommendations.
11. Open Monitoring.
12. Simulate a mild drift batch.
13. Simulate a strong drift batch with automatic retraining enabled.
14. Observe the updated deployment and archived model.
15. Open History & Audit to inspect lifecycle records.

### Water Quality Workflow

1. Select Water Quality from the Monitoring Type selector.
2. Create a Water Quality project.
3. Generate or upload a Water Quality dataset.
4. Train and compare the five baseline algorithms.
5. Deploy the selected model.
6. Generate recommendations.
7. Simulate monitoring batches with different drift levels.
8. Observe alerts and retraining operations.
9. Review deployment and audit history.

**Water CSV format:**

```csv
ph,turbidity,dissolved_oxygen,tds,temperature,conductivity,quality
```

### Soil Quality Workflow

1. Select Soil Quality.
2. Create a Soil Quality project.
3. Generate or upload a Soil Quality dataset.
4. Train and compare the available algorithms.
5. Deploy the selected model.
6. Generate recommendations.
7. Simulate drift and monitor model performance.
8. Review retraining and audit history.

**Soil CSV format:**

```csv
ph,nitrogen,phosphorus,potassium,moisture,temperature,quality
```

The `quality` column must contain one of the following labels:

- `GOOD`
- `MODERATE`
- `POOR`

---

## 14. API and Backend

The Flask application exposes backend API routes for interacting with the platform.

The API handles:

- Project management.
- Dataset uploads and versioning.
- Model training.
- Experiment evaluation.
- Model deployment.
- Model prediction.
- Model archiving and retirement.
- Monitoring and drift simulation.
- Recommendation generation.
- Dataset version ranking.
- Audit history retrieval.

The Water and Soil modules use domain-specific API routes under:

```text
/api/quality/<kind>/
```

Some of the implemented operations include:

| Endpoint | Method | Purpose |
|---|---|---|
| `/api/quality/<kind>/train` | POST | Train a model |
| `/api/quality/<kind>/train-all` | POST | Train all five baseline algorithms |
| `/api/quality/<kind>/deploy` | POST | Deploy a model |
| `/api/quality/<kind>/predict` | POST | Generate predictions |
| `/api/quality/<kind>/monitor` | POST | Monitor a dataset |
| `/api/quality/<kind>/monitor/simulate` | POST | Simulate drift conditions |
| `/api/quality/<kind>/recommendations` | GET | Retrieve recommendations |
| `/api/quality/<kind>/recommendations/generate` | POST | Generate recommendations |
| `/api/quality/<kind>/version-ranking` | GET | Rank dataset versions |
| `/api/quality/<kind>/audit` | GET | Retrieve audit history |

Here, `<kind>` represents the supported quality domain: `water` or `soil`.

---

## 15. Database Management Concepts Demonstrated

This project demonstrates several important DBMS concepts through a practical implementation.

| DBMS Concept | Implementation |
|---|---|
| Relational Database Design | Oracle relational tables |
| Primary Keys | Unique identification of records |
| Foreign Keys | Relationships between projects, datasets, models, and deployments |
| Referential Integrity | Foreign key constraints |
| Normalization | Separation of projects, datasets, versions, experiments, and models |
| Sequences | Automatic identifier generation |
| Triggers | Automatic classification and audit operations |
| Stored Procedures | Dataset versioning and model deployment |
| Functions | Pollution classification |
| Views | Consolidated model registry |
| Transactions | Model deployment and database operations |
| BLOB Storage | Serialized machine learning model artifacts |
| CLOB Storage | Structured sample data in the Water and Soil module |
| Audit Logging | Tracking model registration and lifecycle changes |
| Indexing and Constraints | Database integrity and structured data management |

---

## 16. Security and Data Considerations

- Database credentials should be configured through environment variables.
- Do not commit `.env` files or real database passwords.
- Restrict database access to authorized users.
- Use trusted database sources when loading serialized model artifacts.
- Pickle-based model artifacts can execute arbitrary code when deserialized; never load untrusted model BLOBs.
- Synthetic environmental datasets are for demonstration and experimentation only.
- Real-world environmental applications require independently measured and appropriately validated datasets.

---

<p align="center">

  **Built with Python, Oracle Database and Machine Learning.**

</p>
