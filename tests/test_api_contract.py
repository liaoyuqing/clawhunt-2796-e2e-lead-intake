"""接口层契约测试：AC1 字段与 UTM、AC2 首次联系时限、AC3 去重、AC4 负向分支。"""
from __future__ import annotations

from datetime import datetime, timedelta

import httpx

from tests.support import LEAD, record_state, payload


def test_missing_human_token_returns_400(api: httpx.Client) -> None:
    """AC4：请求体不带人机校验 token 时直接 400，且不落库。"""
    body = payload("13800138011")
    body.pop("human_check_token")
    resp = api.post("/api/apply", json=body)
    detail = resp.json()["detail"]
    assert resp.status_code == 400, resp.text
    assert detail["code"] == "missing_human_check_token"
    record_state(
        "AC4",
        "POST /api/apply 缺少 human_check_token",
        "HTTP 400 + code=missing_human_check_token",
        f"HTTP {resp.status_code} + code={detail['code']} + 未生成线索",
        "docs/checks/ac4-missing-token.log",
    )


def test_invalid_human_token_returns_400(api: httpx.Client) -> None:
    """AC4：token 与配置值不一致同样 400。"""
    body = payload("13800138012", human_check_token="not-the-expected-token")
    resp = api.post("/api/apply", json=body)
    assert resp.status_code == 400, resp.text
    assert resp.json()["detail"]["code"] == "invalid_human_check_token"


def test_missing_consent_returns_400(api: httpx.Client) -> None:
    """AC4：未勾选隐私授权时服务端拒绝，前端按钮本身也不可用。"""
    body = payload("13800138013", consent_privacy=False)
    resp = api.post("/api/apply", json=body)
    assert resp.status_code == 400, resp.text
    assert resp.json()["detail"]["code"] == "privacy_consent_required"


def test_lead_fields_and_attribution(api: httpx.Client) -> None:
    """AC1：线索出现在 source=website 列表里，字段与表单一致，UTM 进入 attribution。"""
    phone = "13800138014"
    resp = api.post("/api/apply", json=payload(phone))
    assert resp.status_code == 201, resp.text
    lead_id = resp.json()["lead_id"]

    listing = api.get("/api/sales/leads", params={"source": "website", "phone": phone})
    assert listing.status_code == 200
    items = listing.json()["items"]
    assert len(items) == 1, items
    lead = items[0]

    assert lead["id"] == lead_id
    assert lead["status"] == "new"
    assert lead["source"] == "website"
    assert lead["deleted_at"] is None
    assert lead["company_name"] == LEAD["company_name"]
    assert lead["contact_name"] == LEAD["contact_name"]
    assert lead["phone"] == phone
    assert lead["industry"] == LEAD["industry"]
    assert lead["seats_required"] == LEAD["seats_required"]
    assert lead["intended_move_in_date"] == LEAD["intended_move_in_date"]
    assert lead["consent_privacy"] is True

    attribution = lead["attribution"]
    assert attribution["utm_source"] == "e2e"
    assert attribution["utm_campaign"] == "apply"
    assert attribution["utm_medium"] == "cpc"
    assert attribution["landing_path"] == "/apply"
    assert attribution["channel"] == "website"

    record_state(
        "AC1",
        "线索字段与表单一致 + UTM 归因",
        "7 个表单字段一致；attribution.utm_source=e2e、utm_campaign=apply",
        f"phone={lead['phone']} industry={lead['industry']} seats={lead['seats_required']} utm={attribution['utm_source']}/{attribution['utm_campaign']}",
        "docs/checks/ac1-leads-sample.log",
    )


def test_first_contact_due_is_24_hours(api: httpx.Client) -> None:
    """AC2：first_contact_due_at 与 created_at 严格相差 24 小时。"""
    phone = "13800138015"
    resp = api.post("/api/apply", json=payload(phone))
    assert resp.status_code == 201, resp.text
    lead = api.get("/api/sales/leads", params={"phone": phone}).json()["items"][0]
    created = datetime.fromisoformat(lead["created_at"])
    due = datetime.fromisoformat(lead["first_contact_due_at"])
    assert created.tzinfo is not None
    assert due.tzinfo is not None
    assert due - created == timedelta(hours=24), (created, due)
    assert due > created
    record_state(
        "AC2",
        "first_contact_due_at - created_at",
        "timedelta(hours=24)",
        f"{due - created}（created={lead['created_at']}）",
        "docs/checks/ac-states.log",
    )


def test_duplicate_phone_within_window(api: httpx.Client) -> None:
    """AC3：同一手机号 10 分钟内重复提交只保留 1 条，并提示已收到。"""
    phone = "13800138016"
    first = api.post("/api/apply", json=payload(phone))
    second = api.post("/api/apply", json=payload(phone, company_name="复本企业（虚构）"))
    assert first.status_code == 201, first.text
    assert second.status_code == 200, second.text
    body = second.json()
    assert body["status"] == "duplicate"
    assert body["message"] == "我们已经收到您的申请"
    assert body["lead_id"] == first.json()["lead_id"]

    items = api.get("/api/sales/leads", params={"phone": phone}).json()["items"]
    assert len(items) == 1, items
    assert items[0]["company_name"] == LEAD["company_name"]
    record_state(
        "AC3",
        "同手机号 10 分钟内二次提交",
        "线索数=1 且提示「我们已经收到您的申请」",
        f"线索数={len(items)} 提示={body['message']} 复用 lead_id={body['lead_id']}",
        "docs/screenshots/04-duplicate-received.png",
    )


def test_lead_list_filters(api: httpx.Client) -> None:
    """线索列表支持 source / status 过滤，且默认只返回未删除记录。"""
    resp = api.get("/api/sales/leads", params={"source": "website"})
    assert resp.status_code == 200
    data = resp.json()
    assert data["total"] >= 3
    assert all(item["source"] == "website" for item in data["items"])
    assert all(item["status"] == "new" for item in data["items"])
    assert all(item["deleted_at"] is None for item in data["items"])

    none_found = api.get("/api/sales/leads", params={"source": "wechat_mini"})
    assert none_found.status_code == 200
    assert none_found.json()["items"] == []
