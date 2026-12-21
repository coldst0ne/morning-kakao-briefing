#!/usr/bin/env python3
"""Send the morning briefing summary to KakaoTalk '나에게 보내기'."""

from __future__ import annotations

import argparse
import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
SUMMARY_PATH = ROOT_DIR / "data" / "kakao_summary.json"


def post_form(url: str, data: dict[str, str], headers: dict[str, str] | None = None) -> dict:
    encoded = urllib.parse.urlencode(data).encode("utf-8")
    req_headers = {"Content-Type": "application/x-www-form-urlencoded;charset=utf-8"}
    if headers:
        req_headers.update(headers)
    req = urllib.request.Request(url, data=encoded, headers=req_headers, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"HTTP {exc.code} from {url}: {body}") from exc


def refresh_access_token(
    rest_api_key: str,
    refresh_token: str,
    client_secret: str = "",
) -> tuple[str, str | None]:
    form = {
        "grant_type": "refresh_token",
        "client_id": rest_api_key,
        "refresh_token": refresh_token,
    }
    if client_secret:
        form["client_secret"] = client_secret

    resp = post_form("https://kauth.kakao.com/oauth/token", form)
    access_token = resp.get("access_token")
    if not access_token:
        raise RuntimeError(f"access_token missing in response: {resp}")
    new_refresh = resp.get("refresh_token")
    return access_token, new_refresh


def send_memo(access_token: str, text: str, report_url: str) -> dict:
    if len(text) > 200:
        text = text[:199].rstrip() + "…"

    template = {
        "object_type": "text",
        "text": text,
        "link": {
            "web_url": report_url,
            "mobile_web_url": report_url,
        },
        "button_title": "전체 브리핑 보기",
    }
    return post_form(
        "https://kapi.kakao.com/v2/api/talk/memo/default/send",
        {"template_object": json.dumps(template, ensure_ascii=False)},
        headers={"Authorization": f"Bearer {access_token}"},
    )


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--dry-run", action="store_true", help="Print payload without calling Kakao API")
    args = parser.parse_args()

    if not SUMMARY_PATH.exists():
        print(f"[error] Summary file not found: {SUMMARY_PATH}", file=sys.stderr)
        return 1

    summary = json.loads(SUMMARY_PATH.read_text(encoding="utf-8"))
    text = summary["text"]
    report_url = os.environ.get("REPORT_URL", "").strip()

    if args.dry_run:
        print("=== DRY RUN ===")
        print(f"REPORT_URL: {report_url or '(not set)'}")
        print(f"LENGTH: {len(text)}/200")
        print(text)
        return 0

    rest_api_key = os.environ.get("KAKAO_REST_API_KEY", "").strip()
    refresh_token = os.environ.get("KAKAO_REFRESH_TOKEN", "").strip()
    client_secret = os.environ.get("KAKAO_CLIENT_SECRET", "").strip()
    rotated_token_file = os.environ.get("ROTATED_TOKEN_FILE", "").strip()

    missing = []
    if not rest_api_key:
        missing.append("KAKAO_REST_API_KEY")
    if not refresh_token:
        missing.append("KAKAO_REFRESH_TOKEN")
    if not report_url:
        missing.append("REPORT_URL")
    if missing:
        print(f"[error] Missing environment variables: {', '.join(missing)}", file=sys.stderr)
        return 1

    access_token, new_refresh = refresh_access_token(
        rest_api_key, refresh_token, client_secret
    )
    print("[info] Refreshed Kakao access_token successfully.")

    if new_refresh:
        print("[info] Kakao issued a new refresh_token (rotation triggered).")
        if rotated_token_file:
            Path(rotated_token_file).write_text(new_refresh, encoding="utf-8")
            print(f"[info] Saved rotated refresh_token to {rotated_token_file}")
        else:
            print(
                "[warn] ROTATED_TOKEN_FILE not set; update KAKAO_REFRESH_TOKEN secret manually.",
                file=sys.stderr,
            )

    res = send_memo(access_token, text, report_url)
    result_code = res.get("result_code")
    if result_code != 0:
        print(f"[error] Kakao send failed: {res}", file=sys.stderr)
        return 1

    print("[info] KakaoTalk morning briefing sent successfully!")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
