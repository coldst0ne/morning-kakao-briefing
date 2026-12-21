#!/usr/bin/env python3
"""Generate a daily Korean morning briefing (HTML report + KakaoTalk summary).

Uses only Python standard library modules so GitHub Actions runs quickly
without external package dependencies.
"""

from __future__ import annotations

import concurrent.futures
import datetime as dt
import html
import json
import os
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path
from zoneinfo import ZoneInfo

KST = ZoneInfo("Asia/Seoul")

# 경상남도 양산시청 기준 좌표
LOCATION_NAME = os.environ.get("WEATHER_LOCATION_NAME", "양산")
LATITUDE = float(os.environ.get("WEATHER_LAT", "35.3386"))
LONGITUDE = float(os.environ.get("WEATHER_LON", "129.0386"))

ROOT_DIR = Path(__file__).resolve().parent.parent
DOCS_DIR = ROOT_DIR / "docs"
ARCHIVE_DIR = DOCS_DIR / "archive"
SUMMARY_PATH = ROOT_DIR / "data" / "kakao_summary.json"

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/130.0.0.0 Safari/537.36"
    ),
    "Accept-Language": "ko-KR,ko;q=0.9,en-US;q=0.8,en;q=0.7",
}

WMO_WEATHER = {
    0: ("맑음", "☀️"),
    1: ("대체로 맑음", "🌤️"),
    2: ("구름 많음", "⛅"),
    3: ("흐림", "☁️"),
    45: ("안개", "🌫️"),
    48: ("짙은 안개", "🌫️"),
    51: ("약한 이슬비", "🌦️"),
    53: ("이슬비", "🌦️"),
    55: ("강한 이슬비", "🌧️"),
    56: ("약한 어는 비", "🌧️"),
    57: ("어는 비", "🌧️"),
    61: ("약한 비", "🌦️"),
    63: ("비", "🌧️"),
    65: ("강한 비", "🌧️"),
    66: ("어는 비", "🌧️"),
    67: ("강한 어는 비", "🌧️"),
    71: ("약한 눈", "🌨️"),
    73: ("눈", "❄️"),
    75: ("강한 눈", "❄️"),
    77: ("싸락눈", "🌨️"),
    80: ("약한 소나기", "🌦️"),
    81: ("소나기", "🌧️"),
    82: ("강한 소나기", "⛈️"),
    85: ("약한 눈보라", "🌨️"),
    86: ("강한 눈보라", "❄️"),
    95: ("뇌우", "⛈️"),
    96: ("우박 동반 뇌우", "⛈️"),
    99: ("강한 우박 뇌우", "⛈️"),
}

MARKET_GROUPS = [
    (
        "국내 증시",
        [
            ("^KS11", "코스피", "index"),
            ("^KQ11", "코스닥", "index"),
        ],
    ),
    (
        "미국 증시",
        [
            ("^GSPC", "S&P 500", "index"),
            ("^IXIC", "나스닥", "index"),
            ("^DJI", "다우존스", "index"),
            ("^SOX", "필라델피아 반도체", "index"),
        ],
    ),
    (
        "환율 · 코인",
        [
            ("KRW=X", "원/달러", "krw"),
            ("BTC-USD", "비트코인", "usd"),
        ],
    ),
]


def fetch_bytes(url: str, timeout: int = 15) -> bytes:
    req = urllib.request.Request(url, headers=HEADERS)
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read()


def fetch_json(url: str, timeout: int = 15) -> dict:
    return json.loads(fetch_bytes(url, timeout=timeout).decode("utf-8"))


def safe_url(url: str) -> str:
    url = (url or "").strip()
    if url.startswith(("https://", "http://")):
        return url
    return ""


def clean_text(raw: str) -> str:
    if not raw:
        return ""
    text = html.unescape(raw)
    text = re.sub(r"<[^>]+>", " ", text)
    text = re.sub(r"\s+", " ", text).strip()
    return text


def pm10_grade(val: float | None) -> str:
    if val is None:
        return "-"
    if val <= 30:
        return "좋음"
    if val <= 80:
        return "보통"
    if val <= 150:
        return "나쁨"
    return "매우나쁨"


def pm25_grade(val: float | None) -> str:
    if val is None:
        return "-"
    if val <= 15:
        return "좋음"
    if val <= 35:
        return "보통"
    if val <= 75:
        return "나쁨"
    return "매우나쁨"


def fetch_weather() -> dict:
    try:
        weather_url = (
            "https://api.open-meteo.com/v1/forecast"
            f"?latitude={LATITUDE}&longitude={LONGITUDE}"
            "&current=temperature_2m,relative_humidity_2m,apparent_temperature,"
            "weather_code,wind_speed_10m"
            "&daily=weather_code,temperature_2m_max,temperature_2m_min,"
            "precipitation_probability_max"
            "&timezone=Asia%2FSeoul&forecast_days=1"
        )
        data = fetch_json(weather_url)
        current = data.get("current", {})
        daily = data.get("daily", {})

        code = current.get("weather_code")
        desc, icon = WMO_WEATHER.get(code, ("정보 없음", "🌡️"))
        daily_codes = daily.get("weather_code") or []
        if daily_codes:
            daily_desc, daily_icon = WMO_WEATHER.get(daily_codes[0], (desc, icon))
        else:
            daily_desc, daily_icon = desc, icon

        pm10 = pm25 = None
        try:
            aq_url = (
                "https://air-quality-api.open-meteo.com/v1/air-quality"
                f"?latitude={LATITUDE}&longitude={LONGITUDE}"
                "&current=pm10,pm2_5&timezone=Asia%2FSeoul"
            )
            aq = fetch_json(aq_url).get("current", {})
            pm10 = aq.get("pm10")
            pm25 = aq.get("pm2_5")
        except Exception as exc:
            print(f"[warn] air quality fetch failed: {exc}", file=sys.stderr)

        return {
            "ok": True,
            "location": LOCATION_NAME,
            "desc": desc,
            "icon": icon,
            "daily_desc": daily_desc,
            "daily_icon": daily_icon,
            "temp": current.get("temperature_2m"),
            "feels_like": current.get("apparent_temperature"),
            "humidity": current.get("relative_humidity_2m"),
            "wind_speed": current.get("wind_speed_10m"),
            "temp_min": (daily.get("temperature_2m_min") or [None])[0],
            "temp_max": (daily.get("temperature_2m_max") or [None])[0],
            "pop_max": (daily.get("precipitation_probability_max") or [None])[0],
            "pm10": pm10,
            "pm25": pm25,
            "pm10_grade": pm10_grade(pm10),
            "pm25_grade": pm25_grade(pm25),
        }
    except Exception as exc:
        print(f"[warn] weather fetch failed: {exc}", file=sys.stderr)
        return {"ok": False, "location": LOCATION_NAME, "error": str(exc)}


def fetch_quote(symbol: str, name: str, kind: str) -> dict:
    try:
        encoded = urllib.parse.quote(symbol, safe="")
        url = (
            f"https://query1.finance.yahoo.com/v8/finance/chart/{encoded}"
            "?interval=1d&range=5d"
        )
        data = fetch_json(url)
        result = data["chart"]["result"][0]
        meta = result.get("meta", {})
        timestamps = result.get("timestamp") or []
        closes_raw = (
            result.get("indicators", {}).get("quote", [{}])[0].get("close") or []
        )

        # 유효한 일봉 종가만 (timestamp, close) 쌍으로 추출
        valid_points: list[tuple[int | None, float]] = []
        for i, val in enumerate(closes_raw):
            if val is not None:
                ts = timestamps[i] if i < len(timestamps) else None
                valid_points.append((ts, float(val)))

        price = meta.get("regularMarketPrice")
        if price is None and valid_points:
            price = valid_points[-1][1]
        if price is None:
            raise ValueError("price not available")
        price = float(price)

        prev_close = None
        market_ts = meta.get("regularMarketTime")
        gmtoffset = int(meta.get("gmtoffset") or 0)
        ex_tz = dt.timezone(dt.timedelta(seconds=gmtoffset))

        if len(valid_points) >= 2:
            last_ts, last_close = valid_points[-1]
            same_day = False
            if last_ts and market_ts:
                last_date = dt.datetime.fromtimestamp(last_ts, tz=ex_tz).date()
                market_date = dt.datetime.fromtimestamp(market_ts, tz=ex_tz).date()
                same_day = last_date == market_date
            elif abs(last_close - price) / max(abs(price), 1e-9) < 0.002:
                same_day = True
            prev_close = valid_points[-2][1] if same_day else last_close
        elif len(valid_points) == 1:
            prev_close = meta.get("previousClose") or meta.get("chartPreviousClose")
        if prev_close is None:
            prev_close = meta.get("previousClose") or meta.get("chartPreviousClose")

        change = pct = None
        if prev_close not in (None, 0):
            prev_close = float(prev_close)
            change = price - prev_close
            pct = (change / prev_close) * 100.0

        as_of = ""
        if market_ts:
            as_of = dt.datetime.fromtimestamp(market_ts, tz=KST).strftime("%m/%d")
        elif valid_points and valid_points[-1][0]:
            as_of = dt.datetime.fromtimestamp(valid_points[-1][0], tz=KST).strftime(
                "%m/%d"
            )

        return {
            "ok": True,
            "symbol": symbol,
            "name": name,
            "kind": kind,
            "price": price,
            "change": change,
            "pct": pct,
            "as_of": as_of,
        }
    except Exception as exc:
        print(f"[warn] quote {symbol} failed: {exc}", file=sys.stderr)
        return {"ok": False, "symbol": symbol, "name": name, "kind": kind}


def fetch_markets() -> list[tuple[str, list[dict]]]:
    tasks: list[tuple[str, str, str, str]] = []
    for group_name, items in MARKET_GROUPS:
        for symbol, name, kind in items:
            tasks.append((group_name, symbol, name, kind))

    results: dict[str, dict] = {}
    with concurrent.futures.ThreadPoolExecutor(max_workers=6) as pool:
        fut_map = {
            pool.submit(fetch_quote, symbol, name, kind): symbol
            for _, symbol, name, kind in tasks
        }
        for fut in concurrent.futures.as_completed(fut_map):
            symbol = fut_map[fut]
            results[symbol] = fut.result()

    grouped: list[tuple[str, list[dict]]] = []
    for group_name, items in MARKET_GROUPS:
        grouped.append((group_name, [results[symbol] for symbol, _, _ in items]))
    return grouped


def parse_google_news_rss(url: str, limit: int = 7) -> list[dict]:
    try:
        raw = fetch_bytes(url)
        root = ET.fromstring(raw)
        items: list[dict] = []
        seen_titles: set[str] = set()
        for item in root.findall(".//item"):
            title = clean_text(item.findtext("title") or "")
            link = safe_url(item.findtext("link") or "")
            source_el = item.find("source")
            source = clean_text(source_el.text or "") if source_el is not None else ""
            if source and title.endswith(f" - {source}"):
                title = title[: -(len(source) + 3)].strip()
            if not title or title in seen_titles:
                continue
            seen_titles.add(title)
            items.append({"title": title, "link": link, "source": source})
            if len(items) >= limit:
                break
        return items
    except Exception as exc:
        print(f"[warn] RSS fetch failed ({url}): {exc}", file=sys.stderr)
        return []


def fetch_google_trends(geo: str, limit: int = 8) -> list[dict]:
    url = f"https://trends.google.com/trending/rss?geo={urllib.parse.quote(geo)}"
    try:
        raw = fetch_bytes(url)
        root = ET.fromstring(raw)
        items: list[dict] = []
        for item in root.findall(".//item"):
            title = clean_text(item.findtext("title") or "")
            if not title:
                continue
            traffic = ""
            news_title = ""
            news_url = ""
            for child in item:
                tag = child.tag
                if tag.endswith("}approx_traffic"):
                    traffic = clean_text(child.text or "")
                elif tag.endswith("}news_item") and not news_title:
                    for sub in child:
                        if sub.tag.endswith("}news_item_title"):
                            news_title = clean_text(sub.text or "")
                        elif sub.tag.endswith("}news_item_url"):
                            news_url = safe_url(sub.text or "")
            fallback_link = safe_url(item.findtext("link") or "")
            items.append(
                {
                    "title": title,
                    "traffic": traffic,
                    "news_title": news_title,
                    "link": news_url or fallback_link,
                }
            )
            if len(items) >= limit:
                break
        return items
    except Exception as exc:
        print(f"[warn] Google Trends ({geo}) failed: {exc}", file=sys.stderr)
        return []


def fetch_hacker_news(limit: int = 8) -> list[dict]:
    try:
        ids = fetch_json("https://hacker-news.firebaseio.com/v0/topstories.json")
        top_ids = ids[: limit + 4]

        def load_item(item_id: int) -> dict | None:
            try:
                it = fetch_json(
                    f"https://hacker-news.firebaseio.com/v0/item/{item_id}.json",
                    timeout=10,
                )
                if not it or it.get("type") != "story" or not it.get("title"):
                    return None
                hn_link = f"https://news.ycombinator.com/item?id={item_id}"
                return {
                    "title": clean_text(it["title"]),
                    "link": safe_url(it.get("url") or hn_link),
                    "hn_link": hn_link,
                    "score": it.get("score", 0),
                    "comments": it.get("descendants", 0),
                }
            except Exception:
                return None

        results: list[dict] = []
        with concurrent.futures.ThreadPoolExecutor(max_workers=5) as pool:
            for item in pool.map(load_item, top_ids):
                if item:
                    results.append(item)
                if len(results) >= limit:
                    break
        return results
    except Exception as exc:
        print(f"[warn] Hacker News failed: {exc}", file=sys.stderr)
        return []


def fmt_price(q: dict) -> str:
    price = q["price"]
    kind = q["kind"]
    if kind == "krw":
        return f"{price:,.1f}원"
    if kind == "usd":
        return f"${price:,.0f}"
    return f"{price:,.2f}"


def fmt_short_price(q: dict) -> str:
    price = q["price"]
    kind = q["kind"]
    if kind == "krw":
        return f"{price:,.0f}원"
    if kind == "usd":
        return f"${price:,.0f}"
    return f"{price:,.0f}"


def fmt_pct(pct: float | None) -> tuple[str, str]:
    if pct is None:
        return "-", "flat"
    if pct > 0.005:
        return f"▲ {pct:.2f}%", "up"
    if pct < -0.005:
        return f"▼ {abs(pct):.2f}%", "down"
    return "0.00%", "flat"


def fmt_short_pct(pct: float | None) -> str:
    if pct is None:
        return "-"
    sign = "+" if pct >= 0 else ""
    return f"{sign}{pct:.1f}%"


def fmt_temp(val: float | None) -> str:
    if val is None:
        return "-"
    return f"{val:.0f}°"


def build_kakao_summary(now: dt.datetime, weather: dict, markets: list, ai_kr: list) -> str:
    date_label = now.strftime("%m/%d")
    weekday = "월화수목금토일"[now.weekday()]
    lines = [f"[{date_label}({weekday}) 아침 브리핑]"]

    if weather.get("ok"):
        pop = weather.get("pop_max")
        pop_str = f"·강수{pop:.0f}%" if pop is not None else ""
        lines.append(
            f"{weather['location']} {weather['daily_desc']} "
            f"{fmt_temp(weather['temp'])} "
            f"({fmt_temp(weather['temp_min'])}/{fmt_temp(weather['temp_max'])}{pop_str})"
        )

    flat_quotes = {q["symbol"]: q for _, items in markets for q in items if q.get("ok")}
    row1 = []
    for sym, label in [("^KS11", "코스피"), ("^IXIC", "나스닥")]:
        q = flat_quotes.get(sym)
        if q:
            row1.append(f"{label} {fmt_short_price(q)}({fmt_short_pct(q['pct'])})")
    if row1:
        lines.append(" | ".join(row1))

    row2 = []
    for sym, label in [("^GSPC", "S&P"), ("KRW=X", "환율")]:
        q = flat_quotes.get(sym)
        if q:
            if sym == "KRW=X":
                row2.append(f"{label} {fmt_short_price(q)}")
            else:
                row2.append(f"{label} {fmt_short_price(q)}({fmt_short_pct(q['pct'])})")
    if row2:
        lines.append(" | ".join(row2))

    if ai_kr:
        headline = ai_kr[0]["title"]
        if len(headline) > 34:
            headline = headline[:33].rstrip() + "…"
        lines.append(f"AI: {headline}")

    footer = "▶ 전체 리포트는 아래 버튼에서 확인"
    lines.append(footer)

    text = "\n".join(lines)
    # 카카오톡 기본 text 템플릿 본문 200자 제한 엄격 준수
    if len(text) > 200:
        excess = len(text) - 200
        if len(lines) >= 2 and lines[-2].startswith("AI: "):
            trimmed = lines[-2][: max(4, len(lines[-2]) - excess - 1)].rstrip() + "…"
            lines[-2] = trimmed
            text = "\n".join(lines)
    if len(text) > 200:
        text = text[:199].rstrip() + "…"
    return text


def render_news_list(items: list[dict], empty_msg: str = "가져온 기사가 없습니다.") -> str:
    if not items:
        return f'<p class="empty">{html.escape(empty_msg)}</p>'
    rows = []
    for it in items:
        title = html.escape(it["title"])
        link = safe_url(it.get("link", ""))
        source = html.escape(it.get("source", ""))
        badge = f'<span class="badge">{source}</span>' if source else ""
        if link:
            rows.append(
                f'<li><a href="{html.escape(link, quote=True)}" target="_blank" rel="noopener noreferrer">'
                f'{title}</a>{badge}</li>'
            )
        else:
            rows.append(f"<li>{title}{badge}</li>")
    return f'<ul class="news-list">{"".join(rows)}</ul>'


def render_trends(items: list[dict]) -> str:
    if not items:
        return '<p class="empty">트렌드 데이터를 가져오지 못했습니다.</p>'
    rows = []
    for idx, it in enumerate(items, start=1):
        title = html.escape(it["title"])
        traffic = html.escape(it.get("traffic", ""))
        news_title = html.escape(it.get("news_title", ""))
        link = safe_url(it.get("link", ""))
        traffic_html = f'<span class="traffic">{traffic}</span>' if traffic else ""
        sub_html = f'<div class="trend-sub">{news_title}</div>' if news_title else ""
        if link:
            title_html = (
                f'<a href="{html.escape(link, quote=True)}" target="_blank" '
                f'rel="noopener noreferrer">{title}</a>'
            )
        else:
            title_html = title
        rows.append(
            f'<li class="trend-item"><span class="rank">{idx}</span>'
            f'<div class="trend-body"><div class="trend-head">{title_html}{traffic_html}</div>'
            f"{sub_html}</div></li>"
        )
    return f'<ul class="trend-list">{"".join(rows)}</ul>'


def render_hn(items: list[dict]) -> str:
    if not items:
        return '<p class="empty">Hacker News 데이터를 가져오지 못했습니다.</p>'
    rows = []
    for it in items:
        title = html.escape(it["title"])
        link = safe_url(it.get("link", ""))
        hn_link = safe_url(it.get("hn_link", ""))
        score = int(it.get("score", 0))
        comments = int(it.get("comments", 0))
        title_html = (
            f'<a href="{html.escape(link, quote=True)}" target="_blank" rel="noopener noreferrer">{title}</a>'
            if link
            else title
        )
        meta = f"▲ {score} · 댓글 {comments}"
        if hn_link:
            meta_html = (
                f'<a class="hn-meta" href="{html.escape(hn_link, quote=True)}" '
                f'target="_blank" rel="noopener noreferrer">{meta}</a>'
            )
        else:
            meta_html = f'<span class="hn-meta">{meta}</span>'
        rows.append(f"<li>{title_html}<br>{meta_html}</li>")
    return f'<ul class="news-list">{"".join(rows)}</ul>'


def render_html(
    now: dt.datetime,
    weather: dict,
    markets: list[tuple[str, list[dict]]],
    ai_kr: list[dict],
    ai_en: list[dict],
    trends_kr: list[dict],
    trends_us: list[dict],
    hn_items: list[dict],
    news_kr: list[dict],
    news_world: list[dict],
    archive_dates: list[str],
    is_archive: bool = False,
) -> str:
    weekday = "월화수목금토일"[now.weekday()]
    date_title = now.strftime(f"%Y년 %m월 %d일 ({weekday})")
    gen_time = now.strftime("%Y-%m-%d %H:%M KST")

    # 날씨 카드
    if weather.get("ok"):
        pop = weather.get("pop_max")
        pop_text = f"{pop:.0f}%" if pop is not None else "-"
        wind = weather.get("wind_speed")
        wind_text = f"{wind:.1f} m/s" if wind is not None else "-"
        hum = weather.get("humidity")
        hum_text = f"{hum:.0f}%" if hum is not None else "-"
        weather_html = f"""
        <div class="weather-main">
          <div class="weather-icon">{weather['icon']}</div>
          <div>
            <div class="weather-temp">{fmt_temp(weather['temp'])}C <span class="weather-desc">{html.escape(weather['desc'])}</span></div>
            <div class="weather-sub">오늘 {html.escape(weather['daily_desc'])} · 최저 {fmt_temp(weather['temp_min'])} / 최고 {fmt_temp(weather['temp_max'])} · 체감 {fmt_temp(weather['feels_like'])}</div>
          </div>
        </div>
        <div class="weather-metrics">
          <div><span>강수확률</span><strong>{pop_text}</strong></div>
          <div><span>습도</span><strong>{hum_text}</strong></div>
          <div><span>바람</span><strong>{wind_text}</strong></div>
          <div><span>미세먼지</span><strong>{html.escape(weather['pm10_grade'])}</strong></div>
          <div><span>초미세</span><strong>{html.escape(weather['pm25_grade'])}</strong></div>
        </div>
        """
    else:
        weather_html = '<p class="empty">날씨 정보를 불러오지 못했습니다.</p>'

    # 증시 카드
    market_sections = []
    for group_name, quotes in markets:
        tiles = []
        for q in quotes:
            if not q.get("ok"):
                tiles.append(
                    f'<div class="quote-tile"><div class="q-name">{html.escape(q["name"])}</div>'
                    '<div class="q-price">-</div><div class="q-chg flat">조회 실패</div></div>'
                )
                continue
            chg_text, chg_cls = fmt_pct(q["pct"])
            as_of = html.escape(q.get("as_of", ""))
            as_of_html = f' <span class="q-date">{as_of}</span>' if as_of else ""
            tiles.append(
                f'<div class="quote-tile">'
                f'<div class="q-name">{html.escape(q["name"])}{as_of_html}</div>'
                f'<div class="q-price">{html.escape(fmt_price(q))}</div>'
                f'<div class="q-chg {chg_cls}">{html.escape(chg_text)}</div>'
                f"</div>"
            )
        market_sections.append(
            f'<h3 class="subhead">{html.escape(group_name)}</h3>'
            f'<div class="quote-grid">{"".join(tiles)}</div>'
        )
    markets_html = "\n".join(market_sections)

    # 지난 브리핑 링크
    if archive_dates:
        links = []
        for d in archive_dates:
            href = f"{d}.html" if is_archive else f"archive/{d}.html"
            links.append(f'<a class="archive-chip" href="{href}">{d}</a>')
        back_link = '<a class="archive-chip" href="../index.html">최신으로</a>' if is_archive else ""
        archive_html = f"""
        <section class="card">
          <h2>지난 브리핑</h2>
          <div class="archive-list">{back_link}{"".join(links)}</div>
        </section>
        """
    else:
        archive_html = ""

    return f"""<!DOCTYPE html>
<html lang="ko">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>{html.escape(date_title)} 아침 브리핑</title>
  <style>
    :root {{
      --bg: #f4f6f9;
      --card: #ffffff;
      --text: #18202c;
      --muted: #5d6a7e;
      --border: #e5e9f0;
      --accent: #2563eb;
      --up: #d93025;
      --down: #1a73e8;
      --chip-bg: #eef2f7;
    }}
    @media (prefers-color-scheme: dark) {{
      :root {{
        --bg: #0f141c;
        --card: #18202c;
        --text: #eef2f7;
        --muted: #9aa7ba;
        --border: #2a3444;
        --accent: #60a5fa;
        --up: #ff6b6b;
        --down: #64b5f6;
        --chip-bg: #232d3d;
      }}
    }}
    * {{ box-sizing: border-box; }}
    body {{
      margin: 0;
      padding: 16px 12px 40px;
      background: var(--bg);
      color: var(--text);
      font-family: -apple-system, BlinkMacSystemFont, "Apple SD Gothic Neo", "Pretendard", "Noto Sans KR", sans-serif;
      line-height: 1.5;
    }}
    .wrap {{
      max-width: 680px;
      margin: 0 auto;
    }}
    header {{
      padding: 8px 4px 16px;
    }}
    header .eyebrow {{
      font-size: 12px;
      font-weight: 700;
      color: var(--accent);
      letter-spacing: 0.04em;
    }}
    header h1 {{
      margin: 4px 0 4px;
      font-size: 24px;
      letter-spacing: -0.02em;
    }}
    header .meta {{
      font-size: 12px;
      color: var(--muted);
    }}
    .card {{
      background: var(--card);
      border: 1px solid var(--border);
      border-radius: 14px;
      padding: 16px;
      margin-bottom: 12px;
    }}
    h2 {{
      margin: 0 0 12px;
      font-size: 16px;
      display: flex;
      align-items: center;
      gap: 6px;
    }}
    .subhead {{
      margin: 14px 0 8px;
      font-size: 13px;
      color: var(--muted);
      font-weight: 600;
    }}
    .card > .subhead:first-of-type {{
      margin-top: 2px;
    }}
    .weather-main {{
      display: flex;
      align-items: center;
      gap: 14px;
      margin-bottom: 14px;
    }}
    .weather-icon {{
      font-size: 42px;
      line-height: 1;
    }}
    .weather-temp {{
      font-size: 26px;
      font-weight: 800;
    }}
    .weather-desc {{
      font-size: 15px;
      font-weight: 600;
      color: var(--muted);
      margin-left: 4px;
    }}
    .weather-sub {{
      font-size: 13px;
      color: var(--muted);
      margin-top: 2px;
    }}
    .weather-metrics {{
      display: grid;
      grid-template-columns: repeat(5, 1fr);
      gap: 6px;
      text-align: center;
      background: var(--chip-bg);
      padding: 10px 6px;
      border-radius: 10px;
    }}
    .weather-metrics span {{
      display: block;
      font-size: 11px;
      color: var(--muted);
    }}
    .weather-metrics strong {{
      display: block;
      font-size: 13px;
      margin-top: 2px;
    }}
    .quote-grid {{
      display: grid;
      grid-template-columns: repeat(2, 1fr);
      gap: 8px;
    }}
    .quote-tile {{
      border: 1px solid var(--border);
      border-radius: 10px;
      padding: 10px 12px;
    }}
    .q-name {{
      font-size: 12px;
      color: var(--muted);
      margin-bottom: 4px;
    }}
    .q-date {{
      font-size: 11px;
      opacity: 0.75;
    }}
    .q-price {{
      font-size: 17px;
      font-weight: 700;
    }}
    .q-chg {{
      font-size: 13px;
      font-weight: 600;
      margin-top: 2px;
    }}
    .up {{ color: var(--up); }}
    .down {{ color: var(--down); }}
    .flat {{ color: var(--muted); }}
    .news-list, .trend-list {{
      list-style: none;
      margin: 0;
      padding: 0;
    }}
    .news-list li {{
      padding: 9px 0;
      border-bottom: 1px solid var(--border);
      font-size: 14px;
    }}
    .news-list li:last-child, .trend-list li:last-child {{
      border-bottom: none;
      padding-bottom: 2px;
    }}
    a {{
      color: var(--text);
      text-decoration: none;
    }}
    a:hover {{
      color: var(--accent);
      text-decoration: underline;
    }}
    .badge {{
      display: inline-block;
      margin-left: 6px;
      padding: 1px 6px;
      font-size: 11px;
      color: var(--muted);
      background: var(--chip-bg);
      border-radius: 999px;
      vertical-align: middle;
    }}
    .hn-meta {{
      font-size: 12px;
      color: var(--muted);
    }}
    .trend-item {{
      display: flex;
      gap: 10px;
      padding: 8px 0;
      border-bottom: 1px solid var(--border);
      align-items: flex-start;
    }}
    .rank {{
      width: 22px;
      height: 22px;
      border-radius: 6px;
      background: var(--chip-bg);
      color: var(--accent);
      font-size: 12px;
      font-weight: 700;
      display: flex;
      align-items: center;
      justify-content: center;
      flex-shrink: 0;
      margin-top: 1px;
    }}
    .trend-body {{ flex: 1; min-width: 0; }}
    .trend-head {{ font-size: 14px; font-weight: 600; }}
    .traffic {{
      margin-left: 6px;
      font-size: 11px;
      font-weight: 500;
      color: var(--muted);
    }}
    .trend-sub {{
      font-size: 12px;
      color: var(--muted);
      margin-top: 2px;
    }}
    .empty {{
      font-size: 13px;
      color: var(--muted);
      margin: 4px 0;
    }}
    .note {{
      font-size: 11px;
      color: var(--muted);
      margin: -6px 0 10px;
    }}
    .archive-list {{
      display: flex;
      flex-wrap: wrap;
      gap: 6px;
    }}
    .archive-chip {{
      font-size: 12px;
      padding: 5px 10px;
      border-radius: 999px;
      background: var(--chip-bg);
      color: var(--text);
    }}
    footer {{
      text-align: center;
      font-size: 11px;
      color: var(--muted);
      margin-top: 18px;
    }}
    @media (max-width: 420px) {{
      .weather-metrics {{ grid-template-columns: repeat(3, 1fr); }}
    }}
  </style>
</head>
<body>
  <div class="wrap">
    <header>
      <div class="eyebrow">MORNING BRIEFING</div>
      <h1>{html.escape(date_title)}</h1>
      <div class="meta">생성 시각: {html.escape(gen_time)} · 지역: {html.escape(weather['location'])}</div>
    </header>

    <section class="card">
      <h2>🌤️ {html.escape(weather['location'])} 날씨</h2>
      {weather_html}
    </section>

    <section class="card">
      <h2>📈 주식시장 시황</h2>
      <p class="note">Yahoo Finance 기준 최근 거래일 종가 (괄호 안은 기준 날짜)</p>
      {markets_html}
    </section>

    <section class="card">
      <h2>🤖 AI 뉴스</h2>
      <h3 class="subhead">국내 AI</h3>
      {render_news_list(ai_kr)}
      <h3 class="subhead">글로벌 AI</h3>
      {render_news_list(ai_en)}
    </section>

    <section class="card">
      <h2>🔥 글로벌 핫토픽</h2>
      <p class="note">X(트위터) 무료 대안: Google Trends(실시간 급상승) · Hacker News(테크/AI 인기글)</p>
      <h3 class="subhead">한국 급상승 (Google Trends)</h3>
      {render_trends(trends_kr)}
      <h3 class="subhead">미국 급상승 (Google Trends)</h3>
      {render_trends(trends_us)}
      <h3 class="subhead">Hacker News 인기글</h3>
      {render_hn(hn_items)}
    </section>

    <section class="card">
      <h2>📰 주요 뉴스</h2>
      <h3 class="subhead">한국 주요 뉴스</h3>
      {render_news_list(news_kr)}
      <h3 class="subhead">세계 주요 뉴스</h3>
      {render_news_list(news_world)}
    </section>

    {archive_html}

    <footer>
      출처: Open-Meteo · Yahoo Finance · Google News · Google Trends · Hacker News
    </footer>
  </div>
</body>
</html>
"""


def main() -> int:
    now = dt.datetime.now(KST)
    date_slug = now.strftime("%Y-%m-%d")

    print(f"[info] Generating briefing for {now.isoformat()}")

    ai_kr_url = (
        "https://news.google.com/rss/search?"
        + urllib.parse.urlencode(
            {
                "q": "(AI OR 인공지능 OR OpenAI OR 제미나이 OR 클로드) when:1d",
                "hl": "ko",
                "gl": "KR",
                "ceid": "KR:ko",
            }
        )
    )
    ai_en_url = (
        "https://news.google.com/rss/search?"
        + urllib.parse.urlencode(
            {
                "q": '(OpenAI OR Anthropic OR "Google AI" OR Gemini OR LLM OR NVIDIA) when:1d',
                "hl": "en-US",
                "gl": "US",
                "ceid": "US:en",
            }
        )
    )
    news_kr_url = "https://news.google.com/rss?hl=ko&gl=KR&ceid=KR:ko"
    news_world_url = (
        "https://news.google.com/rss/headlines/section/topic/WORLD"
        "?hl=en-US&gl=US&ceid=US:en"
    )

    with concurrent.futures.ThreadPoolExecutor(max_workers=6) as pool:
        f_weather = pool.submit(fetch_weather)
        f_markets = pool.submit(fetch_markets)
        f_ai_kr = pool.submit(parse_google_news_rss, ai_kr_url, 6)
        f_ai_en = pool.submit(parse_google_news_rss, ai_en_url, 6)
        f_trends_kr = pool.submit(fetch_google_trends, "KR", 7)
        f_trends_us = pool.submit(fetch_google_trends, "US", 7)
        f_hn = pool.submit(fetch_hacker_news, 8)
        f_news_kr = pool.submit(parse_google_news_rss, news_kr_url, 8)
        f_news_world = pool.submit(parse_google_news_rss, news_world_url, 7)

        weather = f_weather.result()
        markets = f_markets.result()
        ai_kr = f_ai_kr.result()
        ai_en = f_ai_en.result()
        trends_kr = f_trends_kr.result()
        trends_us = f_trends_us.result()
        hn_items = f_hn.result()
        news_kr = f_news_kr.result()
        news_world = f_news_world.result()

    DOCS_DIR.mkdir(parents=True, exist_ok=True)
    ARCHIVE_DIR.mkdir(parents=True, exist_ok=True)
    SUMMARY_PATH.parent.mkdir(parents=True, exist_ok=True)

    existing_dates = sorted(
        {p.stem for p in ARCHIVE_DIR.glob("*.html") if re.match(r"^\d{4}-\d{2}-\d{2}$", p.stem)}
        | {date_slug},
        reverse=True,
    )[:14]

    index_html = render_html(
        now,
        weather,
        markets,
        ai_kr,
        ai_en,
        trends_kr,
        trends_us,
        hn_items,
        news_kr,
        news_world,
        existing_dates,
        is_archive=False,
    )
    archive_html = render_html(
        now,
        weather,
        markets,
        ai_kr,
        ai_en,
        trends_kr,
        trends_us,
        hn_items,
        news_kr,
        news_world,
        existing_dates,
        is_archive=True,
    )

    (DOCS_DIR / "index.html").write_text(index_html, encoding="utf-8")
    (ARCHIVE_DIR / f"{date_slug}.html").write_text(archive_html, encoding="utf-8")

    summary_text = build_kakao_summary(now, weather, markets, ai_kr)
    payload = {
        "date": date_slug,
        "generated_at": now.isoformat(),
        "text": summary_text,
        "char_count": len(summary_text),
    }
    SUMMARY_PATH.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    print(f"[info] Wrote {DOCS_DIR / 'index.html'}")
    print(f"[info] Wrote {ARCHIVE_DIR / f'{date_slug}.html'}")
    print(f"[info] Kakao summary ({len(summary_text)}/200 chars):\n{summary_text}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
