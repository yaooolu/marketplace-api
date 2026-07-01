from typing import Any, Literal, Optional

from pydantic import BaseModel, Field


TaskType = Literal["shop_items", "shop_info", "search_items", "item_detail", "list_items"]
ResultStatus = Literal["success", "failed"]


class ShopeeResponse(BaseModel):
    """同步 RPC 接口的返回结构。"""

    task_id: str = Field(..., description="本次任务的唯一 ID（也是 RabbitMQ correlation_id）")
    status: ResultStatus
    data: Optional[Any] = Field(None, description="爬虫返回的原始数据")
    error: Optional[str] = None


class TaskSubmitResponse(BaseModel):
    """异步提交任务后立即返回的结构，客户端凭 task_id 轮询。"""

    task_id: str
    status: Literal["pending"] = "pending"
    poll_url: str = Field(..., description="结果轮询地址")


class TaskResultResponse(BaseModel):
    """异步轮询结果的返回结构。"""

    task_id: str
    status: Literal["pending", "success", "failed"]
    data: Optional[Any] = None
    error: Optional[str] = None
