# IntelliDQ — Intelligent Data Quality Monitoring and Automated Data Cleansing Platform

IntelliDQ is a full-stack enterprise data quality engineering platform built for M.Sc. Computer Science research and production-ready analytical workflows. It automates dataset profiling, multi-dimensional data quality assessment, machine learning anomaly detection, human-in-the-loop data cleaning with version lineage, statistical data drift monitoring, and multi-format PDF/Excel/CSV reporting.

---

## Architecture & Technology Stack

- **Frontend:** React 18, Vite, Tailwind CSS v4, Plotly.js (`react-plotly.js`), Axios, React Router, Lucide Icons
- **Backend:** Python 3.12, Django 5.2, Django REST Framework, SimpleJWT, `drf-spectacular` (OpenAPI 3 / Swagger UI)
- **Database:** PostgreSQL (normalized 10-table schema + AuditLog)
- **Data Science & Validation:** Pandas, NumPy, SciPy, Great Expectations, Custom Rule Engine
- **Machine Learning:** Scikit-learn (Isolation Forest, Local Outlier Factor), Statistical IQR & Z-Score detection
- **File Processing & Reporting:** OpenPyXL, Python CSV, ReportLab (PDF)
- **Deployment:** Docker, Docker Compose, Gunicorn, WhiteNoise, Nginx

---

## Core Modules

1. **User Authentication & RBAC (`apps/accounts`)**: Registration, login (username or email), JWT token rotation & logout blacklisting, profile management, and role-based access control (`admin`, `analyst`, `viewer`).
2. **Dataset Upload & Versioning (`apps/datasets`)**: CSV and Excel (`.xlsx`) upload with strict extension, size, magic-byte/MIME, and parseability validation. Preserves original files immutably under `backend/storage/datasets/originals/` separately from relational metadata.
3. **Automated Data Profiling (`apps/profiling`)**: Row/column counts, semantic type inference, missing/unique counts, duplicates, mean/median/mode/std/min/max/quartiles/skewness, numerical histograms, categorical distributions, and Pearson/Spearman correlation matrices.
4. **Data Quality Assessment & Configurable Scoring Engine (`apps/quality`)**:
   - Detects missing values, duplicate records, invalid values, inconsistent formats, out-of-range values, and Great Expectations validation failures.
   - Computes configurable weighted score:
     $$\text{DQ Score} = w_C C + w_U U + w_V V + w_S S + w_A A$$
     Default weights: $0.25C + 0.20U + 0.20V + 0.20S + 0.15A$ (each dimension bounded in $[0, 100]$).
   - **Accuracy Limitation Note:** Without an external authoritative ground-truth reference, dimension `A` measures *rule-based accuracy-related validation* (domain bounds, schema expectations, and statistical plausibility) rather than verified real-world factual truth.
5. **ML Anomaly Detection (`apps/anomalies`)**: Runs Isolation Forest, Local Outlier Factor (LOF), IQR fences, and Z-score detection. Computes composite anomaly scores, lists affected columns and human-readable explanations, and supports analyst review (`pending`, `confirmed`, `dismissed`, `false_positive`) without ever auto-deleting records.
6. **Intelligent Data Cleaning (`apps/cleaning`)**: Generates smart cleaning recommendations and supports custom operations (missing-value imputation, duplicate removal, dtype correction, date standardization, categorical standardization, invalid-value handling, outlier treatment). Provides before/after preview diffs and projected DQ score lift, approve/reject controls, and generates a brand-new cleaned `DatasetVersion` while preserving the original upload.
7. **Data Drift Monitoring (`apps/drift`)**: Compares reference vs target dataset versions using Population Stability Index (PSI), Kolmogorov-Smirnov (KS) test, Chi-Square test, missing-rate delta comparison, distribution overlays, and severity alerts (`none`, `moderate`, `significant`).
8. **Analytics Dashboard (`apps/dashboard`)**: Aggregated KPI cards, 5-dimension radar chart, dataset score bars, issue breakdown, before-and-after cleaning ROI chart, and audit history.
9. **Multi-Format Reports (`apps/reports`)**: Generates downloadable PDF (ReportLab), Excel (OpenPyXL), and CSV reports for Profiling, Quality Assessment, Anomaly Detection, Data Drift, Cleaning History, and Before-and-After Comparisons.

---

## Database Setup (PostgreSQL)

Ensure PostgreSQL is running locally on port `5432`, then create the database and user using `psql`:

```powershell
& "C:\Program Files\PostgreSQL\18\bin\psql.exe" -U postgres -c "CREATE USER intellidq_user WITH PASSWORD 'your_strong_password';"
& "C:\Program Files\PostgreSQL\18\bin\psql.exe" -U postgres -c "CREATE DATABASE intellidq OWNER intellidq_user;"
& "C:\Program Files\PostgreSQL\18\bin\psql.exe" -U postgres -c "GRANT ALL PRIVILEGES ON DATABASE intellidq TO intellidq_user;"
```

Copy `.env.example` to `.env` and fill in `DJANGO_SECRET_KEY`, `DB_NAME`, `DB_USER`, and `DB_PASSWORD`.

---

## Running Locally on Windows PowerShell

### 1. Backend Setup

```powershell
# From project root
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt

Copy-Item .env.example .env
# Edit .env with your PostgreSQL credentials and secret key

cd backend
python manage.py migrate
python manage.py createsuperuser
python manage.py runserver 8000
```

API Swagger documentation will be available at `http://localhost:8000/api/docs/` and health check at `http://localhost:8000/api/health/`.

### 2. Frontend Setup (new PowerShell terminal)

```powershell
cd frontend
npm install
npm run dev
```

Open `http://localhost:5173` in your browser.

---

## Running Automated Tests

```powershell
cd backend
# Using SQLite for isolated fast test runs:
$env:DB_ENGINE="django.db.backends.sqlite3"
$env:DB_NAME="test_intellidq.sqlite3"
..\.venv\Scripts\python.exe -m pytest

# Or run against PostgreSQL (requires createdb permissions for test DB):
Remove-Item Env:DB_ENGINE -ErrorAction SilentlyContinue
..\.venv\Scripts\python.exe -m pytest
```

---

## Docker Deployment

```powershell
Copy-Item .env.example .env
# Edit .env and set DJANGO_SECRET_KEY and DB_PASSWORD

docker compose up --build -d
```

- Frontend (Nginx + React): `http://localhost:3000`
- Backend API & Swagger Docs: `http://localhost:8000/api/docs/`
- Health Check: `http://localhost:8000/api/health/`

---

## Known Limitations

1. **Rule-Based Accuracy vs. Ground-Truth Accuracy:** Standalone uploaded files cannot be cross-checked against external authoritative sources; therefore, dimension `A` reflects rule-based validation conformance rather than ground-truth factual correctness.
2. **Synchronous Processing:** Profiling, ML anomaly detection, and cleaning execute synchronously within request workers. For multi-million-row enterprise files, offloading execution to a Celery/Redis task queue is recommended as future work.
3. **Anomaly Detection on Non-Numeric Datasets:** Isolation Forest, LOF, IQR, and Z-score require at least 3 rows and 1 non-constant numerical feature; purely categorical datasets gracefully return zero numeric anomalies.
