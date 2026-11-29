"""取证工作台集成测试：旧站名归并、核对单、证据受理与回查。

每个用例开始前重置内存仓库，避免用例之间互相污染。
"""
from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.store import store

client = TestClient(app)


@pytest.fixture(autouse=True)
def reset_store():
    store.__init__()
    yield
    store.__init__()


def _samples_by_id():
    return {int(row["id"]): row for row in store.rows("water_quality")}


class TestStationAliasMerge:
    def test_two_stations_share_bay_alias(self):
        resp = client.get("/api/evidence/stations")
        assert resp.status_code == 200
        stations = {item["site_code"]: item for item in resp.json()["items"]}
        assert "BW-01" in stations and "BW-02" in stations
        assert "北湾" in stations["BW-01"]["aliases"]
        assert "北湾" in stations["BW-02"]["aliases"]

    def test_merge_old_name_appends_history(self):
        resp = client.post("/api/evidence/stations/6/aliases",
                           json={"alias": "北港湾", "note": "历史叫法", "operator": "工程师"})
        assert resp.status_code == 200
        data = resp.json()
        assert data["ok"] is True
        assert "北港湾" in data["station"]["aliases"]
        assert any(item["事件"] == "归并旧站名" for item in data["station"]["history"])


class TestSheetClassification:
    def test_shared_alias_stays_pending(self):
        sheet = client.get("/api/evidence/sheets/1").json()["sheet"]
        samples = {item["sample_id"]: item for item in sheet["samples"]}
        # 样本 6 只写「北湾」，两个站共用该简称 -> 必须停在待核对
        assert samples[6]["status"] == "待核对"
        assert set(samples[6]["pending_site_codes"]) == {"BW-01", "BW-02"}
        # 样本 7 有原站号 BW-01 -> 唯一归属
        assert samples[7]["status"] == "已确认"
        assert samples[7]["site_code"] == "BW-01"

    def test_station_outside_sheet_stays_pending(self):
        resp = client.post("/api/evidence/sheets", json={
            "period": "2026-06~2026-08",
            "station_codes": ["BW-01"],
            "sample_ids": [8],
        })
        sheet = resp.json()["sheet"]
        sample = sheet["samples"][0]
        assert sample["status"] == "待核对"
        assert sample["pending_site_codes"] == ["BW-02"]

    def test_unknown_original_code_is_pending(self):
        resp = client.post("/api/evidence/samples/6/original-code",
                           json={"original_code": "", "reason": "测试"})
        assert resp.status_code == 200
        # 清空原站号后仍按共用简称停在待核对
        sheet = client.get("/api/evidence/sheets/1").json()["sheet"]
        sample = next(item for item in sheet["samples"] if item["sample_id"] == 6)
        assert sample["status"] == "待核对"


class TestEvidenceSubmission:
    def test_unconfirmed_sample_keeps_draft_and_lists_codes(self):
        resp = client.post("/api/assessment_report/4/actions", json={
            "action": "提交报告", "sheet_id": 1, "sample_ids": [1, 6, 7],
        })
        data = resp.json()
        assert data["ok"] is False
        assert data["entry"] is None
        context = data["context"]
        assert context["latest"]["stage"] == "待核对"
        assert set(context["latest"]["pending_site_codes"]) == {"BW-01", "BW-02"}
        assert context["draft"]["status"] == "草稿"
        # 报告不推进
        report = client.get("/api/assessment_report/4").json()
        assert report["status"] == "编写中"

    def test_accepted_samples_become_frozen_evidence(self):
        resp = client.post("/api/assessment_report/4/actions", json={
            "action": "提交报告", "sheet_id": 1, "sample_ids": [7],
        })
        data = resp.json()
        assert data["ok"] is True
        assert data["context"]["accepted"]["site_codes"] == ["BW-01"]
        evidence = client.get("/api/evidence/reports/4").json()["evidence"]
        assert [(row["sample_id"], row["site_code"]) for row in evidence] == [(7, "BW-01")]

    def test_duplicate_submission_yields_single_evidence(self):
        body = {"action": "提交报告", "sheet_id": 1, "sample_ids": [7]}
        first = client.post("/api/assessment_report/4/actions", json=body).json()
        second = client.post("/api/assessment_report/4/actions", json=body).json()
        assert first["ok"] and second["ok"]
        assert second["context"]["replayed"] is True
        assert second["context"]["latest"]["submission_id"] == first["context"]["latest"]["submission_id"]
        evidence = client.get("/api/evidence/reports/4").json()["evidence"]
        matching = [row for row in evidence if row["sample_id"] == 7]
        assert len(matching) == 1

    def test_correction_after_lost_response_replay_keeps_first_site(self):
        """应答丢失后原站号被更正，回查仍能给出第一次受理的站号。"""
        first = client.post("/api/assessment_report/4/actions", json={
            "action": "提交报告", "sheet_id": 1, "sample_ids": [7],
        }).json()
        assert first["ok"] is True
        assert first["context"]["accepted"]["site_codes"] == ["BW-01"]

        client.post("/api/evidence/samples/7/original-code",
                    json={"original_code": "BW-02", "reason": "复核"})

        # 另一处重试：同一核对单幂等键 -> 回放首次受理
        retry = client.post("/api/assessment_report/4/actions", json={
            "action": "提交报告", "sheet_id": 1, "sample_ids": [7],
        }).json()
        assert retry["ok"] is True
        assert retry["context"]["replayed"] is True
        assert retry["context"]["accepted"]["site_codes"] == ["BW-01"]

        # 回查接口独立确认第一次是否受理及计入站号
        status = client.get("/api/evidence/reports/4/submission?sheet_id=1").json()
        assert status["first"]["accepted"] is True
        assert status["first"]["site_codes"] == ["BW-01"]
        assert status["latest"]["attempt"] == 1

    def test_new_sheet_revision_evaluates_corrected_code(self):
        client.post("/api/assessment_report/4/actions", json={
            "action": "提交报告", "sheet_id": 1, "sample_ids": [7],
        })
        client.post("/api/evidence/samples/7/original-code",
                    json={"original_code": "BW-02", "reason": "复核"})
        # 修改核对单 -> 新版本，重新评估，此次样本 7 归属 BW-02
        patch = client.patch("/api/evidence/sheets/1", json={"sample_ids": [7]}).json()
        assert patch["sheet"]["revision"] == 2
        retry = client.post("/api/assessment_report/4/actions", json={
            "action": "提交报告", "sheet_id": 1, "sample_ids": [7],
        }).json()
        assert retry["ok"] is True
        assert retry["context"]["latest"]["sheet_revision"] == 2
        assert retry["context"]["latest"]["site_codes"] == ["BW-02"]
        # 回查：第一次受理仍停在 BW-01，新版受理在 BW-02
        status = client.get("/api/evidence/reports/4/submission?sheet_id=1").json()
        assert status["first"]["sheet_revision"] == 1
        assert status["first"]["site_codes"] == ["BW-01"]
        assert status["latest"]["sheet_revision"] == 2
        assert status["latest"]["site_codes"] == ["BW-02"]
        # 报告的当前依据以最新受理为准，同一份样本只留一条
        evidence = client.get("/api/evidence/reports/4").json()["evidence"]
        matching = [row for row in evidence if row["sample_id"] == 7]
        assert len(matching) == 1
        assert matching[0]["site_code"] == "BW-02"

    def test_evidence_frozen_after_review(self):
        client.post("/api/assessment_report/4/actions", json={
            "action": "提交报告", "sheet_id": 1, "sample_ids": [7],
        })
        client.post("/api/assessment_report/4/actions", json={"action": "审定通过"})
        retry = client.post("/api/assessment_report/4/actions", json={
            "action": "提交报告", "sheet_id": 1, "sample_ids": [7],
        }).json()
        assert retry["ok"] is False
        assert "冻结" in retry["message"]


class TestRenameDoesNotRewriteReports:
    def test_renamed_station_keeps_old_report_snapshot(self):
        before = client.get("/api/evidence/reports/1").json()["evidence"]
        assert before[0]["site_name"] == "黄海监测站"
        resp = client.post("/api/evidence/stations/1/rename", json={
            "new_name": "黄海一号监测站", "reason": "规范化命名", "operator": "工程师",
        })
        assert resp.json()["ok"] is True
        after = client.get("/api/evidence/reports/1").json()["evidence"]
        assert after[0]["site_name"] == "黄海监测站"
        assert after[0]["site_code"] == "BH-001"
        assert after[0]["sample_id"] == 1
        # 新填报的旧名仍按唯一站名解析
        stations = {item["site_code"]: item for item in
                    client.get("/api/evidence/stations").json()["items"]}
        assert stations["BH-001"]["aliases"] == ["黄海监测站"]


class TestSheetCreation:
    def test_create_sheet_auto_attaches_period_samples(self):
        resp = client.post("/api/evidence/sheets", json={
            "period": "2026-06~2026-08", "station_codes": ["BW-01", "BW-02"],
        })
        sheet = resp.json()["sheet"]
        # 只附上对得上核对单站点的样本；黄海/东海的样本不塞进来。
        assert sheet["sample_ids"] == [6, 7, 8]
        assert sheet["period"] == "2026-06~2026-08"

    def test_unknown_station_rejected(self):
        resp = client.post("/api/evidence/sheets", json={
            "period": "2026-06~2026-08", "station_codes": ["NOPE-9"],
        })
        assert resp.json()["ok"] is False


class TestReportSubmissionWithoutSheet:
    def test_report_without_sheet_is_rejected(self):
        resp = client.post("/api/assessment_report/2/actions", json={
            "action": "提交报告",
        })
        data = resp.json()
        assert data["ok"] is False
        assert "核对单" in data["message"]


class TestStationRegistration:
    def test_register_two_stations_sharing_alias(self):
        first = client.post("/api/evidence/stations", json={
            "site_code": "BW-11", "site_name": "北湾十一号站", "area": "渤海",
            "aliases": ["北湾"], "operator": "工程师",
        }).json()
        second = client.post("/api/evidence/stations", json={
            "site_code": "BW-12", "site_name": "北湾十二号站", "area": "渤海",
            "aliases": ["北湾"], "operator": "工程师",
        }).json()
        assert first["ok"] and second["ok"]
        stations = {item["site_code"]: item for item in
                    client.get("/api/evidence/stations").json()["items"]}
        assert stations["BW-11"]["aliases"] == ["北湾"]
        assert stations["BW-12"]["aliases"] == ["北湾"]

    def test_duplicate_code_rejected(self):
        resp = client.post("/api/evidence/stations", json={
            "site_code": "BW-01", "site_name": "重复站", "area": "渤海",
        }).json()
        assert resp["ok"] is False
        assert "已登记" in resp["message"]


class TestDraftSelectionScope:
    def test_unchecked_pending_sample_does_not_block(self):
        """只写共用简称的样本没勾选时，不应挡住本次提交。"""
        client.put("/api/evidence/reports/4/draft/samples", json={"sample_ids": [7]})
        resp = client.post("/api/assessment_report/4/actions", json={
            "action": "提交报告", "sheet_id": 1,
        }).json()
        assert resp["ok"] is True
        assert resp["context"]["latest"]["sample_ids"] == [7]
        assert resp["context"]["latest"]["site_codes"] == ["BW-01"]

    def test_workbench_action_uses_draft_selection(self):
        client.put("/api/evidence/reports/4/draft/samples", json={"sample_ids": [7]})
        resp = client.post("/api/assessment_report/4/actions", json={
            "action": "提交报告", "sheet_id": 1,
        }).json()
        assert resp["ok"] is True
        evidence = client.get("/api/evidence/reports/4").json()["evidence"]
        # 只计入勾选的样本 7，未勾选的样本 6 不进报告依据
        assert [row["sample_id"] for row in evidence] == [7]

    def test_both_places_agree_on_first_submission(self):
        client.post("/api/assessment_report/4/actions", json={
            "action": "提交报告", "sheet_id": 1, "sample_ids": [7],
        })
        report_side = client.get(
            "/api/evidence/reports/4/submission?sheet_id=1").json()
        sheet_side = client.get("/api/evidence/sheets/1").json()["sheet"]
        assert report_side["first"]["submission_id"] == sheet_side["accepted_receipt"]["submission_id"]
        assert report_side["first"]["stage"] == sheet_side["accepted_receipt"]["stage"]
        assert report_side["first"]["site_codes"] == sheet_side["accepted_receipt"]["site_codes"]


class TestRenameAfterEvidence:
    def test_rename_does_not_change_accepted_evidence(self):
        client.post("/api/assessment_report/4/actions", json={
            "action": "提交报告", "sheet_id": 1, "sample_ids": [7],
        })
        before = client.get("/api/evidence/reports/4").json()["evidence"][0]
        client.post("/api/evidence/stations/6/rename", json={
            "new_name": "北湾西站", "reason": "规范化", "operator": "工程师",
        })
        after = client.get("/api/evidence/reports/4").json()["evidence"][0]
        assert after["site_name"] == before["site_name"] == "北湾一号站"
        assert after["site_code"] == "BW-01"
        # 站点目录已更新，旧站名变成曾用简称
        stations = {item["site_code"]: item for item in
                    client.get("/api/evidence/stations").json()["items"]}
        assert stations["BW-01"]["site_name"] == "北湾西站"
        assert "北湾一号站" in stations["BW-01"]["aliases"]
