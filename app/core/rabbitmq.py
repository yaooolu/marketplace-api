"""RabbitMQ 客户端：负责发布任务、监听结果、为同步 RPC 与异步轮询两种模式提供底层支持。

设计要点：
- 任务发布到共享队列 ``rabbitmq_task_queue``，由爬虫端消费。
- 每个 API 实例启动时会声明一个临时的、独占的 reply queue（``exclusive``/``auto_delete``）。
  发布任务时把这个队列名写入 AMQP ``reply_to`` 属性，爬虫端拿到结果后必须按此回写，
  从而保证 RPC 的结果总是回到发起请求的那个 API 实例。
- 收到的结果有两个用途：
  1. 唤醒当前实例上等待该 ``task_id`` 的 Future（RPC 模式）；
  2. 缓存到 ``_results`` 字典中，供异步模式的客户端轮询（默认 TTL ``task_result_ttl`` 秒）。
"""

from __future__ import annotations

import asyncio
import json
import logging
import time
from typing import Any, Optional

import aio_pika
from aio_pika.abc import (
    AbstractIncomingMessage,
    AbstractRobustChannel,
    AbstractRobustConnection,
    AbstractRobustQueue,
)

from app.config import Settings

logger = logging.getLogger(__name__)


class RabbitMQClient:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.connection: Optional[AbstractRobustConnection] = None
        self.channel: Optional[AbstractRobustChannel] = None
        self.task_queue: Optional[AbstractRobustQueue] = None
        self.reply_queue: Optional[AbstractRobustQueue] = None
        self.reply_queue_name: str = ""

        self._pending: dict[str, asyncio.Future[dict[str, Any]]] = {}
        self._results: dict[str, tuple[dict[str, Any], float]] = {}
        self._gc_task: Optional[asyncio.Task[None]] = None

    async def connect(self) -> None:
        self.connection = await aio_pika.connect_robust(self.settings.rabbitmq_url)
        self.channel = await self.connection.channel()
        await self.channel.set_qos(prefetch_count=32)

        self.task_queue = await self.channel.declare_queue(
            self.settings.rabbitmq_task_queue, durable=True
        )
        await self.channel.declare_queue(
            self.settings.rabbitmq_lazada_task_queue, durable=True
        )

        # 每个 API 实例独占一个 reply queue，server 自动生成名字，连接断开即清理。
        self.reply_queue = await self.channel.declare_queue(
            "", exclusive=True, auto_delete=True
        )
        self.reply_queue_name = self.reply_queue.name
        await self.reply_queue.consume(self._on_result, no_ack=False)

        self._gc_task = asyncio.create_task(self._gc_loop())

        logger.info(
            "RabbitMQ connected. task_queue=%s reply_queue=%s",
            self.settings.rabbitmq_task_queue,
            self.reply_queue_name,
        )

    async def close(self) -> None:
        if self._gc_task is not None:
            self._gc_task.cancel()
            try:
                await self._gc_task
            except asyncio.CancelledError:
                pass
        if self.connection is not None and not self.connection.is_closed:
            await self.connection.close()

    async def _publish(self, task: dict[str, Any], routing_key: Optional[str] = None) -> None:
        assert self.channel is not None, "RabbitMQClient not connected"
        message_task = dict(task)
        message_task["published_at"] = time.time()
        resolved_routing_key = routing_key or self.settings.rabbitmq_task_queue
        logger.info(
            "Publishing task task_id=%s task_type=%s routing_key=%s callback_mode=%s",
            message_task.get("task_id"),
            message_task.get("task_type"),
            resolved_routing_key,
            message_task.get("callback_mode"),
        )
        body = json.dumps(message_task, ensure_ascii=False).encode("utf-8")
        message = aio_pika.Message(
            body=body,
            content_type="application/json",
            correlation_id=task["task_id"],
            reply_to=self.reply_queue_name,
            delivery_mode=aio_pika.DeliveryMode.PERSISTENT,
        )
        await self.channel.default_exchange.publish(
            message, routing_key=resolved_routing_key
        )

    async def submit_rpc(
        self,
        task: dict[str, Any],
        timeout: Optional[float] = None,
        routing_key: Optional[str] = None,
    ) -> dict[str, Any]:
        """发布任务并等待结果。超时会抛 asyncio.TimeoutError。"""
        timeout = timeout if timeout is not None else self.settings.rpc_timeout
        task_id = task["task_id"]
        loop = asyncio.get_running_loop()
        future: asyncio.Future[dict[str, Any]] = loop.create_future()
        self._pending[task_id] = future
        try:
            await self._publish(task, routing_key)
            return await asyncio.wait_for(future, timeout=timeout)
        finally:
            self._pending.pop(task_id, None)

    async def submit_async(
        self, task: dict[str, Any], routing_key: Optional[str] = None
    ) -> None:
        """只发布不等待，客户端后续凭 task_id 轮询。"""
        await self._publish(task, routing_key)

    def get_result(self, task_id: str) -> Optional[dict[str, Any]]:
        entry = self._results.get(task_id)
        if entry is None:
            return None
        result, expires_at = entry
        if time.time() > expires_at:
            self._results.pop(task_id, None)
            return None
        return result

    async def _on_result(self, message: AbstractIncomingMessage) -> None:
        async with message.process(requeue=False):
            try:
                payload = json.loads(message.body.decode("utf-8"))
            except (json.JSONDecodeError, UnicodeDecodeError):
                logger.exception("Bad result message body, dropping")
                return

            task_id = payload.get("task_id") or message.correlation_id
            if not task_id:
                logger.warning("Result message missing task_id, dropping")
                return
            payload["task_id"] = task_id

            future = self._pending.get(task_id)
            if future is not None and not future.done():
                future.set_result(payload)

            expires_at = time.time() + self.settings.task_result_ttl
            self._results[task_id] = (payload, expires_at)

    async def _gc_loop(self) -> None:
        while True:
            try:
                await asyncio.sleep(60)
            except asyncio.CancelledError:
                return
            now = time.time()
            expired = [tid for tid, (_, exp) in self._results.items() if now > exp]
            for tid in expired:
                self._results.pop(tid, None)
            if expired:
                logger.debug("Expired %d task results", len(expired))
