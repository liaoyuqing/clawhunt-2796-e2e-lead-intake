"""不带人机校验 token 直接调用 /api/apply，验证返回 400（AC4 后段）。"""
from __future__ import annotations

import argparse
import json

import httpx

BODY = {
    "company_name": "星澜智造（虚构）",
    "contact_name": "林舟",
    "phone": "13800138031",
    "industry": "先进制造",
    "seats_required": 8,
    "intended_move_in_date": "2027-03-01",
    "consent_privacy": True,
    "attribution": {"utm_source": "e2e", "utm_campaign": "apply"},
}


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--base", required=True, help="接口桩地址，取出 serve.py 打印的地址")
    args = parser.parse_args()

    resp = httpx.post(args.base.rstrip("/") + "/api/apply", json=BODY, timeout=10.0)
    print("HTTP", resp.status_code)
    print(json.dumps(resp.json(), ensure_ascii=False, indent=2))
    ok = resp.status_code == 400
    print("RESULT", "PASS" if ok else "FAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
