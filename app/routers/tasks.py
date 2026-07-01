"""异步任务模式接口。

提交接口立即返回 task_id；客户端凭 task_id 调用 /tasks/{task_id} 轮询结果。
适用于长耗时任务、批量任务、不希望长连接的客户端。

注意：当前实现把结果缓存在 API 进程内存中（带 TTL）。如需多实例水平扩展，需要把
``RabbitMQClient._results`` 替换为 Redis 等共享存储，或让客户端的轮询通过 sticky session
路由到提交时的同一实例。
"""

from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request

from app.schemas.shopee import TaskResultResponse, TaskSubmitResponse
from app.services.shopee_service import ShopeeService

router = APIRouter(tags=["async tasks"])


def get_service(request: Request) -> ShopeeService:
    return request.app.state.shopee_service


def _submit_response(task_id: str) -> TaskSubmitResponse:
    return TaskSubmitResponse(task_id=task_id, poll_url=f"/tasks/{task_id}")


@router.get(
    "/async/shop/items",
    response_model=TaskSubmitResponse,
    summary="[异步] 提交店铺商品任务",
)
async def submit_shop_items(
    site: str = Query(...),
    shop_id: int = Query(...),
    by: str = Query("relevancy"),
    order: str = Query("desc"),
    page: int = Query(1, ge=1),
    service: ShopeeService = Depends(get_service),
) -> TaskSubmitResponse:
    task_id = await service.submit(
        "shop_items",
        {"site": site, "shop_id": shop_id, "by": by, "order": order, "page": page},
    )
    return _submit_response(task_id)


@router.get(
    "/async/shop/shop_info",
    response_model=TaskSubmitResponse,
    summary="[异步] 提交店铺信息任务",
)
async def submit_shop_info(
    site: str = Query(...),
    shop_id: int = Query(...),
    service: ShopeeService = Depends(get_service),
) -> TaskSubmitResponse:
    task_id = await service.submit("shop_info", {"site": site, "shop_id": shop_id})
    return _submit_response(task_id)


@router.get(
    "/async/search/items",
    response_model=TaskSubmitResponse,
    summary="[异步] 提交关键词搜索任务",
)
async def submit_search_items(
    site: str = Query(...),
    keyword: str = Query(...),
    by: str = Query("relevancy"),
    order: str = Query("desc"),
    page: int = Query(1, ge=1),
    shop_id: Optional[int] = Query(None),
    service: ShopeeService = Depends(get_service),
) -> TaskSubmitResponse:
    params = {
        "site": site,
        "keyword": keyword,
        "by": by,
        "order": order,
        "page": page,
    }
    if shop_id is not None:
        params["shop_id"] = shop_id
    task_id = await service.submit("search_items", params)
    return _submit_response(task_id)


@router.get(
    "/async/list/items",
    response_model=TaskSubmitResponse,
    summary="[异步] 提交分类列表任务",
)
async def submit_list_items(
    target_url: str = Query(...),
    service: ShopeeService = Depends(get_service),
) -> TaskSubmitResponse:
    task_id = await service.submit("list_items", {"target_url": target_url})
    return _submit_response(task_id)


@router.get(
    "/async/item_detail",
    response_model=TaskSubmitResponse,
    summary="[异步] 提交商品详情任务",
)
async def submit_item_detail(
    site: str = Query(...),
    item_id: int = Query(...),
    shop_id: int = Query(...),
    service: ShopeeService = Depends(get_service),
) -> TaskSubmitResponse:
    task_id = await service.submit(
        "item_detail",
        {"site": site, "item_id": item_id, "shop_id": shop_id},
    )
    return _submit_response(task_id)


@router.get(
    "/tasks/{task_id}",
    response_model=TaskResultResponse,
    summary="查询异步任务结果",
    description=(
        "返回 status=pending 表示结果尚未到达；"
        "status=success/failed 表示已完成。结果在内存中缓存默认 TTL 秒，过期后再查会变回 pending。"
    ),
)
async def get_task_result(task_id: str, request: Request) -> TaskResultResponse:
    mq = request.app.state.mq
    result = mq.get_result(task_id)
    if result is None:
        return TaskResultResponse(task_id=task_id, status="pending")
    return TaskResultResponse(
        task_id=task_id,
        status=result.get("status", "failed"),
        data=result.get("data"),
        error=result.get("error"),
    )
