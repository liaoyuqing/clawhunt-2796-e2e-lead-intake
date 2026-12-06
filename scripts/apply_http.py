"""不经浏览器直接提交一份申请（接口桩联调与手工复现用）。"""
from __future__ import annotations

import argparse
import json
import os

import httpx

DEFAULT_TOKEN = os.environ.get("APPLY_HUMAN_CHECK_TOKEN", "e2e-check-token-2049")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--base", required=True, help="接口桩地址，取出 serve.py 打印的地址")
    parser.add_argument("--phone", default="13800138088")
    parser.add_argument("--company", default="星澜智造（虚构）")
    parser.add_argument("--contact", default="林舟")
    parser.add_argument("--industry", default="先进制造")
    parser.add_argument("--seats", type=int, default=8)
    parser.add_argument("--move-in", default="2027-03-01")
    parser.add_argument("--token", default=DEFAULT_TOKEN)
    args = parser.parse_args()

    body = {
        "company_name": args.company,
        "contact_name": args.contact,
        "phone": args.phone,
        "industry": args.industry,
        "seats_required": args.seats,
        "intended_move_in_date": args.move_in,
        "consent_privacy": True,
        "human_check_token": args.token,
        "attribution": {
            "utm_source": "e2e",
            "utm_campaign": "apply",
            "utm_medium": "cpc",
            "landing_path": "/apply",
            "referrer": "https://partner.example.test/campaign",
        },
    }
    resp = httpx.post(args.base.rstrip("/") + "/api/apply", json=body, timeout=10.0)
    print("HTTP", resp.status_code)
    print(json.dumps(resp.json(), ensure_ascii=False, indent=2))
    return 0 if resp.status_code in (200, 201) else 1


if __name__ == "__main__":
    raise SystemExit(main())
