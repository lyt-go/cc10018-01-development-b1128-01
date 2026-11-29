"""取证工作台接口：站点核对单、旧站名归并、报告采样证据受理。

路径统一挂在 /api/evidence 下，并在通用资源路由之前注册，
避免 /api/{module}/{entry_id} 抢先匹配。
"""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field

from app.services import evidence
from app.store import store

router = APIRouter(prefix="/api/evidence", tags=["取证工作台"])


class SheetPayload(BaseModel):
    period: str | None = None
    title: str | None = None
    station_codes: list[str] | None = None
    station_ids: list[int] | None = None
    sample_ids: list[int] | None = None
    operator: str | None = None


class EvidenceSubmitPayload(BaseModel):
    sheet_id: int
    sample_ids: list[int] | None = None
    submission_key: str | None = None
    operator: str | None = None
    require_all: bool = True


class SampleCodePayload(BaseModel):
    original_code: str = ""
    reason: str = ""
    operator: str = ""


class RenamePayload(BaseModel):
    new_name: str
    reason: str = ""
    operator: str = ""
    effective_date: str = ""


class AliasPayload(BaseModel):
    alias: str
    note: str = ""
    operator: str = ""


class StationCreatePayload(BaseModel):
    site_code: str
    site_name: str
    area: str
    aliases: list[str] = Field(default_factory=list)
    station_type: str = ""
    operator: str = ""


class DraftSamplesPayload(BaseModel):
    sample_ids: list[int] = Field(default_factory=list)


@router.get("/stations")
def get_stations() -> dict[str, Any]:
    return {"items": evidence.list_stations()}


@router.post("/stations")
def post_station(payload: StationCreatePayload) -> dict[str, Any]:
    station, error = evidence.register_station(
        payload.site_code, payload.site_name, payload.area,
        payload.aliases, payload.station_type, payload.operator)
    if station is None:
        return {"ok": False, "message": error, "station": None}
    return {"ok": True, "message": "监测站点已登记", "station": station}


@router.get("/samples")
def get_samples(period: str | None = Query(default=None)) -> dict[str, Any]:
    items = evidence.sample_catalog(period)
    return {"items": items, "total": len(items)}


@router.get("/sheets")
def get_sheets(period: str | None = Query(default=None)) -> dict[str, Any]:
    items = evidence.list_sheets(period)
    return {"items": items, "total": len(items)}


@router.post("/sheets")
def post_sheet(payload: SheetPayload) -> dict[str, Any]:
    sheet, error = evidence.create_sheet(payload.model_dump())
    if sheet is None:
        return {"ok": False, "message": error, "sheet": None}
    return {"ok": True, "message": "核对单已建立", "sheet": sheet}


@router.get("/sheets/{sheet_id}")
def get_sheet(sheet_id: int) -> dict[str, Any]:
    sheet = evidence.get_sheet(sheet_id)
    if sheet is None:
        raise HTTPException(status_code=404, detail=f"核对单 {sheet_id} 不存在")
    return {"sheet": sheet}


@router.patch("/sheets/{sheet_id}")
def patch_sheet(sheet_id: int, payload: SheetPayload) -> dict[str, Any]:
    sheet, error = evidence.update_sheet(sheet_id, payload.model_dump(exclude_none=True))
    if sheet is None:
        return {"ok": False, "message": error, "sheet": None}
    return {"ok": True, "message": "核对单已更新", "sheet": sheet}


@router.get("/reports/{report_id}")
def get_report(report_id: int) -> dict[str, Any]:
    view = evidence.report_view(report_id)
    if view is None:
        raise HTTPException(status_code=404, detail=f"报告档案 {report_id} 不存在或已归档")
    return view


@router.put("/reports/{report_id}/draft/samples")
def put_draft_samples(report_id: int, payload: DraftSamplesPayload) -> dict[str, Any]:
    draft = evidence.update_draft_samples(report_id, payload.sample_ids)
    if draft is None:
        return {"ok": False, "message": f"报告档案 {report_id} 不存在或已归档", "draft": None}
    return {"ok": True, "message": "草稿样本已保存", "draft": draft}


@router.get("/reports/{report_id}/submission")
def get_report_submission(
    report_id: int,
    sheet_id: int = Query(...),
    submission_key: str | None = Query(default=None),
) -> dict[str, Any]:
    sheet = store.find_in(evidence.SHEETS, sheet_id)
    if sheet is None:
        raise HTTPException(status_code=404, detail=f"核对单 {sheet_id} 不存在")
    revision = int(sheet.get("revision", 1) or 1)
    return evidence.submission_overview(
        report_id, sheet_id, revision, submission_key)


@router.post("/reports/{report_id}/submit")
def submit_report_evidence(report_id: int, payload: EvidenceSubmitPayload) -> dict[str, Any]:
    result = evidence.submit_evidence(
        report_id=report_id,
        sheet_id=payload.sheet_id,
        sample_ids=payload.sample_ids,
        submission_key=payload.submission_key,
        operator=payload.operator,
        require_all=payload.require_all,
    )
    return result


@router.post("/samples/{sample_id}/original-code")
def correct_original_code(sample_id: int, payload: SampleCodePayload) -> dict[str, Any]:
    sample, error = evidence.correct_original_code(
        sample_id, payload.original_code, payload.reason, payload.operator)
    if sample is None:
        return {"ok": False, "message": error, "sample": None}
    return {"ok": True, "message": "原站号已更正", "sample": sample}


@router.post("/stations/{station_id}/rename")
def rename_station(station_id: int, payload: RenamePayload) -> dict[str, Any]:
    station, error = evidence.rename_station(
        station_id, payload.new_name, payload.reason,
        payload.operator, payload.effective_date)
    if station is None:
        return {"ok": False, "message": error, "station": None}
    return {"ok": True, "message": "站点已更名，旧报告快照未改动", "station": station}


@router.post("/stations/{station_id}/aliases")
def add_station_alias(station_id: int, payload: AliasPayload) -> dict[str, Any]:
    station, error = evidence.add_alias(
        station_id, payload.alias, payload.note, payload.operator)
    if station is None:
        return {"ok": False, "message": error, "station": None}
    return {"ok": True, "message": "旧站名已归并", "station": station}
