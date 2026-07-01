"""同步 RPC 模式接口。

客户端调用后阻塞等待爬虫返回，路径与查询参数严格遵循原始 API 设计。
"""

from __future__ import annotations

import asyncio
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request

from app.schemas.shopee import ShopeeResponse
from app.services.shopee_service import ShopeeService

router = APIRouter(prefix="/shopee", tags=["shopee (sync RPC)"])


def get_service(request: Request) -> ShopeeService:
    return request.app.state.shopee_service


async def _run_rpc(service: ShopeeService, task_type: str, params: dict) -> ShopeeResponse:
    try:
        result = await service.rpc(task_type, params)
    except asyncio.TimeoutError:
        raise HTTPException(
            status_code=504,
            detail="Crawler did not respond within the RPC timeout. "
                   "The task may still complete — use the async /async + /tasks/{id} flow "
                   "for long-running scrapes.",
        )
    return ShopeeResponse(
        task_id=result["task_id"],
        status=result.get("status", "failed"),
        data=result.get("data"),
        error=result.get("error"),
    )


@router.get(
    "/shop/items",
    response_model=ShopeeResponse,
    summary="店铺商品列表",
    description="按店铺 ID 拉取该店铺下的商品列表，支持排序、翻页。",
)
async def shop_items(
    site: str = Query(..., description="站点代码：my/sg/id/th/vn/ph/tw/br/mx", examples=["my"]),
    shop_id: int = Query(..., description="店铺 ID", examples=[140500145]),
    by: str = Query("relevancy", description="排序字段：relevancy / sales / pop / ctime / price"),
    order: str = Query("desc", description="排序方向：asc / desc"),
    page: int = Query(1, ge=1, description="页码，从 1 开始"),
    service: ShopeeService = Depends(get_service),
) -> ShopeeResponse:
    params = {"site": site, "shop_id": shop_id, "by": by, "order": order, "page": page}
    return await _run_rpc(service, "shop_items", params)


@router.get(
    "/shop/shop_info",
    response_model=ShopeeResponse,
    summary="店铺信息",
    description="按店铺 ID 拉取店铺基本信息。",
)
async def shop_info(
    site: str = Query(..., examples=["my"]),
    shop_id: int = Query(..., examples=[140500145]),
    service: ShopeeService = Depends(get_service),
) -> ShopeeResponse:
    params = {"site": site, "shop_id": shop_id}
    return await _run_rpc(service, "shop_info", params)


@router.get(
    "/search/items",
    response_model=ShopeeResponse,
    summary="关键词搜索商品",
    description="按关键词搜索商品；若传入 shop_id，则限定在该店铺内搜索。",
)
async def search_items(
    site: str = Query(..., examples=["my"]),
    keyword: str = Query(..., examples=["iphone"]),
    by: str = Query("relevancy"),
    order: str = Query("desc"),
    page: int = Query(1, ge=1),
    shop_id: Optional[int] = Query(None, description="可选；店内搜索时传入"),
    service: ShopeeService = Depends(get_service),
) -> ShopeeResponse:
    params = {
        "site": site,
        "keyword": keyword,
        "by": by,
        "order": order,
        "page": page,
    }
    if shop_id is not None:
        params["shop_id"] = shop_id
    return await _run_rpc(service, "search_items", params)


@router.get(
    "/list/items",
    response_model=ShopeeResponse,
    summary="分类列表抓取",
    description="直接提交完整的 Shopee 分类列表 URL 给爬虫执行。",
)
async def list_items(
    site: str = Query(..., description="站点代码：my/sg/id/th/vn/ph/tw/br/mx", examples=["sg"]),
    target_url: str = Query(..., description="完整 Shopee 分类列表 URL"),
    service: ShopeeService = Depends(get_service),
) -> ShopeeResponse:
    return await _run_rpc(service, "list_items", {"site": site, "target_url": target_url})


@router.get(
    "/item_detail",
    response_model=ShopeeResponse,
    summary="商品详情",
    description="按商品 ID + 店铺 ID 拉取商品详情。",
)
async def item_detail(
    site: str = Query(..., examples=["sg"]),
    item_id: int = Query(..., examples=[4457387648]),
    shop_id: int = Query(..., examples=[318043109]),
    service: ShopeeService = Depends(get_service),
) -> ShopeeResponse:
    params = {"site": site, "item_id": item_id, "shop_id": shop_id}
    return await _run_rpc(service, "item_detail", params)
