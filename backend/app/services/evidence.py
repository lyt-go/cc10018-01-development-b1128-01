"""取证工作台：站点核对单、旧站名/站号归并、报告采样证据受理。

业务规则集中在这里，路由层只做参数转换：

* 核对单按监测周期圈定参与核对的站点，工程师在核对单上确认样本归属。
* 样本优先按``原站号``归到站点；只写了旧简称的样本，如果该简称被多个
  站点共用，就停在``待核对``，绝不自动归到任何一站。
* 报告提交（``提交报告``动作）先走证据受理：有未确认样本时保留草稿并
  列出要补齐的站号，全部确认后才把样本计入报告依据。
* 受理结果按``报告 + 核对单 + 核对单版本``做幂等：同一张核对单重复提交
  只落一份相同的采样证据；已受理的记录可回查，后续改站号/更名不改写旧记录。
"""
from __future__ import annotations

from datetime import datetime
from typing import Any

from app.store import store

STATIONS = "station_register"
SAMPLES = "water_quality"
SHEETS = "station_verification_sheets"
DRAFTS = "assessment_report_drafts"
SNAPSHOTS = "assessment_report_evidence"
SUBMISSIONS = "evidence_submissions"

SAMPLE_PERIOD = "监测周期"
SAMPLE_SITE_LABEL = "监测站点"
SAMPLE_ORIGINAL_CODE = "原站号"

CONFIRMED = "已确认"
PENDING = "待核对"
ACCEPTED = "已受理"


def _now() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def _clean(value: Any) -> str:
    return str(value or "").strip()


def _aliases(station: dict[str, Any]) -> list[str]:
    raw = station.get("曾用简称")
    if isinstance(raw, (list, tuple)):
        parts = [str(item) for item in raw]
    else:
        text = str(raw or "")
        for separator in ("、", "，", ",", ";", "；", "|"):
            text = text.replace(separator, "\n")
        parts = text.split("\n")
    return [part.strip() for part in parts if part.strip()]


def _station_public(station: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": station.get("id"),
        "site_code": _clean(station.get("站点编号")),
        "site_name": _clean(station.get("站点名称")),
        "aliases": _aliases(station),
        "area": _clean(station.get("所属海域")),
        "status": _clean(station.get("status")),
        "enabled_at": _clean(station.get("启用日期")),
        "disabled_at": _clean(station.get("停用日期")),
        "history": [dict(item) for item in station.get("站点沿革", [])],
        "note": _clean(station.get("备注说明")),
    }


def list_stations() -> list[dict[str, Any]]:
    return [_station_public(row) for row in store.rows(STATIONS)]


def register_station(
    site_code: str,
    site_name: str,
    area: str,
    aliases: list[str] | str | None = None,
    station_type: str = "",
    operator: str = "",
) -> tuple[dict[str, Any] | None, str]:
    """登记监测站点，可同时写入曾用简称；同一站号只允许登记一次。"""
    code = _clean(site_code)
    name = _clean(site_name)
    area_text = _clean(area)
    if not code or not name or not area_text:
        return None, "站点编号、站点名称和所属海域为必填项"
    if code in station_directory()["by_code"]:
        return None, f"站点编号 {code} 已登记"
    if isinstance(aliases, str):
        raw_aliases = [aliases]
    else:
        raw_aliases = list(aliases or [])
    alias_list = [_clean(item) for item in raw_aliases if _clean(item)]
    now = _now()
    station = {
        "id": store.next_id(STATIONS),
        "status": "已建站",
        "pending": True,
        "abnormal": False,
        "站点编号": code,
        "站点名称": name,
        "所属海域": area_text,
        "经纬坐标": "",
        "站点类型": station_type or "综合性监测站",
        "建站日期": datetime.now().strftime("%Y-%m-%d"),
        "登记人": _clean(operator) or "监测工程师",
        "备注说明": "",
        "曾用简称": "、".join(alias_list),
        "启用日期": "",
        "停用日期": "",
        "站点沿革": [{
            "事件": "登记",
            "日期": datetime.now().strftime("%Y-%m-%d"),
            "说明": f"以 {code} 建站"
                    + (f"，曾用简称：{'、'.join(alias_list)}" if alias_list else ""),
        }],
    }
    store.rows(STATIONS).append(station)
    return _station_public(station), ""


def station_directory() -> dict[str, Any]:
    """按站号、当前站名、曾用简称建立索引，用于样本归属判定。"""
    by_code: dict[str, dict[str, Any]] = {}
    by_name: dict[str, list[dict[str, Any]]] = {}
    by_alias: dict[str, list[dict[str, Any]]] = {}
    for row in store.rows(STATIONS):
        code = _clean(row.get("站点编号"))
        name = _clean(row.get("站点名称"))
        if code:
            by_code[code] = row
        if name:
            by_name.setdefault(name, []).append(row)
        for alias in _aliases(row):
            by_alias.setdefault(alias, []).append(row)
    return {"by_code": by_code, "by_name": by_name, "by_alias": by_alias}


def sample_title(sample: dict[str, Any]) -> str:
    code = _clean(sample.get("样本编号"))
    site = _clean(sample.get(SAMPLE_SITE_LABEL))
    date = _clean(sample.get("监测时间"))
    if code:
        return f"{site} {date} 水质样本（{code}）".strip()
    return f"{site} {date} 水质样本".strip()


def _sample_public(sample: dict[str, Any]) -> dict[str, Any]:
    return {
        "sample_id": sample.get("id"),
        "sample_code": _clean(sample.get("样本编号")),
        "sample_title": sample_title(sample),
        "site_label": _clean(sample.get(SAMPLE_SITE_LABEL)),
        "original_code": _clean(sample.get(SAMPLE_ORIGINAL_CODE)),
        "period": _clean(sample.get(SAMPLE_PERIOD)),
        "status": _clean(sample.get("status")),
    }


def resolve_sample(
    sample: dict[str, Any],
    allowed_codes: set[str] | None = None,
) -> dict[str, Any]:
    """判定单个样本能否归到一个明确站号。

    返回结果包含 ``status``（已确认/待核对）、``site_code``、``site_name``
    以及待补齐的站号列表。只有唯一归属才允许自动确认。
    """
    directory = station_directory()
    code = _clean(sample.get(SAMPLE_ORIGINAL_CODE))
    label = _clean(sample.get(SAMPLE_SITE_LABEL))
    public = _sample_public(sample)
    public.update({"status": PENDING, "site_code": "", "site_name": "",
                   "pending_site_codes": [], "reason": ""})

    def confirmed(station: dict[str, Any], reason: str) -> dict[str, Any]:
        public.update({
            "status": CONFIRMED,
            "site_code": _clean(station.get("站点编号")),
            "site_name": _clean(station.get("站点名称")),
            "site_id": station.get("id"),
            "pending_site_codes": [],
            "reason": reason,
        })
        return public

    def pending(codes: list[str], reason: str) -> dict[str, Any]:
        unique = sorted({item for item in codes if item})
        public.update({"status": PENDING, "pending_site_codes": unique, "reason": reason})
        return public

    # 1. 有原站号：按站号精确归属，核对单没圈定的站也要补齐。
    if code:
        station = directory["by_code"].get(code)
        if station is None:
            return pending([code], f"原站号 {code} 未在站点登记中找到")
        if allowed_codes is not None and code not in allowed_codes:
            return pending([code], f"原站号 {code} 不在本核对单的监测站点范围内")
        return confirmed(station, f"按原站号 {code} 归属")

    # 2. 没有原站号：只有完整站名或唯一旧简称才能自动归属。
    named = directory["by_name"].get(label, [])
    if len(named) == 1:
        station = named[0]
        station_code = _clean(station.get("站点编号"))
        if allowed_codes is not None and station_code not in allowed_codes:
            return pending([station_code], f"站点 {station_code} 不在本核对单范围内")
        return confirmed(station, f"按当前站名「{label}」归属")
    if len(named) > 1:
        codes = [_clean(row.get("站点编号")) for row in named]
        return pending(codes, f"站名「{label}」对应多个站点，必须补录原站号")

    aliased = directory["by_alias"].get(label, [])
    if len(aliased) == 1:
        station = aliased[0]
        station_code = _clean(station.get("站点编号"))
        if allowed_codes is not None and station_code not in allowed_codes:
            return pending([station_code], f"站点 {station_code} 不在本核对单范围内")
        return confirmed(station, f"按唯一旧简称「{label}」归属")

    if len(aliased) > 1:
        codes = [_clean(row.get("站点编号")) for row in aliased]
        return pending(
            codes,
            f"旧简称「{label}」由 {len(aliased)} 个站点共用，必须补录原站号后才能归属",
        )

    return pending([], f"样本「{label}」没有原站号，也没有匹配到已登记站点")


def classify_samples(
    sample_ids: list[int],
    allowed_codes: set[str] | None = None,
) -> list[dict[str, Any]]:
    results: list[dict[str, Any]] = []
    for sample_id in sample_ids:
        sample = store.find(SAMPLES, int(sample_id))
        if sample is None:
            results.append({
                "sample_id": int(sample_id), "sample_code": "", "sample_title": "",
                "site_label": "", "original_code": "", "period": "", "status": PENDING,
                "site_code": "", "site_name": "", "pending_site_codes": [],
                "reason": f"样本 {sample_id} 不存在或已归档",
            })
            continue
        results.append(resolve_sample(sample, allowed_codes))
    return results


def _sheet_public(sheet: dict[str, Any], with_evaluation: bool = True) -> dict[str, Any]:
    payload = {
        "id": sheet.get("id"),
        "period": _clean(sheet.get("period")),
        "title": _clean(sheet.get("title")),
        "station_codes": list(sheet.get("station_codes", [])),
        "sample_ids": list(sheet.get("sample_ids", [])),
        "revision": int(sheet.get("revision", 1) or 1),
        "status": _clean(sheet.get("status")),
        "created_at": sheet.get("created_at"),
        "updated_at": sheet.get("updated_at"),
        "created_by": sheet.get("created_by"),
    }
    if with_evaluation:
        samples = classify_samples(payload["sample_ids"], set(payload["station_codes"]))
        payload["samples"] = samples
        payload["confirmed_count"] = sum(1 for item in samples if item["status"] == CONFIRMED)
        payload["pending_count"] = sum(1 for item in samples if item["status"] == PENDING)
        pending_codes: list[str] = []
        for item in samples:
            if item["status"] == PENDING:
                for code in item["pending_site_codes"]:
                    if code not in pending_codes:
                        pending_codes.append(code)
        payload["pending_site_codes"] = pending_codes
    return payload


def list_sheets(period: str | None = None) -> list[dict[str, Any]]:
    rows = store.table(SHEETS)
    if period:
        rows = [row for row in rows if _clean(row.get("period")) == _clean(period)]
    return [_sheet_public(row) for row in rows]


def get_sheet(sheet_id: int) -> dict[str, Any] | None:
    row = store.find_in(SHEETS, int(sheet_id))
    if row is None:
        return None
    payload = _sheet_public(row)
    receipts = [_submission_public(item) for item in find_submissions(sheet_id=sheet_id)]
    payload["receipts"] = receipts
    payload["accepted_receipt"] = next(
        (item for item in receipts if item.get("accepted")), None)
    return payload


def _normalize_codes(payload: dict[str, Any]) -> list[str]:
    codes = payload.get("station_codes")
    if codes is None and payload.get("station_ids") is not None:
        codes = []
        for station_id in payload.get("station_ids") or []:
            station = store.find(STATIONS, int(station_id))
            if station is not None:
                codes.append(_clean(station.get("站点编号")))
    return [_clean(code) for code in (codes or []) if _clean(code)]


def create_sheet(payload: dict[str, Any]) -> tuple[dict[str, Any] | None, str]:
    period = _clean(payload.get("period") or payload.get("监测周期"))
    if not period:
        return None, "核对单必须填写监测周期"
    station_codes = _normalize_codes(payload)
    if not station_codes:
        return None, "核对单必须圈定至少一个监测站点"
    unknown = [code for code in station_codes if code not in station_directory()["by_code"]]
    if unknown:
        return None, f"站点编号未登记：{'、'.join(unknown)}"

    sample_ids: list[int] = []
    raw_samples = payload.get("sample_ids")
    if raw_samples is None:
        # 未显式指定时，自动附上本监测期、且能对上核对单站点的样本：
        # 原站号属于核对单站点，或填报站名/旧简称命中核对单站点。
        directory = station_directory()
        sheet_stations = [directory["by_code"][code] for code in station_codes
                          if code in directory["by_code"]]
        labels = set()
        for station in sheet_stations:
            labels.add(_clean(station.get("站点名称")))
            labels.update(_aliases(station))
        for row in store.rows(SAMPLES):
            if _clean(row.get(SAMPLE_PERIOD)) != period:
                continue
            code = _clean(row.get(SAMPLE_ORIGINAL_CODE))
            label = _clean(row.get(SAMPLE_SITE_LABEL))
            if (code and code in station_codes) or (not code and label in labels):
                sample_ids.append(int(row.get("id", 0)))
    else:
        sample_ids = [int(item) for item in raw_samples]

    now = _now()
    sheet = {
        "id": store.next_id(SHEETS),
        "period": period,
        "title": _clean(payload.get("title")) or f"{period} 站点核对单",
        "station_codes": sorted(set(station_codes)),
        "sample_ids": sample_ids,
        "revision": 1,
        "status": PENDING,
        "created_at": now,
        "updated_at": now,
        "created_by": _clean(payload.get("operator")) or "监测工程师",
    }
    store.table(SHEETS).append(sheet)
    return _sheet_public(sheet), ""


def update_sheet(sheet_id: int, payload: dict[str, Any]) -> tuple[dict[str, Any] | None, str]:
    sheet = store.find_in(SHEETS, int(sheet_id))
    if sheet is None:
        return None, f"核对单 {sheet_id} 不存在"
    changed = False
    if payload.get("period") is not None:
        period = _clean(payload.get("period"))
        if period and period != sheet.get("period"):
            sheet["period"] = period
            changed = True
    if payload.get("station_codes") is not None or payload.get("station_ids") is not None:
        codes = _normalize_codes(payload)
        unknown = [code for code in codes if code not in station_directory()["by_code"]]
        if unknown:
            return None, f"站点编号未登记：{'、'.join(unknown)}"
        if sorted(set(codes)) != list(sheet.get("station_codes", [])):
            sheet["station_codes"] = sorted(set(codes))
            changed = True
    if payload.get("sample_ids") is not None:
        sample_ids = [int(item) for item in payload.get("sample_ids") or []]
        if sample_ids != list(sheet.get("sample_ids", [])):
            sheet["sample_ids"] = sample_ids
            changed = True
    if payload.get("title") is not None:
        title = _clean(payload.get("title"))
        if title and title != sheet.get("title"):
            sheet["title"] = title
            changed = True
    if changed:
        # 选择内容变了就是新版本，旧的受理记录仍按旧版本可回查。
        sheet["revision"] = int(sheet.get("revision", 1) or 1) + 1
        sheet["updated_at"] = _now()
        sheet["status"] = PENDING
    return _sheet_public(sheet), ""


def _submission_public(row: dict[str, Any], replayed: bool = False) -> dict[str, Any]:
    return {
        "submission_id": row.get("id"),
        "idempotency_key": row.get("idempotency_key"),
        "report_id": row.get("report_id"),
        "sheet_id": row.get("sheet_id"),
        "sheet_revision": row.get("sheet_revision"),
        "attempt": row.get("attempt", 1),
        "accepted": row.get("accepted", False),
        "stage": row.get("stage"),
        "message": row.get("message"),
        "sample_ids": list(row.get("sample_ids", [])),
        "evidence": [dict(item) for item in row.get("evidence", [])],
        "site_codes": list(row.get("site_codes", [])),
        "pending_site_codes": list(row.get("pending_site_codes", [])),
        "pending_samples": [dict(item) for item in row.get("pending_samples", [])],
        "operator": row.get("operator"),
        "created_at": row.get("created_at"),
        "replayed": replayed,
    }


def _idempotency_key(report_id: int, sheet_id: int, sheet_revision: int,
                     explicit: str | None) -> str:
    if explicit:
        return explicit
    return f"report:{report_id}:sheet:{sheet_id}:rev:{sheet_revision}"


def _draft_for(report_id: int) -> dict[str, Any]:
    for draft in store.table(DRAFTS):
        if int(draft.get("report_id", 0)) == int(report_id):
            return draft
    report = store.find("assessment_report", int(report_id)) or {}
    draft = {
        "id": store.next_id(DRAFTS),
        "report_id": int(report_id),
        "report_title": _clean(report.get("报告标题")),
        "monitoring_period": _clean(report.get("监测周期")),
        "status": "草稿",
        "selected_samples": [],
        "accepted_evidence": [],
        "created_at": _now(),
        "updated_at": _now(),
    }
    store.table(DRAFTS).append(draft)
    return draft


def update_draft_samples(report_id: int, sample_ids: list[int]) -> dict[str, Any] | None:
    """在报告草稿上勾选纳入本次提交的样本；保存不等于受理。"""
    report = store.find("assessment_report", int(report_id))
    if report is None:
        return None
    draft = _draft_for(report_id)
    draft["selected_samples"] = [int(item) for item in sample_ids]
    draft["updated_at"] = _now()
    return _draft_public(draft)


def find_draft(report_id: int) -> dict[str, Any] | None:
    for draft in store.table(DRAFTS):
        if int(draft.get("report_id", 0)) == int(report_id):
            return _draft_public(draft)
    return None


def _record_evidence(report_id: int, submission_id: int, samples: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """把已确认样本冻结为报告依据。

    同一报告同一样本只保留一条当前依据：同一站号重复受理不重复落账；
    若核对单新版本把样本改到了另一个站号，则以最新受理为准。
    历史每次受理仍留在 evidence_submissions 里可回查。
    """
    existing = store.table(SNAPSHOTS)
    accepted: list[dict[str, Any]] = []
    for item in samples:
        if item["status"] != CONFIRMED:
            continue
        duplicate = next(
            (
                row for row in existing
                if int(row.get("report_id", 0)) == int(report_id)
                and int(row.get("sample_id", 0)) == int(item["sample_id"])
            ),
            None,
        )
        if duplicate is not None and _clean(duplicate.get("site_code")) == _clean(item["site_code"]):
            accepted.append(dict(duplicate))
            continue
        snapshot_fields = {
            "report_title": _clean((store.find("assessment_report", int(report_id)) or {}).get("报告标题")),
            "monitoring_period": item.get("period", ""),
            "site_code": item["site_code"],
            "site_name": item["site_name"],
            "sample_code": item.get("sample_code", ""),
            "sample_title": item.get("sample_title", ""),
            "original_code": item.get("original_code", ""),
            "source": "站点核对单受理",
            "submission_id": submission_id,
            "created_at": _now(),
        }
        if duplicate is not None:
            duplicate.update(snapshot_fields)
            duplicate["source"] = "站点核对单受理（复核更新）"
            accepted.append(dict(duplicate))
            continue
        snapshot = {
            "id": store.next_id(SNAPSHOTS),
            "report_id": int(report_id),
            "sample_id": int(item["sample_id"]),
            **snapshot_fields,
        }
        existing.append(snapshot)
        accepted.append(dict(snapshot))
    return accepted


def _sync_draft_evidence(draft: dict[str, Any], accepted: list[dict[str, Any]]) -> None:
    evidence = [
        dict(row) for row in draft.get("accepted_evidence", [])
        if int(row.get("sample_id", 0)) not in {int(item.get("sample_id", 0)) for item in accepted}
    ]
    evidence.extend(dict(row) for row in accepted)
    draft["accepted_evidence"] = evidence
    draft["updated_at"] = _now()


def find_submissions(
    report_id: int | None = None,
    sheet_id: int | None = None,
    idempotency_key: str | None = None,
) -> list[dict[str, Any]]:
    rows = list(store.table(SUBMISSIONS))
    if report_id is not None:
        rows = [row for row in rows if int(row.get("report_id", 0)) == int(report_id)]
    if sheet_id is not None:
        rows = [row for row in rows if int(row.get("sheet_id", 0)) == int(sheet_id)]
    if idempotency_key:
        rows = [row for row in rows if row.get("idempotency_key") == idempotency_key]
    return sorted(rows, key=lambda row: int(row.get("id", 0)))


def submission_overview(report_id: int, sheet_id: int, sheet_revision: int,
                        explicit_key: str | None = None) -> dict[str, Any]:
    """回查一张核对单上的全部受理尝试。

    默认跨越核对单版本：``first`` 始终是这张核对单的第一次提交，
    ``latest`` 是最近一次；``attempts`` 按发生顺序排列。带幂等键时只查该键。
    """
    key = _idempotency_key(report_id, sheet_id, sheet_revision, explicit_key)
    if explicit_key:
        rows = find_submissions(idempotency_key=key)
    else:
        rows = find_submissions(report_id=report_id, sheet_id=sheet_id)
    accepted = next((row for row in rows if row.get("accepted")), None)
    latest = rows[-1] if rows else None
    return {
        "idempotency_key": key,
        "first": _submission_public(rows[0]) if rows else None,
        "latest": _submission_public(latest) if latest else None,
        "accepted": _submission_public(accepted) if accepted else None,
        "attempts": [_submission_public(row) for row in rows],
    }


def submit_evidence(
    report_id: int,
    sheet_id: int | None,
    sample_ids: list[int] | None = None,
    submission_key: str | None = None,
    operator: str | None = None,
    require_all: bool = True,
) -> dict[str, Any]:
    """执行一次报告证据受理。

    同一幂等键下如果已有受理成功的记录，直接原样回放；被退回的记录不会
    锁死核对单，补录站号后再次提交会重新判定并生成新的尝试记录。
    """
    report = store.find("assessment_report", int(report_id))
    if report is None:
        return {"ok": False, "message": f"报告档案 {report_id} 不存在或已归档",
                "submission": None}

    draft = _draft_for(report_id)
    sheet = store.find_in(SHEETS, int(sheet_id)) if sheet_id is not None else None
    if sheet is None:
        return {"ok": False, "message": "请先选择站点核对单，证据受理必须凭核对单进行",
                "submission": None}

    revision = int(sheet.get("revision", 1) or 1)
    key = _idempotency_key(int(report_id), int(sheet["id"]), revision, submission_key)

    # 报告已进入审核/发布流程后，采样证据已经冻结，不再接受新的受理。
    # 回查仍走 /reports/{id}/submission 与报告取证视图，不受影响。
    if _clean(report.get("status")) in ("已审定", "已发布"):
        return {"ok": False,
                "message": f"报告当前为「{report.get('status')}」，采样证据已冻结，不能再次受理",
                "submission": None, "draft": _draft_public(draft)}

    existing = [row for row in find_submissions(idempotency_key=key) if row.get("accepted")]
    if existing:
        record = _submission_public(existing[0])
        record["replayed"] = True
        return {"ok": True, "message": "该核对单已受理，返回首次受理记录",
                "submission": record, "draft": _draft_public(draft),
                "replayed": True}

    selected = [int(item) for item in (
        sample_ids
        if sample_ids is not None
        else (draft.get("selected_samples") or sheet.get("sample_ids", []))
    )]
    allowed = set(_clean(code) for code in sheet.get("station_codes", []))
    classified = classify_samples(selected, allowed)
    confirmed = [item for item in classified if item["status"] == CONFIRMED]
    pending = [item for item in classified if item["status"] != CONFIRMED]

    pending_codes: list[str] = []
    for item in pending:
        for code in item["pending_site_codes"]:
            if code not in pending_codes:
                pending_codes.append(code)

    attempt = len(find_submissions(idempotency_key=key)) + 1
    accepted = not pending if require_all else bool(confirmed)
    stage = ACCEPTED if accepted else PENDING
    if accepted:
        message = f"证据受理通过，{len(confirmed)} 份样本已计入报告依据"
    else:
        codes_text = "、".join(pending_codes) if pending_codes else "（无可用站号）"
        message = (
            f"仍有 {len(pending)} 份样本待核对，报告保留为草稿；"
            f"请补齐站号：{codes_text}"
        )

    record: dict[str, Any] = {
        "id": store.next_id(SUBMISSIONS),
        "idempotency_key": key,
        "report_id": int(report_id),
        "sheet_id": int(sheet["id"]),
        "sheet_revision": revision,
        "attempt": attempt,
        "accepted": accepted,
        "stage": stage,
        "message": message,
        "sample_ids": selected,
        "operator": _clean(operator) or "报告员",
        "created_at": _now(),
        "pending_site_codes": pending_codes,
        "pending_samples": [
            {
                "sample_id": item["sample_id"],
                "sample_title": item["sample_title"],
                "site_label": item["site_label"],
                "original_code": item["original_code"],
                "reason": item["reason"],
                "pending_site_codes": item["pending_site_codes"],
            }
            for item in pending
        ],
        "evidence": [],
        "site_codes": [],
    }

    if accepted:
        evidence: list[dict[str, Any]] = []
        for item in confirmed:
            evidence.append({
                "sample_id": item["sample_id"],
                "sample_code": item.get("sample_code", ""),
                "sample_title": item.get("sample_title", ""),
                "site_code": item["site_code"],
                "site_name": item["site_name"],
                "original_code": item.get("original_code", ""),
                "period": item.get("period", ""),
            })
        record["evidence"] = evidence
        record["site_codes"] = sorted({item["site_code"] for item in evidence})
        store.table(SUBMISSIONS).append(record)
        snapshots = _record_evidence(int(report_id), int(record["id"]), confirmed)
        _sync_draft_evidence(draft, snapshots)
        draft["status"] = "已提交"
        draft["selected_samples"] = selected
        # 校验通过才把报告从编写中推进到已提交。
        report["status"] = "已提交"
        report["报告状态"] = "已提交"
        report["pending"] = True
        report["abnormal"] = False
        sheet["status"] = "已核对"
        sheet["updated_at"] = _now()
        # 同一张单上还有未确认样本时标注为部分核对，方便工程师继续补录；
        # 但这些样本不阻塞本次已确认证据的受理。
        if pending:
            sheet["status"] = "部分核对"
    else:
        store.table(SUBMISSIONS).append(record)
        draft["status"] = "草稿"
        draft["selected_samples"] = selected
        draft["updated_at"] = _now()
        # 保留草稿：报告状态维持编写中，不推进。
        if report.get("status") not in ("编写中", "已提交"):
            report["pending"] = True

    return {
        "ok": accepted,
        "message": message,
        "submission": _submission_public(record),
        "draft": _draft_public(draft),
        "report": dict(report),
        "pending_site_codes": pending_codes,
    }


def _draft_public(draft: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": draft.get("id"),
        "report_id": draft.get("report_id"),
        "report_title": draft.get("report_title"),
        "monitoring_period": draft.get("monitoring_period"),
        "status": draft.get("status"),
        "selected_samples": list(draft.get("selected_samples", [])),
        "accepted_evidence": [dict(item) for item in draft.get("accepted_evidence", [])],
        "created_at": draft.get("created_at"),
        "updated_at": draft.get("updated_at"),
    }


def report_view(report_id: int) -> dict[str, Any] | None:
    report = store.find("assessment_report", int(report_id))
    if report is None:
        return None
    # 只读查询不新建草稿；报告还未进入提交流程时给一个空的草稿壳。
    draft = find_draft(report_id)
    if draft is None:
        draft = {
            "id": None,
            "report_id": int(report_id),
            "report_title": _clean(report.get("报告标题")),
            "monitoring_period": _clean(report.get("监测周期")),
            "status": "草稿",
            "selected_samples": [],
            "accepted_evidence": [],
            "created_at": None,
            "updated_at": None,
        }
    period = _clean(report.get("监测周期"))
    sheets = list_sheets(period) if period else list_sheets()
    evidence = [
        dict(row) for row in store.table(SNAPSHOTS)
        if int(row.get("report_id", 0)) == int(report_id)
    ]
    submissions = find_submissions(report_id=report_id)
    return {
        "report": dict(report),
        "draft": _draft_public(draft),
        "sheets": sheets,
        "evidence": evidence,
        "submissions": [_submission_public(row) for row in submissions],
        "accepted_count": sum(1 for row in submissions if row.get("accepted")),
    }


def rename_station(
    station_id: int,
    new_name: str,
    reason: str = "",
    operator: str = "",
    effective_date: str = "",
) -> tuple[dict[str, Any] | None, str]:
    station = store.find(STATIONS, int(station_id))
    if station is None:
        return None, f"监测站点 {station_id} 不存在或已归档"
    new_name = _clean(new_name)
    if not new_name:
        return None, "新站名不能为空"
    old_name = _clean(station.get("站点名称"))
    if new_name == old_name:
        return _station_public(station), "站名未变化"
    aliases = _aliases(station)
    if old_name and old_name not in aliases:
        aliases.append(old_name)
    station["曾用简称"] = "、".join(aliases)
    station["站点名称"] = new_name
    history = list(station.get("站点沿革", []))
    history.append({
        "事件": "更名",
        "日期": _clean(effective_date) or datetime.now().strftime("%Y-%m-%d"),
        "说明": f"由「{old_name}」更名为「{new_name}」"
                + (f"；原因：{reason}" if reason else "")
                + (f"；操作人：{operator}" if operator else ""),
    })
    station["站点沿革"] = history
    return _station_public(station), ""


def add_alias(
    station_id: int,
    alias: str,
    note: str = "",
    operator: str = "",
) -> tuple[dict[str, Any] | None, str]:
    station = store.find(STATIONS, int(station_id))
    if station is None:
        return None, f"监测站点 {station_id} 不存在或已归档"
    alias = _clean(alias)
    if not alias:
        return None, "旧简称不能为空"
    aliases = _aliases(station)
    if alias not in aliases:
        aliases.append(alias)
        station["曾用简称"] = "、".join(aliases)
        history = list(station.get("站点沿革", []))
        history.append({
            "事件": "归并旧站名",
            "日期": datetime.now().strftime("%Y-%m-%d"),
            "说明": f"旧简称「{alias}」归入站号 {_clean(station.get('站点编号'))}"
                    + (f"；{note}" if note else "")
                    + (f"；操作人：{operator}" if operator else ""),
        })
        station["站点沿革"] = history
    return _station_public(station), ""


def correct_original_code(
    sample_id: int,
    original_code: str,
    reason: str = "",
    operator: str = "",
) -> tuple[dict[str, Any] | None, str]:
    sample = store.find(SAMPLES, int(sample_id))
    if sample is None:
        return None, f"水质样本 {sample_id} 不存在或已归档"
    code = _clean(original_code)
    old_code = _clean(sample.get(SAMPLE_ORIGINAL_CODE))
    if code and code not in station_directory()["by_code"]:
        return None, f"站号 {code} 未在站点登记中找到"
    sample[SAMPLE_ORIGINAL_CODE] = code
    history = list(sample.get("取证明细", []))
    history.append({
        "时间": _now(),
        "动作": "更正原站号",
        "原值": old_code,
        "新值": code,
        "原因": _clean(reason),
        "操作人": _clean(operator),
    })
    sample["取证明细"] = history
    sample["取证备注"] = _clean(reason) or sample.get("取证备注", "")
    return _sample_public(sample) | {"original_code": code}, ""


def sample_catalog(period: str | None = None) -> list[dict[str, Any]]:
    rows = store.rows(SAMPLES)
    if period:
        rows = [row for row in rows if _clean(row.get(SAMPLE_PERIOD)) == period]
    return [_sample_public(row) for row in rows]


def latest_sheet_for_period(period: str) -> dict[str, Any] | None:
    """取报告监测周期下最新的核对单：同一个监测期永远落在同一张核对单上。"""
    candidates = [
        row for row in store.table(SHEETS)
        if _clean(row.get("period")) == _clean(period)
    ]
    if not candidates:
        return None
    # 以最新建立的一张为准；修改同一张单只增加 revision，不改变它是当前单。
    return max(candidates, key=lambda row: int(row.get("id", 0)))


def _payload_value(payload: dict[str, Any], *names: str) -> Any:
    for name in names:
        if payload.get(name) is not None:
            return payload.get(name)
    return None


def resolve_action_sheet(report_id: int, sheet_id: int | None) -> dict[str, Any] | None:
    """动作没带核对单时，按报告监测周期取最新核对单。"""
    if sheet_id is not None:
        return store.find_in(SHEETS, int(sheet_id))
    report = store.find("assessment_report", int(report_id)) or {}
    period = _clean(report.get("监测周期"))
    return latest_sheet_for_period(period) if period else None


def run_report_action(
    entry_id: int,
    action: str,
    payload: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """评价报告的「提交报告」动作：先做证据受理，再推进报告状态。"""
    payload = payload or {}

    def reject(message: str) -> dict[str, Any]:
        return {"ok": False, "entry": None, "message": message, "context": {}}

    if action != "提交报告":
        return reject(f"动作「{action}」不属于取证受理范围")

    report = store.find("assessment_report", int(entry_id))
    if report is None:
        return reject(f"报告档案 {entry_id} 不存在或已归档")

    sheet_id = _payload_value(payload, "sheet_id", "sheetId", "核对单编号", "核对单")
    period = _clean(report.get("监测周期"))
    if sheet_id is None and period:
        # 同一监测期的报告优先复用已有核对单：连续两次提交落在同一张单上，
        # 靠幂等键把重复证据收敛为一份。
        sheet_row = latest_sheet_for_period(period)
        if sheet_row is not None:
            sheet_id = sheet_row["id"]
    if sheet_id is None:
        target_codes = _payload_value(payload, "station_codes", "station_ids", "站点")
        if target_codes:
            codes = target_codes if isinstance(target_codes, list) else [target_codes]
            normalized = []
            for code in codes:
                text = _clean(code)
                if text.isdigit():
                    station = store.find(STATIONS, int(text))
                    text = _clean((station or {}).get("站点编号")) or text
                normalized.append(text)
            sheet, error = create_sheet({
                "period": period,
                "station_codes": normalized,
                "sample_ids": _payload_value(payload, "sample_ids", "sampleIds", "样本") or [],
                "operator": _payload_value(payload, "operator", "操作人"),
            })
            if sheet is None:
                return reject(error)
            sheet_id = sheet["id"]
    if sheet_id is None:
        return reject("该报告监测周期还没有站点核对单，请先在取证工作台建立核对单")

    result = submit_evidence(
        report_id=int(entry_id),
        sheet_id=int(sheet_id),
        sample_ids=_payload_value(payload, "sample_ids", "sampleIds", "样本"),
        submission_key=_payload_value(payload, "submission_key", "submissionKey", "idempotency_key"),
        operator=_payload_value(payload, "operator", "操作人"),
        require_all=bool(payload.get("require_all", True)),
    )
    submission = result.get("submission") or {}
    sheet_row = store.find_in(SHEETS, int(sheet_id)) or {}
    context = submission_overview(
        int(entry_id), int(sheet_id),
        int(sheet_row.get("revision", 1) or 1),
        _payload_value(payload, "submission_key", "submissionKey", "idempotency_key"),
    )
    context.update({
        "report_id": int(entry_id),
        "sheet_id": int(sheet_id),
        "draft": result.get("draft"),
        "report": result.get("report"),
        "pending_site_codes": result.get("pending_site_codes", []),
        "replayed": bool(result.get("replayed")),
    })
    if not result.get("ok"):
        return {
            "ok": False,
            "entry": None,
            "message": str(result.get("message") or "证据受理未通过"),
            "context": context,
        }
    message = str(result.get("message") or "报告已提交")
    sheet_revision = submission.get("sheet_revision")
    if sheet_revision is not None:
        message = f"{message}（核对单第 {sheet_revision} 版）"
    return {"ok": True, "entry": dict(report), "message": message, "context": context}
