-- NOTE: written for Oracle 11g XE (sequences + triggers instead of identity columns)
-- =====================================================================
--  Self-Learning Database Management Framework for AI Model Lifecycle
--  Oracle schema: tables, constraints, views, PL/SQL procedures, triggers
--  Statements are separated by a line containing only "/"
-- =====================================================================

CREATE TABLE ai_projects (
  project_id    NUMBER PRIMARY KEY,
  project_name  VARCHAR2(120) NOT NULL UNIQUE,
  description   VARCHAR2(500),
  problem_type  VARCHAR2(30)  DEFAULT 'CLASSIFICATION' NOT NULL,
  status        VARCHAR2(15)  DEFAULT 'ACTIVE' NOT NULL CHECK (status IN ('ACTIVE','ARCHIVED')),
  created_at    TIMESTAMP     DEFAULT SYSTIMESTAMP NOT NULL
);
/
CREATE SEQUENCE seq_ai_projects START WITH 1 INCREMENT BY 1 NOCACHE
/
CREATE OR REPLACE TRIGGER trg_ai_projects_id
BEFORE INSERT ON ai_projects
FOR EACH ROW
WHEN (NEW.project_id IS NULL)
BEGIN
  :NEW.project_id := seq_ai_projects.NEXTVAL;
END;
/

CREATE TABLE datasets (
  dataset_id    NUMBER PRIMARY KEY,
  project_id    NUMBER NOT NULL REFERENCES ai_projects(project_id) ON DELETE CASCADE,
  dataset_name  VARCHAR2(120) NOT NULL,
  source        VARCHAR2(200),
  target_column VARCHAR2(50) DEFAULT 'POLLUTION_LEVEL' NOT NULL,
  description   VARCHAR2(500),
  created_at    TIMESTAMP DEFAULT SYSTIMESTAMP NOT NULL,
  CONSTRAINT uq_dataset UNIQUE (project_id, dataset_name)
);
/
CREATE SEQUENCE seq_datasets START WITH 1 INCREMENT BY 1 NOCACHE
/
CREATE OR REPLACE TRIGGER trg_datasets_id
BEFORE INSERT ON datasets
FOR EACH ROW
WHEN (NEW.dataset_id IS NULL)
BEGIN
  :NEW.dataset_id := seq_datasets.NEXTVAL;
END;
/

CREATE TABLE dataset_versions (
  version_id  NUMBER PRIMARY KEY,
  dataset_id  NUMBER NOT NULL REFERENCES datasets(dataset_id) ON DELETE CASCADE,
  version_no  NUMBER NOT NULL,
  row_count   NUMBER DEFAULT 0 NOT NULL,
  notes       VARCHAR2(300),
  created_at  TIMESTAMP DEFAULT SYSTIMESTAMP NOT NULL,
  CONSTRAINT uq_dataset_version UNIQUE (dataset_id, version_no)
);
/
CREATE SEQUENCE seq_dataset_versions START WITH 1 INCREMENT BY 1 NOCACHE
/
CREATE OR REPLACE TRIGGER trg_dataset_versions_id
BEFORE INSERT ON dataset_versions
FOR EACH ROW
WHEN (NEW.version_id IS NULL)
BEGIN
  :NEW.version_id := seq_dataset_versions.NEXTVAL;
END;
/

CREATE TABLE env_measurements (
  measure_id      NUMBER PRIMARY KEY,
  version_id      NUMBER NOT NULL REFERENCES dataset_versions(version_id) ON DELETE CASCADE,
  recorded_at     TIMESTAMP NOT NULL,
  pm25            NUMBER(8,2) NOT NULL CHECK (pm25 >= 0),
  pm10            NUMBER(8,2) CHECK (pm10 >= 0),
  temperature     NUMBER(5,2),
  humidity        NUMBER(5,2) CHECK (humidity BETWEEN 0 AND 100),
  wind_speed      NUMBER(5,2) CHECK (wind_speed >= 0),
  pollution_level VARCHAR2(10) CHECK (pollution_level IN ('GOOD','MODERATE','POOR'))
);
/
CREATE SEQUENCE seq_env_measurements START WITH 1 INCREMENT BY 1 NOCACHE
/
CREATE OR REPLACE TRIGGER trg_env_measurements_id
BEFORE INSERT ON env_measurements
FOR EACH ROW
WHEN (NEW.measure_id IS NULL)
BEGIN
  :NEW.measure_id := seq_env_measurements.NEXTVAL;
END;
/

CREATE INDEX ix_env_version ON env_measurements(version_id);
/

CREATE TABLE ml_models (
  model_id    NUMBER PRIMARY KEY,
  project_id  NUMBER NOT NULL REFERENCES ai_projects(project_id) ON DELETE CASCADE,
  algorithm   VARCHAR2(40) NOT NULL,
  model_name  VARCHAR2(120) NOT NULL,
  created_at  TIMESTAMP DEFAULT SYSTIMESTAMP NOT NULL,
  CONSTRAINT uq_model UNIQUE (project_id, algorithm)
);
/
CREATE SEQUENCE seq_ml_models START WITH 1 INCREMENT BY 1 NOCACHE
/
CREATE OR REPLACE TRIGGER trg_ml_models_id
BEFORE INSERT ON ml_models
FOR EACH ROW
WHEN (NEW.model_id IS NULL)
BEGIN
  :NEW.model_id := seq_ml_models.NEXTVAL;
END;
/

CREATE TABLE experiments (
  experiment_id      NUMBER PRIMARY KEY,
  project_id         NUMBER NOT NULL REFERENCES ai_projects(project_id) ON DELETE CASCADE,
  dataset_version_id NUMBER NOT NULL REFERENCES dataset_versions(version_id),
  algorithm          VARCHAR2(40) NOT NULL,
  hyperparams        CLOB,
  accuracy           NUMBER(6,5) CHECK (accuracy BETWEEN 0 AND 1),
  precision_score    NUMBER(6,5) CHECK (precision_score BETWEEN 0 AND 1),
  recall_score       NUMBER(6,5) CHECK (recall_score BETWEEN 0 AND 1),
  f1_score           NUMBER(6,5) CHECK (f1_score BETWEEN 0 AND 1),
  training_time_sec  NUMBER(10,4),
  train_rows         NUMBER,
  test_rows          NUMBER,
  trigger_source     VARCHAR2(20) DEFAULT 'MANUAL' NOT NULL
                     CHECK (trigger_source IN ('MANUAL','BASELINE','RECOMMENDATION','AUTO_RETRAIN')),
  run_at             TIMESTAMP DEFAULT SYSTIMESTAMP NOT NULL
);
/
CREATE SEQUENCE seq_experiments START WITH 1 INCREMENT BY 1 NOCACHE
/
CREATE OR REPLACE TRIGGER trg_experiments_id
BEFORE INSERT ON experiments
FOR EACH ROW
WHEN (NEW.experiment_id IS NULL)
BEGIN
  :NEW.experiment_id := seq_experiments.NEXTVAL;
END;
/

CREATE TABLE model_versions (
  mv_id         NUMBER PRIMARY KEY,
  model_id      NUMBER NOT NULL REFERENCES ml_models(model_id) ON DELETE CASCADE,
  experiment_id NUMBER NOT NULL REFERENCES experiments(experiment_id),
  version_no    NUMBER NOT NULL,
  status        VARCHAR2(10) DEFAULT 'TRAINED' NOT NULL
                CHECK (status IN ('TRAINED','DEPLOYED','ARCHIVED','RETIRED')),
  model_blob    BLOB,
  feature_stats CLOB,
  created_at    TIMESTAMP DEFAULT SYSTIMESTAMP NOT NULL,
  CONSTRAINT uq_model_version UNIQUE (model_id, version_no)
);
/
CREATE SEQUENCE seq_model_versions START WITH 1 INCREMENT BY 1 NOCACHE
/
CREATE OR REPLACE TRIGGER trg_model_versions_id
BEFORE INSERT ON model_versions
FOR EACH ROW
WHEN (NEW.mv_id IS NULL)
BEGIN
  :NEW.mv_id := seq_model_versions.NEXTVAL;
END;
/

CREATE TABLE deployments (
  deployment_id NUMBER PRIMARY KEY,
  mv_id         NUMBER NOT NULL REFERENCES model_versions(mv_id),
  project_id    NUMBER NOT NULL REFERENCES ai_projects(project_id) ON DELETE CASCADE,
  baseline_error NUMBER(6,5) DEFAULT 0 NOT NULL,
  status        VARCHAR2(10) DEFAULT 'ACTIVE' NOT NULL CHECK (status IN ('ACTIVE','RETIRED')),
  deployed_at   TIMESTAMP DEFAULT SYSTIMESTAMP NOT NULL,
  retired_at    TIMESTAMP
);
/
CREATE SEQUENCE seq_deployments START WITH 1 INCREMENT BY 1 NOCACHE
/
CREATE OR REPLACE TRIGGER trg_deployments_id
BEFORE INSERT ON deployments
FOR EACH ROW
WHEN (NEW.deployment_id IS NULL)
BEGIN
  :NEW.deployment_id := seq_deployments.NEXTVAL;
END;
/

CREATE TABLE monitoring_logs (
  log_id             NUMBER PRIMARY KEY,
  deployment_id      NUMBER NOT NULL REFERENCES deployments(deployment_id) ON DELETE CASCADE,
  dataset_version_id NUMBER REFERENCES dataset_versions(version_id),
  checked_at         TIMESTAMP DEFAULT SYSTIMESTAMP NOT NULL,
  batch_size         NUMBER,
  error_rate         NUMBER(6,5) NOT NULL,
  drift_score        NUMBER(8,4) NOT NULL,
  drifted_feature    VARCHAR2(40),
  alert_level        VARCHAR2(10) CHECK (alert_level IN ('OK','WARNING','CRITICAL')),
  message            VARCHAR2(300)
);
/
CREATE SEQUENCE seq_monitoring_logs START WITH 1 INCREMENT BY 1 NOCACHE
/
CREATE OR REPLACE TRIGGER trg_monitoring_logs_id
BEFORE INSERT ON monitoring_logs
FOR EACH ROW
WHEN (NEW.log_id IS NULL)
BEGIN
  :NEW.log_id := seq_monitoring_logs.NEXTVAL;
END;
/

CREATE TABLE recommendations (
  rec_id        NUMBER PRIMARY KEY,
  project_id    NUMBER NOT NULL REFERENCES ai_projects(project_id) ON DELETE CASCADE,
  algorithm     VARCHAR2(40) NOT NULL,
  hyperparams   CLOB,
  predicted_f1  NUMBER(6,5),
  reason        VARCHAR2(400),
  status        VARCHAR2(10) DEFAULT 'NEW' NOT NULL CHECK (status IN ('NEW','APPLIED','DISMISSED')),
  created_at    TIMESTAMP DEFAULT SYSTIMESTAMP NOT NULL
);
/
CREATE SEQUENCE seq_recommendations START WITH 1 INCREMENT BY 1 NOCACHE
/
CREATE OR REPLACE TRIGGER trg_recommendations_id
BEFORE INSERT ON recommendations
FOR EACH ROW
WHEN (NEW.rec_id IS NULL)
BEGIN
  :NEW.rec_id := seq_recommendations.NEXTVAL;
END;
/

CREATE TABLE audit_log (
  audit_id   NUMBER PRIMARY KEY,
  table_name VARCHAR2(40),
  record_id  NUMBER,
  action     VARCHAR2(30),
  old_value  VARCHAR2(100),
  new_value  VARCHAR2(100),
  changed_at TIMESTAMP DEFAULT SYSTIMESTAMP NOT NULL
);
/
CREATE SEQUENCE seq_audit_log START WITH 1 INCREMENT BY 1 NOCACHE
/
CREATE OR REPLACE TRIGGER trg_audit_log_id
BEFORE INSERT ON audit_log
FOR EACH ROW
WHEN (NEW.audit_id IS NULL)
BEGIN
  :NEW.audit_id := seq_audit_log.NEXTVAL;
END;
/

-- ---------- View: model registry (model version + its experiment metrics) ----------
CREATE OR REPLACE VIEW v_model_registry AS
SELECT mv.mv_id, m.project_id, m.algorithm, mv.version_no, mv.status,
       e.experiment_id, e.dataset_version_id, e.accuracy, e.precision_score,
       e.recall_score, e.f1_score, e.training_time_sec, e.trigger_source,
       e.hyperparams, mv.created_at
FROM model_versions mv
JOIN ml_models m   ON m.model_id = mv.model_id
JOIN experiments e ON e.experiment_id = mv.experiment_id;
/

-- ---------- PL/SQL function: label PM2.5 into a pollution class ----------
CREATE OR REPLACE FUNCTION fn_pollution_level(p_pm25 NUMBER) RETURN VARCHAR2 DETERMINISTIC IS
BEGIN
  IF p_pm25 IS NULL THEN RETURN NULL; END IF;
  IF p_pm25 <= 30 THEN RETURN 'GOOD';
  ELSIF p_pm25 <= 60 THEN RETURN 'MODERATE';
  ELSE RETURN 'POOR';
  END IF;
END;
/

-- ---------- Trigger: derive the target label inside the database ----------
CREATE OR REPLACE TRIGGER trg_env_level
BEFORE INSERT OR UPDATE OF pm25 ON env_measurements
FOR EACH ROW
BEGIN
  :NEW.pollution_level := fn_pollution_level(:NEW.pm25);
END;
/

-- ---------- Procedure: create the next version number of a dataset ----------
CREATE OR REPLACE PROCEDURE sp_create_dataset_version(
  p_dataset_id IN NUMBER, p_notes IN VARCHAR2, p_version_id OUT NUMBER) IS
  v_no NUMBER;
BEGIN
  SELECT NVL(MAX(version_no), 0) + 1 INTO v_no
    FROM dataset_versions WHERE dataset_id = p_dataset_id;
  INSERT INTO dataset_versions(dataset_id, version_no, notes)
  VALUES (p_dataset_id, v_no, p_notes)
  RETURNING version_id INTO p_version_id;
END;
/

CREATE OR REPLACE PROCEDURE sp_refresh_row_count(p_version_id IN NUMBER) IS
BEGIN
  UPDATE dataset_versions
     SET row_count = (SELECT COUNT(*) FROM env_measurements WHERE version_id = p_version_id)
   WHERE version_id = p_version_id;
END;
/

-- ---------- Procedure: deploy a model version (transactional) ----------
CREATE OR REPLACE PROCEDURE sp_deploy_model(
  p_mv_id IN NUMBER, p_baseline_error IN NUMBER, p_deployment_id OUT NUMBER) IS
  v_project NUMBER;
  v_status  VARCHAR2(10);
BEGIN
  SAVEPOINT sp_deploy_start;
  SELECT m.project_id, mv.status INTO v_project, v_status
    FROM model_versions mv JOIN ml_models m ON m.model_id = mv.model_id
   WHERE mv.mv_id = p_mv_id;
  IF v_status = 'RETIRED' THEN
    RAISE_APPLICATION_ERROR(-20001, 'A retired model version cannot be deployed.');
  END IF;
  -- the previous active deployment of this project is retired and its model archived
  FOR r IN (SELECT deployment_id, mv_id FROM deployments
             WHERE project_id = v_project AND status = 'ACTIVE') LOOP
    UPDATE deployments SET status = 'RETIRED', retired_at = SYSTIMESTAMP
     WHERE deployment_id = r.deployment_id;
    UPDATE model_versions SET status = 'ARCHIVED' WHERE mv_id = r.mv_id;
  END LOOP;
  INSERT INTO deployments(mv_id, project_id, baseline_error, status)
  VALUES (p_mv_id, v_project, p_baseline_error, 'ACTIVE')
  RETURNING deployment_id INTO p_deployment_id;
  UPDATE model_versions SET status = 'DEPLOYED' WHERE mv_id = p_mv_id;
EXCEPTION
  WHEN OTHERS THEN
    ROLLBACK TO sp_deploy_start;
    RAISE;
END;
/

-- ---------- Procedure: retire a model version ----------
CREATE OR REPLACE PROCEDURE sp_retire_model(p_mv_id IN NUMBER) IS
BEGIN
  UPDATE deployments SET status = 'RETIRED', retired_at = SYSTIMESTAMP
   WHERE mv_id = p_mv_id AND status = 'ACTIVE';
  UPDATE model_versions SET status = 'RETIRED' WHERE mv_id = p_mv_id;
END;
/

-- ---------- Trigger: audit every model lifecycle change ----------
CREATE OR REPLACE TRIGGER trg_model_audit
AFTER INSERT OR UPDATE OF status ON model_versions
FOR EACH ROW
BEGIN
  IF INSERTING THEN
    INSERT INTO audit_log(table_name, record_id, action, new_value)
    VALUES ('MODEL_VERSIONS', :NEW.mv_id, 'REGISTERED', :NEW.status);
  ELSIF :OLD.status <> :NEW.status THEN
    INSERT INTO audit_log(table_name, record_id, action, old_value, new_value)
    VALUES ('MODEL_VERSIONS', :NEW.mv_id, 'STATUS_CHANGE', :OLD.status, :NEW.status);
  END IF;
END;
/

-- ---------- Trigger: classify every monitoring check (OK / WARNING / CRITICAL) ----------
CREATE OR REPLACE TRIGGER trg_monitor_alert
BEFORE INSERT ON monitoring_logs
FOR EACH ROW
DECLARE
  v_base NUMBER := 0;
  v_rise NUMBER;
BEGIN
  SELECT NVL(baseline_error, 0) INTO v_base
    FROM deployments WHERE deployment_id = :NEW.deployment_id;
  v_rise := :NEW.error_rate - v_base;
  IF v_rise >= 0.25 OR :NEW.drift_score >= 1.0 THEN
    :NEW.alert_level := 'CRITICAL';
  ELSIF v_rise >= 0.07 OR :NEW.drift_score >= 0.5 THEN
    :NEW.alert_level := 'WARNING';
  ELSE
    :NEW.alert_level := 'OK';
  END IF;
  :NEW.message := 'Error ' || ROUND(:NEW.error_rate * 100, 1) || '% (baseline '
               || ROUND(v_base * 100, 1) || '%), drift ' || ROUND(:NEW.drift_score, 2)
               || ' on ' || :NEW.drifted_feature;
END;
/
