"""Report generation services for PDF (ReportLab), Excel (OpenPyXL), and CSV exports."""

import csv
from io import BytesIO, StringIO
from typing import Any, Dict, List, Tuple
import openpyxl
from openpyxl.styles import Font, PatternFill
from django.core.files.base import ContentFile
from django.utils import timezone
from reportlab.lib import colors
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import inch
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from apps.anomalies.models import AnomalyResult
from apps.anomalies.services import run_anomaly_detection_for_version
from apps.cleaning.models import CleaningOperation
from apps.core.exceptions import DatasetProcessingError
from apps.core.json_utils import sanitize_for_json
from apps.datasets.models import DatasetVersion
from apps.drift.models import DriftResult
from apps.profiling.models import ProfilingResult
from apps.profiling.services import run_profiling_for_version
from apps.quality.models import QualityAssessment
from apps.quality.services import run_quality_assessment_for_version
from apps.reports.models import Report


def _ensure_profile(version: DatasetVersion) -> ProfilingResult:
    existing = ProfilingResult.objects.filter(dataset_version=version).first()
    return existing if existing else run_profiling_for_version(version)


def _ensure_quality(version: DatasetVersion, user=None) -> QualityAssessment:
    existing = QualityAssessment.objects.prefetch_related("issues").filter(dataset_version=version).first()
    return existing if existing else run_quality_assessment_for_version(version, user=user)


def _collect_report_payload(
    *,
    report_type: str,
    version: DatasetVersion | None = None,
    compare_version: DatasetVersion | None = None,
    drift_result: DriftResult | None = None,
    user=None,
) -> Tuple[str, List[Tuple[str, Any]], List[str], List[List[Any]], str]:
    """
    Assemble normalized report sections:
    Returns (title, summary_kv_pairs, table_headers, table_rows, footer_notes).
    """
    notes = ""

    if report_type == Report.ReportType.PROFILING:
        if version is None:
            raise DatasetProcessingError("dataset_version is required for profiling report.")
        prof = _ensure_profile(version)
        title = f"Dataset Profiling Report - {version.dataset.name} (v{version.version_number})"
        summary = [
            ("Dataset", version.dataset.name),
            ("Version", f"v{version.version_number} ({'Original' if version.is_original else 'Cleaned'})"),
            ("Total Rows", prof.row_count),
            ("Total Columns", prof.column_count),
            ("Duplicate Rows", prof.duplicate_row_count),
            ("Missing Cells", f"{prof.missing_cells_count} ({prof.missing_cells_pct}%)"),
            ("Execution Time", f"{prof.execution_time_ms} ms"),
        ]
        headers = ["Column", "Type", "Missing (%)", "Unique (%)", "Mean", "Median", "Std Dev", "Min", "Max"]
        rows = [
            [
                c["name"],
                c["inferred_type"],
                f"{c['missing_count']} ({c['missing_pct']}%)",
                f"{c['unique_count']} ({c['unique_pct']}%)",
                c["mean"] if c["mean"] is not None else "-",
                c["median"] if c["median"] is not None else "-",
                c["std"] if c["std"] is not None else "-",
                c["min"] if c["min"] is not None else "-",
                c["max"] if c["max"] is not None else "-",
            ]
            for c in prof.column_profiles
        ]
        return title, summary, headers, rows, notes

    if report_type == Report.ReportType.QUALITY:
        if version is None:
            raise DatasetProcessingError("dataset_version is required for quality report.")
        qa = _ensure_quality(version, user=user)
        title = f"Data Quality Assessment Report - {version.dataset.name} (v{version.version_number})"
        summary = [
            ("Dataset", version.dataset.name),
            ("Version", f"v{version.version_number}"),
            ("Overall DQ Score", f"{qa.overall_dq_score} / 100"),
            ("Completeness (C)", f"{qa.completeness_score} / 100"),
            ("Uniqueness (U)", f"{qa.uniqueness_score} / 100"),
            ("Validity (V)", f"{qa.validity_score} / 100"),
            ("Consistency (S)", f"{qa.consistency_score} / 100"),
            ("Accuracy Validation (A)", f"{qa.accuracy_validation_score} / 100"),
            ("Total Issues", qa.total_issues_count),
            ("Invalid Records", qa.invalid_records_count),
        ]
        headers = ["Column", "Issue Type", "Severity", "Affected Rows", "Affected %", "Description", "Recommended Action"]
        rows = [
            [
                iss.column_name,
                iss.get_issue_type_display(),
                iss.severity.upper(),
                iss.affected_rows_count,
                f"{iss.affected_percentage}%",
                iss.description,
                iss.recommended_action,
            ]
            for iss in qa.issues.all()
        ]
        notes = qa.scoring_methodology_notes
        return title, summary, headers, rows, notes

    if report_type == Report.ReportType.ANOMALY:
        if version is None:
            raise DatasetProcessingError("dataset_version is required for anomaly report.")
        anomalies = list(AnomalyResult.objects.filter(dataset_version=version))
        if not anomalies:
            run_anomaly_detection_for_version(
                version,
                contamination=getattr(user, "anomaly_contamination", 0.05) if user else 0.05,
            )
            anomalies = list(AnomalyResult.objects.filter(dataset_version=version))
        title = f"Anomaly Detection Report - {version.dataset.name} (v{version.version_number})"
        summary = [
            ("Dataset", version.dataset.name),
            ("Version", f"v{version.version_number}"),
            ("Suspicious Records", len(anomalies)),
            ("Confirmed Anomalies", sum(1 for a in anomalies if a.review_status == "confirmed")),
            ("Pending Review", sum(1 for a in anomalies if a.review_status == "pending")),
            ("Dismissed / FP", sum(1 for a in anomalies if a.review_status in {"dismissed", "false_positive"})),
        ]
        headers = [
            "Row Index",
            "Composite Score",
            "IF Score",
            "LOF Score",
            "Methods Flagged",
            "Affected Columns",
            "Review Status",
            "Explanation",
        ]
        rows = [
            [
                a.row_index,
                a.composite_anomaly_score,
                a.isolation_forest_score,
                a.lof_score,
                ", ".join(a.methods_flagged or []),
                ", ".join(a.affected_columns or []),
                a.review_status.upper(),
                a.explanation,
            ]
            for a in anomalies
        ]
        notes = "Anomalies are never deleted automatically; human analyst review is preserved."
        return title, summary, headers, rows, notes

    if report_type == Report.ReportType.DRIFT:
        if drift_result is None:
            raise DatasetProcessingError("drift_result is required for drift report.")
        title = (
            f"Data Drift Report - {drift_result.reference_version.dataset.name} "
            f"v{drift_result.reference_version.version_number} vs "
            f"{drift_result.target_version.dataset.name} v{drift_result.target_version.version_number}"
        )
        summary = [
            ("Reference Dataset", f"{drift_result.reference_version.dataset.name} v{drift_result.reference_version.version_number}"),
            ("Target Dataset", f"{drift_result.target_version.dataset.name} v{drift_result.target_version.version_number}"),
            ("Overall Drift Status", drift_result.overall_drift_status.upper()),
            ("Drifted Columns", f"{drift_result.drifted_columns_count} / {drift_result.total_compared_columns}"),
            ("PSI Threshold", drift_result.psi_threshold_used),
            ("Active Alerts", len(drift_result.alerts or [])),
        ]
        headers = ["Column", "Type", "PSI", "KS Stat", "KS p-value", "Chi2 Stat", "Chi2 p-value", "Status"]
        rows = [
            [
                d["column"],
                d["feature_type"],
                d["psi"],
                d["ks_statistic"] if d["ks_statistic"] is not None else "-",
                d["ks_p_value"] if d["ks_p_value"] is not None else "-",
                d["chi2_statistic"] if d["chi2_statistic"] is not None else "-",
                d["chi2_p_value"] if d["chi2_p_value"] is not None else "-",
                d["drift_status"].upper(),
            ]
            for d in (drift_result.column_drift_details or [])
        ]
        notes = "PSI < 0.10: stable; 0.10–threshold: moderate drift; >= threshold: significant drift."
        return title, summary, headers, rows, notes

    if report_type == Report.ReportType.CLEANING_HISTORY:
        if version is None:
            raise DatasetProcessingError("dataset_version is required for cleaning history report.")
        ops = list(
            CleaningOperation.objects.select_related("source_version", "target_version", "approved_by")
            .filter(dataset=version.dataset)
            .order_by("-created_at")
        )
        title = f"Cleaning History Report - {version.dataset.name}"
        summary = [
            ("Dataset", version.dataset.name),
            ("Total Logged Operations", len(ops)),
            ("Applied Operations", sum(1 for o in ops if o.status == "applied")),
            ("Approved Pending Apply", sum(1 for o in ops if o.status == "approved")),
            ("Rejected Operations", sum(1 for o in ops if o.status == "rejected")),
        ]
        headers = [
            "Operation Type",
            "Column",
            "Source Ver",
            "Target Ver",
            "Status",
            "Est. Rows",
            "Actual Rows",
            "Approved By",
            "Reason",
        ]
        rows = [
            [
                op.get_operation_type_display(),
                op.column_name,
                f"v{op.source_version.version_number}",
                f"v{op.target_version.version_number}" if op.target_version else "-",
                op.status.upper(),
                op.estimated_rows_affected,
                op.actual_rows_affected if op.actual_rows_affected is not None else "-",
                op.approved_by.username if op.approved_by else "-",
                op.recommendation_reason,
            ]
            for op in ops
        ]
        return title, summary, headers, rows, notes

    if report_type == Report.ReportType.BEFORE_AFTER:
        if version is None:
            raise DatasetProcessingError("dataset_version is required for before-and-after report.")
        # Choose original v1 vs target cleaned version (or latest version)
        before_ver = (
            compare_version
            or version.source_version
            or version.dataset.versions.order_by("version_number").first()
        )
        after_ver = version
        if before_ver is None:
            before_ver = version

        qa_before = _ensure_quality(before_ver, user=user)
        qa_after = _ensure_quality(after_ver, user=user)
        prof_before = _ensure_profile(before_ver)
        prof_after = _ensure_profile(after_ver)

        title = (
            f"Before-and-After Comparison Report - {version.dataset.name} "
            f"(v{before_ver.version_number} -> v{after_ver.version_number})"
        )
        delta_dq = round(qa_after.overall_dq_score - qa_before.overall_dq_score, 2)
        summary = [
            ("Dataset", version.dataset.name),
            ("Before Version", f"v{before_ver.version_number}"),
            ("After Version", f"v{after_ver.version_number}"),
            ("DQ Score Before", f"{qa_before.overall_dq_score} / 100"),
            ("DQ Score After", f"{qa_after.overall_dq_score} / 100"),
            ("Net Quality Improvement", f"{delta_dq:+.2f} pts"),
        ]
        headers = ["Metric", f"Before (v{before_ver.version_number})", f"After (v{after_ver.version_number})", "Delta"]
        rows = [
            ["Overall DQ Score", qa_before.overall_dq_score, qa_after.overall_dq_score, f"{delta_dq:+.2f}"],
            [
                "Completeness (C)",
                qa_before.completeness_score,
                qa_after.completeness_score,
                f"{qa_after.completeness_score - qa_before.completeness_score:+.2f}",
            ],
            [
                "Uniqueness (U)",
                qa_before.uniqueness_score,
                qa_after.uniqueness_score,
                f"{qa_after.uniqueness_score - qa_before.uniqueness_score:+.2f}",
            ],
            [
                "Validity (V)",
                qa_before.validity_score,
                qa_after.validity_score,
                f"{qa_after.validity_score - qa_before.validity_score:+.2f}",
            ],
            [
                "Consistency (S)",
                qa_before.consistency_score,
                qa_after.consistency_score,
                f"{qa_after.consistency_score - qa_before.consistency_score:+.2f}",
            ],
            [
                "Accuracy Validation (A)",
                qa_before.accuracy_validation_score,
                qa_after.accuracy_validation_score,
                f"{qa_after.accuracy_validation_score - qa_before.accuracy_validation_score:+.2f}",
            ],
            ["Total Rows", prof_before.row_count, prof_after.row_count, prof_after.row_count - prof_before.row_count],
            [
                "Missing Cells (%)",
                prof_before.missing_cells_pct,
                prof_after.missing_cells_pct,
                f"{prof_after.missing_cells_pct - prof_before.missing_cells_pct:+.2f}%",
            ],
            [
                "Duplicate Rows",
                prof_before.duplicate_row_count,
                prof_after.duplicate_row_count,
                prof_after.duplicate_row_count - prof_before.duplicate_row_count,
            ],
            [
                "Total Quality Issues",
                qa_before.total_issues_count,
                qa_after.total_issues_count,
                qa_after.total_issues_count - qa_before.total_issues_count,
            ],
        ]
        notes = qa_after.scoring_methodology_notes
        return title, summary, headers, rows, notes

    raise DatasetProcessingError(f"Unsupported report_type '{report_type}'.")


def _render_pdf_bytes(
    title: str,
    summary: List[Tuple[str, Any]],
    headers: List[str],
    rows: List[List[Any]],
    notes: str,
) -> bytes:
    buffer = BytesIO()
    doc = SimpleDocTemplate(
        buffer,
        pagesize=letter,
        leftMargin=0.5 * inch,
        rightMargin=0.5 * inch,
        topMargin=0.55 * inch,
        bottomMargin=0.55 * inch,
    )
    styles = getSampleStyleSheet()
    title_style = ParagraphStyle(
        "ReportTitle",
        parent=styles["Heading1"],
        fontSize=15,
        textColor=colors.HexColor("#0f172a"),
        spaceAfter=6,
    )
    meta_style = ParagraphStyle(
        "MetaText",
        parent=styles["Normal"],
        fontSize=8.5,
        textColor=colors.HexColor("#475569"),
        spaceAfter=12,
    )
    cell_style = ParagraphStyle(
        "CellText",
        parent=styles["Normal"],
        fontSize=7.5,
        leading=9.5,
        textColor=colors.HexColor("#1e293b"),
    )
    header_cell_style = ParagraphStyle(
        "HeaderCellText",
        parent=styles["Normal"],
        fontSize=8,
        leading=10,
        textColor=colors.white,
        fontName="Helvetica-Bold",
    )

    elements = [
        Paragraph(title, title_style),
        Paragraph(
            f"Generated by IntelliDQ Platform on {timezone.now().strftime('%Y-%m-%d %H:%M UTC')}",
            meta_style,
        ),
    ]

    # Summary KPI table
    summary_data = [[Paragraph("Metric", header_cell_style), Paragraph("Value", header_cell_style)]]
    for k, v in summary:
        summary_data.append([Paragraph(str(k), cell_style), Paragraph(str(v), cell_style)])

    sum_table = Table(summary_data, colWidths=[2.3 * inch, 5.1 * inch])
    sum_table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1e293b")),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f8fafc")]),
                ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#cbd5e1")),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("TOPPADDING", (0, 0), (-1, -1), 4),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
            ]
        )
    )
    elements.append(sum_table)
    elements.append(Spacer(1, 14))

    # Detail table
    if headers and rows:
        usable_width = 7.4 * inch
        col_w = usable_width / len(headers)
        detail_data = [[Paragraph(str(h), header_cell_style) for h in headers]]
        for row in rows[:250]:
            detail_data.append([Paragraph(str(cell if cell is not None else "-"), cell_style) for cell in row])

        detail_table = Table(detail_data, colWidths=[col_w] * len(headers), repeatRows=1)
        detail_table.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#334155")),
                    ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f1f5f9")]),
                    ("GRID", (0, 0), (-1, -1), 0.35, colors.HexColor("#cbd5e1")),
                    ("VALIGN", (0, 0), (-1, -1), "TOP"),
                    ("TOPPADDING", (0, 0), (-1, -1), 3),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
                ]
            )
        )
        elements.append(detail_table)
    else:
        elements.append(Paragraph("No detail records to display for this report.", styles["Normal"]))

    if notes:
        elements.append(Spacer(1, 12))
        elements.append(Paragraph(f"<b>Methodology & Notes:</b> {notes}", meta_style))

    doc.build(elements)
    buffer.seek(0)
    return buffer.getvalue()


def _render_xlsx_bytes(
    title: str,
    summary: List[Tuple[str, Any]],
    headers: List[str],
    rows: List[List[Any]],
    notes: str,
) -> bytes:
    wb = openpyxl.Workbook()
    ws_sum = wb.active
    ws_sum.title = "Summary"
    ws_sum.append([title])
    ws_sum["A1"].font = Font(bold=True, size=13)
    ws_sum.append(["Generated At", timezone.now().strftime("%Y-%m-%d %H:%M UTC")])
    ws_sum.append([])
    ws_sum.append(["Metric", "Value"])
    for cell in ws_sum[4]:
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = PatternFill(start_color="1E293B", end_color="1E293B", fill_type="solid")
    for k, v in summary:
        ws_sum.append([str(k), str(v)])
    if notes:
        ws_sum.append([])
        ws_sum.append(["Methodology Notes", notes])
    ws_sum.column_dimensions["A"].width = 28
    ws_sum.column_dimensions["B"].width = 64

    ws_det = wb.create_sheet("Details")
    if headers:
        ws_det.append(headers)
        for cell in ws_det[1]:
            cell.font = Font(bold=True, color="FFFFFF")
            cell.fill = PatternFill(start_color="334155", end_color="334155", fill_type="solid")
    for row in rows:
        ws_det.append([str(c) if isinstance(c, (list, dict)) else c for c in row])

    buf = BytesIO()
    wb.save(buf)
    buf.seek(0)
    return buf.getvalue()


def _render_csv_bytes(
    title: str,
    summary: List[Tuple[str, Any]],
    headers: List[str],
    rows: List[List[Any]],
) -> bytes:
    out = StringIO()
    writer = csv.writer(out)
    writer.writerow(["# Report", title])
    for k, v in summary:
        writer.writerow([f"# {k}", v])
    writer.writerow([])
    if headers:
        writer.writerow(headers)
    for row in rows:
        writer.writerow(row)
    return out.getvalue().encode("utf-8")


def generate_and_save_report(
    *,
    report_type: str,
    report_format: str,
    user,
    version: DatasetVersion | None = None,
    compare_version: DatasetVersion | None = None,
    drift_result: DriftResult | None = None,
) -> Report:
    """Build report content in PDF/XLSX/CSV and persist Report record + file."""
    title, summary, headers, rows, notes = _collect_report_payload(
        report_type=report_type,
        version=version,
        compare_version=compare_version,
        drift_result=drift_result,
        user=user,
    )

    if report_format == Report.ReportFormat.PDF:
        content = _render_pdf_bytes(title, summary, headers, rows, notes)
    elif report_format == Report.ReportFormat.XLSX:
        content = _render_xlsx_bytes(title, summary, headers, rows, notes)
    elif report_format == Report.ReportFormat.CSV:
        content = _render_csv_bytes(title, summary, headers, rows)
    else:
        raise DatasetProcessingError(f"Unsupported report format '{report_format}'.")

    dataset = (
        version.dataset
        if version is not None
        else (drift_result.reference_version.dataset if drift_result else None)
    )

    report = Report(
        dataset=dataset,
        dataset_version=version,
        drift_result=drift_result,
        report_type=report_type,
        report_format=report_format,
        title=title,
        summary_metadata=sanitize_for_json({"summary": dict(summary), "rows_count": len(rows)}),
        generated_by=user if user and getattr(user, "is_authenticated", False) else None,
    )
    filename = f"{report_type}_{timezone.now().strftime('%Y%m%d_%H%M%S')}.{report_format}"
    report.file.save(filename, ContentFile(content), save=False)
    report.save()
    return report
