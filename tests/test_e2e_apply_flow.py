"""端到端用例：真实 Chromium 打开官网 /apply，提交后线索进入池子。"""
from __future__ import annotations

import html
import json
from datetime import datetime, timedelta

from playwright.sync_api import Page, expect

from tests.support import APPLY_PATH, CHECKS, LEAD, SHOTS, payload, record_state


def _fill_form(page: Page, phone: str | None = None, company: str | None = None) -> None:
    page.fill("#company_name", company or str(LEAD["company_name"]))
    page.fill("#contact_name", str(LEAD["contact_name"]))
    page.fill("#phone", phone or str(LEAD["phone"]))
    page.select_option("#industry", str(LEAD["industry"]))
    page.fill("#seats_required", str(LEAD["seats_required"]))
    page.fill("#intended_move_in_date", str(LEAD["intended_move_in_date"]))


def _shot(page: Page, name: str) -> None:
    """截图前清掉焦点，避免输入控件高亮影响审阅。"""
    page.evaluate("() => { const el = document.activeElement; if (el && el.blur) { el.blur(); } }")
    page.screenshot(path=str(SHOTS / name), full_page=True)


def _card(heading: str, badge: str, meta: list[tuple[str, str]], body: str) -> str:
    """把真实响应渲染成一张证据卡片，便于截图审阅。"""
    rows = "".join(
        "<div class=\"row\"><dt>" + html.escape(key) + "</dt><dd>" + html.escape(value) + "</dd></div>"
        for key, value in meta
    )
    return (
        "<!doctype html><html lang=\"zh-CN\"><head><meta charset=\"utf-8\"><style>"
        "body{margin:0;padding:26px;background:#0d1a21;color:#e6eff3;"
        "font-family:\"Segoe UI\",\"Microsoft YaHei\",system-ui,sans-serif}"
        ".card{max-width:820px;background:#12242c;border:1px solid #254552;border-radius:14px;padding:22px 24px}"
        "h1{margin:0 0 6px;font-size:20px;font-weight:650}"
        ".badge{display:inline-block;margin:0 0 16px;padding:3px 10px;border-radius:999px;"
        "font-size:12px;letter-spacing:.06em;background:#3a1410;color:#ffb4a1;border:1px solid #61261d}"
        ".rows{display:grid;gap:2px}"
        "dt{color:#87a9b7;font-size:12px}"
        "dd{margin:2px 0 10px;font-size:13px;word-break:break-all}"
        "pre{margin:6px 0 0;padding:14px;border-radius:10px;background:#08131a;border:1px solid #1d3844;"
        "color:#c9e3ec;font-size:12px;line-height:1.55;white-space:pre-wrap;word-break:break-word;overflow:hidden}"
        "</style></head><body><section class=\"card\"><h1>" + html.escape(heading) + "</h1>"
        "<p class=\"badge\">" + html.escape(badge) + "</p><div class=\"rows\">" + rows + "</div>"
        "<pre>" + html.escape(body) + "</pre></section></body></html>"
    )


def test_ac1_ac2_submit_flow(server: str, api, mobile_page: Page, desktop_page: Page) -> None:
    """AC1 + AC2：带 UTM 打开申请页，勾选授权提交，页面与线索接口双向核对。"""
    page = mobile_page
    page.goto(server + APPLY_PATH, wait_until="load")

    assert page.input_value("#utm_source") == "e2e"
    assert page.input_value("#utm_campaign") == "apply"
    assert page.input_value("#landing_path") == "/apply"
    expect(page.locator("#attr-chip")).to_contain_text("来源 e2e")

    _fill_form(page)
    submit = page.locator("#submit-btn")
    expect(submit).to_be_disabled()
    expect(page.locator("#consent-hint")).to_be_visible()
    _shot(page, "01-form-consent-required.png")

    page.check("#consent")
    expect(submit).to_be_enabled()
    expect(page.locator("#consent-hint")).to_be_hidden()
    _shot(page, "02-form-ready.png")

    submit.click()
    expect(page.locator("#result")).to_be_visible()
    expect(page.locator("#apply-form")).to_be_hidden()
    expect(page.locator("#result-title")).to_have_text("提交成功，预计 24 小时内联系您")
    _shot(page, "03-submit-success.png")

    listing = api.get("/api/sales/leads", params={"source": "website", "phone": LEAD["phone"]})
    assert listing.status_code == 200
    items = listing.json()["items"]
    assert len(items) == 1, items
    lead = items[0]

    assert lead["status"] == "new"
    assert lead["company_name"] == LEAD["company_name"]
    assert lead["contact_name"] == LEAD["contact_name"]
    assert lead["industry"] == LEAD["industry"]
    assert lead["seats_required"] == LEAD["seats_required"]
    assert lead["intended_move_in_date"] == LEAD["intended_move_in_date"]
    assert lead["attribution"]["utm_source"] == "e2e"
    assert lead["attribution"]["utm_campaign"] == "apply"
    assert lead["attribution"]["utm_medium"] == "cpc"

    created = datetime.fromisoformat(lead["created_at"])
    due = datetime.fromisoformat(lead["first_contact_due_at"])
    assert due - created == timedelta(hours=24)

    expect(page.locator("#result-detail")).to_contain_text(lead["id"])
    expect(page.locator("#result-detail")).to_contain_text(lead["first_contact_due_at"])

    record_state(
        "AC1",
        "页面提交后线索入库（浏览器路径）",
        "result 可见、表单隐藏、线索字段与 UTM 一致",
        f"lead={lead['id']} status={lead['status']} utm={lead['attribution']['utm_source']}/{lead['attribution']['utm_campaign']}",
        "docs/screenshots/03-submit-success.png, docs/screenshots/06-leads-api.png",
    )
    record_state(
        "AC2",
        "页面展示首次联系截止时间",
        "created_at + 24h（UTC ISO）",
        f"due-created={due - created}",
        "docs/screenshots/03-submit-success.png",
    )

    card = _card(
        "GET /api/sales/leads?source=website 的真实响应",
        "HTTP " + str(listing.status_code) + " · 线索数 " + str(listing.json()["total"]),
        [("请求", "GET /api/sales/leads?source=website&phone=" + str(LEAD["phone"]))],
        json.dumps(lead, ensure_ascii=False, indent=2),
    )
    desktop_page.set_content(card)
    _shot(desktop_page, "06-leads-api.png")


def test_ac3_duplicate_in_browser(server: str, api, mobile_page: Page) -> None:
    """AC3：浏览器里连交两次同一手机号，第二次提示已收到且不新增线索。"""
    page = mobile_page
    phone = "13800138021"
    page.goto(server + APPLY_PATH, wait_until="load")
    _fill_form(page, phone=phone)
    page.check("#consent")
    page.click("#submit-btn")
    expect(page.locator("#result-title")).to_have_text("提交成功，预计 24 小时内联系您")

    page.click("#again-btn")
    expect(page.locator("#apply-form")).to_be_visible()
    expect(page.locator("#submit-btn")).to_be_enabled()
    page.click("#submit-btn")
    expect(page.locator("#result-title")).to_have_text("我们已经收到您的申请")
    expect(page.locator("#result-detail")).to_contain_text("首次提交时间")
    _shot(page, "04-duplicate-received.png")

    items = api.get("/api/sales/leads", params={"phone": phone}).json()["items"]
    assert len(items) == 1, items
    record_state(
        "AC3",
        "浏览器内 10 分钟内二次提交",
        "第二条提示「我们已经收到您的申请」，该手机号线索数=1",
        f"线索数={len(items)} 提示文案命中页面",
        "docs/screenshots/04-duplicate-received.png",
    )


def test_ac4a_consent_gate(server: str, mobile_page: Page) -> None:
    """AC4 前段：未勾选隐私授权时提交按钮不可用，并有可读提示。"""
    page = mobile_page
    page.goto(server + APPLY_PATH, wait_until="load")
    _fill_form(page)
    submit = page.locator("#submit-btn")
    expect(submit).to_be_disabled()
    expect(submit).to_have_text("提交申请")
    expect(page.locator("#consent-hint")).to_have_text("请先阅读并勾选隐私授权，勾选后提交按钮可用。")

    page.check("#consent")
    expect(submit).to_be_enabled()
    page.uncheck("#consent")
    expect(submit).to_be_disabled()
    record_state(
        "AC4",
        "未勾选隐私授权时的提交入口",
        "按钮 disabled + 提示文案常驻",
        "disabled / 勾选后 enabled / 取消勾选再次 disabled",
        "docs/screenshots/01-form-consent-required.png",
    )


def test_ac4b_missing_token_400(server: str, api, desktop_page: Page) -> None:
    """AC4 后段：绕过页面直接调用接口且不带 token，服务端 400 并留痕。"""
    body = payload("13800138031")
    body.pop("human_check_token")
    resp = api.post("/api/apply", json=body)
    assert resp.status_code == 400, resp.text
    detail = resp.json()["detail"]
    assert detail["code"] == "missing_human_check_token"

    log_path = CHECKS / "server-access.log"
    log_tail = "\n".join(log_path.read_text(encoding="utf-8").strip().splitlines()[-6:])
    assert "POST /api/apply -> 400" in log_tail

    card = _card(
        "POST /api/apply（不带人机校验 token）",
        "HTTP " + str(resp.status_code) + " · 拒绝入库",
        [("请求体字段", "company_name, contact_name, phone, industry, seats_required, intended_move_in_date, consent_privacy, attribution"),
         ("响应", "application/json")],
        resp.text + "\n\n--- server-access.log ---\n" + log_tail,
    )
    desktop_page.set_content(card)
    _shot(desktop_page, "05-missing-token-400.png")

    record_state(
        "AC4",
        "缺少 token 的接口调用",
        "HTTP 400 + code=missing_human_check_token + 访问日志留痕",
        f"HTTP {resp.status_code} code={detail['code']}",
        "docs/screenshots/05-missing-token-400.png, docs/checks/server-access.log",
    )
