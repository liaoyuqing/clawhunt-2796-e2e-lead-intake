"""测试共用的常量、虚构数据与 AC 状态记录器。"""
from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CHECKS = ROOT / "docs" / "checks"
SHOTS = ROOT / "docs" / "screenshots"
TEST_TOKEN = "e2e-check-token-2049"
ORG_ID = "5c2f9b7e-1a34-4d6f-9e21-7b0c4a88d301"
SITE_ID = "a7d1e3c5-0b42-4f18-8c6e-1d2f3a4b5c60"
APPLY_PATH = "/apply?utm_source=e2e&utm_campaign=apply&utm_medium=cpc"

# 全虚构数据：企业、联系人、手机号均为测试专用，不对应任何真实主体。
LEAD = {
    "company_name": "星澜智造（虚构）",
    "contact_name": "林舟",
    "phone": "13800138000",
    "industry": "先进制造",
    "seats_required": 8,
    "intended_move_in_date": "2027-03-01",
}

_AC_ROWS: list[tuple[str, str, str, str, str]] = []


def record_state(ac: str, item: str, expected: str, actual: str, evidence: str) -> None:
    """记录一条 AC 状态，会话结束时写入 docs/checks/ac-states.log。"""
    _AC_ROWS.append((ac, item, expected, actual, evidence))


def ac_rows() -> list[tuple[str, str, str, str, str]]:
    return list(_AC_ROWS)


def payload(phone: str, **overrides) -> dict:
    """构造一份合法的申请请求体。"""
    body = {
        "company_name": LEAD["company_name"],
        "contact_name": LEAD["contact_name"],
        "phone": phone,
        "industry": LEAD["industry"],
        "seats_required": LEAD["seats_required"],
        "intended_move_in_date": LEAD["intended_move_in_date"],
        "consent_privacy": True,
        "human_check_token": TEST_TOKEN,
        "attribution": {
            "utm_source": "e2e",
            "utm_campaign": "apply",
            "utm_medium": "cpc",
            "landing_path": "/apply",
            "referrer": "https://partner.example.test/campaign",
        },
    }
    body.update(overrides)
    return body
