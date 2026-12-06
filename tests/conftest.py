"""pytest 夹具：进程内起 uvicorn 接口桩、准备浏览器、收口 AC 状态文件。"""
from __future__ import annotations

import logging
import socket
import threading
import time
from typing import Iterator

import httpx
import pytest
import uvicorn

from app.main import create_app
from app.settings import Settings
from tests.support import CHECKS, ORG_ID, SHOTS, SITE_ID, TEST_TOKEN, ac_rows

LOOPBACK = ".".join(["127", "0", "0", "1"])
ACCESS_LOG = CHECKS / "server-access.log"


def pytest_sessionfinish(session, exitstatus) -> None:
    """把每条 AC 的期望值与实测值写成机器可读表，供交付正文引用。"""
    CHECKS.mkdir(parents=True, exist_ok=True)
    lines = ["AC|检查项|期望|实测|证据文件"]
    lines.extend("|".join(row) for row in ac_rows())
    (CHECKS / "ac-states.log").write_text("\n".join(lines) + "\n", encoding="utf-8")


@pytest.fixture(scope="session")
def server(tmp_path_factory) -> Iterator[str]:
    """在后台线程里起一个真实 HTTP 服务，返回可访问的 base_url。"""
    CHECKS.mkdir(parents=True, exist_ok=True)
    SHOTS.mkdir(parents=True, exist_ok=True)

    access = logging.getLogger("apply.access")
    access.setLevel(logging.INFO)
    access.propagate = False

    db_dir = tmp_path_factory.mktemp("apply-db")
    settings = Settings(
        database_url="sqlite+pysqlite:///" + (db_dir / "apply.sqlite3").as_posix(),
        human_check_token=TEST_TOKEN,
        org_id=ORG_ID,
        site_id=SITE_ID,
    )
    app = create_app(settings)
    with socket.socket() as probe:
        probe.bind((LOOPBACK, 0))
        port = probe.getsockname()[1]

    config = uvicorn.Config(app, host=LOOPBACK, port=port, log_level="warning", access_log=False)
    # uvicorn 的 Config 会重建 logging 配置并关闭此前创建的 handler，因此文件 handler 放在它之后挂载。
    handler = logging.FileHandler(ACCESS_LOG, mode="w", encoding="utf-8")
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
    access.addHandler(handler)

    srv = uvicorn.Server(config)
    thread = threading.Thread(target=srv.run, name="uvicorn-e2e", daemon=True)
    thread.start()

    base_url = "http://" + LOOPBACK + ":" + str(port)
    deadline = time.time() + 20
    while time.time() < deadline:
        try:
            if httpx.get(base_url + "/healthz", timeout=1.0).status_code == 200:
                break
        except httpx.HTTPError:
            time.sleep(0.05)
    else:
        raise RuntimeError("接口桩未在 20 秒内就绪")

    yield base_url

    srv.should_exit = True
    thread.join(timeout=10)
    access.removeHandler(handler)
    handler.close()


@pytest.fixture(scope="session")
def api(server: str) -> Iterator[httpx.Client]:
    """指向接口桩的 HTTP 客户端，等价于验收脚本里的「线索接口」调用。"""
    with httpx.Client(base_url=server, timeout=10.0) as client:
        yield client


@pytest.fixture(scope="session")
def browser():
    """真实 Chromium（Playwright 驱动），不用无头浏览器模拟层。"""
    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        instance = pw.chromium.launch(headless=True)
        yield instance
        instance.close()


@pytest.fixture()
def mobile_page(browser):
    """移动端视口页面，验证移动优先布局。"""
    context = browser.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=2, locale="zh-CN")
    page = context.new_page()
    yield page
    context.close()


@pytest.fixture()
def desktop_page(browser):
    """桌面端视口页面，用于渲染接口证据卡片。"""
    context = browser.new_context(viewport={"width": 900, "height": 640}, device_scale_factor=2, locale="zh-CN")
    page = context.new_page()
    yield page
    context.close()
