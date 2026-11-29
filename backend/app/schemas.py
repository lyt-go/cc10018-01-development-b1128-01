"""通用接口契约；模块字段由领域服务持有，不再为每个模块复制一份模型类。"""
from __future__ import annotations

from typing import Any, Generic, TypeVar

from pydantic import BaseModel, Field

T = TypeVar("T")


class PageResult(BaseModel, Generic[T]):
    items: list[T]
    total: int
    page: int = 1
    size: int = 20


class ActionResult(BaseModel):
    ok: bool
    message: str
    entry: dict[str, Any] | None = None


class EntryPayload(BaseModel):
    values: dict[str, Any] = Field(default_factory=dict)
    remark: str | None = None


class ActionPayload(BaseModel):
    action: str
    remark: str | None = None
    # 证据受理参数：核对单、勾选的样本、幂等键和操作人。
    sheet_id: int | None = None
    sheetId: int | None = None
    sampleIds: list[int] | None = None
    submissionKey: str | None = None
    sample_ids: list[int] | None = None
    submission_key: str | None = None
    operator: str | None = None


class ActionOutcome(ActionResult):
    """动作执行结果；需业务校验的动作额外返回结构化上下文（如待补齐站号）。"""

    context: dict[str, Any] = Field(default_factory=dict)
