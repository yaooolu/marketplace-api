import json
import unittest
from types import SimpleNamespace

from app.config import Settings
from app.core.rabbitmq import RabbitMQClient


class _FakeExchange:
    def __init__(self):
        self.calls = []

    async def publish(self, message, routing_key):
        self.calls.append((message, routing_key))


class _FakeChannel:
    def __init__(self):
        self.default_exchange = _FakeExchange()


class RabbitMQPublishTests(unittest.TestCase):
    def test_publish_injects_published_at(self) -> None:
        settings = Settings()
        client = RabbitMQClient(settings)
        client.channel = _FakeChannel()
        client.reply_queue_name = "reply.q"
        task = {
            "task_id": "task-1",
            "task_type": "list_items",
            "params": {"target_url": "https://shopee.sg/cat?page=0"},
            "url": "https://shopee.sg/cat?page=0",
            "callback_mode": "queue",
            "timestamp": 123.0,
        }

        self._run_async(client._publish(task))

        message, routing_key = client.channel.default_exchange.calls[0]
        payload = json.loads(message.body.decode("utf-8"))
        self.assertEqual(routing_key, settings.rabbitmq_task_queue)
        self.assertEqual(payload["task_id"], "task-1")
        self.assertIn("published_at", payload)
        self.assertIsInstance(payload["published_at"], float)
        self.assertGreater(payload["published_at"], 0)

    def test_publish_logs_task_metadata(self) -> None:
        settings = Settings()
        client = RabbitMQClient(settings)
        client.channel = _FakeChannel()
        client.reply_queue_name = "reply.q"
        task = {
            "task_id": "task-2",
            "task_type": "list_items",
            "params": {"target_url": "https://shopee.sg/cat?page=1"},
            "url": "https://shopee.sg/cat?page=1",
            "callback_mode": "rpc",
            "timestamp": 456.0,
        }

        with self.assertLogs("app.core.rabbitmq", level="INFO") as logs:
            self._run_async(client._publish(task))

        joined = "\n".join(logs.output)
        self.assertIn("task_id=task-2", joined)
        self.assertIn("task_type=list_items", joined)
        self.assertIn(f"routing_key={settings.rabbitmq_task_queue}", joined)

    def _run_async(self, coro):
        import asyncio

        return asyncio.run(coro)


if __name__ == "__main__":
    unittest.main()
