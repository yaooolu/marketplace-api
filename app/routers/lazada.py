"""Lazada 同步 RPC 模式接口。

客户端调用后阻塞等待爬虫返回。商品详情支持两种查询方式：站点+商品ID+店铺ID，或直接传 page_link；
店铺信息与店铺商品列表仅支持 page_link 方式。
"""

from __future__ import annotations

import asyncio
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request

from app.schemas.lazada import LazadaResponse
from app.services.lazada_service import LazadaService

router = APIRouter(prefix="/lazada", tags=["lazada (sync RPC)"])


def get_service(request: Request) -> LazadaService:
    return request.app.state.lazada_service


async def _run_rpc(service: LazadaService, task_type: str, params: dict) -> LazadaResponse:
    try:
        result = await service.rpc(task_type, params)
    except asyncio.TimeoutError:
        raise HTTPException(
            status_code=504,
            detail="Crawler did not respond within the RPC timeout.",
        )
    return LazadaResponse(
        task_id=result["task_id"],
        status=result.get("status", "failed"),
        data=result.get("data"),
        error=result.get("error"),
    )


@router.get(
    "/item_detail",
    response_model=LazadaResponse,
    summary="商品详情",
    description=(
        "按商品 ID + 店铺 ID 拉取商品详情，或直接传入商品页面链接 `page_link`。\n\n"
        "两种方式二选一：传入 `page_link` 时其它参数被忽略；否则必须同时提供 `site`、`item_id`、`shop_id`。"
    ),
)
async def item_detail(
    site: Optional[str] = Query(None, description="站点代码：my/sg/id/th/vn/ph", examples=["sg"]),
    item_id: Optional[int] = Query(None, description="商品 ID", examples=[4457387648]),
    shop_id: Optional[int] = Query(None, description="店铺 ID", examples=[318043109]),
    page_link: Optional[str] = Query(None, description="商品页面 URL", examples=["https://www.lazada.sg/products/..."]),
    service: LazadaService = Depends(get_service),
) -> LazadaResponse:
    if page_link:
        params: dict = {"page_link": page_link}
    else:
        if not (site and item_id and shop_id):
            raise HTTPException(
                status_code=400,
                detail="必须提供 page_link，或同时提供 site/item_id/shop_id。",
            )
        params = {"site": site, "item_id": item_id, "shop_id": shop_id}
    return await _run_rpc(service, "item_detail", params)


@router.get(
    "/search/items",
    response_model=LazadaResponse,
    summary="关键词搜索商品",
    description="按关键词搜索 Lazada 商品。",
)
async def search_items(
    site: str = Query(..., description="站点代码：my/sg/id/th/vn/ph", examples=["my"]),
    keyword: str = Query(..., examples=["iphone"]),
    by: str = Query("sort", description="排序方式，如 sort / priceasc / pricedesc / popular / newest"),
    service: LazadaService = Depends(get_service),
) -> LazadaResponse:
    params = {"site": site, "keyword": keyword, "by": by}
    return await _run_rpc(service, "search_items", params)


@router.get(
    "/shop/shop_info",
    response_model=LazadaResponse,
    summary="店铺信息（按链接）",
    description="按店铺页面链接拉取店铺基本信息。",
)
async def shop_info(
    page_link: str = Query(..., description="店铺页面 URL", examples=["https://www.lazada.sg/shop/..."]),
    service: LazadaService = Depends(get_service),
) -> LazadaResponse:
    params = {"page_link": page_link}
    return await _run_rpc(service, "shop_info", params)


@router.get(
    "/shop/items",
    response_model=LazadaResponse,
    summary="店铺商品列表（按链接）",
    description="按店铺页面链接拉取该店铺的商品列表。",
)
async def shop_items(
    page_link: str = Query(..., description="店铺页面 URL", examples=["https://www.lazada.sg/shop/..."]),
    service: LazadaService = Depends(get_service),
) -> LazadaResponse:
    params = {"page_link": page_link}
    return await _run_rpc(service, "shop_items", params)
