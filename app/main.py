"""官网入驻申请 + 招商线索入池的接口桩（FastAPI）。"""
from __future__ import annotations

import json
import logging
import re
import time
import uuid
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.orm import Session, sessionmaker

from .db import build_engine, build_session_factory, init_schema
from .industry import INDUSTRIES, industry_labels
from .models import Lead
from .settings import Settings, load_settings

ACCESS = logging.getLogger("apply.access")
PHONE_RE = re.compile(r"^1[3-9]\d{9}$")
STATIC_DIR = Path(__file__).resolve().parent / "static"


class Attribution(BaseModel):
    utm_source: str | None = None
    utm_campaign: str | None = None
    utm_medium: str | None = None
    landing_path: str | None = None
    referrer: str | None = None


class ApplyRequest(BaseModel):
    """申请表单。字段全部可选，业务校验统一返回 400 与错误码，便于前端逐项提示。"""

    company_name: str | None = None
    contact_name: str | None = None
    phone: str | None = None
    industry: str | None = None
    seats_required: int | None = None
    intended_move_in_date: str | None = None
    consent_privacy: bool = False
    human_check_token: str | None = None
    attribution: Attribution | None = None


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def as_stored(dt: datetime) -> datetime:
    """SQLite 不保存时区，统一按 UTC 朴素时间落库。"""
    if dt.tzinfo is None:
        return dt
    return dt.astimezone(timezone.utc).replace(tzinfo=None)


def as_iso(dt: datetime) -> str:
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc).isoformat(timespec="microseconds")


def lead_payload(lead: Lead) -> dict:
    return {
        "id": lead.id,
        "org_id": lead.org_id,
        "site_id": lead.site_id,
        "company_name": lead.company_name,
        "contact_name": lead.contact_name,
        "phone": lead.phone,
        "industry": lead.industry,
        "seats_required": lead.seats_required,
        "intended_move_in_date": lead.intended_move_in_date.isoformat(),
        "consent_privacy": lead.consent_privacy,
        "source": lead.source,
        "status": lead.status,
        "attribution": json.loads(lead.attribution or "{}"),
        "first_contact_due_at": as_iso(lead.first_contact_due_at),
        "created_at": as_iso(lead.created_at),
        "created_by": lead.created_by,
        "updated_at": as_iso(lead.updated_at),
        "deleted_at": as_iso(lead.deleted_at) if lead.deleted_at else None,
    }


def bad_request(code: str, message: str, field: str | None = None) -> HTTPException:
    detail = {"code": code, "message": message}
    if field:
        detail["field"] = field
    return HTTPException(status_code=400, detail=detail)


def _clean(value: str | None) -> str:
    return (value or "").strip()


def _parse_move_in_date(raw: str) -> date:
    try:
        parsed = date.fromisoformat(raw)
    except ValueError as exc:
        raise bad_request("invalid_move_in_date", "意向入驻时间格式应为 YYYY-MM-DD", "intended_move_in_date") from exc
    if parsed < utcnow().date():
        raise bad_request("invalid_move_in_date", "意向入驻时间不能早于今天", "intended_move_in_date")
    return parsed


def _attribution(raw: Attribution | None, settings: Settings) -> dict:
    data = raw.model_dump() if raw else {}
    return {
        "utm_source": (data.get("utm_source") or "").strip() or None,
        "utm_campaign": (data.get("utm_campaign") or "").strip() or None,
        "utm_medium": (data.get("utm_medium") or "").strip() or None,
        "landing_path": (data.get("landing_path") or "/apply").strip(),
        "referrer": (data.get("referrer") or "").strip() or None,
        "channel": "website",
        "site_id": settings.site_id,
    }


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or load_settings()
    engine = build_engine(settings.database_url)
    init_schema(engine)
    session_factory: sessionmaker[Session] = build_session_factory(engine)

    app = FastAPI(
        title="会员空间平台 · 官网申请与线索入池（接口桩）",
        version="1.0.0",
        description="S4-SITE 官网申请页与 S3-SALES 线索池之间的联调用接口桩。",
    )
    app.state.settings = settings
    app.state.session_factory = session_factory

    @app.middleware("http")
    async def access_log(request: Request, call_next):
        started = time.perf_counter()
        response = await call_next(request)
        elapsed_ms = (time.perf_counter() - started) * 1000
        ACCESS.info("%s %s -> %s %.1fms", request.method, request.url.path, response.status_code, elapsed_ms)
        return response

    @app.get("/healthz")
    def healthz() -> dict:
        return {"status": "ok", "service": "apply-intake"}

    @app.get("/")
    def index() -> RedirectResponse:
        return RedirectResponse(url="/apply")

    @app.get("/apply")
    def apply_page() -> FileResponse:
        return FileResponse(STATIC_DIR / "apply.html", media_type="text/html; charset=utf-8")

    @app.get("/api/meta/industries")
    def industries() -> dict:
        return {"items": list(INDUSTRIES), "total": len(INDUSTRIES)}

    @app.post("/api/apply")
    def submit_apply(payload: ApplyRequest) -> JSONResponse:
        token = _clean(payload.human_check_token)
        if not token:
            raise bad_request("missing_human_check_token", "缺少人机校验 token，本次提交未被接收", "human_check_token")
        if token != settings.human_check_token:
            raise bad_request("invalid_human_check_token", "人机校验未通过，请刷新页面后重试", "human_check_token")
        if not payload.consent_privacy:
            raise bad_request("privacy_consent_required", "请先阅读并勾选隐私授权", "consent_privacy")

        company_name = _clean(payload.company_name)
        contact_name = _clean(payload.contact_name)
        phone = _clean(payload.phone)
        industry = _clean(payload.industry)

        for value, field, message in (
            (company_name, "company_name", "请填写企业名称"),
            (contact_name, "contact_name", "请填写联系人"),
            (phone, "phone", "请填写手机号"),
            (industry, "industry", "请选择产业方向"),
        ):
            if not value:
                raise bad_request("field_required", message, field)
        if not PHONE_RE.match(phone):
            raise bad_request("invalid_phone", "手机号格式不正确", "phone")
        if industry not in industry_labels():
            raise bad_request("invalid_industry", "产业方向不在字典中", "industry")
        if payload.seats_required is None or not 1 <= payload.seats_required <= 500:
            raise bad_request("invalid_seats", "需求工位数应在 1 到 500 之间", "seats_required")
        if not payload.intended_move_in_date:
            raise bad_request("field_required", "请选择意向入驻时间", "intended_move_in_date")
        move_in_date = _parse_move_in_date(_clean(payload.intended_move_in_date))

        now = utcnow()
        window_start = as_stored(now - timedelta(minutes=settings.dedupe_window_minutes))
        with session_factory() as session:
            duplicate = session.scalars(
                select(Lead)
                .where(Lead.phone == phone)
                .where(Lead.deleted_at.is_(None))
                .where(Lead.created_at >= window_start)
                .order_by(Lead.created_at.desc())
                .limit(1)
            ).first()
            if duplicate is not None:
                body = {
                    "status": "duplicate",
                    "message": "我们已经收到您的申请",
                    "lead_id": duplicate.id,
                    "created_at": as_iso(duplicate.created_at),
                    "first_contact_due_at": as_iso(duplicate.first_contact_due_at),
                }
                return JSONResponse(status_code=200, content=body)

            lead = Lead(
                id=str(uuid.uuid4()),
                org_id=settings.org_id,
                site_id=settings.site_id,
                company_name=company_name,
                contact_name=contact_name,
                phone=phone,
                industry=industry,
                seats_required=payload.seats_required,
                intended_move_in_date=move_in_date,
                consent_privacy=bool(payload.consent_privacy),
                source="website",
                status="new",
                attribution=json.dumps(_attribution(payload.attribution, settings), ensure_ascii=False),
                first_contact_due_at=as_stored(now + timedelta(hours=settings.first_contact_hours)),
                created_at=as_stored(now),
                created_by="website.apply",
                updated_at=as_stored(now),
            )
            session.add(lead)
            session.commit()
            body = {
                "status": "created",
                "message": "提交成功，预计 24 小时内联系您",
                "lead_id": lead.id,
                "created_at": as_iso(lead.created_at),
                "first_contact_due_at": as_iso(lead.first_contact_due_at),
            }
            return JSONResponse(status_code=201, content=body)

    @app.get("/api/sales/leads")
    def list_leads(
        source: str | None = Query(default=None),
        status: str | None = Query(default=None),
        phone: str | None = Query(default=None),
        limit: int = Query(default=50, ge=1, le=200),
        offset: int = Query(default=0, ge=0),
    ) -> dict:
        with session_factory() as session:
            conditions = [Lead.deleted_at.is_(None)]
            if source:
                conditions.append(Lead.source == source)
            if status:
                conditions.append(Lead.status == status)
            if phone:
                conditions.append(Lead.phone == phone)
            total = session.scalar(select(func.count()).select_from(Lead).where(*conditions)) or 0
            rows = session.scalars(
                select(Lead)
                .where(*conditions)
                .order_by(Lead.created_at.desc())
                .limit(limit)
                .offset(offset)
            ).all()
        return {
            "total": total,
            "limit": limit,
            "offset": offset,
            "filters": {"source": source, "status": status, "phone": phone},
            "items": [lead_payload(row) for row in rows],
        }

    app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")
    return app


app = create_app()
