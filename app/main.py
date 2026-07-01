"""FastAPI 入口。

启动时连接 RabbitMQ、绑定服务到 ``app.state``；关闭时断开连接、回收后台任务。
"""

from __future__ import annotations

import logging
from contextlib import asynccontextmanager
from typing import AsyncIterator

from fastapi import FastAPI

from app.config import get_settings
from app.core.rabbitmq import RabbitMQClient
from app.routers import async_tasks, lazada, shopee
from app.services.lazada_service import LazadaService
from app.services.shopee_service import ShopeeService

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    settings = get_settings()
    mq = RabbitMQClient(settings)
    await mq.connect()

    app.state.settings = settings
    app.state.mq = mq
    app.state.shopee_service = ShopeeService(mq, settings)
    app.state.lazada_service = LazadaService(mq, settings)
    try:
        yield
    finally:
        await mq.close()


app = FastAPI(
    title="Marketplace API",
    description=(
        "面向客户的电商数据采集 API。\n\n"
        "- 同步 `/shopee/*`：阻塞等待爬虫返回结果（RPC over RabbitMQ）。\n"
        "- 异步 `/async/*` + `/tasks/{task_id}`：立即返回 task_id，凭 ID 轮询结果。\n\n"
        "底层任务通过 RabbitMQ 转发给独立的爬虫服务执行。"
    ),
    version="0.1.0",
    lifespan=lifespan,
)

app.include_router(shopee.router)
app.include_router(lazada.router)
app.include_router(async_tasks.router)


@app.get("/healthz", tags=["meta"], summary="健康检查")
async def healthz() -> dict[str, str]:
    return {"status": "ok"}
