"""__NAME__领域服务：字段、状态和动作来自业务配置，数据处理骨架由基类复用。"""
from __future__ import annotations

from typing import Any

from app.services import evidence
from app.services.base import BaseModuleService


class AssessmentReportService(BaseModuleService):
    MODULE = "assessment_report"
    ENTITY = "报告档案"
    OPERATION_TERM = "提交报告"
    LIST_FIELDS = ["报告标题", "监测周期", "评价海域", "环境等级", "主要结论", "编制人", "报告状态", "备注说明"]
    REQUIRED_FIELDS = ["报告标题", "监测周期", "评价海域"]
    STATUS_ORDER = ["编写中", "已提交", "已审定", "已发布"]
    ACTION_RULES = {"提交报告": "已提交", "审定通过": "已审定", "发布报告": "已发布"}
    NEGATIVE_ACTIONS = []

    def run_action_result(
        self,
        entry_id: int,
        action: str,
        payload: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        # 提交报告不是简单改状态：必须先凭站点核对单受理采样证据，
        # 未确认样本退回草稿；审定通过 / 发布报告仍走普通状态流转。
        if action == "提交报告":
            return evidence.run_report_action(entry_id, action, payload)
        entry, message = self.run_action(entry_id, action)
        return {
            "ok": entry is not None,
            "entry": entry,
            "message": message,
            "context": {},
        }

    def run_action_with_payload(
        self,
        entry_id: int,
        action: str,
        payload: dict[str, Any] | None = None,
    ) -> tuple[dict[str, Any] | None, str]:
        outcome = self.run_action_result(entry_id, action, payload)
        return outcome["entry"], outcome["message"]
