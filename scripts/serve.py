"""本地起接口桩，打印可访问地址，便于人工点检与脚本探测。"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import uvicorn  # noqa: E402

from app.main import create_app  # noqa: E402
from app.settings import load_settings  # noqa: E402


def main() -> None:
    settings = load_settings()
    app = create_app(settings)
    print("serving on " + settings.base_url, flush=True)
    uvicorn.run(app, host=settings.bind_host, port=settings.bind_port)


if __name__ == "__main__":
    main()
