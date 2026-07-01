# Marketplace API

面向客户的电商数据采集 API。本服务把客户的查询请求封装成任务消息，投递到 RabbitMQ；独立的爬虫项目从 MQ 取任务、执行、把结果写回；本服务再把结果交付给客户。

```
client ──HTTP──▶ marketplace-api ──amqp──▶ RabbitMQ ──amqp──▶ crawler
                       ▲                                          │
                       └────────── result (amqp reply_to) ────────┘
```

两种交付模式：

| 模式 | 路径 | 行为 |
| --- | --- | --- |
| 同步 RPC | `GET /shopee/*` | HTTP 阻塞等待，直到爬虫返回结果或超时（默认 60s） |
| 异步任务 | `GET /async/shopee/*` / `GET /async/lazada/*` + `GET /tasks/{task_id}` | 立即返回 `task_id`，客户端凭 ID 轮询结果 |

## 运行

```bash
# 安装依赖
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt

# 配置
cp .env.example .env
# 编辑 .env，填入实际的 RABBITMQ_URL

# 启动（推荐：会读取 .env 中的 APP_HOST / APP_PORT / APP_DEBUG）
python -m app

# 或直接用 uvicorn CLI（注意：uvicorn 不会读 .env，必须显式传 --host/--port）
# uvicorn app.main:app --host 0.0.0.0 --port 8089 --reload
```

- Swagger UI： http://localhost:8089/docs
- ReDoc：       http://localhost:8089/redoc
- 健康检查：    http://localhost:8089/healthz

Docker：

```bash
docker build -t marketplace-api .
docker run --rm -p 8000:8000 --env-file .env marketplace-api
```

## 接口一览

所有接口返回 JSON。响应结构：

```json
{
  "task_id": "uuid",
  "status": "success | failed",
  "data":   { /* 爬虫返回的原始数据 */ },
  "error":  null
}
```

### 同步 RPC（与原始 API 列表一一对应）

| 用途 | 接口 |
| --- | --- |
| 店铺商品列表 | `GET /shopee/shop/items?site=my&shop_id=140500145&by=relevancy&order=desc&page=1` |
| 店铺信息 | `GET /shopee/shop/shop_info?site=my&shop_id=140500145` |
| 关键词搜索 | `GET /shopee/search/items?site=my&keyword=iphone&by=relevancy&order=desc&page=1` |
| 店内关键词搜索 | `GET /shopee/search/items?site=my&keyword=iphone&by=relevancy&order=desc&page=1&shop_id=140500145` |
| 分类列表（直接传 URL） | `GET /shopee/list/items?site=sg&target_url=https://shopee.sg/Team-Sports-Equipment-cat.11012018.11012182?...` |
| 商品详情 | `GET /shopee/item_detail?site=sg&item_id=4457387648&shop_id=318043109` |

### 异步任务

提交（与同步接口同名参数）：

| 用途 | 提交接口 |
| --- | --- |
| Shopee 店铺商品列表 | `GET /async/shopee/shop/items` |
| Shopee 店铺信息 | `GET /async/shopee/shop/shop_info` |
| Shopee 关键词搜索 | `GET /async/shopee/search/items` |
| Shopee 分类列表（直接传 URL） | `GET /async/shopee/list/items?site=sg&target_url=https://shopee.sg/Team-Sports-Equipment-cat.11012018.11012182?...` |
| Shopee 商品详情 | `GET /async/shopee/item_detail` |
| Lazada 店铺商品列表 | `GET /async/lazada/shop/items` |
| Lazada 店铺信息 | `GET /async/lazada/shop/shop_info` |
| Lazada 关键词搜索 | `GET /async/lazada/search/items` |
| Lazada 商品详情 | `GET /async/lazada/item_detail` |

提交后返回：

```json
{ "task_id": "uuid", "status": "pending", "poll_url": "/tasks/uuid" }
```

轮询：`GET /tasks/{task_id}`，返回 `status=pending | success | failed`。

兼容性说明：旧的 Shopee 异步路径 `/async/*` 仍保留，但文档与后续新增能力统一使用 `/async/shopee/*`。

## 爬虫端对接（消息协议）

> 这部分需要爬虫项目按以下约定来消费/回写消息。

### 任务消息（API → 爬虫）

发布到的 queue：`shopee.tasks`（可通过 `RABBITMQ_TASK_QUEUE` 改名）

AMQP 属性：

- `content_type`: `application/json`
- `correlation_id`: 与 body 中的 `task_id` 一致
- `reply_to`: API 实例的独占 reply queue 名称（**爬虫必须按此回写**）
- `delivery_mode`: 2 (PERSISTENT)

Body（UTF-8 JSON）：

```json
{
  "task_id": "9d0a8c1e-...-...",
  "task_type": "shop_items",
  "params": {
    "site": "my",
    "shop_id": 140500145,
    "by": "relevancy",
    "order": "desc",
    "page": 1
  },
  "url": "https://shopee.com.my/api/v4/shop/search_items?...",
  "callback_mode": "rpc",
  "timestamp": 1734924800.123,
  "published_at": 1734924800.456
}
```

字段说明：

| 字段 | 说明 |
| --- | --- |
| `task_id` | 任务唯一 ID（UUID4），同时是 AMQP correlation_id |
| `task_type` | `shop_items` / `shop_info` / `search_items` / `item_detail` / `list_items` |
| `params` | 客户端原始参数。爬虫可以基于此自行拼请求 |
| `url` | API 已预拼好的 Shopee 内部接口 URL，或 `list_items` 直接传入的 `target_url` |
| `callback_mode` | `rpc` 表示同步，`queue` 表示异步。爬虫处理上没有区别——一律按 `reply_to` 回写即可 |
| `timestamp` | 任务提交时的 Unix 时间戳（秒） |
| `published_at` | 实际发布到 RabbitMQ 时的 Unix 时间戳（秒） |

### 结果消息（爬虫 → API）

发布到的 queue：消息属性中的 `reply_to`（**不是固定 queue**，每个 API 实例不同）

AMQP 属性：

- `content_type`: `application/json`
- `correlation_id`: 原任务的 `task_id`

Body：

```json
{
  "task_id": "9d0a8c1e-...-...",
  "status":  "success",
  "data":    { /* 爬虫抓到的原始数据 */ },
  "error":   null,
  "timestamp": 1734924815.456
}
```

失败：

```json
{
  "task_id": "9d0a8c1e-...-...",
  "status":  "failed",
  "data":    null,
  "error":   "captcha challenge unresolved",
  "timestamp": 1734924815.456
}
```

### 爬虫端伪代码（aio-pika）

```python
import asyncio, json
import aio_pika

async def main():
    conn = await aio_pika.connect_robust("amqp://guest:guest@localhost/")
    channel = await conn.channel()
    await channel.set_qos(prefetch_count=8)
    queue = await channel.declare_queue("shopee.tasks", durable=True)

    async with queue.iterator() as it:
        async for message in it:
            async with message.process():
                task = json.loads(message.body)
                try:
                    data = await crawl(task)            # 你的爬虫逻辑
                    result = {"task_id": task["task_id"],
                              "status": "success",
                              "data": data,
                              "error": None}
                except Exception as e:
                    result = {"task_id": task["task_id"],
                              "status": "failed",
                              "data": None,
                              "error": str(e)}

                await channel.default_exchange.publish(
                    aio_pika.Message(
                        body=json.dumps(result).encode("utf-8"),
                        content_type="application/json",
                        correlation_id=message.correlation_id,
                    ),
                    routing_key=message.reply_to,        # 关键：用 reply_to
                )

asyncio.run(main())
```

## 部署注意事项

- **多实例**：同步 RPC 模式天然支持多实例（每个实例独占 reply queue）。异步轮询模式当前把结果缓存在进程内存，若需多实例水平扩展，把 `app/core/rabbitmq.py` 中的 `_results` 替换为 Redis；或在网关做 sticky session。
- **超时**：`RPC_TIMEOUT` 默认 60 秒。超时后 HTTP 504 返回，但任务仍可能完成并被缓存（TTL 内可用同一 task_id 走 `/tasks/{task_id}` 取回）。
- **持久化**：任务队列以 `durable=True` 声明，消息以 `delivery_mode=2` 发布，RabbitMQ 重启不丢任务。reply queue 是临时队列，API 重启后旧任务的结果会丢——长任务务必走异步模式。

## 配置项（环境变量）

| 变量 | 默认 | 说明 |
| --- | --- | --- |
| `APP_HOST` | `0.0.0.0` | 监听地址 |
| `APP_PORT` | `8000` | 监听端口 |
| `APP_DEBUG` | `false` | 调试模式 |
| `RABBITMQ_URL` | `amqp://guest:guest@localhost:5672/` | RabbitMQ 连接串 |
| `RABBITMQ_TASK_QUEUE` | `shopee.tasks` | 任务队列名 |
| `RPC_TIMEOUT` | `60` | 同步 RPC 超时（秒） |
| `TASK_RESULT_TTL` | `600` | 异步结果缓存 TTL（秒） |
