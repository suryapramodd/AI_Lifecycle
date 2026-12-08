-- Oracle 11g compatible. Additive migration; preserves all existing air tables/data.
CREATE TABLE quality_datasets (
 dataset_id NUMBER PRIMARY KEY,
 kind VARCHAR2(10) NOT NULL,
 dataset_name VARCHAR2(120) NOT NULL,
 row_count NUMBER NOT NULL,
 created_at DATE DEFAULT SYSDATE NOT NULL,
 CONSTRAINT ck_quality_kind CHECK (kind IN ('water','soil'))
);
CREATE SEQUENCE seq_quality_datasets START WITH 1 INCREMENT BY 1;
CREATE OR REPLACE TRIGGER trg_quality_datasets BEFORE INSERT ON quality_datasets FOR EACH ROW BEGIN IF :NEW.dataset_id IS NULL THEN SELECT seq_quality_datasets.NEXTVAL INTO :NEW.dataset_id FROM dual; END IF; END;
/
CREATE TABLE quality_samples (
 sample_id NUMBER PRIMARY KEY,
 dataset_id NUMBER NOT NULL REFERENCES quality_datasets(dataset_id),
 payload CLOB NOT NULL
);
CREATE SEQUENCE seq_quality_samples START WITH 1 INCREMENT BY 1;
CREATE OR REPLACE TRIGGER trg_quality_samples BEFORE INSERT ON quality_samples FOR EACH ROW BEGIN IF :NEW.sample_id IS NULL THEN SELECT seq_quality_samples.NEXTVAL INTO :NEW.sample_id FROM dual; END IF; END;
/
CREATE TABLE quality_models (
 model_id NUMBER PRIMARY KEY,
 dataset_id NUMBER NOT NULL REFERENCES quality_datasets(dataset_id),
 algorithm VARCHAR2(50) NOT NULL,
 accuracy NUMBER, f1_score NUMBER, precision_score NUMBER, recall_score NUMBER,
 model_blob BLOB NOT NULL,
 is_active NUMBER(1) DEFAULT 0 NOT NULL,
 created_at DATE DEFAULT SYSDATE NOT NULL
);
CREATE SEQUENCE seq_quality_models START WITH 1 INCREMENT BY 1;
CREATE OR REPLACE TRIGGER trg_quality_models BEFORE INSERT ON quality_models FOR EACH ROW BEGIN IF :NEW.model_id IS NULL THEN SELECT seq_quality_models.NEXTVAL INTO :NEW.model_id FROM dual; END IF; END;
/
CREATE TABLE quality_checks (
 check_id NUMBER PRIMARY KEY,
 model_id NUMBER NOT NULL REFERENCES quality_models(model_id),
 dataset_id NUMBER NOT NULL REFERENCES quality_datasets(dataset_id),
 f1_score NUMBER NOT NULL,
 row_count NUMBER NOT NULL,
 checked_at DATE DEFAULT SYSDATE NOT NULL
);
CREATE SEQUENCE seq_quality_checks START WITH 1 INCREMENT BY 1;
CREATE OR REPLACE TRIGGER trg_quality_checks BEFORE INSERT ON quality_checks FOR EACH ROW BEGIN IF :NEW.check_id IS NULL THEN SELECT seq_quality_checks.NEXTVAL INTO :NEW.check_id FROM dual; END IF; END;
/
-- ===== Phase 2: full lifecycle for water/soil (additive, safe to re-run) =====
ALTER TABLE quality_datasets ADD (notes VARCHAR2(400));
ALTER TABLE quality_models ADD (hyperparams VARCHAR2(1000));
ALTER TABLE quality_models ADD (trigger_source VARCHAR2(20) DEFAULT 'MANUAL');
ALTER TABLE quality_models ADD (status VARCHAR2(12) DEFAULT 'TRAINED');
ALTER TABLE quality_models ADD (training_time_sec NUMBER);
ALTER TABLE quality_checks ADD (deployment_id NUMBER);
ALTER TABLE quality_checks ADD (error_rate NUMBER);
ALTER TABLE quality_checks ADD (drift_score NUMBER);
ALTER TABLE quality_checks ADD (drifted_feature VARCHAR2(40));
ALTER TABLE quality_checks ADD (alert_level VARCHAR2(10));
ALTER TABLE quality_checks ADD (message VARCHAR2(400));
CREATE TABLE quality_deployments (
 deployment_id NUMBER PRIMARY KEY,
 kind VARCHAR2(10) NOT NULL,
 model_id NUMBER NOT NULL REFERENCES quality_models(model_id),
 baseline_error NUMBER,
 status VARCHAR2(10) DEFAULT 'ACTIVE' NOT NULL,
 deployed_at DATE DEFAULT SYSDATE NOT NULL,
 retired_at DATE
);
CREATE SEQUENCE seq_quality_deployments START WITH 1 INCREMENT BY 1;
CREATE OR REPLACE TRIGGER trg_quality_deployments BEFORE INSERT ON quality_deployments FOR EACH ROW BEGIN IF :NEW.deployment_id IS NULL THEN SELECT seq_quality_deployments.NEXTVAL INTO :NEW.deployment_id FROM dual; END IF; END;
/
CREATE TABLE quality_recommendations (
 rec_id NUMBER PRIMARY KEY,
 kind VARCHAR2(10) NOT NULL,
 algorithm VARCHAR2(50) NOT NULL,
 hyperparams VARCHAR2(1000),
 predicted_f1 NUMBER,
 reason VARCHAR2(400),
 status VARCHAR2(10) DEFAULT 'NEW' NOT NULL,
 created_at DATE DEFAULT SYSDATE NOT NULL
);
CREATE SEQUENCE seq_quality_recommendations START WITH 1 INCREMENT BY 1;
CREATE OR REPLACE TRIGGER trg_quality_recs BEFORE INSERT ON quality_recommendations FOR EACH ROW BEGIN IF :NEW.rec_id IS NULL THEN SELECT seq_quality_recommendations.NEXTVAL INTO :NEW.rec_id FROM dual; END IF; END;
/
CREATE TABLE quality_audit (
 audit_id NUMBER PRIMARY KEY,
 kind VARCHAR2(10),
 table_name VARCHAR2(40),
 record_id NUMBER,
 action VARCHAR2(30),
 old_value VARCHAR2(100),
 new_value VARCHAR2(100),
 changed_at DATE DEFAULT SYSDATE NOT NULL
);
CREATE SEQUENCE seq_quality_audit START WITH 1 INCREMENT BY 1;
CREATE OR REPLACE TRIGGER trg_quality_audit_id BEFORE INSERT ON quality_audit FOR EACH ROW BEGIN IF :NEW.audit_id IS NULL THEN SELECT seq_quality_audit.NEXTVAL INTO :NEW.audit_id FROM dual; END IF; END;
/
CREATE OR REPLACE TRIGGER trg_quality_model_audit AFTER INSERT OR UPDATE OF status ON quality_models FOR EACH ROW BEGIN IF INSERTING THEN INSERT INTO quality_audit(table_name, record_id, action, new_value) VALUES ('QUALITY_MODELS', :NEW.model_id, 'REGISTERED', :NEW.status); ELSIF :OLD.status <> :NEW.status THEN INSERT INTO quality_audit(table_name, record_id, action, old_value, new_value) VALUES ('QUALITY_MODELS', :NEW.model_id, 'STATUS_CHANGE', :OLD.status, :NEW.status); END IF; END;
/
-- ===== Phase 3: projects for water/soil (additive, safe to re-run) =====
CREATE TABLE quality_projects (
 project_id NUMBER PRIMARY KEY,
 kind VARCHAR2(10) NOT NULL,
 project_name VARCHAR2(120) NOT NULL,
 description VARCHAR2(400),
 created_at DATE DEFAULT SYSDATE NOT NULL,
 CONSTRAINT ck_quality_proj_kind CHECK (kind IN ('water','soil')),
 CONSTRAINT uq_quality_project UNIQUE (kind, project_name)
);
CREATE SEQUENCE seq_quality_projects START WITH 1 INCREMENT BY 1;
CREATE OR REPLACE TRIGGER trg_quality_projects BEFORE INSERT ON quality_projects FOR EACH ROW BEGIN IF :NEW.project_id IS NULL THEN SELECT seq_quality_projects.NEXTVAL INTO :NEW.project_id FROM dual; END IF; END;
/
ALTER TABLE quality_datasets ADD (project_id NUMBER);
ALTER TABLE quality_recommendations ADD (project_id NUMBER);
