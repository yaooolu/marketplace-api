import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock

from app.routers import async_tasks


class AsyncMarketplaceRouteTests(unittest.TestCase):
    def setUp(self) -> None:
        self.shopee_service = SimpleNamespace(submit=AsyncMock(return_value="shopee-task-1"))
        self.lazada_service = SimpleNamespace(submit=AsyncMock(return_value="lazada-task-1"))

    def test_shopee_namespaced_async_route_uses_shopee_service(self) -> None:
        response = self._run_async(
            async_tasks.submit_shopee_list_items(
                site="sg",
                target_url="https://shopee.sg/cat?page=0&sortBy=sales",
                service=self.shopee_service,
            )
        )

        self.assertEqual(
            response.model_dump(),
            {
                "task_id": "shopee-task-1",
                "status": "pending",
                "poll_url": "/tasks/shopee-task-1",
            },
        )
        self.shopee_service.submit.assert_awaited_once_with(
            "list_items",
            {"site": "sg", "target_url": "https://shopee.sg/cat?page=0&sortBy=sales"},
        )

    def test_lazada_namespaced_async_route_uses_lazada_service(self) -> None:
        response = self._run_async(
            async_tasks.submit_lazada_shop_items(
                page_link="https://www.lazada.sg/shop/demo",
                service=self.lazada_service,
            )
        )

        self.assertEqual(
            response.model_dump(),
            {
                "task_id": "lazada-task-1",
                "status": "pending",
                "poll_url": "/tasks/lazada-task-1",
            },
        )
        self.lazada_service.submit.assert_awaited_once_with(
            "shop_items",
            {"page_link": "https://www.lazada.sg/shop/demo"},
        )

    def _run_async(self, coro):
        import asyncio

        return asyncio.run(coro)


if __name__ == "__main__":
    unittest.main()
