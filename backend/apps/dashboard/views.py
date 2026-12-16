"""Aggregated Analytics Dashboard API backed by real PostgreSQL & analytical results."""

from django.db.models import Q
from rest_framework import permissions
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.anomalies.models import AnomalyResult
from apps.cleaning.models import CleaningOperation
from apps.core.json_utils import sanitize_for_json
from apps.core.models import AuditLog
from apps.datasets.models import Dataset, DatasetVersion
from apps.drift.models import DriftResult
from apps.profiling.models import ProfilingResult
from apps.quality.models import QualityAssessment, QualityIssue


class DashboardSummaryView(APIView):
    """Return real-time KPI metrics, chart series, and improvement tracking for the user."""

    permission_classes = [permissions.IsAuthenticated]

    def get(self, request):
        user = request.user
        is_admin = getattr(user, "role", None) == "admin" or user.is_superuser
        dataset_id = request.query_params.get("dataset_id")

        datasets_qs = Dataset.objects.filter(is_archived=False)
        if not is_admin:
            datasets_qs = datasets_qs.filter(owner=user)
        if dataset_id:
            datasets_qs = datasets_qs.filter(id=dataset_id)

        dataset_ids = list(datasets_qs.values_list("id", flat=True))
        total_datasets = len(dataset_ids)

        # Latest version per dataset for headline KPIs
        latest_versions = []
        for ds in datasets_qs.prefetch_related("versions"):
            lv = ds.versions.order_by("-version_number").first()
            if lv:
                latest_versions.append(lv)
        latest_version_ids = [v.id for v in latest_versions]

        total_records_analysed = sum(v.row_count for v in latest_versions)

        # Latest profiling metrics
        profiles = list(ProfilingResult.objects.filter(dataset_version_id__in=latest_version_ids))
        total_cells = sum(max(p.row_count * p.column_count, 1) for p in profiles)
        total_missing_cells = sum(p.missing_cells_count for p in profiles)
        missing_pct = round((total_missing_cells / max(total_cells, 1)) * 100.0, 2) if profiles else 0.0
        duplicate_count = sum(p.duplicate_row_count for p in profiles)

        # Latest quality assessment per latest version
        latest_assessments = []
        for vid in latest_version_ids:
            qa = QualityAssessment.objects.filter(dataset_version_id=vid).order_by("-created_at").first()
            if qa:
                latest_assessments.append(qa)

        overall_quality_score = (
            round(sum(q.overall_dq_score for q in latest_assessments) / len(latest_assessments), 2)
            if latest_assessments
            else None
        )
        invalid_record_count = sum(q.invalid_records_count for q in latest_assessments)

        # Dimension averages for radar / bar chart
        dimension_averages = {
            "completeness": round(sum(q.completeness_score for q in latest_assessments) / len(latest_assessments), 2)
            if latest_assessments
            else 0.0,
            "uniqueness": round(sum(q.uniqueness_score for q in latest_assessments) / len(latest_assessments), 2)
            if latest_assessments
            else 0.0,
            "validity": round(sum(q.validity_score for q in latest_assessments) / len(latest_assessments), 2)
            if latest_assessments
            else 0.0,
            "consistency": round(sum(q.consistency_score for q in latest_assessments) / len(latest_assessments), 2)
            if latest_assessments
            else 0.0,
            "accuracy_validation": round(
                sum(q.accuracy_validation_score for q in latest_assessments) / len(latest_assessments), 2
            )
            if latest_assessments
            else 0.0,
        }

        # Issue type breakdown across latest assessments
        assessment_ids = [q.id for q in latest_assessments]
        issues = list(QualityIssue.objects.filter(assessment_id__in=assessment_ids))
        issue_type_counts = {}
        severity_counts = {"low": 0, "medium": 0, "high": 0, "critical": 0}
        for iss in issues:
            issue_type_counts[iss.issue_type] = issue_type_counts.get(iss.issue_type, 0) + 1
            severity_counts[iss.severity] = severity_counts.get(iss.severity, 0) + 1

        # Anomaly count across latest versions
        anomaly_count = AnomalyResult.objects.filter(dataset_version_id__in=latest_version_ids).count()

        # Drift status
        drift_qs = DriftResult.objects.filter(
            Q(reference_version__dataset_id__in=dataset_ids)
            | Q(target_version__dataset_id__in=dataset_ids)
        ).order_by("-created_at")
        latest_drift = drift_qs.first()
        drift_status = latest_drift.overall_drift_status if latest_drift else "none"

        # Quality improvement after cleaning (original v1 vs latest cleaned version per dataset)
        cleaning_improvements = []
        for ds in datasets_qs:
            orig_ver = ds.versions.filter(is_original=True).order_by("version_number").first()
            cleaned_ver = ds.versions.filter(is_original=False).order_by("-version_number").first()
            if orig_ver and cleaned_ver:
                qa_before = QualityAssessment.objects.filter(dataset_version=orig_ver).order_by("-created_at").first()
                qa_after = QualityAssessment.objects.filter(dataset_version=cleaned_ver).order_by("-created_at").first()
                if qa_before and qa_after:
                    cleaning_improvements.append(
                        {
                            "dataset_id": str(ds.id),
                            "dataset_name": ds.name,
                            "before_version": orig_ver.version_number,
                            "after_version": cleaned_ver.version_number,
                            "score_before": qa_before.overall_dq_score,
                            "score_after": qa_after.overall_dq_score,
                            "improvement": round(qa_after.overall_dq_score - qa_before.overall_dq_score, 2),
                        }
                    )

        avg_improvement = (
            round(
                sum(c["improvement"] for c in cleaning_improvements) / len(cleaning_improvements), 2
            )
            if cleaning_improvements
            else 0.0
        )

        # Per-dataset score overview for bar chart
        dataset_scores = []
        for qa in latest_assessments:
            dataset_scores.append(
                {
                    "dataset_id": str(qa.dataset_version.dataset_id),
                    "dataset_name": qa.dataset_version.dataset.name,
                    "version_number": qa.dataset_version.version_number,
                    "overall_dq_score": qa.overall_dq_score,
                    "completeness": qa.completeness_score,
                    "uniqueness": qa.uniqueness_score,
                    "validity": qa.validity_score,
                    "consistency": qa.consistency_score,
                    "accuracy": qa.accuracy_validation_score,
                }
            )

        # Recent cleaning & audit activity
        audit_qs = AuditLog.objects.select_related("user")
        if not is_admin:
            audit_qs = audit_qs.filter(user=user)
        recent_activity = [
            {
                "id": str(a.id),
                "action": a.action,
                "resource_type": a.resource_type,
                "resource_id": a.resource_id,
                "username": a.user.username if a.user else "system",
                "created_at": a.created_at.isoformat(),
            }
            for a in audit_qs[:10]
        ]

        total_cleaning_applied = CleaningOperation.objects.filter(
            dataset_id__in=dataset_ids, status=CleaningOperation.Status.APPLIED
        ).count()

        return Response(
            sanitize_for_json(
                {
                    "kpis": {
                        "total_datasets": total_datasets,
                        "total_records_analysed": total_records_analysed,
                        "overall_quality_score": overall_quality_score,
                        "missing_value_percentage": missing_pct,
                        "duplicate_count": duplicate_count,
                        "invalid_record_count": invalid_record_count,
                        "anomaly_count": anomaly_count,
                        "data_drift_status": drift_status,
                        "quality_improvement_after_cleaning": avg_improvement,
                        "cleaning_operations_applied": total_cleaning_applied,
                    },
                    "dimension_averages": dimension_averages,
                    "dataset_scores": dataset_scores,
                    "issue_type_counts": issue_type_counts,
                    "severity_counts": severity_counts,
                    "cleaning_improvements": cleaning_improvements,
                    "recent_activity": recent_activity,
                }
            )
        )
