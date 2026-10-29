"""Report endpoints (spec §37, §40). ``{id}`` is the analysis id; report ids are accepted as a fallback."""

from __future__ import annotations

import json
from uuid import UUID

from fastapi import APIRouter, Body, Depends
from fastapi.responses import Response
from sqlmodel import Session

from trinetra.api.errors import ApiError, not_found
from trinetra.config import get_settings
from trinetra.api.schemas.report import (
    ReportGenerateResponse,
    ReportInterpretRequest,
    ReportInterpretResponse,
    ReportReadResponse,
)
from trinetra.api import persistence
from trinetra.pipeline.llm import ReportInterpreter

router = APIRouter(prefix="/reports", tags=["reports"])


def _require_analysis(session: Session, analysis_id: UUID):
    row = persistence.get_analysis(session, analysis_id)
    if row is None:
        raise not_found("Analysis", analysis_id)
    return row


def _require_report(session: Session, report_id: UUID):
    row = persistence.get_report(session, report_id)
    if row is None or not row.report_json:
        raise not_found("Report", report_id)
    return row


def _not_ready(analysis) -> ApiError:
    return ApiError(status_code=409, code="analysis_not_finished",
                    message=f"Analysis is '{analysis.status}'; a report is available once the pipeline has finished.")


@router.post("/{analysis_id}/generate", response_model=ReportGenerateResponse, summary="Return the report built by the pipeline")
def generate_report(analysis_id: UUID, session: Session = Depends(persistence.get_session)) -> ReportGenerateResponse:
    analysis = _require_analysis(session, analysis_id)
    row = persistence.get_report_by_analysis(session, analysis_id)
    if row is None or not row.report_json:
        raise _not_ready(analysis)
    return ReportGenerateResponse(report=persistence.report_to_model(row))


@router.post("/{analysis_id}/interpret", response_model=ReportInterpretResponse, summary="(Re)generate the Groq interpretation")
def interpret_report(
    analysis_id: UUID,
    payload: ReportInterpretRequest = Body(default=ReportInterpretRequest()),
    session: Session = Depends(persistence.get_session),
) -> ReportInterpretResponse:
    analysis = _require_analysis(session, analysis_id)
    row = persistence.get_report_by_analysis(session, analysis_id)
    if row is None or not row.report_json:
        raise not_found("Report", analysis_id)
    settings = get_settings()
    if not settings.llm_configured:
        reason = "GROQ_API_KEY not configured"
        row.llm_interpretation, row.llm_error = None, reason
        persistence.save_report(session, row)
        return ReportInterpretResponse(interpretation=None, reason=reason)
    if row.llm_interpretation and not payload.force:
        return ReportInterpretResponse(interpretation=row.llm_interpretation)

    result = {
        "video": persistence.video_to_metadata(persistence.get_video(session, analysis.video_id)).model_dump(),
        "frames": json.loads(analysis.frames_json or "{}"),
        "detection": (json.loads(analysis.detections_json or "{}") or {}).get("summary") or {},
        "motility": json.loads(analysis.motility_json or "null") or {},
        "morphology": json.loads(analysis.morphology_json or "null") or {},
        "evaluation": (json.loads(analysis.metrics_json or "{}") or {}).get("evaluation") or {},
    }
    interp = ReportInterpreter(settings.groq_api_key, settings.groq_model, settings.groq_endpoint).generate(result)
    if interp.source == "groq":
        row.llm_interpretation, row.llm_error = interp.text, None
        persistence.save_report(session, row)
        return ReportInterpretResponse(interpretation=interp.text)
    row.llm_interpretation, row.llm_error = None, interp.reason
    persistence.save_report(session, row)
    return ReportInterpretResponse(interpretation=None, reason=interp.reason)


@router.get("/{report_id}", response_model=ReportReadResponse, summary="Fetch a generated report")
def get_report(report_id: UUID, session: Session = Depends(persistence.get_session)) -> ReportReadResponse:
    return ReportReadResponse(report=persistence.report_to_model(_require_report(session, report_id)))


@router.get("/{report_id}/pdf", summary="Download the PDF report", responses={200: {"content": {"application/pdf": {}}}})
def get_report_pdf(report_id: UUID, session: Session = Depends(persistence.get_session)) -> Response:
    row = _require_report(session, report_id)
    return Response(content=row.report_pdf or b"", media_type="application/pdf",
                    headers={"Content-Disposition": f'attachment; filename="trinetra-{row.analysis_id}.pdf"'})


@router.get("/{report_id}/csv", summary="Download the report as CSV")
def get_report_csv(report_id: UUID, session: Session = Depends(persistence.get_session)) -> Response:
    row = _require_report(session, report_id)
    return Response(content=row.report_csv or "", media_type="text/csv",
                    headers={"Content-Disposition": f'attachment; filename="trinetra-{row.analysis_id}.csv"'})
