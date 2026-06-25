"""使 ``python -m app`` 启动时读取 .env 的 APP_HOST / APP_PORT / APP_DEBUG。

直接用 ``uvicorn`` CLI 启动不会读 .env（uvicorn 只看自己的命令行参数与环境变量）。
"""

import uvicorn

from app.config import get_settings


def main() -> None:
    settings = get_settings()
    uvicorn.run(
        "app.main:app",
        host=settings.app_host,
        port=settings.app_port,
        reload=settings.app_debug,
    )


if __name__ == "__main__":
    main()
