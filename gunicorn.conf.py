"""生产环境 gunicorn 配置。

启动命令： gunicorn app.main:app -c gunicorn.conf.py
"""

import multiprocessing
import os

# 监听地址：与 .env 的 APP_HOST/APP_PORT 保持一致
bind = f"{os.getenv('APP_HOST', '0.0.0.0')}:{os.getenv('APP_PORT', '8089')}"

# 必须用 uvicorn worker 才能跑 ASGI
worker_class = "uvicorn.workers.UvicornWorker"

# Worker 数：CPU 密集型用 2*CPU+1，I/O 密集（本项目属于此）也够用。
# !!! 重要：异步轮询 /tasks/{id} 的结果缓存在每个 worker 进程内存中。
# 多 worker 时必须搭配 sticky session（按 task_id 或 client IP 做亲和），
# 否则提交在 worker A、轮询命中 worker B 时永远拿不到结果。
# 不想折腾就 workers=1，或把 _results 换成 Redis。
workers = int(os.getenv("GUNICORN_WORKERS", "1"))

# 异步框架（uvicorn worker）建议每 worker 多线程意义不大
threads = 1

# 超时：要 >= RPC_TIMEOUT，否则同步 RPC 还没等到结果就被 gunicorn 杀掉
timeout = int(os.getenv("GUNICORN_TIMEOUT", "120"))
graceful_timeout = 30
keepalive = 5

# 防止 worker 内存泄漏长期堆积
max_requests = 10000
max_requests_jitter = 500

# 日志输出到 stdout/stderr，交给 systemd / docker / k8s 采集
accesslog = "-"
errorlog = "-"
loglevel = os.getenv("LOG_LEVEL", "info")
access_log_format = '%(h)s "%(r)s" %(s)s %(b)s %(L)ss "%(f)s" "%(a)s"'

# 进程标识
proc_name = "marketplace-api"
