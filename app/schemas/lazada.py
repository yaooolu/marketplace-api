from typing import Any, Literal, Optional

from pydantic import BaseModel, Field


LazadaTaskType = Literal["item_detail", "search_items", "shop_info", "shop_items"]
ResultStatus = Literal["success", "failed"]


class LazadaResponse(BaseModel):
    """同步 RPC 接口的返回结构。"""

    task_id: str = Field(..., description="本次任务的唯一 ID（也是 RabbitMQ correlation_id）")
    status: ResultStatus
    data: Optional[Any] = Field(None, description="爬虫返回的原始数据")
    error: Optional[str] = None
