from __future__ import annotations

import json

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db import get_db
from ..models import Analysis
from ..schemas import AnalysisOut
from ..services.report_pdf import render_pdf

router = APIRouter(prefix="/api/analyses", tags=["analyses"])


def analysis_out(a: Analysis) -> AnalysisOut:
    return AnalysisOut.model_validate(a).model_copy(update={"project_name": a.project.name if a.project else None})


def _get(db: Session, analysis_id: str) -> Analysis:
    a = db.get(Analysis, analysis_id)
    if a is None:
        raise HTTPException(404, "Analysis not found")
    return a


@router.get("", response_model=list[AnalysisOut])
def recent(limit: int = Query(20, ge=1, le=200), db: Session = Depends(get_db)):
    return [analysis_out(a) for a in db.scalars(select(Analysis).order_by(Analysis.created_at.desc()).limit(limit))]


@router.get("/{analysis_id}", response_model=AnalysisOut)
def get_analysis(analysis_id: str, db: Session = Depends(get_db)):
    return analysis_out(_get(db, analysis_id))


@router.get("/{analysis_id}/report")
def get_report(analysis_id: str, format: str = Query("json", pattern="^(json|pdf)$"), download: bool = False, db: Session = Depends(get_db)):
    a = _get(db, analysis_id)
    if a.status != "completed" or not a.report:
        raise HTTPException(409, f"Analysis is {a.status}; the report is not available")
    if format == "pdf":
        return Response(render_pdf(a.report), media_type="application/pdf",
                        headers={"Content-Disposition": f'attachment; filename="dependenx-{a.id}.pdf"'})
    if download:
        return Response(json.dumps(a.report, indent=2), media_type="application/json",
                        headers={"Content-Disposition": f'attachment; filename="dependenx-{a.id}.json"'})
    return a.report


@router.get("/{analysis_id}/graph")
def get_graph(analysis_id: str, db: Session = Depends(get_db)):
    a = _get(db, analysis_id)
    if a.status != "completed" or not a.graph:
        raise HTTPException(409, f"Analysis is {a.status}; the graph is not available")
    return a.graph


@router.delete("/{analysis_id}", status_code=204)
def delete_analysis(analysis_id: str, db: Session = Depends(get_db)):
    db.delete(_get(db, analysis_id))
    db.commit()
