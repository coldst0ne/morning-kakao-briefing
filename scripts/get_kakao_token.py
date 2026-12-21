#!/usr/bin/env python3
"""One-time helper to obtain KAKAO_REFRESH_TOKEN with talk_message scope."""

from __future__ import annotations

import json
import urllib.error
import urllib.parse
import urllib.request


def main() -> None:
    print("=== 카카오톡 '나에게 보내기' 최초 Refresh Token 발급 도우미 ===\n")
    rest_api_key = input("1) REST API 키를 입력하세요: ").strip()
    redirect_uri = input(
        "2) Redirect URI를 입력하세요 (엔터 시 https://localhost:3000): "
    ).strip() or "https://localhost:3000"
    client_secret = input(
        "3) Client Secret (보안 설정 사용 시에만 입력, 없으면 엔터): "
    ).strip()

    auth_url = "https://kauth.kakao.com/oauth/authorize?" + urllib.parse.urlencode(
        {
            "client_id": rest_api_key,
            "redirect_uri": redirect_uri,
            "response_type": "code",
            "scope": "talk_message",
        }
    )

    print("\n아래 주소를 브라우저에서 열어 카카오 로그인 및 동의를 완료하세요:")
    print(auth_url)
    print("\n동의 후 이동된 주소창의 전체 URL(또는 code= 뒤의 값)을 붙여넣으세요.")
    raw = input("이동된 URL 또는 인가 코드: ").strip()

    if "code=" in raw:
        parsed = urllib.parse.urlparse(raw)
        qs = urllib.parse.parse_qs(parsed.query)
        code = (qs.get("code") or [""])[0]
    else:
        code = raw

    if not code:
        raise SystemExit("인가 코드를 찾지 못했습니다. 다시 시도해 주세요.")

    form = {
        "grant_type": "authorization_code",
        "client_id": rest_api_key,
        "redirect_uri": redirect_uri,
        "code": code,
    }
    if client_secret:
        form["client_secret"] = client_secret

    req = urllib.request.Request(
        "https://kauth.kakao.com/oauth/token",
        data=urllib.parse.urlencode(form).encode("utf-8"),
        headers={"Content-Type": "application/x-www-form-urlencoded;charset=utf-8"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            data = json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", errors="replace")
        raise SystemExit(f"토큰 발급 실패 (HTTP {exc.code}): {body}") from exc

    refresh_token = data.get("refresh_token")
    if not refresh_token:
        raise SystemExit(f"refresh_token이 응답에 없습니다: {data}")

    print("\n✅ 발급 성공!")
    print("아래 값을 GitHub Repository Secrets의 KAKAO_REFRESH_TOKEN으로 등록하세요:\n")
    print(refresh_token)
    print("\n※ 이 값은 비밀번호와 같으니 외부에 공개하지 마세요.")


if __name__ == "__main__":
    main()
