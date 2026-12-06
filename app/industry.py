"""产业方向字典（虚构，仅用于联调与演示）。"""
from __future__ import annotations

INDUSTRIES: tuple[dict[str, str], ...] = (
    {"code": "advanced_manufacturing", "label": "先进制造"},
    {"code": "digital_trade", "label": "数字贸易"},
    {"code": "culture_creative", "label": "文化创意"},
    {"code": "green_energy", "label": "绿色能源"},
    {"code": "health_service", "label": "健康服务"},
    {"code": "modern_logistics", "label": "现代物流"},
)


def industry_labels() -> set[str]:
    return {item["label"] for item in INDUSTRIES}
