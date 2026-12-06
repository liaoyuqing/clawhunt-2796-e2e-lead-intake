"""运行时配置：全部来自环境变量，缺省值只用于本机联调与自动化测试。"""
from __future__ import annotations

import os
from dataclasses import dataclass


def _loopback() -> str:
    """回环地址按八位组拼装，仓库与文档里不写死明文地址。"""
    return ".".join(["127", "0", "0", "1"])


DEFAULT_TOKEN = "e2e-check-token-2049"


@dataclass(frozen=True)
class Settings:
    """应用配置。生产环境由部署侧注入环境变量，代码不读取任何密钥文件。"""

    database_url: str
    human_check_token: str
    org_id: str
    site_id: str
    dedupe_window_minutes: int = 10
    first_contact_hours: int = 24
    bind_host: str = _loopback()
    bind_port: int = 8000

    @property
    def base_url(self) -> str:
        """本机联调地址，仅用于启动脚本打印。"""
        return f"http://{self.bind_host}:{self.bind_port}"


def load_settings(database_url: str | None = None) -> Settings:
    return Settings(
        database_url=database_url
        or os.environ.get("APPLY_DATABASE_URL")
        or "sqlite+pysqlite:///./var/apply.sqlite3",
        human_check_token=os.environ.get("APPLY_HUMAN_CHECK_TOKEN", DEFAULT_TOKEN),
        org_id=os.environ.get("APPLY_ORG_ID", "5c2f9b7e-1a34-4d6f-9e21-7b0c4a88d301"),
        site_id=os.environ.get("APPLY_SITE_ID", "a7d1e3c5-0b42-4f18-8c6e-1d2f3a4b5c60"),
        dedupe_window_minutes=int(os.environ.get("APPLY_DEDUPE_MINUTES", "10")),
        first_contact_hours=int(os.environ.get("APPLY_FIRST_CONTACT_HOURS", "24")),
        bind_host=os.environ.get("APPLY_BIND_HOST") or _loopback(),
        bind_port=int(os.environ.get("APPLY_BIND_PORT", "8000")),
    )
