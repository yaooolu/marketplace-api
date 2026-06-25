"""Lazada 业务服务层：构造任务消息（含目标 URL），交给 RabbitMQ 客户端发布。

URL 拼接基于 Lazada 各站点公开的页面/接口。爬虫端如果想自己拼，可以忽略 ``url`` 字段，
按 ``task_type`` + ``params`` 自行处理。当用户直接传入 ``page_link`` 时，``url`` 即为该链接。
"""

from __future__ import annotations

import time
import uuid
from typing import Any, Optional
from urllib.parse import urlencode

from app.config import Settings
from app.core.rabbitmq import RabbitMQClient


LAZADA_BASE: dict[str, str] = {
    "my": "https://www.lazada.com.my",
    "sg": "https://www.lazada.sg",
    "id": "https://www.lazada.co.id",
    "th": "https://www.lazada.co.th",
    "vn": "https://www.lazada.vn",
    "ph": "https://www.lazada.com.ph",
}


def _base(site: str) -> str:
    return LAZADA_BASE.get(site, LAZADA_BASE["sg"])


def build_url(task_type: str, params: dict[str, Any]) -> Optional[str]:
    if params.get("page_link"):
        return params["page_link"]

    site = params.get("site", "sg")
    base = _base(site)

    if task_type == "item_detail":
        return f"{base}/products/-i{params['item_id']}-s{params['shop_id']}.html"

    if task_type == "search_items":
        q: dict[str, Any] = {"q": params["keyword"]}
        if params.get("by"):
            q["sort"] = params["by"]
        return f"{base}/catalog/?{urlencode(q)}"

    return None


class LazadaService:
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
        return await self.mq.submit_rpc(
            task,
            timeout=timeout,
            routing_key=self.settings.rabbitmq_lazada_task_queue,
        )

    async def submit(self, task_type: str, params: dict[str, Any]) -> str:
        task = self._new_task(task_type, params, "queue")
        await self.mq.submit_async(
            task, routing_key=self.settings.rabbitmq_lazada_task_queue
        )
        return task["task_id"]
