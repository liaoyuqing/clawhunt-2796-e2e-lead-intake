"""打印线索池 JSON（默认 source=website），用于逐字段核对 AC1。"""
from __future__ import annotations

import argparse
import json

import httpx


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--base", required=True, help="接口桩地址，取出 serve.py 打印的地址")
    parser.add_argument("--source", default="website")
    parser.add_argument("--phone", default=None)
    args = parser.parse_args()

    params = {"source": args.source}
    if args.phone:
        params["phone"] = args.phone
    resp = httpx.get(args.base.rstrip("/") + "/api/sales/leads", params=params, timeout=10.0)
    print("HTTP", resp.status_code)
    print(json.dumps(resp.json(), ensure_ascii=False, indent=2))
    return 0 if resp.status_code == 200 else 1


if __name__ == "__main__":
    raise SystemExit(main())
