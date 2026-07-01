"""业务服务层：构造任务消息（含目标 URL），交给 RabbitMQ 客户端发布。

URL 拼接基于 Shopee 各站点公开的内部接口。爬虫端如果想自己拼，可以忽略 ``url`` 字段，
按 ``task_type`` + ``params`` 自行处理。
"""

from __future__ import annotations

import time
import uuid
from typing import Any, Optional
from urllib.parse import urlencode

from app.config import Settings
from app.core.rabbitmq import RabbitMQClient


SHOPEE_BASE: dict[str, str] = {
    "my": "https://shopee.com.my",
    "sg": "https://shopee.sg",
    "id": "https://shopee.co.id",
    "th": "https://shopee.co.th",
    "vn": "https://shopee.vn",
    "ph": "https://shopee.ph",
    "tw": "https://shopee.tw",
    "br": "https://shopee.com.br",
    "mx": "https://shopee.com.mx",
}


def _base(site: str) -> str:
    return SHOPEE_BASE.get(site, SHOPEE_BASE["sg"])


def build_url(task_type: str, params: dict[str, Any]) -> str:
    if task_type == "list_items":
        return str(params["target_url"])

    site = params.get("site", "sg")
    base = _base(site)

    if task_type == "shop_items":
        q = {
            "by": params.get("by", "relevancy"),
            "order": params.get("order", "desc"),
            "page": params.get("page", 1),
            "shopid": params["shop_id"],
        }
        return f"{base}/api/v4/shop/search_items?{urlencode(q)}"

    if task_type == "shop_info":
        return f"{base}/api/v4/shop/get_shop_detail?shopid={params['shop_id']}"

    if task_type == "search_items":
        page = int(params.get("page", 1))
        q: dict[str, Any] = {
            "keyword": params["keyword"],
            "by": params.get("by", "relevancy"),
            "order": params.get("order", "desc"),
            "page_type": "search",
            "newest": (page - 1) * 60,
            "limit": 60,
        }
        if params.get("shop_id"):
            q["match_id"] = params["shop_id"]
        return f"{base}/api/v4/search/search_items?{urlencode(q)}"

    if task_type == "item_detail":
        q = {"itemid": params["item_id"], "shopid": params["shop_id"]}
        return f"{base}/api/v4/item/get?{urlencode(q)}"

    raise ValueError(f"Unknown task_type: {task_type}")


class ShopeeService:
    def __init__(self, mq: RabbitMQClient, settings: Settings) -> None:
        self.mq = mq
        self.settings = settings

    def _new_task(
        self, task_type: str, params: dict[str, Any], mode: str
    ) -> dict[str, Any]:
        task_id = str(uuid.uuid4())
        return {
            "task_id": task_id,
            "task_type": task_type,
            "params": params,
            "url": build_url(task_type, params),
            "callback_mode": mode,
            "timestamp": time.time(),
        }

    async def rpc(
        self,
        task_type: str,
        params: dict[str, Any],
        timeout: Optional[float] = None,
    ) -> dict[str, Any]:
        task = self._new_task(task_type, params, "rpc")
        return await self.mq.submit_rpc(task, timeout=timeout)

    async def submit(self, task_type: str, params: dict[str, Any]) -> str:
        task = self._new_task(task_type, params, "queue")
        await self.mq.submit_async(task)
        return task["task_id"]
