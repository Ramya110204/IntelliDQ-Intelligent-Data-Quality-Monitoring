"""Comprehensive automated integration and unit tests for IntelliDQ."""

from pathlib import Path
from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse
import pytest

from apps.quality.scoring_engine import DataQualityScoringEngine, DimensionMetrics


@pytest.mark.django_db
def test_health_check(api_client):
    res = api_client.get("/api/health/")
    assert res.status_code == 200
    assert res.data["status"] == "healthy"


@pytest.mark.django_db
def test_auth_register_login_profile_weights_and_logout(api_client):
    reg_res = api_client.post(
        "/api/v1/auth/register/",
        {
            "username": "msc_student",
            "email": "student@university.edu",
            "password": "ComplexPass987!",
            "password_confirm": "ComplexPass987!",
            "first_name": "Asha",
            "last_name": "Patel",
        },
        format="json",
    )
    assert reg_res.status_code == 201
    assert "access" in reg_res.data
    assert reg_res.data["user"]["role"] == "analyst"

    # Login via email
    login_res = api_client.post(
        "/api/v1/auth/login/",
        {"username": "student@university.edu", "password": "ComplexPass987!"},
        format="json",
    )
    assert login_res.status_code == 200
    access = login_res.data["access"]
    refresh = login_res.data["refresh"]

    api_client.credentials(HTTP_AUTHORIZATION=f"Bearer {access}")
    prof_res = api_client.get("/api/v1/auth/profile/")
    assert prof_res.status_code == 200
    assert prof_res.data["username"] == "msc_student"

    # Invalid weights (don't sum to 1.0) must be rejected
    bad_weights = api_client.patch(
        "/api/v1/auth/profile/",
        {
            "default_dq_weights": {
                "completeness": 0.5,
                "uniqueness": 0.5,
                "validity": 0.5,
                "consistency": 0.1,
                "accuracy": 0.1,
            }
        },
        format="json",
    )
    assert bad_weights.status_code == 400

    # Valid custom weights
    good_weights = api_client.patch(
        "/api/v1/auth/profile/",
        {
            "default_dq_weights": {
                "completeness": 0.30,
                "uniqueness": 0.20,
                "validity": 0.20,
                "consistency": 0.15,
                "accuracy": 0.15,
            }
        },
        format="json",
    )
    assert good_weights.status_code == 200
    assert good_weights.data["default_dq_weights"]["completeness"] == 0.3

    logout_res = api_client.post("/api/v1/auth/logout/", {"refresh": refresh}, format="json")
    assert logout_res.status_code == 200


@pytest.mark.django_db
def test_invalid_file_rejection_and_xlsx_upload(api_client, analyst_user, controlled_xlsx_file):
    api_client.force_authenticate(user=analyst_user)

    # 1. Unsupported extension
    bad_ext = SimpleUploadedFile("script.exe", b"MZbinary", content_type="application/octet-stream")
    r1 = api_client.post("/api/v1/datasets/upload/", {"file": bad_ext}, format="multipart")
    assert r1.status_code == 400

    # 2. Binary disguised as .csv
    fake_csv = SimpleUploadedFile("fake.csv", b"%PDF-1.4\x00binary", content_type="text/csv")
    r2 = api_client.post("/api/v1/datasets/upload/", {"file": fake_csv}, format="multipart")
    assert r2.status_code == 400

    # 3. Empty file
    empty_csv = SimpleUploadedFile("empty.csv", b"", content_type="text/csv")
    r3 = api_client.post("/api/v1/datasets/upload/", {"file": empty_csv}, format="multipart")
    assert r3.status_code == 400

    # 4. Valid XLSX upload
    r4 = api_client.post(
        "/api/v1/datasets/upload/",
        {"file": controlled_xlsx_file, "name": "Customer Spend"},
        format="multipart",
    )
    assert r4.status_code == 201
    assert r4.data["dataset"]["file_format"] == "xlsx"
    assert r4.data["version"]["row_count"] == 8
    assert r4.data["version"]["is_original"] is True


@pytest.mark.django_db
def test_permissions_and_cross_user_isolation(api_client, analyst_user, other_user, viewer_user, controlled_xlsx_file):
    # Viewer cannot upload
    api_client.force_authenticate(user=viewer_user)
    r_view = api_client.post("/api/v1/datasets/upload/", {"file": controlled_xlsx_file}, format="multipart")
    assert r_view.status_code == 403

    # Analyst1 uploads
    controlled_xlsx_file.seek(0)
    api_client.force_authenticate(user=analyst_user)
    r_up = api_client.post("/api/v1/datasets/upload/", {"file": controlled_xlsx_file}, format="multipart")
    assert r_up.status_code == 201
    ds_id = r_up.data["dataset"]["id"]
    ver_id = r_up.data["version"]["id"]

    # Analyst2 cannot view or profile Analyst1's dataset
    api_client.force_authenticate(user=other_user)
    assert api_client.get(f"/api/v1/datasets/{ds_id}/").status_code == 404
    assert api_client.get(f"/api/v1/datasets/versions/{ver_id}/preview/").status_code == 403
    assert api_client.post(f"/api/v1/profiling/versions/{ver_id}/").status_code == 403


def test_scoring_engine_formula_exactness():
    engine = DataQualityScoringEngine()
    res = engine.calculate(
        DimensionMetrics(
            completeness=80.0,
            uniqueness=90.0,
            validity=70.0,
            consistency=60.0,
            accuracy_validation=100.0,
        )
    )
    # 0.25*80 + 0.20*90 + 0.20*70 + 0.20*60 + 0.15*100 = 20 + 18 + 14 + 12 + 15 = 79.0
    assert res["overall_dq_score"] == 79.0
    assert "ground-truth" in res["methodology_notes"].lower()


@pytest.mark.django_db
def test_full_dq_pipeline_profiling_quality_anomaly_cleaning_reports_and_dashboard(
    api_client, analyst_user, controlled_dirty_csv_file
):
    api_client.force_authenticate(user=analyst_user)

    # 1. Upload controlled dirty dataset
    up_res = api_client.post(
        "/api/v1/datasets/upload/",
        {"file": controlled_dirty_csv_file, "name": "Employees Dirty"},
        format="multipart",
    )
    assert up_res.status_code == 201
    ds_id = up_res.data["dataset"]["id"]
    v1_id = up_res.data["version"]["id"]

    # Preview check
    prev_res = api_client.get(f"/api/v1/datasets/versions/{v1_id}/preview/?page=1&page_size=5")
    assert prev_res.status_code == 200
    assert prev_res.data["total_rows"] == 12
    assert len(prev_res.data["rows"]) == 5

    # 2. Automated Profiling
    prof_res = api_client.post(f"/api/v1/profiling/versions/{v1_id}/", {}, format="json")
    assert prof_res.status_code == 200
    assert prof_res.data["row_count"] == 12
    assert prof_res.data["column_count"] == 7
    assert prof_res.data["duplicate_row_count"] == 1
    assert prof_res.data["missing_cells_count"] == 2
    assert len(prof_res.data["correlation_matrix"]["columns"]) >= 2

    # 3. Quality Assessment
    qa_res = api_client.post(f"/api/v1/quality/versions/{v1_id}/", {}, format="json")
    assert qa_res.status_code == 201
    score_before = qa_res.data["overall_dq_score"]
    assert 0 <= score_before < 100
    issue_types = {i["issue_type"] for i in qa_res.data["issues"]}
    assert "missing_value" in issue_types
    assert "duplicate_record" in issue_types
    assert "out_of_range" in issue_types
    assert "invalid_value" in issue_types
    assert "inconsistent_format" in issue_types

    # 4. ML Anomaly Detection (row 11 has income=950000, score=9999)
    anom_res = api_client.post(
        f"/api/v1/anomalies/versions/{v1_id}/",
        {"contamination": 0.1, "z_threshold": 2.5},
        format="json",
    )
    assert anom_res.status_code == 200
    assert anom_res.data["summary"]["anomalies_count"] >= 1
    flagged_indices = {a["row_index"] for a in anom_res.data["results"]}
    assert 11 in flagged_indices
    top_anom = anom_res.data["results"][0]
    assert top_anom["explanation"]
    assert len(top_anom["affected_columns"]) >= 1

    # Review anomaly (never auto-deletes)
    rev_res = api_client.patch(
        f"/api/v1/anomalies/{top_anom['id']}/review/",
        {"review_status": "confirmed", "reviewer_notes": "Verified data entry typo."},
        format="json",
    )
    assert rev_res.status_code == 200
    assert rev_res.data["review_status"] == "confirmed"

    # GET anomalies list after detection & review (ensures SQLite compatibility)
    anom_get_res = api_client.get(f"/api/v1/anomalies/versions/{v1_id}/")
    assert anom_get_res.status_code == 200
    assert anom_get_res.data["total_anomalies"] >= 1
    assert anom_get_res.data["status_counts"]["confirmed"] == 1

    # 5. Intelligent Cleaning Recommendations -> Preview -> Approve/Reject -> Apply
    rec_res = api_client.post(f"/api/v1/cleaning/versions/{v1_id}/", {}, format="json")
    assert rec_res.status_code == 201
    ops = rec_res.data
    assert len(ops) >= 4

    # Preview first 3 ops
    preview_clean = api_client.post(
        f"/api/v1/cleaning/versions/{v1_id}/preview/",
        {"operation_ids": [o["id"] for o in ops[:3]]},
        format="json",
    )
    assert preview_clean.status_code == 200
    assert "projected_score_after" in preview_clean.data

    # Approve all except outlier_treatment (reject outlier treatment to demonstrate selective review)
    approved_ids = []
    for o in ops:
        decision = "reject" if o["operation_type"] == "outlier_treatment" else "approve"
        dec_res = api_client.post(f"/api/v1/cleaning/operations/{o['id']}/{decision}/", {}, format="json")
        assert dec_res.status_code == 200
        if decision == "approve":
            approved_ids.append(o["id"])

    apply_res = api_client.post(
        f"/api/v1/cleaning/versions/{v1_id}/apply/",
        {"operation_ids": approved_ids},
        format="json",
    )
    assert apply_res.status_code == 201
    v2_id = apply_res.data["new_version_id"]
    score_after = apply_res.data["new_overall_dq_score"]
    assert apply_res.data["new_version"]["is_original"] is False
    assert apply_res.data["new_version"]["version_number"] == 2
    assert score_after > score_before

    # Verify original v1 file is still intact and has original 12 rows
    v1_preview_after = api_client.get(f"/api/v1/datasets/versions/{v1_id}/preview/")
    assert v1_preview_after.data["total_rows"] == 12

    # 6. Reports (PDF, XLSX, CSV)
    for rtype, fmt in [
        ("quality", "pdf"),
        ("before_after", "xlsx"),
        ("anomaly", "csv"),
        ("cleaning_history", "pdf"),
    ]:
        rep_res = api_client.post(
            "/api/v1/reports/",
            {
                "report_type": rtype,
                "report_format": fmt,
                "dataset_version_id": v2_id,
                "compare_version_id": v1_id,
            },
            format="json",
        )
        assert rep_res.status_code == 201
        dl_res = api_client.get(f"/api/v1/reports/{rep_res.data['id']}/download/")
        assert dl_res.status_code == 200
        content = b"".join(dl_res.streaming_content)
        assert len(content) > 100
        if fmt == "pdf":
            assert content.startswith(b"%PDF")

    # 7. Dashboard summary reflects real DB data
    dash_res = api_client.get("/api/v1/dashboard/summary/")
    assert dash_res.status_code == 200
    kpis = dash_res.data["kpis"]
    assert kpis["total_datasets"] == 1
    assert kpis["overall_quality_score"] == score_after
    assert kpis["quality_improvement_after_cleaning"] > 0


@pytest.mark.django_db
def test_data_drift_detection_psi_ks_chi2(
    api_client, analyst_user, controlled_xlsx_file, drifted_csv_file
):
    api_client.force_authenticate(user=analyst_user)

    r1 = api_client.post(
        "/api/v1/datasets/upload/",
        {"file": controlled_xlsx_file, "name": "Customers Baseline"},
        format="multipart",
    )
    assert r1.status_code == 201
    ref_ver_id = r1.data["version"]["id"]
    ds_id = r1.data["dataset"]["id"]

    r2 = api_client.post(
        f"/api/v1/datasets/{ds_id}/versions/upload/",
        {"file": drifted_csv_file, "notes": "Next month shifted batch"},
        format="multipart",
    )
    assert r2.status_code == 201
    target_ver_id = r2.data["id"]

    drift_res = api_client.post(
        "/api/v1/drift/",
        {
            "reference_version_id": ref_ver_id,
            "target_version_id": target_ver_id,
            "psi_threshold": 0.25,
        },
        format="json",
    )
    assert drift_res.status_code == 201
    assert drift_res.data["overall_drift_status"] == "significant"
    assert drift_res.data["drifted_columns_count"] >= 2
    assert len(drift_res.data["alerts"]) >= 1

    # Generate Drift PDF Report
    rep_res = api_client.post(
        "/api/v1/reports/",
        {
            "report_type": "drift",
            "report_format": "pdf",
            "drift_result_id": drift_res.data["id"],
        },
        format="json",
    )
    assert rep_res.status_code == 201


@pytest.mark.django_db
def test_openapi_schema_and_swagger_docs(api_client, analyst_user):
    api_client.force_authenticate(user=analyst_user)
    schema_res = api_client.get("/api/schema/")
    assert schema_res.status_code == 200
    docs_res = api_client.get("/api/docs/")
    assert docs_res.status_code == 200

