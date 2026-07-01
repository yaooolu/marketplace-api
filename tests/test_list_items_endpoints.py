import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock

from app.routers import async_tasks, shopee


class ListItemsEndpointTests(unittest.TestCase):
    def setUp(self) -> None:
        self.service = SimpleNamespace(
            rpc=AsyncMock(
                return_value={
                    "task_id": "rpc-task-1",
                    "status": "success",
                    "data": {"ok": True},
                    "error": None,
                }
            ),
            submit=AsyncMock(return_value="async-task-1"),
        )

    def test_sync_list_items_uses_target_url_task(self) -> None:
        site = "sg"
        target_url = (
            "https://shopee.sg/Team-Sports-Equipment-cat.11012018.11012182"
            "?fe_filter_options=%5B%7B%22group_name%22%3A%22PRICE_RANGE%22%2C"
            "%22values%22%3A%5B%221%E2%96%B6%E2%97%802222%22%5D%7D%5D&page=0&sortBy=sales"
        )

        response = self._run_async(
            shopee.list_items(site=site, target_url=target_url, service=self.service)
        )

        self.assertEqual(
            response.model_dump(),
            {
                "task_id": "rpc-task-1",
                "status": "success",
                "data": {"ok": True},
                "error": None,
            },
        )
        self.service.rpc.assert_awaited_once_with(
            "list_items",
            {"site": site, "target_url": target_url},
        )

    def test_async_list_items_uses_target_url_task(self) -> None:
        site = "sg"
        target_url = "https://shopee.sg/Team-Sports-Equipment-cat.11012018.11012182?page=0&sortBy=sales"

        response = self._run_async(
            async_tasks.submit_shopee_list_items(
                site=site,
                target_url=target_url,
                service=self.service,
            )
        )

        self.assertEqual(
            response.model_dump(),
            {
                "task_id": "async-task-1",
                "status": "pending",
                "poll_url": "/tasks/async-task-1",
            },
        )
        self.service.submit.assert_awaited_once_with(
            "list_items",
            {"site": site, "target_url": target_url},
        )

    def _run_async(self, coro):
        import asyncio

        return asyncio.run(coro)


if __name__ == "__main__":
    unittest.main()
