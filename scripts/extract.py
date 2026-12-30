#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
매일 국내 주식 '수급 + 차트' 종목 추출기 (표준 라이브러리만 사용)

하는 일
  1) 네이버 금융에서 시장 지수(코스피·코스닥)와 당일 시황 뉴스 헤드라인을 읽는다.
  2) 거래대금·시가총액·상승률 상위 종목을 모아 종목 풀(pool)을 만든다.
  3) 종목별 최근 5거래일 외국인·기관 순매수(수급)를 읽어 등급을 매긴다.
       - BOTH_5D       : 외국인·기관 모두 5거래일 연속 순매수 (최강)
       - F_5D          : 외국인 5거래일 연속 순매수
       - O_5D          : 기관 5거래일 연속 순매수
       - DUAL_FLOW_5D  : 최근 5거래일 중 양쪽 모두 순매수인 날이 3일 이상
       - EARLY_FLOW    : 최근 2~3거래일 연속 외인·기관 동반 순매수(또는 합산 2~3일 연속 순매수) — 초입 후보
  4) 수급 통과 종목만 일봉·주봉·월봉을 받아 다음을 계산한다.
       - 당일 등락률(+15% 이상 플래그)
       - 일목균형표 구름대(9·26·52, shift 25): 구름대 위/돌파/안/아래
       - 52주(260거래일) 안에 일 거래대금 2,000억원 이상 횟수 (종가×거래량)
       - 주봉 상승(5주선>20주선 & 종가>20주선), 월봉 상승(5월선>12월선 & 종가>12월선)
       - 초입 수급(EARLY_ENTRY) 판정: 최근 2~3거래일 연속 외인·기관 동반 순매수(또는 합산
         2~3일 연속 순매수) + 구름대 위이면서 상단 대비 이격도 ≤ +12% + 최근 5거래일
         누적 상승률 ≤ +12% + 52주 최고가 대비 -5% 이상 아래
  5) 조건별 표 3종을 같은 실행에서 함께 스캔해 payload.conditionTables 로 저장한다.
       - 5m_buy : 5분봉 ‘매수’ 수식 — 오분선(R2) 첫 CrossUp + 봉거래량≥5만 + C>O×1.01
                  + C>전일고가 + RSI(14)≥70 + 상승률 1~10% (당일 첫 신호)
       - day_ab : 일봉 CROSSUP(C, A=피봇 R2) AND CROSSUP(C, B=기준선 26)
       - 5m_ab  : 5분봉 당일 CROSSUP(C, A=피봇 R2) AND CROSSUP(C, B=기준선 26)
       (ETF·ETN·스팩·우선주는 제외)
  6) v4.1: 주요 종목(급등·상한가·초입 수급·조건표 ②③)마다 네이버 모바일 증권 '종목 뉴스'에서
     최신 뉴스 1건(title·url·date·source)을 찾아 news 필드로 붙인다.
     (중복 코드 캐싱 + 병렬 조회 + 4초 타임아웃, 실패·없음이면 null)
  7) docs/data/latest.json, docs/data/history/{기준일}.json, docs/data/index.json 로 저장한다.
  8) 환경변수 TELEGRAM_BOT_TOKEN, TELEGRAM_CHAT_ID 가 있으면 텔레그램으로 요약을 보낸다.
     (없으면 조용히 건너뛴다. --telegram-dry-run 이면 보내지 않고 메시지만 출력한다.)

실행 예
  python3 scripts/extract.py
  python3 scripts/extract.py --data-dir docs/data --workers 6
  TELEGRAM_BOT_TOKEN=... TELEGRAM_CHAT_ID=... PAGES_URL=https://me.github.io/stock-extractor/ \
      python3 scripts/extract.py

주의: 네이버 금융 공개 페이지/API를 읽어 정리하는 참고 자료이며 투자 추천이 아니다.
"""
from __future__ import annotations

import argparse
import concurrent.futures as cf
import html
import json
import os
import random
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

KST = timezone(timedelta(hours=9))
ROOT = Path(__file__).resolve().parent.parent

UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/125.0 Safari/537.36"
)
HEADERS_COMMON = {
    "User-Agent": UA,
    "Accept-Language": "ko-KR,ko;q=0.9,en;q=0.8",
}

# 종목 풀 크기 (시장별)
POOL_TRADE_VALUE = 100   # 거래대금 상위
POOL_MARKET_CAP = 50     # 시가총액 상위
POOL_GAINERS = 30        # 상승률 상위 (활발한 중소형주 보강)

TURNOVER_THRESHOLD = 200_000_000_000  # 2,000억원
TURNOVER_WINDOW = 260                 # 약 52주(260거래일)
FLOW_WINDOW = 5                       # 최근 5거래일

# 초입 수급(EARLY_ENTRY) 기준
EARLY_FLOW_MIN_DAYS = 2               # 수급 초입: 최소 연속 일수
EARLY_FLOW_MAX_DAYS = 3               # 수급 초입: 최대 연속 일수 (4일 이상은 후발/지속으로 본다)
EARLY_CLOUD_GAP_MAX_PCT = 12.0       # 구름대 상단 대비 이격도 상한 (%)
EARLY_RET5_MAX_PCT = 12.0             # 최근 5거래일 누적 상승률 상한 (%)
EARLY_FROM_HIGH_MAX_PCT = -5.0        # 52주 최고가 대비 하한 (%) — 이 값 이하 = 고점에서 5% 이상 아래

# 조건별 표(3종) 기준 — 2026-12-28 v3 추가
COND_5M_BUY_MIN_VOLUME = 50_000       # 단일 5분봉 거래량 하한 (주)
COND_5M_BUY_MIN_BODY_PCT = 1.0        # C > O * 1.01
COND_5M_BUY_RSI_PERIOD = 14           # 5분봉 RSI 기간
COND_5M_BUY_RSI_MIN = 70.0            # RSI(14) >= 70
COND_5M_BUY_RET_MIN_PCT = 1.0         # 상승률 = (C / 전일종가 - 1) * 100
COND_5M_BUY_RET_MAX_PCT = 10.0
COND_MIDPERIOD = 26                   # 기준선 B: (HIGHEST(H,26) + LOWEST(L,26)) / 2
COND_POOL_ACTIVE_SIZE = 100           # 조건 스캔 보강용: 모바일 급등(up)·체결강도(quantTop) 상위 종목 수

# v4 급등 섹션 — 2026-12-30 추가 (ETF·ETN·스팩·우선주 제외)
SURGE_LIST_PAGES = 2                  # 시장별 '상승률 상위' 목록 페이지 수 (페이지당 100종목)
SURGE_INTRADAY_MIN_PCT = 5.0          # ⚡ 장중 초입 하한
SURGE_INTRADAY_MAX_PCT = 6.99         # ⚡ 장중 초입 상한
SURGE_INTRADAY_MIN_VALUE = 50_000_000_000  # ⚡ 거래대금 500억원 이상
SURGE_CLOSE_MIN_PCT = 5.0             # 📈 장마감 급등 하한
SURGE_CLOSE_MAX_PCT = 10.0            # 📈 장마감 급등 상한
SURGE_CLOSE_TOP_N = 20                # 📈 거래대금 큰 순 상위 20개
SURGE_LIMIT_UP_MIN_PCT = 29.0         # 🔥 상한가

# v4.1 종목별 최신 뉴스 — 2026-12-30 추가 (네이버 모바일 증권 '종목 뉴스' API)
STOCK_NEWS_URL = "https://m.stock.naver.com/api/news/stock/{code}?pageSize=20&page=1"
STOCK_NEWS_TIMEOUT = 4.0              # 요청 1건당 타임아웃(초)
STOCK_NEWS_WORKERS = 6                # 동시 조회 수
STOCK_NEWS_TABLE_IDS = ("day_ab", "5m_ab")  # 뉴스를 붙일 조건표(앱 ②③ 탭)

# ETF·ETN·스팩 등 종목이 아닌 상품(또는 우선주)은 조건 스캔에서 뺀다.
EXCLUDED_NAME_RE = re.compile(
    r"(KODEX|TIGER|ARIRANG|KBSTAR|HANARO|TIMEFOLIO|히어로즈|레버리지|인버스|ETF|ETN|스팩|SPAC)",
    re.IGNORECASE,
)
EXCLUDED_BRAND_PREFIXES = (
    "SOL ", "ACE ", "RISE ", "PLUS ", "1Q ", "MIDAS ", "KIWOOM ", "TIME ",
)

COND_TABLE_DEFS = [
    {
        "id": "5m_buy",
        "badge": "①",
        "title": "5분봉 ‘매수’ 수식 (100% 일치)",
        "subtitle": "오분선(R2) 첫 돌파 · V≥5만 · 양봉 +1%↑ · 전일고가↑ · RSI(14)≥70 · 상승률 1~10%",
    },
    {
        "id": "day_ab",
        "badge": "②",
        "title": "일봉 A(피봇 R2) + B(기준선 26) 동시 돌파",
        "subtitle": "CROSSUP(C, A) AND CROSSUP(C, B) · A=(전일고+전일저+전일종)/3+전일고-전일저 · B=(26일 최고+26일 최저)/2",
    },
    {
        "id": "5m_ab",
        "badge": "③",
        "title": "5분봉 A(피봇 R2) + B(기준선 26) 동시 돌파",
        "subtitle": "당일 5분봉 CROSSUP(C, A) AND CROSSUP(C, B) · A=피봇 R2 · B=(26봉 최고+26봉 최저)/2",
    },
]


# ---------------------------------------------------------------------------
# HTTP helpers
# ---------------------------------------------------------------------------
def http_get(url: str, referer: str = "https://stock.naver.com/", timeout: int = 15,
             retries: int = 3, as_json: bool = False, encoding: str = "utf-8"):
    """GET 요청 + 재시도. 실패하면 마지막 예외를 올린다."""
    last_err: Exception | None = None
    for attempt in range(retries):
        try:
            req = urllib.request.Request(
                url, headers={**HEADERS_COMMON, "Referer": referer, "Accept": "*/*"}
            )
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                raw = resp.read()
            text = raw.decode(encoding, errors="ignore")
            if as_json:
                return json.loads(text)
            return text
        except Exception as e:  # noqa: BLE001
            last_err = e
            if attempt < retries - 1:
                time.sleep(0.6 * (attempt + 1) + random.random() * 0.4)
    raise last_err  # type: ignore[misc]


def to_num(value) -> float:
    """'1,234', '+567', '-8', None, 'N/A' 같은 값을 float 로 바꾼다."""
    if value is None:
        return 0.0
    s = str(value).strip().replace(",", "").replace("+", "")
    if s in ("", "-", "N/A", "null", "None"):
        return 0.0
    try:
        return float(s)
    except ValueError:
        return 0.0


def fmt_date_kr(yyyymmdd: str) -> str:
    """'20261224' -> '2026-12-24'"""
    s = str(yyyymmdd).strip()
    if len(s) == 8 and s.isdigit():
        return f"{s[:4]}-{s[4:6]}-{s[6:8]}"
    return s


# ---------------------------------------------------------------------------
# 1) 시장 지수 · 시황 뉴스
# ---------------------------------------------------------------------------
def fetch_index(symbol: str) -> dict | None:
    """코스피/코스닥 지수 (m.stock.naver.com)."""
    url = f"https://m.stock.naver.com/api/index/{symbol}/basic"
    try:
        d = http_get(url, referer="https://m.stock.naver.com/", as_json=True)
        return {
            "name": d.get("stockName") or symbol,
            "close": to_num(d.get("closePrice")),
            "change": to_num(d.get("compareToPreviousClosePrice")),
            "changeRate": to_num(d.get("fluctuationsRatio")),
            "direction": (d.get("compareToPreviousPrice") or {}).get("name", ""),
            "status": d.get("marketStatus", ""),
            "tradedAt": d.get("localTradedAt", ""),
        }
    except Exception as e:  # noqa: BLE001
        print(f"[warn] 지수 {symbol} 조회 실패: {e}")
        return None


# 시황 기사로 우선 고를 키워드 (점수 높은 순)
NEWS_KEYWORDS = {
    "시황": 5, "증시": 4, "코스피": 4, "코스닥": 4, "마감": 3, "개장": 3,
    "외국인": 3, "기관": 3, "수급": 3, "환율": 2, "급등": 2, "급락": 2,
    "상승": 1, "하락": 1, "반도체": 1, "주간": 1, "전망": 1, "투자": 1,
}


def fetch_news(limit: int = 5) -> list[dict]:
    """네이버 증권 모바일 뉴스 목록에서 당일 핵심 시황 헤드라인을 고른다."""
    items: list[dict] = []
    seen_titles: set[str] = set()
    for page in (1, 2):
        try:
            d = http_get(
                f"https://m.stock.naver.com/api/news/list?page={page}&pageSize=30",
                referer="https://m.stock.naver.com/", as_json=True,
            )
        except Exception as e:  # noqa: BLE001
            print(f"[warn] 뉴스 목록 {page}페이지 조회 실패: {e}")
            continue
        for it in d or []:
            title = (it.get("tit") or "").strip()
            if not title or title in seen_titles:
                continue
            seen_titles.add(title)
            oid = str(it.get("oid") or "")
            aid = str(it.get("aid") or "")
            if not oid or not aid:
                continue
            dt = str(it.get("dt") or "")            # 예: 20261228070815
            iso = ""
            if len(dt) >= 12 and dt[:12].isdigit():
                iso = f"{dt[:4]}-{dt[4:6]}-{dt[6:8]}T{dt[8:10]}:{dt[10:12]}:{dt[12:14] if len(dt) >= 14 else '00'}+09:00"
            score = sum(w for k, w in NEWS_KEYWORDS.items() if k in title)
            items.append({
                "title": title,
                "press": (it.get("ohnm") or "").strip(),
                "url": f"https://n.news.naver.com/mnews/article/{oid}/{aid}",
                "datetime": iso,
                "dt": dt,
                "score": score,
            })
    if not items:
        return []
    items.sort(key=lambda x: (x["score"], x["dt"]), reverse=True)
    picked = items[:limit]
    # 점수가 0인 기사뿐이면 최신순으로 채운다
    if all(p["score"] == 0 for p in picked):
        picked = sorted(items, key=lambda x: x["dt"], reverse=True)[:limit]
    picked.sort(key=lambda x: x["dt"], reverse=True)
    for p in picked:
        p.pop("score", None)
        p.pop("dt", None)
    return picked


def _parse_news_dt(dt: str) -> str:
    """'202612301246' -> '2026-12-30T12:46:00+09:00'"""
    s = str(dt or "").strip()
    if len(s) >= 12 and s[:12].isdigit():
        sec = s[12:14] if len(s) >= 14 and s[12:14].isdigit() else "00"
        return f"{s[:4]}-{s[4:6]}-{s[6:8]}T{s[8:10]}:{s[10:12]}:{sec}+09:00"
    return ""


def fetch_stock_news(code: str, name: str, timeout: float = STOCK_NEWS_TIMEOUT) -> dict | None:
    """네이버 모바일 증권 '종목 뉴스'에서 최신 뉴스 1건을 고른다.

    응답은 기사 묶음(그룹) 리스트이고, 각 묶음의 items 안에 기사가 들어 있다.
      1순위: 제목에 종목명이 들어간 가장 최신 기사
      2순위: 본문에 종목명이 들어간 가장 최신 기사 (시황 기사 등)
      3순위: 종목 뉴스 목록의 가장 최신 기사
    실패하거나 기사가 없으면 None 을 돌려준다(예외를 밖으로 내보내지 않는다).
    """
    if not code:
        return None
    url = STOCK_NEWS_URL.format(code=urllib.parse.quote(str(code)))
    try:
        req = urllib.request.Request(
            url, headers={**HEADERS_COMMON, "Referer": "https://m.stock.naver.com/", "Accept": "*/*"}
        )
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            data = json.loads(resp.read().decode("utf-8", errors="ignore"))
    except Exception:  # noqa: BLE001
        return None

    items: list[dict] = []
    if isinstance(data, list):
        for grp in data:
            if isinstance(grp, dict):
                items.extend(it for it in (grp.get("items") or []) if isinstance(it, dict))
    elif isinstance(data, dict):
        items.extend(it for it in (data.get("items") or []) if isinstance(it, dict))
    if not items:
        return None
    items.sort(key=lambda it: str(it.get("datetime") or ""), reverse=True)

    def to_news(it: dict) -> dict | None:
        title = html.unescape(str(it.get("titleFull") or it.get("title") or "")).strip()
        link = str(it.get("mobileNewsUrl") or "").strip()
        if not title or not link:
            return None
        return {
            "title": title,
            "url": link,
            "date": _parse_news_dt(it.get("datetime")),
            "source": html.unescape(str(it.get("officeName") or "")).strip(),
        }

    name_key = re.sub(r"\s+", "", name or "")
    name_base = re.sub(r"(\d?우B?)$", "", name_key)
    keys = [k for k in (name_key, name_base) if k and len(k) >= 2]
    if keys:
        for it in items:
            title = re.sub(r"\s+", "", html.unescape(str(it.get("titleFull") or it.get("title") or "")))
            if any(k in title for k in keys):
                n = to_news(it)
                if n:
                    return n
        for it in items:
            body = re.sub(r"\s+", "", str(it.get("body") or ""))
            if any(k in body for k in keys):
                n = to_news(it)
                if n:
                    return n
    return to_news(items[0])


def attach_stock_news(payload: dict) -> dict:
    """주요 종목 카드(급등·상한가·초입 수급·조건표 ②③)에 최신 뉴스 1건을 붙인다.
    같은 종목 코드는 한 번만 조회하고(캐시), 결과는 모든 섹션에 같은 값으로 붙는다."""
    targets: dict[str, str] = {}

    def add(code, name):
        if code and str(code).strip() and code not in targets:
            targets[code] = name or ""

    for key in ("intraday_5_7", "close_5_10", "limit_up"):
        for it in payload.get(key) or []:
            add(it.get("code"), it.get("name"))
    for s in payload.get("stocks") or []:
        if s.get("early_entry"):
            add(s.get("code"), s.get("name"))
    for t in ((payload.get("conditionTables") or {}).get("tables") or []):
        if t.get("id") in STOCK_NEWS_TABLE_IDS:
            for r in t.get("rows") or []:
                add(r.get("code"), r.get("name"))

    news_by_code: dict[str, dict | None] = {}
    if targets:
        with cf.ThreadPoolExecutor(max_workers=STOCK_NEWS_WORKERS) as ex:
            fut_map = {ex.submit(fetch_stock_news, code, name): code for code, name in targets.items()}
            for fut in cf.as_completed(fut_map):
                code = fut_map[fut]
                try:
                    news_by_code[code] = fut.result()
                except Exception:  # noqa: BLE001
                    news_by_code[code] = None

    for key in ("intraday_5_7", "close_5_10", "limit_up"):
        for it in payload.get(key) or []:
            it["news"] = news_by_code.get(it.get("code"))
    for s in payload.get("stocks") or []:
        if s.get("code") in news_by_code:
            s["news"] = news_by_code.get(s.get("code"))
    for t in ((payload.get("conditionTables") or {}).get("tables") or []):
        if t.get("id") in STOCK_NEWS_TABLE_IDS:
            for r in t.get("rows") or []:
                r["news"] = news_by_code.get(r.get("code"))

    hit = sum(1 for v in news_by_code.values() if v)
    stats = {"targets": len(targets), "collected": hit, "missing": len(targets) - hit}
    print(f"      뉴스 대상 {stats['targets']}종목 → 수집 {stats['collected']} · 없음/실패 {stats['missing']}")
    return stats


# ---------------------------------------------------------------------------
# 2) 종목 풀
# ---------------------------------------------------------------------------
PREFERRED_RE = re.compile(r"\d?우B?$")


def is_preferred(name: str) -> bool:
    """우선주(예: 삼성전자우, 현대차2우B)는 제외한다."""
    return bool(name) and bool(PREFERRED_RE.search(name))


def is_excluded_security(name: str, code: str = "", end_type: str | None = None) -> bool:
    """ETF·ETN·스팩 등 종목이 아닌 상품은 조건별 표 스캔에서 제외한다.
    네이버 랭킹의 stockEndType 이 'stock' 이 아니면 제외하고, 이름으로도 한 번 더 걸러낸다."""
    if end_type and str(end_type).strip().lower() not in ("", "stock"):
        return True
    n = (name or "").strip()
    if not n:
        return True
    if EXCLUDED_NAME_RE.search(n):
        return True
    up = n.upper()
    for pref in EXCLUDED_BRAND_PREFIXES:
        if up.startswith(pref):
            return True
    return False


def fetch_ranking(listing_type: str, market: str, size: int) -> list[dict]:
    """stock.naver.com 랭킹 API (index=0 이 진짜 1위부터)."""
    url = (
        "https://stock.naver.com/api/domestic/market/stock/ranking"
        f"?exchangeType=krx&index=0&size={size}&listingType={listing_type}&marketType={market}"
    )
    d = http_get(url, referer="https://stock.naver.com/", as_json=True)
    out = []
    for it in d.get("items", []):
        k = it.get("krx") or {}
        if k.get("currentPrice") in (None, ""):
            continue
        out.append({
            "code": it.get("itemCode"),
            "name": (it.get("itemName") or "").strip(),
            "market": it.get("marketType") or market,
            "endType": it.get("stockEndType") or "stock",
            "close": to_num(k.get("currentPrice")),
            "changeRate": to_num(k.get("changeRate")),
            "tradingValue": to_num(k.get("tradingValue")),
            "marketCap": to_num(k.get("marketCap")),
        })
    return out


def fetch_ranking_mobile(kind: str, market: str, size: int) -> list[dict]:
    """대체 경로: m.stock.naver.com (marketValue / up)."""
    url = f"https://m.stock.naver.com/api/stocks/{kind}/{market}?page=1&pageSize={size}"
    d = http_get(url, referer="https://m.stock.naver.com/", as_json=True)
    out = []
    for it in d.get("stocks", []):
        out.append({
            "code": it.get("itemCode"),
            "name": (it.get("stockName") or "").strip(),
            "market": market,
            "endType": it.get("stockEndType") or "stock",
            "close": to_num(it.get("closePrice")),
            "changeRate": to_num(it.get("fluctuationsRatio")),
            "tradingValue": to_num(it.get("accumulatedTradingValue")) * 1_000_000,
            "marketCap": to_num(it.get("marketValue")) * 100_000_000,
        })
    return out


def build_pool() -> list[dict]:
    """거래대금·시가총액·상승률 상위를 합쳐 중복 없는 종목 풀을 만든다."""
    pool: dict[str, dict] = {}
    errors = 0
    for market in ("KOSPI", "KOSDAQ"):
        jobs = [
            ("tradingValueDesc", POOL_TRADE_VALUE),
            ("marketCapDesc", POOL_MARKET_CAP),
            ("changeRateDescUpAll", POOL_GAINERS),
        ]
        for listing_type, size in jobs:
            try:
                rows = fetch_ranking(listing_type, market, size)
            except Exception as e:  # noqa: BLE001
                errors += 1
                print(f"[warn] 랭킹 {market}/{listing_type} 실패: {e}")
                rows = []
            for r in rows:
                if not r["code"] or not r["name"] or is_preferred(r["name"]):
                    continue
                if is_excluded_security(r["name"], r["code"], r.get("endType")):
                    continue
                pool.setdefault(r["code"], r)
    if errors:  # 일부라도 실패하면 모바일 API 로 보강
        for market in ("KOSPI", "KOSDAQ"):
            for kind, size in (("marketValue", 100), ("up", 50)):
                try:
                    for r in fetch_ranking_mobile(kind, market, size):
                        if r["code"] and r["name"] and not is_preferred(r["name"]):
                            if is_excluded_security(r["name"], r["code"], r.get("endType")):
                                continue
                            pool.setdefault(r["code"], r)
                except Exception as e:  # noqa: BLE001
                    print(f"[warn] 모바일 랭킹 {market}/{kind} 실패: {e}")
    # 조건별 표 스캔 범위 보강: 모바일 급등(up)·체결강도(quantTop) 상위 종목 (ETF·ETN·스팩 제외)
    for market in ("KOSPI", "KOSDAQ"):
        for kind in ("up", "quantTop"):
            try:
                rows = fetch_ranking_mobile(kind, market, COND_POOL_ACTIVE_SIZE)
            except Exception as e:  # noqa: BLE001
                print(f"[warn] 모바일 랭킹 {market}/{kind} 실패: {e}")
                continue
            for r in rows:
                if not r["code"] or not r["name"] or is_preferred(r["name"]):
                    continue
                if is_excluded_security(r["name"], r["code"], r.get("endType")):
                    continue
                pool.setdefault(r["code"], r)
    return list(pool.values())


# ---------------------------------------------------------------------------
# 2-2) v4 급등 섹션 (⚡ 장중 +5~6.99% · 📈 +5~10% · 🔥 상한가)
# ---------------------------------------------------------------------------
def fetch_surge_universe(pages: int = SURGE_LIST_PAGES, page_size: int = 100) -> tuple[list[dict], str]:
    """네이버 모바일 증권 API '상승률 상위(up)' 목록에서 급등 후보를 모은다.
    반환: (종목 리스트, 시장 상태 OPEN/CLOSED/"")"""
    rows_by_code: dict[str, dict] = {}
    status = ""
    for market in ("KOSPI", "KOSDAQ"):
        for page in range(1, pages + 1):
            url = f"https://m.stock.naver.com/api/stocks/up/{market}?page={page}&pageSize={page_size}"
            try:
                d = http_get(url, referer="https://m.stock.naver.com/", as_json=True)
            except Exception as e:  # noqa: BLE001
                print(f"[warn] 급등 목록 {market} {page}페이지 실패: {e}")
                continue
            if not status and d.get("marketStatus"):
                status = str(d.get("marketStatus"))
            for it in d.get("stocks") or []:
                code = it.get("itemCode")
                name = (it.get("stockName") or "").strip()
                if not code or not name:
                    continue
                if is_preferred(name) or is_excluded_security(name, code, it.get("stockEndType")):
                    continue
                tv = to_num(it.get("accumulatedTradingValueRaw"))
                if tv <= 0:
                    tv = to_num(it.get("accumulatedTradingValue")) * 1_000_000
                close = to_num(it.get("closePriceRaw")) or to_num(it.get("closePrice"))
                chg = to_num(it.get("compareToPreviousClosePriceRaw")) or to_num(it.get("compareToPreviousClosePrice"))
                if it.get("marketStatus") == "OPEN":
                    status = "OPEN"
                rows_by_code.setdefault(code, {
                    "code": code,
                    "name": name,
                    "market": it.get("stockExchangeType", {}).get("nameKor") or market,
                    "close": close,
                    "change": chg,
                    "changeRate": round(to_num(it.get("fluctuationsRatio")), 2),
                    "tradingValue": tv,
                    "marketStatus": it.get("marketStatus") or "",
                    "tradedAt": it.get("localTradedAt") or "",
                })
    return list(rows_by_code.values()), status


def select_surge_sections(rows: list[dict]) -> dict[str, list[dict]]:
    """급등 목록에서 v4 세 섹션을 고른다."""
    intraday = [
        r for r in rows
        if SURGE_INTRADAY_MIN_PCT <= r["changeRate"] <= SURGE_INTRADAY_MAX_PCT
        and r["tradingValue"] >= SURGE_INTRADAY_MIN_VALUE
    ]
    close = [r for r in rows if SURGE_CLOSE_MIN_PCT <= r["changeRate"] <= SURGE_CLOSE_MAX_PCT]
    limit = [r for r in rows if r["changeRate"] >= SURGE_LIMIT_UP_MIN_PCT]
    intraday.sort(key=lambda r: (-r["tradingValue"], -r["changeRate"]))
    close.sort(key=lambda r: -r["tradingValue"])
    close = close[:SURGE_CLOSE_TOP_N]
    limit.sort(key=lambda r: -r["tradingValue"])
    return {"intraday_5_7": intraday, "close_5_10": close, "limit_up": limit}


def flow_brief_from_rows(rows: list[dict]) -> dict:
    """최근 5거래일 수급 행에서 급등 섹션 카드용 요약(당일·5일 금액 억원)을 만든다."""
    if not rows:
        return {}
    last5 = rows[:FLOW_WINDOW]
    f1, o1 = last5[0]["foreignQty"], last5[0]["organQty"]
    cp1 = last5[0]["close"]
    return {
        "flowDate": rows[0]["date"],
        "fDays": sum(1 for r in last5 if r["foreignQty"] > 0),
        "oDays": sum(1 for r in last5 if r["organQty"] > 0),
        "foreign1AmtEok": int(round(f1 * cp1 / 1e8)),
        "organ1AmtEok": int(round(o1 * cp1 / 1e8)),
        "foreign5AmtEok": int(round(sum(r["foreignQty"] * r["close"] for r in last5) / 1e8)),
        "organ5AmtEok": int(round(sum(r["organQty"] * r["close"] for r in last5) / 1e8)),
    }


def surge_chart_stats(day: list[tuple]) -> dict:
    """일봉만으로 구름대·2,000억 횟수·5일 수익률·52주 고점 대비를 계산한다(주봉·월봉은 생략)."""
    if not day or len(day) < 2:
        return {}
    window = day[-TURNOVER_WINDOW:]
    amounts = [b[4] * b[5] for b in window]
    close = day[-1][4]
    cloud = ichimoku_cloud(day)
    gap = round((close / cloud["top"] - 1.0) * 100.0, 2) if cloud and cloud.get("top") else None
    high52 = max(b[2] for b in window) if window else None
    from52 = round((close / high52 - 1.0) * 100.0, 2) if high52 else None
    ret5 = round((close / day[-6][4] - 1.0) * 100.0, 2) if len(day) >= 6 and day[-6][4] > 0 else None
    return {
        "cloud": cloud,
        "cloudGapPct": gap,
        "ret5dPct": ret5,
        "from52wHighPct": from52,
        "turnover2000Count": sum(1 for a in amounts if a >= TURNOVER_THRESHOLD),
        "turnoverMaxEok": round(max(amounts) / 1e8, 1) if amounts else 0,
    }


def build_surge_item(base: dict, flow: dict, chart: dict) -> dict:
    return {
        "code": base["code"],
        "name": base["name"],
        "market": base["market"],
        "close": int(round(base.get("close") or 0)),
        "change": int(round(base.get("change") or 0)),
        "changeRate": round(float(base.get("changeRate") or 0), 2),
        "tradingValue": int(round(base.get("tradingValue") or 0)),
        "tradingValueEok": round((base.get("tradingValue") or 0) / 1e8, 1),
        "tradedAt": base.get("tradedAt") or "",
        "flowDate": flow.get("flowDate"),
        "fDays": flow.get("fDays"),
        "oDays": flow.get("oDays"),
        "foreign1AmtEok": flow.get("foreign1AmtEok"),
        "organ1AmtEok": flow.get("organ1AmtEok"),
        "foreign5AmtEok": flow.get("foreign5AmtEok"),
        "organ5AmtEok": flow.get("organ5AmtEok"),
        "cloud": chart.get("cloud"),
        "cloudGapPct": chart.get("cloudGapPct"),
        "ret5dPct": chart.get("ret5dPct"),
        "from52wHighPct": chart.get("from52wHighPct"),
        "turnover2000Count": chart.get("turnover2000Count"),
        "turnoverMaxEok": chart.get("turnoverMaxEok"),
        "earlyEntry": False,
        "naverUrl": f"https://m.stock.naver.com/domestic/stock/{base['code']}/total",
    }


# ---------------------------------------------------------------------------
# 3) 수급 (외국인·기관 순매수) 등급
# ---------------------------------------------------------------------------
def fetch_trend(code: str, page_size: int = 10) -> list[dict]:
    url = f"https://m.stock.naver.com/api/stock/{code}/trend?pageSize={page_size}&page=1"
    d = http_get(url, referer="https://m.stock.naver.com/", as_json=True)
    rows = []
    for r in d or []:
        rows.append({
            "date": fmt_date_kr(r.get("bizdate", "")),
            "foreignQty": to_num(r.get("foreignerPureBuyQuant")),
            "organQty": to_num(r.get("organPureBuyQuant")),
            "close": to_num(r.get("closePrice")),
        })
    rows.sort(key=lambda x: x["date"], reverse=True)
    return rows


def _streak(days: list[dict], pred) -> int:
    """최신일(days[0])부터 과거로 연속으로 조건을 만족하는 일수."""
    n = 0
    for d in days:
        if pred(d):
            n += 1
        else:
            break
    return n


def evaluate_flow(rows: list[dict]) -> dict | None:
    """최근 5거래일 수급으로 등급과 초입 수급 여부를 계산한다. 5거래일이 안 되면 None."""
    if len(rows) < FLOW_WINDOW:
        return None
    last5 = rows[:FLOW_WINDOW]  # 최신 → 과거 순
    days = []
    for r in last5:
        fq, oq, cp = r["foreignQty"], r["organQty"], r["close"]
        days.append({
            "date": r["date"],
            "fQty": int(round(fq)),
            "oQty": int(round(oq)),
            "fAmtEok": int(round(fq * cp / 1e8)),   # 순매수 대금(억원, 주식수×종가 근사)
            "oAmtEok": int(round(oq * cp / 1e8)),
            "fBuy": fq > 0,
            "oBuy": oq > 0,
        })
    f_buy = [d["fBuy"] for d in days]
    o_buy = [d["oBuy"] for d in days]
    both = [a and b for a, b in zip(f_buy, o_buy)]

    # 초입 수급: 최근 2~3거래일 연속 외인·기관 동반 순매수이거나,
    # 외인·기관 합산 순매수가 최근 2~3거래일 연속(순매수 전환 후 2~3일째)인 경우.
    both_streak = _streak(days, lambda d: d["fQty"] > 0 and d["oQty"] > 0)
    sum_streak = _streak(days, lambda d: d["fQty"] + d["oQty"] > 0)
    early_flow = bool(
        (EARLY_FLOW_MIN_DAYS <= both_streak <= EARLY_FLOW_MAX_DAYS)
        or (EARLY_FLOW_MIN_DAYS <= sum_streak <= EARLY_FLOW_MAX_DAYS)
    )

    grades: list[str] = []
    if all(both):
        grades.append("BOTH_5D")
    if all(f_buy):
        grades.append("F_5D")
    if all(o_buy):
        grades.append("O_5D")
    if sum(both) >= 3:
        grades.append("DUAL_FLOW_5D")
    if not grades and not early_flow:
        return None

    return {
        "flowDate": days[0]["date"],
        "grades": grades,
        "grade": grades[0] if grades else "EARLY_FLOW",
        "fDays": sum(f_buy),
        "oDays": sum(o_buy),
        "bothDays": sum(both),
        "earlyFlow": early_flow,
        "bothStreak": both_streak,
        "sumStreak": sum_streak,
        "foreign5AmtEok": sum(d["fAmtEok"] for d in days),
        "organ5AmtEok": sum(d["oAmtEok"] for d in days),
        "foreign1AmtEok": days[0]["fAmtEok"],
        "organ1AmtEok": days[0]["oAmtEok"],
        "days": days,
    }


# ---------------------------------------------------------------------------
# 4) 차트 지표 (일봉·주봉·월봉)
# ---------------------------------------------------------------------------
ITEM_RE = re.compile(r'data="([^"]+)"')


def fetch_chart(code: str, timeframe: str, count: int) -> list[tuple]:
    """fchart.stock.naver.com 차트 데이터 -> [(날짜, 시가, 고가, 저가, 종가, 거래량), ...]"""
    url = (
        "https://fchart.stock.naver.com/sise.nhn"
        f"?symbol={code}&timeframe={timeframe}&count={count}&requestType=0"
    )
    text = http_get(url, referer="https://finance.naver.com/", timeout=20,
                    retries=3, encoding="euc-kr")
    bars = []
    for m in ITEM_RE.finditer(text):
        p = m.group(1).split("|")
        if len(p) >= 6:
            try:
                bars.append((
                    p[0], float(p[1]), float(p[2]), float(p[3]),
                    float(p[4]), float(p[5]),
                ))
            except ValueError:
                continue
    # 날짜 오름차순 정렬
    bars.sort(key=lambda b: b[0])
    return bars


def sma(values: list[float], n: int) -> float | None:
    if len(values) < n:
        return None
    return sum(values[-n:]) / n


def ichimoku_cloud(bars: list[tuple], shift: int = 25) -> dict | None:
    """
    일목균형표(9·26·52, shift 25).
    현재 봉의 구름대는 shift(25)봉 전에 계산된 선행스팬1·2 값이다.
    """
    n = len(bars)
    if n < 52 + shift + 1:
        return None

    def donchian(idx: int, period: int) -> float:
        seg = bars[idx - period + 1: idx + 1]
        hi = max(b[2] for b in seg)
        lo = min(b[3] for b in seg)
        return (hi + lo) / 2.0

    def cloud_at(bar_idx: int) -> tuple[float, float, float, float, float, float]:
        j = bar_idx - shift
        tk = donchian(j, 9)
        kj = donchian(j, 26)
        sa = (tk + kj) / 2.0
        sb = donchian(j, 52)
        return tk, kj, sa, sb, max(sa, sb), min(sa, sb)

    tk, kj, sa, sb, top, bottom = cloud_at(n - 1)
    _, _, _, _, prev_top, _ = cloud_at(n - 2)
    close = bars[-1][4]
    prev_close = bars[-2][4]

    if close > top:
        status = "ABOVE"
    elif close < bottom:
        status = "BELOW"
    else:
        status = "IN"
    breakout = bool(close > top and prev_close <= prev_top)
    return {
        "status": status,          # ABOVE / IN / BELOW
        "breakout": breakout,      # 오늘 구름대 상단을 위로 뚫고 올라섰는지
        "top": round(top),
        "bottom": round(bottom),
        "spanA": round(sa),
        "spanB": round(sb),
        "tenkan": round(tk),
        "kijun": round(kj),
    }


def evaluate_chart(day: list[tuple], week: list[tuple], month: list[tuple]) -> dict:
    """일봉·주봉·월봉 지표를 계산한다."""
    if len(day) < 2:
        return {"ok": False}

    last = day[-1]
    prev = day[-2]
    close = last[4]
    prev_close = prev[4]
    change = close - prev_close
    change_rate = (change / prev_close * 100.0) if prev_close else 0.0

    # 52주(260거래일) 일 거래대금 = 종가 × 거래량
    window = day[-TURNOVER_WINDOW:]
    amounts = [b[4] * b[5] for b in window]
    turnover_days = sum(1 for a in amounts if a >= TURNOVER_THRESHOLD)
    turnover_max = max(amounts) if amounts else 0.0
    today_amount = last[4] * last[5]

    cloud = ichimoku_cloud(day)

    # 최근 5거래일 누적 등락률 (5거래일 전 종가 → 현재가)
    ret5d = None
    if len(day) >= 6 and day[-6][4] > 0:
        ret5d = (close / day[-6][4] - 1.0) * 100.0

    # 52주(260거래일) 최고가(장중 고가 기준)와 그 대비 현재가 위치(%)
    high_window = day[-TURNOVER_WINDOW:]
    high52 = max(b[2] for b in high_window) if high_window else None
    from52 = ((close / high52 - 1.0) * 100.0) if high52 else None

    # 구름대 상단 대비 이격도(%) — 구름대 안/아래면 음수
    cloud_gap = ((close / cloud["top"] - 1.0) * 100.0) if cloud and cloud.get("top") else None

    # 주봉 (5주선 > 20주선, 현재가 > 20주선)
    wc = [b[4] for b in week]
    w5, w20 = sma(wc, 5), sma(wc, 20)
    weekly_up = bool(w5 is not None and w20 is not None and w5 > w20 and wc[-1] > w20)

    # 월봉 (5월선 > 12월선, 현재가 > 12월선)
    mc = [b[4] for b in month]
    m5, m12 = sma(mc, 5), sma(mc, 12)
    monthly_up = bool(m5 is not None and m12 is not None and m5 > m12 and mc[-1] > m12)

    return {
        "ok": True,
        "date": fmt_date_kr(last[0]),
        "close": round(close),
        "prevClose": round(prev_close),
        "change": round(change),
        "changeRate": round(change_rate, 2),
        "high15": change_rate >= 15.0,
        "cloud": cloud,
        "cloudGapPct": round(cloud_gap, 2) if cloud_gap is not None else None,
        "ret5dPct": round(ret5d, 2) if ret5d is not None else None,
        "high52": round(high52) if high52 else None,
        "from52wHighPct": round(from52, 2) if from52 is not None else None,
        "turnover": {
            "count2000": turnover_days,
            "maxEok": round(turnover_max / 1e8, 1),
            "todayEok": round(today_amount / 1e8, 1),
            "window": len(window),
            "ok2000": turnover_days >= 2,
        },
        "weekly": {
            "up": weekly_up,
            "ma5": round(w5) if w5 else None,
            "ma20": round(w20) if w20 else None,
            "close": round(wc[-1]) if wc else None,
            "bars": len(wc),
        },
        "monthly": {
            "up": monthly_up,
            "ma5": round(m5) if m5 else None,
            "ma12": round(m12) if m12 else None,
            "close": round(mc[-1]) if mc else None,
            "bars": len(mc),
        },
        "bars": len(day),
    }


# ---------------------------------------------------------------------------
# 4-2) 조건별 표 3종 (5분봉 매수 · 일봉 A+B · 5분봉 A+B)
# ---------------------------------------------------------------------------
def pivot_r2(prev_high: float, prev_low: float, prev_close: float) -> float:
    """오분선(A) = (전일고가+전일저가+전일종가)/3 + 전일고가 - 전일저가 (피봇 R2)."""
    return (prev_high + prev_low + prev_close) / 3.0 + (prev_high - prev_low)


def parse_minute5_bars(raw) -> list[dict]:
    """네이버 5분봉 API 응답을 시간 오름차순 봉 목록으로 바꾼다.

    응답의 accumulatedTradingVolume 은 이름과 달리 '그 5분봉의 거래량'으로 내려온다
    (봉별 거래량 합 = 그날 누적 거래량). 혹시 진짜 누적값으로 바뀌어 오면
    같은 날 안에서 한 번이라도 줄어드는지 보고, 누적값이면 날짜별로 차분한다.
    """
    bars: list[dict] = []
    for r in raw or []:
        if not isinstance(r, dict):
            continue
        dt = str(r.get("localDateTime") or "")
        if len(dt) < 12:
            continue
        try:
            o = float(r.get("openPrice"))
            h = float(r.get("highPrice"))
            lo = float(r.get("lowPrice"))
            c = float(r.get("currentPrice"))
            v = float(r.get("accumulatedTradingVolume") or 0)
        except (TypeError, ValueError):
            continue
        if c <= 0 or o <= 0:
            continue
        bars.append({
            "dt": dt,
            "date": dt[:8],
            "time": f"{dt[8:10]}:{dt[10:12]}",
            "o": o, "h": h, "l": lo, "c": c, "v": max(v, 0.0),
        })
    bars.sort(key=lambda b: b["dt"])

    by_date: dict[str, list[dict]] = {}
    for b in bars:
        by_date.setdefault(b["date"], []).append(b)
    for arr in by_date.values():
        if len(arr) < 2:
            continue
        vols = [x["v"] for x in arr]
        monotonic = all(vols[i] >= vols[i - 1] for i in range(1, len(vols)))
        if monotonic and vols[-1] > vols[0]:
            prev_v = 0.0
            for x in arr:
                cur_v = x["v"]
                x["v"] = max(cur_v - prev_v, 0.0)
                prev_v = cur_v
    return bars


def fetch_minute5(code: str, now: datetime) -> list[dict]:
    """네이버 증권 5분봉 API (최근 10일 범위: 전 거래일 + 당일 봉을 함께 받는다)."""
    start = (now - timedelta(days=10)).strftime("%Y%m%d") + "0900"
    end = now.strftime("%Y%m%d") + "1530"
    url = (
        "https://api.stock.naver.com/chart/domestic/item/"
        f"{code}/minute5?startDateTime={start}&endDateTime={end}"
    )
    raw = http_get(url, referer="https://m.stock.naver.com/", timeout=15,
                   retries=3, as_json=True)
    return parse_minute5_bars(raw)


def rsi14_series(closes: list[float]) -> list[float | None]:
    """Wilder 방식 RSI(14). closes 와 같은 길이의 리스트(앞 14개는 None)."""
    n = len(closes)
    out: list[float | None] = [None] * n
    if n < COND_5M_BUY_RSI_PERIOD + 1:
        return out
    gains: list[float] = []
    losses: list[float] = []
    for i in range(1, n):
        diff = closes[i] - closes[i - 1]
        gains.append(max(diff, 0.0))
        losses.append(max(-diff, 0.0))
    p = COND_5M_BUY_RSI_PERIOD
    avg_g = sum(gains[:p]) / p
    avg_l = sum(losses[:p]) / p
    out[p] = 100.0 if avg_l == 0 else 100.0 - 100.0 / (1.0 + avg_g / avg_l)
    for i in range(p, len(gains)):
        avg_g = (avg_g * (p - 1) + gains[i]) / p
        avg_l = (avg_l * (p - 1) + losses[i]) / p
        out[i + 1] = 100.0 if avg_l == 0 else 100.0 - 100.0 / (1.0 + avg_g / avg_l)
    return out


def _split_minute5_days(bars: list[dict]) -> tuple[list[dict], list[dict]] | None:
    """5분봉 목록에서 (전 거래일 봉, 당일 봉)을 가른다. 2거래일 이상이 없으면 None."""
    dates = sorted({b["date"] for b in bars})
    if len(dates) < 2:
        return None
    today = dates[-1]
    prev = dates[-2]
    prev_bars = [b for b in bars if b["date"] == prev]
    today_bars = [b for b in bars if b["date"] == today]
    if not prev_bars or not today_bars:
        return None
    return prev_bars, today_bars


def scan_5m_buy(bars: list[dict]) -> dict | None:
    """① 5분봉 ‘매수’ 수식 (100% 일치) — 당일 첫 신호만 포착.

    오분선(A)=피봇 R2, 상승률=(C/전일종가-1)*100
    V>=50000 AND C>O*1.01 AND C>전일고가 AND RSI(14)>=70 AND CrossUp(C, 오분선)
    AND 1<=상승률<=10  → 당일 첫 신호(cnt==1 && cnt(1)==0)
    """
    split = _split_minute5_days(bars)
    if split is None:
        return None
    prev_bars, _today_bars = split
    ph = max(b["h"] for b in prev_bars)
    pl = min(b["l"] for b in prev_bars)
    pc = prev_bars[-1]["c"]
    if pc <= 0:
        return None
    r2 = pivot_r2(ph, pl, pc)
    closes = [b["c"] for b in bars]
    rsis = rsi14_series(closes)
    today = bars[-1]["date"]

    hits: list[dict] = []
    for i, b in enumerate(bars):
        if b["date"] != today or i == 0:
            continue
        prev_bar = bars[i - 1]
        rsi = rsis[i]
        if rsi is None or b["o"] <= 0:
            continue
        ret_pct = (b["c"] / pc - 1.0) * 100.0
        cross_up = (prev_bar["c"] <= r2) and (b["c"] > r2)
        ok = (
            b["v"] >= COND_5M_BUY_MIN_VOLUME
            and b["c"] > b["o"] * (1.0 + COND_5M_BUY_MIN_BODY_PCT / 100.0)
            and b["c"] > ph
            and rsi >= COND_5M_BUY_RSI_MIN
            and cross_up
            and COND_5M_BUY_RET_MIN_PCT <= ret_pct <= COND_5M_BUY_RET_MAX_PCT
        )
        if not ok:
            continue
        hits.append({
            "signalTime": b["time"],
            "signalClose": int(round(b["c"])),
            "rsi14": round(rsi, 1),
            "barVolume": int(round(b["v"])),
            "r2": round(r2),
            "prevHigh": round(ph),
            "prevClose": round(pc),
            "retPct": round(ret_pct, 2),
            "barOpen": round(b["o"]),
        })
    if not hits:
        return None
    first = dict(hits[0])
    first["signalCount"] = len(hits)
    first["lastSignalTime"] = hits[-1]["signalTime"]
    return first


def scan_day_ab(day_bars: list[tuple]) -> dict | None:
    """② 일봉 A(피봇 R2) + B(기준선 26) 동시 돌파.
    A=(전일고+전일저+전일종)/3 + 전일고 - 전일저, B=(HIGHEST(H,26)+LOWEST(L,26))/2
    CROSSUP(C, A) AND CROSSUP(C, B) — C(1)<=A<C 이고, C(1)<=B(1) & C>B.
    """
    if len(day_bars) < COND_MIDPERIOD + 1:
        return None
    prev = day_bars[-2]
    cur = day_bars[-1]
    ph, pl, pc = prev[2], prev[3], prev[4]
    c_now = cur[4]
    if pc <= 0 or c_now <= 0:
        return None
    a_val = pivot_r2(ph, pl, pc)
    win_now = day_bars[-COND_MIDPERIOD:]
    win_prev = day_bars[-(COND_MIDPERIOD + 1):-1]
    b_now = (max(b[2] for b in win_now) + min(b[3] for b in win_now)) / 2.0
    b_prev = (max(b[2] for b in win_prev) + min(b[3] for b in win_prev)) / 2.0
    cross_a = (pc <= a_val) and (c_now > a_val)
    cross_b = (pc <= b_prev) and (c_now > b_now)
    if not (cross_a and cross_b):
        return None
    return {
        "r2": round(a_val),
        "kijun26": round(b_now),
        "prevClose": round(pc),
        "signalDate": fmt_date_kr(cur[0]),
    }


def scan_5m_ab(bars: list[dict]) -> dict | None:
    """③ 5분봉 당일 A(피봇 R2) + B(기준선 26) 동시 돌파.
    B = (직전 25봉 + 현재봉 = 26봉 HIGHEST(H) + LOWEST(L)) / 2,
    CROSSUP(C, A) AND CROSSUP(C, B) (B 도 이전 봉의 값과 비교).
    """
    split = _split_minute5_days(bars)
    if split is None:
        return None
    prev_bars, _today_bars = split
    ph = max(b["h"] for b in prev_bars)
    pl = min(b["l"] for b in prev_bars)
    pc = prev_bars[-1]["c"]
    if pc <= 0:
        return None
    a_val = pivot_r2(ph, pl, pc)
    today = bars[-1]["date"]

    hits: list[dict] = []
    for i in range(COND_MIDPERIOD, len(bars)):
        b = bars[i]
        if b["date"] != today:
            continue
        prev_bar = bars[i - 1]
        win_now = bars[i - (COND_MIDPERIOD - 1):i + 1]
        win_prev = bars[i - COND_MIDPERIOD:i]
        b_now = (max(x["h"] for x in win_now) + min(x["l"] for x in win_now)) / 2.0
        b_prev = (max(x["h"] for x in win_prev) + min(x["l"] for x in win_prev)) / 2.0
        cross_a = (prev_bar["c"] <= a_val) and (b["c"] > a_val)
        cross_b = (prev_bar["c"] <= b_prev) and (b["c"] > b_now)
        if cross_a and cross_b:
            hits.append({
                "signalTime": b["time"],
                "signalClose": int(round(b["c"])),
                "r2": round(a_val),
                "kijun26": round(b_now),
            })
    if not hits:
        return None
    first = dict(hits[0])
    first["signalCount"] = len(hits)
    first["lastSignalTime"] = hits[-1]["signalTime"]
    return first


def summarize_flow_days(rows: list[dict]) -> dict:
    """최근 5거래일 수급 요약(조건별 표 열): 양수 일수 · 순매수 합계(주) · 환산 금액(억)."""
    last5 = (rows or [])[:FLOW_WINDOW]
    f_sum = int(round(sum(r["foreignQty"] for r in last5)))
    o_sum = int(round(sum(r["organQty"] for r in last5)))
    f_eok = int(round(sum(r["foreignQty"] * r["close"] for r in last5) / 1e8))
    o_eok = int(round(sum(r["organQty"] * r["close"] for r in last5) / 1e8))
    return {
        "foreignPosDays": sum(1 for r in last5 if r["foreignQty"] > 0),
        "organPosDays": sum(1 for r in last5 if r["organQty"] > 0),
        "foreignSum5d": f_sum,
        "organSum5d": o_sum,
        "foreignSum5dEok": f_eok,
        "organSum5dEok": o_eok,
        "days": len(last5),
    }


def cloud_status_kr(day_bars: list[tuple]) -> str:
    """일목 구름대 위치를 위/안/아래/미형성 으로 돌려준다."""
    cloud = ichimoku_cloud(day_bars) if day_bars else None
    if not cloud:
        return "미형성"
    return {"ABOVE": "위", "IN": "안", "BELOW": "아래"}.get(cloud.get("status"), "미형성")


def build_cond_row(stock: dict, day_bars: list[tuple], flow_sum: dict, extra: dict) -> dict:
    last = day_bars[-1]
    prev = day_bars[-2]
    close = last[4]
    prev_close = prev[4]
    change_pct = ((close / prev_close - 1.0) * 100.0) if prev_close else 0.0
    window = day_bars[-TURNOVER_WINDOW:]
    count200 = sum(1 for b in window if b[4] * b[5] >= TURNOVER_THRESHOLD)
    row = {
        "code": stock["code"],
        "name": stock["name"],
        "market": stock["market"],
        "close": int(round(close)),
        "changePct": round(change_pct, 2),
        "cloud": cloud_status_kr(day_bars),
        "turnover200bCount": count200,
        "todayTurnoverEok": round(last[4] * last[5] / 1e8, 1),
        "foreignPosDays": flow_sum.get("foreignPosDays", 0),
        "foreignSum5d": flow_sum.get("foreignSum5d", 0),
        "organPosDays": flow_sum.get("organPosDays", 0),
        "organSum5d": flow_sum.get("organSum5d", 0),
        "foreignSum5dEok": flow_sum.get("foreignSum5dEok", 0),
        "organSum5dEok": flow_sum.get("organSum5dEok", 0),
        "isBig200": count200 > 0,
        "naverUrl": f"https://m.stock.naver.com/domestic/stock/{stock['code']}/total",
    }
    row.update(extra)
    return row


# ---------------------------------------------------------------------------
# 5) 등급 정렬·최우선 판정
# ---------------------------------------------------------------------------
def flow_priority(flow: dict) -> int:
    g = set(flow["grades"])
    if "BOTH_5D" in g:
        base = 50
    elif "F_5D" in g and "O_5D" in g:
        base = 45
    elif "F_5D" in g:
        base = 35
    elif "O_5D" in g:
        base = 30
    else:
        base = 10
    if "DUAL_FLOW_5D" in g:
        base += flow["bothDays"] * 4
    return base


# ---------------------------------------------------------------------------
# 6) 텔레그램
# ---------------------------------------------------------------------------
def format_eok(value: float) -> str:
    v = int(round(value))
    sign = "+" if v > 0 else ""
    return f"{sign}{v:,}억"


def build_telegram_message(payload: dict) -> str:
    base = payload["baseDate"]
    try:
        d = datetime.strptime(base, "%Y-%m-%d")
        date_label = f"{d.month}월 {d.day}일"
    except ValueError:
        date_label = base

    lines = [f"📈 <b>{date_label} 종목 추출 결과</b>"]
    mk = payload.get("market") or {}
    k, q = mk.get("KOSPI"), mk.get("KOSDAQ")
    if k and q:
        lines.append(
            f"코스피 {k['close']:,.2f} ({k['changeRate']:+.2f}%) · "
            f"코스닥 {q['close']:,.2f} ({q['changeRate']:+.2f}%)"
        )
    news = payload.get("news") or []
    if news:
        lines.append(f"📰 {html.escape(news[0]['title'])}")

    earlies = [s for s in payload["stocks"] if s.get("early_entry")]
    tops = [s for s in payload["stocks"] if s.get("isTop")]
    lines.append("")
    if earlies:
        lines.append(f"🎯 <b>초입 수급 {len(earlies)}종목</b> (외인·기관 2~3일째 + 구름대 막 돌파)")
        for s in earlies[:8]:
            reason = html.escape(s.get("early_entry_reason") or "")
            lines.append(
                f"• <b>{html.escape(s['name'])}</b>({s['code']}) {s['close']:,}원 {s['changeRate']:+.2f}%\n"
                f"   {reason}"
            )
    else:
        lines.append("🎯 초입 수급(외인·기관 2~3일째 + 구름대 막 돌파) 종목은 오늘 없습니다.")
    lines.append("")
    if tops:
        lines.append(f"🔥 <b>최우선 {len(tops)}종목</b> (외인·기관 5일 연속↑ + 구름대 위)")
        for s in tops[:8]:
            badge = html.escape(" · ".join(s.get("badges") or []))
            lines.append(
                f"• <b>{html.escape(s['name'])}</b>({s['code']}) {s['close']:,}원 {s['changeRate']:+.2f}%\n"
                f"   {badge}"
            )
    else:
        lines.append("🔥 최우선(외인·기관 5일 연속↑ + 구름대 위) 종목은 오늘 없습니다.")

    # 📊 조건별 표 요약 (① 5분봉 매수 / ② 일봉 A+B / ③ 5분봉 A+B)
    tables = ((payload.get("conditionTables") or {}).get("tables") or [])
    if tables:
        lines.append("")
        count_txt = " / ".join(
            f"{t.get('badge', '')} {t.get('count', 0)}종목".strip() for t in tables
        )
        lines.append(f"📊 <b>조건별 표</b> — {count_txt}")
        star_bits: list[str] = []
        for t in tables:
            names = [
                html.escape(r["name"]) for r in (t.get("rows") or [])
                if r.get("turnover200bCount", 0) > 0
            ]
            if names:
                more = " 외" if len(names) > 5 else ""
                star_bits.append(f"{t.get('badge', '')} " + ", ".join(names[:5]) + more)
        if star_bits:
            lines.append("★ 2,000억↑: " + " · ".join(star_bits))
        else:
            lines.append("★ 2,000억↑: 없음")

    others = [s for s in payload["stocks"] if not s.get("isTop") and not s.get("early_entry")]
    lines.append("")
    lines.append(
        f"수급 통과 {len(payload['stocks'])}종목 (🎯 초입 {len(earlies)} · 🔥 최우선 {len(tops)} · 그 외 {len(others)})"
    )
    # 그 외는 상위 5개만 이름 나열
    if others:
        names = ", ".join(f"{html.escape(s['name'])}({s['changeRate']:+.1f}%)" for s in others[:5])
        more = " …" if len(others) > 5 else ""
        lines.append(f"그 외: {names}{more}")
    pages_url = os.environ.get("PAGES_URL", "").strip()
    if pages_url:
        lines.append("")
        lines.append(f"👉 앱에서 전체 보기: {html.escape(pages_url)}")
    lines.append("<i>참고 자료이며 투자 추천이 아닙니다.</i>")
    return "\n".join(lines)


def send_telegram(text: str, dry_run: bool = False) -> bool:
    token = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
    chat_id = os.environ.get("TELEGRAM_CHAT_ID", "").strip()
    if not token or not chat_id:
        print("[telegram] TELEGRAM_BOT_TOKEN / TELEGRAM_CHAT_ID 가 없어 건너뜁니다.")
        return False
    if dry_run:
        print("[telegram] (dry-run) 보내지 않고 메시지만 출력합니다.\n" + text)
        return True
    url = f"https://api.telegram.org/bot{token}/sendMessage"
    body = json.dumps({
        "chat_id": chat_id,
        "text": text,
        "parse_mode": "HTML",
        "disable_web_page_preview": True,
    }).encode("utf-8")
    req = urllib.request.Request(
        url, data=body, headers={"Content-Type": "application/json", "User-Agent": UA}
    )
    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            d = json.loads(resp.read().decode("utf-8", errors="ignore"))
        ok = bool(d.get("ok"))
        print(f"[telegram] 전송 {'성공' if ok else '실패'}: {d.get('description', '')}")
        return ok
    except Exception as e:  # noqa: BLE001
        print(f"[telegram] 전송 실패(무시하고 계속): {e}")
        return False


# ---------------------------------------------------------------------------
# 7) 메인
# ---------------------------------------------------------------------------
def build_early_reason(flow: dict, cloud_gap_pct: float | None, ret_5d_pct: float | None) -> str:
    """초입 수급 사유 한 줄. 예: '외인·기관 2일 연속 · 구름대 +3.1% · 5일 +4.2%'"""
    if flow.get("bothStreak", 0) >= EARLY_FLOW_MIN_DAYS:
        flow_txt = f"외인·기관 {flow['bothStreak']}일 연속"
    else:
        flow_txt = f"외인·기관 합산 {flow.get('sumStreak', 0)}일 연속"
    parts = [flow_txt]
    if cloud_gap_pct is not None:
        parts.append(f"구름대 {cloud_gap_pct:+.1f}%")
    if ret_5d_pct is not None:
        parts.append(f"5일 {ret_5d_pct:+.1f}%")
    return " · ".join(parts)


def build_badges(s: dict) -> list[str]:
    """앱 카드·텔레그램에 쓰는 짧은 배지 문구."""
    g = set(s["grades"])
    badges: list[str] = []
    if s.get("early_entry"):
        badges.append("🎯 초입")
    if "BOTH_5D" in g:
        badges.append("외인·기관 5일 연속↑")
    else:
        if "F_5D" in g:
            badges.append("외인 5일↑")
        elif s["fDays"] >= 2:
            badges.append(f"외인 {s['fDays']}/5일↑")
        if "O_5D" in g:
            badges.append("기관 5일↑")
        elif s["oDays"] >= 2:
            badges.append(f"기관 {s['oDays']}/5일↑")
        if "DUAL_FLOW_5D" in g:
            badges.append(f"쌍끌이 {s['bothDays']}/5일")
        if s.get("bothStreak", 0) >= EARLY_FLOW_MIN_DAYS:
            badges.append(f"외인·기관 {s['bothStreak']}일 연속")
        elif s.get("sumStreak", 0) >= EARLY_FLOW_MIN_DAYS:
            badges.append(f"합산 {s['sumStreak']}일 순매수")
    cloud = s.get("cloud")
    if cloud:
        if cloud["breakout"]:
            badges.append("구름대 돌파")
        elif cloud["status"] == "ABOVE":
            badges.append("구름대 위")
        elif cloud["status"] == "IN":
            badges.append("구름대 안")
        elif cloud["status"] == "BELOW":
            badges.append("구름대 아래")
    if s.get("turnover") and s["turnover"]["ok2000"]:
        badges.append(f"2,000억↑ {s['turnover']['count2000']}회")
    if s.get("weekly", {}).get("up"):
        badges.append("주봉↑")
    if s.get("monthly", {}).get("up"):
        badges.append("월봉↑")
    if s.get("high15"):
        badges.append("+15% 급등")
    return badges


def main() -> int:
    parser = argparse.ArgumentParser(description="국내 주식 수급·차트 종목 추출기")
    parser.add_argument("--data-dir", default=str(ROOT / "docs" / "data"),
                        help="결과 JSON 을 저장할 폴더 (기본: docs/data)")
    parser.add_argument("--workers", type=int, default=6, help="동시 요청 수 (기본 6)")
    parser.add_argument("--limit-pool", type=int, default=0,
                        help="테스트용: 종목 풀을 앞에서 N개만 사용")
    parser.add_argument("--news-count", type=int, default=5, help="시황 헤드라인 수 (기본 5)")
    parser.add_argument("--telegram-dry-run", action="store_true",
                        help="텔레그램을 보내지 않고 메시지만 출력")
    parser.add_argument("--no-telegram", action="store_true", help="텔레그램 전송 안 함")
    parser.add_argument("--history-keep", type=int, default=30, help="보관할 일자 수 (기본 30)")
    args = parser.parse_args()

    t_start = time.time()
    now = datetime.now(KST)
    data_dir = Path(args.data_dir)
    data_dir.mkdir(parents=True, exist_ok=True)
    history_dir = data_dir / "history"
    history_dir.mkdir(parents=True, exist_ok=True)

    # 1) 시장 지수 · 뉴스
    print("[1/6] 시장 지수·시황 뉴스 수집")
    market = {}
    for symbol in ("KOSPI", "KOSDAQ"):
        info = fetch_index(symbol)
        if info:
            market[symbol] = info
    news = fetch_news(args.news_count)
    print(f"      지수 {list(market.keys())} / 뉴스 {len(news)}건")

    # 2) 종목 풀
    print("[2/6] 종목 풀 수집 (거래대금·시가총액·상승률·급등·체결강도 상위)")
    pool = build_pool()
    if args.limit_pool > 0:
        pool = pool[:args.limit_pool]
    print(f"      종목 풀 {len(pool)}종목")
    if len(pool) < 10:
        print("[error] 종목 풀을 거의 못 모았습니다. 네이버 접속 상태를 확인하세요.", file=sys.stderr)
        return 1

    # 3) 수급 스크리닝
    print("[3/6] 최근 5거래일 외국인·기관 수급 확인")
    flow_passed: list[dict] = []
    trend_summary: dict[str, dict] = {}
    short_history = 0
    no_signal = 0
    trend_fail = 0
    latest_flow_date = ""
    with cf.ThreadPoolExecutor(max_workers=args.workers) as ex:
        future_map = {ex.submit(fetch_trend, s["code"]): s for s in pool}

        def on_done(fut):
            nonlocal short_history, no_signal, trend_fail, latest_flow_date
            s = future_map[fut]
            try:
                rows = fut.result()
            except Exception as e:  # noqa: BLE001
                trend_fail += 1
                print(f"[warn] 수급 {s['code']} {s['name']} 실패: {e}")
                return
            if rows and rows[0]["date"] > latest_flow_date:
                latest_flow_date = rows[0]["date"]
            trend_summary[s["code"]] = summarize_flow_days(rows)
            if len(rows) < FLOW_WINDOW:
                short_history += 1
                return
            flow = evaluate_flow(rows)
            if flow is None:
                no_signal += 1
                return
            flow_passed.append({**s, "flow": flow})

        for fut in cf.as_completed(future_map):
            on_done(fut)
    print(f"      수급 통과 {len(flow_passed)}종목 "
          f"(신호 없음 {no_signal}, 상장 초기 {short_history}, 조회 실패 {trend_fail})")

    # 4) 차트 지표 — 일봉은 조건별 표(②③)에도 쓰므로 종목 풀 전체를 받는다
    print(f"[4/6] 일봉 차트 수집 ({len(pool)}종목) → 주봉·월봉 계산 ({len(flow_passed)}종목)")
    day_bars_cache: dict[str, list[tuple]] = {}

    def day_job(stock: dict):
        code = stock["code"]
        time.sleep(0.02)  # 서버 부담을 조금 줄인다
        try:
            return code, fetch_chart(code, "day", 300), None
        except Exception as e:  # noqa: BLE001
            return code, [], str(e)

    day_fail = 0
    with cf.ThreadPoolExecutor(max_workers=args.workers) as ex:
        for code, day, err in ex.map(day_job, pool):
            day_bars_cache[code] = day or []
            if not day:
                day_fail += 1
                print(f"[warn] 일봉 {code} 실패: {err}")

    chart_cache: dict[str, dict] = {}

    def chart_job(stock: dict) -> tuple[str, dict]:
        code = stock["code"]
        day = day_bars_cache.get(code) or []
        if len(day) < 2:
            return code, {"ok": False, "error": "daily empty"}
        time.sleep(0.02)  # 서버 부담을 조금 줄인다
        try:
            week = fetch_chart(code, "week", 60)
            month = fetch_chart(code, "month", 36)
            return code, evaluate_chart(day, week, month)
        except Exception as e:  # noqa: BLE001
            return code, {"ok": False, "error": str(e)}

    chart_fail = 0
    with cf.ThreadPoolExecutor(max_workers=args.workers) as ex:
        for code, res in ex.map(chart_job, flow_passed):
            chart_cache[code] = res
            if not res.get("ok"):
                chart_fail += 1
                print(f"[warn] 차트 {code} 실패: {res.get('error')}")

    # 5) 조건별 표 3종 (5분봉 매수 · 일봉 A+B · 5분봉 A+B)
    print(f"[5/6] 조건별 표 스캔 ① 5분봉 매수 · ② 일봉 A+B · ③ 5분봉 A+B ({len(pool)}종목)")
    cond_universe = [
        s for s in pool
        if not is_excluded_security(s.get("name", ""), s.get("code", ""), s.get("endType"))
    ]

    minute5_cache: dict[str, list[dict]] = {}
    minute5_fail = 0

    def minute5_job(stock: dict):
        code = stock["code"]
        time.sleep(0.02)
        try:
            return code, fetch_minute5(code, now), None
        except Exception as e:  # noqa: BLE001
            return code, None, str(e)

    with cf.ThreadPoolExecutor(max_workers=args.workers) as ex:
        for code, bars5, err in ex.map(minute5_job, cond_universe):
            if bars5 is None:
                minute5_fail += 1
            else:
                minute5_cache[code] = bars5

    cond_rows: dict[str, list[dict]] = {"5m_buy": [], "day_ab": [], "5m_ab": []}
    cond_skip = 0
    for s in cond_universe:
        code = s["code"]
        day = day_bars_cache.get(code) or []
        if len(day) < 2:
            cond_skip += 1
            continue
        flow_sum = trend_summary.get(code, {})
        bars5 = minute5_cache.get(code) or []
        hit = scan_5m_buy(bars5) if len(bars5) >= COND_5M_BUY_RSI_PERIOD + 1 else None
        if hit:
            cond_rows["5m_buy"].append(build_cond_row(s, day, flow_sum, hit))
        hit = scan_day_ab(day)
        if hit:
            cond_rows["day_ab"].append(build_cond_row(s, day, flow_sum, hit))
        hit = scan_5m_ab(bars5) if len(bars5) >= COND_MIDPERIOD + 1 else None
        if hit:
            cond_rows["5m_ab"].append(build_cond_row(s, day, flow_sum, hit))

    def cond_sort_key(r: dict):
        # 52주 2,000억↑ 기록 종목(★)을 맨 위로, 그다음 횟수·등락률·신호시각 순
        return (
            1 if r.get("turnover200bCount", 0) > 0 else 0,
            r.get("turnover200bCount", 0),
            r.get("changePct", 0),
            r.get("signalTime", ""),
        )

    cond_tables: list[dict] = []
    cond_counts: dict[str, int] = {}
    cond_big_counts: dict[str, int] = {}
    for td in COND_TABLE_DEFS:
        rows = cond_rows.get(td["id"], [])
        rows.sort(key=cond_sort_key, reverse=True)
        big_n = sum(1 for r in rows if r.get("turnover200bCount", 0) > 0)
        cond_counts[td["id"]] = len(rows)
        cond_big_counts[td["id"]] = big_n
        cond_tables.append({
            "id": td["id"],
            "badge": td["badge"],
            "title": td["title"],
            "subtitle": td["subtitle"],
            "count": len(rows),
            "big200Count": big_n,
            "rows": rows,
        })
    print("      " + " / ".join(
        f"{t['badge']} {t['count']}종목(★{t['big200Count']})" for t in cond_tables
    ) + f"  [5분봉 조회 실패 {minute5_fail}, 일봉 없음 {cond_skip}]")

    # 5-2) v4 급등 섹션: ⚡ 장중 +5~6.99%(거래대금 500억↑) · 📈 +5~10%(상위 20) · 🔥 상한가
    print("[5b/6] v4 급등 섹션 (장중 +5~6.99% · +5~10% · 상한가)")
    intraday_5_7: list[dict] = []
    close_5_10: list[dict] = []
    limit_up: list[dict] = []
    surge_meta: dict = {
        "asOf": now.isoformat(timespec="seconds"),
        "marketStatus": "",
        "universe": 0,
        "pagesPerMarket": SURGE_LIST_PAGES,
        "criteria": {
            "intraday_5_7": "+5.0% ≤ 등락률 ≤ +6.99% & 거래대금 500억원 이상 (ETF·ETN·스팩·우선주 제외)",
            "close_5_10": "+5.0% ≤ 등락률 ≤ +10.0% · 거래대금 큰 순 상위 20종목",
            "limit_up": "등락률 ≥ +29.0% (상한가)",
        },
        "counts": {"intraday_5_7": 0, "close_5_10": 0, "limit_up": 0},
        "failed": False,
    }
    try:
        up_rows, surge_status = fetch_surge_universe()
        picked = select_surge_sections(up_rows)
        need_codes: list[str] = []
        for lst in picked.values():
            for r in lst:
                if r["code"] not in need_codes:
                    need_codes.append(r["code"])
        # 수급: 이미 3)에서 받은 종목은 재사용, 나머지는 추가 조회
        flow_by_code: dict[str, dict] = {s["code"]: s["flow"] for s in flow_passed}
        need_flow = [c for c in need_codes if c not in flow_by_code]

        def surge_flow_job(code: str):
            try:
                return code, flow_brief_from_rows(fetch_trend(code))
            except Exception:  # noqa: BLE001
                return code, {}

        if need_flow:
            with cf.ThreadPoolExecutor(max_workers=args.workers) as ex:
                for code, fb in ex.map(surge_flow_job, need_flow):
                    if fb:
                        flow_by_code[code] = fb
        # 구름대·2,000억 횟수: 이미 4)에서 받은 일봉은 재사용, 없으면 추가 조회
        need_chart = [c for c in need_codes if len(day_bars_cache.get(c) or []) < 2]

        def surge_day_job(code: str):
            try:
                return code, fetch_chart(code, "day", 300)
            except Exception:  # noqa: BLE001
                return code, []

        if need_chart:
            with cf.ThreadPoolExecutor(max_workers=args.workers) as ex:
                for code, bars in ex.map(surge_day_job, need_chart):
                    day_bars_cache[code] = bars or []
        chart_by_code = {c: surge_chart_stats(day_bars_cache.get(c) or []) for c in need_codes}

        def make_items(lst: list[dict]) -> list[dict]:
            return [
                build_surge_item(r, flow_by_code.get(r["code"], {}), chart_by_code.get(r["code"], {}))
                for r in lst
            ]

        intraday_5_7 = make_items(picked["intraday_5_7"])
        close_5_10 = make_items(picked["close_5_10"])
        limit_up = make_items(picked["limit_up"])
        surge_meta.update({
            "marketStatus": surge_status or "",
            "universe": len(up_rows),
            "counts": {
                "intraday_5_7": len(intraday_5_7),
                "close_5_10": len(close_5_10),
                "limit_up": len(limit_up),
            },
        })
        print(f"      ⚡ 장중 +5~6.99%(500억↑) {len(intraday_5_7)} · 📈 +5~10% {len(close_5_10)} · 🔥 상한가 {len(limit_up)}"
              f"  (상승률 상위 {len(up_rows)}종목 스캔 · 상태 {surge_status or '?'} · 추가 수급 {len(need_flow)} · 추가 일봉 {len(need_chart)})")
    except Exception as e:  # noqa: BLE001
        print(f"[warn] v4 급등 섹션 생성 실패: {e}")
        surge_meta["failed"] = True
        surge_meta["error"] = str(e)

    # 6) 결과 조립
    stocks: list[dict] = []
    base_date_votes: dict[str, int] = {}
    for s in flow_passed:
        c = chart_cache.get(s["code"], {"ok": False})
        if c.get("ok"):
            base_date_votes[c["date"]] = base_date_votes.get(c["date"], 0) + 1
        flow = s["flow"]
        grades = flow["grades"]
        cloud = c.get("cloud") if c.get("ok") else None
        is_top = bool(("BOTH_5D" in grades) and cloud and cloud["status"] == "ABOVE")
        cloud_gap_pct = c.get("cloudGapPct") if c.get("ok") else None
        ret_5d_pct = c.get("ret5dPct") if c.get("ok") else None
        from_52w_high_pct = c.get("from52wHighPct") if c.get("ok") else None
        # 초입 수급(EARLY_ENTRY): 수급 초입 + 구름대 위(상단 대비 +12% 이내) + 5일 +12% 이하
        #                         + 52주 최고가 대비 -5% 이상 아래
        early_entry = bool(
            flow.get("earlyFlow")
            and cloud is not None
            and cloud.get("status") == "ABOVE"
            and cloud_gap_pct is not None and cloud_gap_pct <= EARLY_CLOUD_GAP_MAX_PCT
            and ret_5d_pct is not None and ret_5d_pct <= EARLY_RET5_MAX_PCT
            and from_52w_high_pct is not None and from_52w_high_pct <= EARLY_FROM_HIGH_MAX_PCT
        )
        early_reason = build_early_reason(flow, cloud_gap_pct, ret_5d_pct) if early_entry else ""
        item = {
            "code": s["code"],
            "name": s["name"],
            "market": s["market"],
            "close": c.get("close", round(s["close"])),
            "change": c.get("change", 0),
            "changeRate": c.get("changeRate", round(s["changeRate"], 2)),
            "high15": bool(c.get("high15", False)),
            "flowDate": flow["flowDate"],
            "grade": flow["grade"],
            "grades": grades,
            "fDays": flow["fDays"],
            "oDays": flow["oDays"],
            "bothDays": flow["bothDays"],
            "earlyFlow": bool(flow.get("earlyFlow")),
            "bothStreak": flow.get("bothStreak", 0),
            "sumStreak": flow.get("sumStreak", 0),
            "early_entry": early_entry,
            "early_entry_reason": early_reason,
            "cloud_gap_pct": cloud_gap_pct,
            "ret_5d_pct": ret_5d_pct,
            "from_52w_high_pct": from_52w_high_pct,
            "high52": c.get("high52") if c.get("ok") else None,
            "foreign5AmtEok": flow["foreign5AmtEok"],
            "organ5AmtEok": flow["organ5AmtEok"],
            "foreign1AmtEok": flow["foreign1AmtEok"],
            "organ1AmtEok": flow["organ1AmtEok"],
            "flowDays": flow["days"],
            "cloud": cloud,
            "turnover": c.get("turnover"),
            "weekly": c.get("weekly"),
            "monthly": c.get("monthly"),
            "isTop": is_top,
            "chartOk": bool(c.get("ok")),
            "naverUrl": f"https://m.stock.naver.com/domestic/stock/{s['code']}/total",
            "_priority": flow_priority(flow),
        }
        item["badges"] = build_badges(item)
        stocks.append(item)

    def sort_key(x: dict):
        cloud_st = (x.get("cloud") or {}).get("status")
        turn = x.get("turnover") or {}
        return (
            1 if x.get("early_entry") else 0,
            1 if x["isTop"] else 0,
            x["_priority"],
            1 if cloud_st == "ABOVE" else 0,
            1 if turn.get("ok2000") else 0,
            turn.get("count2000", 0),
            x.get("changeRate", 0),
        )

    stocks.sort(key=sort_key, reverse=True)
    for x in stocks:
        x.pop("_priority", None)

    # 급등 섹션 종목에 초입 수급(EARLY_ENTRY) 여부를 표시해 둔다
    early_codes = {s["code"] for s in stocks if s.get("early_entry")}
    for lst in (intraday_5_7, close_5_10, limit_up):
        for it in lst:
            it["earlyEntry"] = it["code"] in early_codes

    base_date = ""
    if base_date_votes:
        base_date = max(base_date_votes.items(), key=lambda kv: kv[1])[0]
    elif latest_flow_date:
        base_date = latest_flow_date
    else:
        base_date = now.strftime("%Y-%m-%d")

    notes: list[str] = []
    if latest_flow_date and base_date and latest_flow_date != base_date:
        notes.append(
            f"수급 데이터 기준일({latest_flow_date})이 주가 기준일({base_date})보다 이전입니다. "
            "장 마감 직후에는 당일 수급이 아직 갱신되지 않을 수 있습니다."
        )
    if chart_fail:
        notes.append(f"차트 조회 실패 {chart_fail}종목은 수급 정보만 표시합니다.")
    if trend_fail:
        notes.append(f"수급 조회 실패 {trend_fail}종목은 이번 결과에서 빠졌습니다.")
    if minute5_fail:
        notes.append(f"5분봉 조회 실패 {minute5_fail}종목은 조건별 표에서 빠졌습니다.")
    if not news:
        notes.append("시황 뉴스를 불러오지 못했습니다.")
    if len(market) < 2:
        notes.append("시장 지수 일부를 불러오지 못했습니다.")
    if surge_meta.get("failed"):
        notes.append("v4 급등 섹션(장중 +5~6.99% · +5~10% · 상한가) 데이터를 불러오지 못했습니다.")
    if surge_meta.get("marketStatus") == "OPEN":
        notes.append("장중에 추출한 결과입니다. 등락률·거래대금은 추출 시점의 값이며 장 마감 후와 다를 수 있습니다.")
    notes.append("네이버 금융 공개 데이터를 정리한 참고 자료이며 투자 추천이 아닙니다.")

    top_count = sum(1 for s in stocks if s["isTop"])
    early_count = sum(1 for s in stocks if s.get("early_entry"))
    counts = {
        "BOTH_5D": sum(1 for s in stocks if "BOTH_5D" in s["grades"]),
        "F_5D": sum(1 for s in stocks if "F_5D" in s["grades"]),
        "O_5D": sum(1 for s in stocks if "O_5D" in s["grades"]),
        "DUAL_FLOW_5D": sum(1 for s in stocks if "DUAL_FLOW_5D" in s["grades"]),
        "EARLY_ENTRY": early_count,
        "aboveCloud": sum(1 for s in stocks if (s.get("cloud") or {}).get("status") == "ABOVE"),
        "high15": sum(1 for s in stocks if s.get("high15")),
        "turnover2000": sum(1 for s in stocks if (s.get("turnover") or {}).get("ok2000")),
    }
    payload = {
        "schema": 1,
        "generatedAt": now.isoformat(timespec="seconds"),
        "baseDate": base_date,
        "flowDate": latest_flow_date or base_date,
        "source": "Naver Finance 공개 데이터 (m.stock.naver.com, stock.naver.com, fchart.stock.naver.com)",
        "criteria": {
            "flowWindow": FLOW_WINDOW,
            "ichimoku": {"tenkan": 9, "kijun": 26, "senkouB": 52, "shift": 25},
            "turnoverThresholdEok": 2000,
            "turnoverWindowDays": TURNOVER_WINDOW,
            "weekly": "5주선>20주선 & 종가>20주선",
            "monthly": "5월선>12월선 & 종가>12월선",
            "top": "외국인·기관 5거래일 연속 동반 순매수(BOTH_5D) + 종가가 일목 구름대 위(돌파 포함)",
            "earlyEntry": {
                "flow": "최근 2~3거래일 연속 외인·기관 동반 순매수 또는 합산 순매수 전환 2~3일째",
                "cloudGapMaxPct": EARLY_CLOUD_GAP_MAX_PCT,
                "ret5MaxPct": EARLY_RET5_MAX_PCT,
                "from52wHighMinPct": EARLY_FROM_HIGH_MAX_PCT,
                "summary": "수급 2~3일째 + 구름대 위(상단 대비 +12% 이내) + 5일 누적 +12% 이하 + 52주 최고가 대비 -5% 이상 아래",
            },
            "conditionTables": {
                "5m_buy": "5분봉 오분선(R2) 첫 CrossUp + 봉거래량≥5만 + C>O×1.01 + C>전일고가 + RSI(14)≥70 + 상승률 1~10%",
                "day_ab": "일봉 A=(전일고+전일저+전일종)/3+전일고-전일저, B=(HIGHEST(H,26)+LOWEST(L,26))/2 → CROSSUP(C,A) AND CROSSUP(C,B)",
                "5m_ab": "5분봉 당일 CROSSUP(C,A) AND CROSSUP(C,B) (B=26봉 기준선)",
                "excluded": "ETF·ETN·스팩·우선주 제외",
                "midPeriod": COND_MIDPERIOD,
                "minBarVolume": COND_5M_BUY_MIN_VOLUME,
                "rsiPeriod": COND_5M_BUY_RSI_PERIOD,
                "rsiMin": COND_5M_BUY_RSI_MIN,
                "retMinPct": COND_5M_BUY_RET_MIN_PCT,
                "retMaxPct": COND_5M_BUY_RET_MAX_PCT,
            },
            "surge": {
                "intraday_5_7": "+5.0% ≤ 등락률 ≤ +6.99% & 거래대금 500억원 이상",
                "close_5_10": "+5.0% ≤ 등락률 ≤ +10.0% · 거래대금 상위 20종목",
                "limit_up": "등락률 ≥ +29.0% (상한가)",
                "excluded": "ETF·ETN·스팩·우선주 제외",
            },
        },
        "market": market,
        "news": news,
        "summary": {
            "scanned": len(pool),
            "flowPassed": len(stocks),
            "earlyCount": early_count,
            "topCount": top_count,
            "chartFailed": chart_fail,
            "trendFailed": trend_fail,
            "shortHistory": short_history,
            "counts": counts,
            "condCounts": cond_counts,
            "condBig200": cond_big_counts,
            "surgeCounts": surge_meta.get("counts", {}),
        },
        "notes": notes,
        "conditionTables": {
            "asOf": now.isoformat(timespec="seconds"),
            "date": base_date,
            "universe": "코스피·코스닥 거래대금·시가총액·상승률·급등·체결강도 상위 종목 (ETF·ETN·스팩·우선주 제외)",
            "excluded": "ETF·ETN·스팩·우선주 제외",
            "scanned": len(cond_universe),
            "minute5Failed": minute5_fail,
            "tables": cond_tables,
        },
        "stocks": stocks,
        "intraday_5_7": intraday_5_7,
        "close_5_10": close_5_10,
        "limit_up": limit_up,
        "surgeMeta": surge_meta,
    }

    # 6-2) v4.1 종목별 최신 뉴스 1건 (급등·상한가·초입 수급·조건표 ②③)
    print("[6/6] 종목별 최신 뉴스 1건 조회")
    payload["summary"]["stockNews"] = attach_stock_news(payload)

    latest_path = data_dir / "latest.json"
    latest_path.write_text(json.dumps(payload, ensure_ascii=False, indent=1), encoding="utf-8")
    hist_path = history_dir / f"{base_date}.json"
    hist_path.write_text(json.dumps(payload, ensure_ascii=False, indent=1), encoding="utf-8")

    # index.json (최근 N일)
    index_path = data_dir / "index.json"
    dates: dict[str, dict] = {}
    if index_path.exists():
        try:
            old = json.loads(index_path.read_text(encoding="utf-8"))
            for e in old.get("dates", []):
                if e.get("date"):
                    dates[e["date"]] = e
        except Exception:  # noqa: BLE001
            pass
    dates[base_date] = {
        "date": base_date,
        "flowDate": latest_flow_date or base_date,
        "count": len(stocks),
        "earlyCount": early_count,
        "topCount": top_count,
        "condCounts": cond_counts,
        "surgeCounts": surge_meta.get("counts", {}),
        "generatedAt": payload["generatedAt"],
    }
    # 오래된 파일 정리 + 목록 최신순
    ordered = sorted(dates.keys(), reverse=True)
    keep = ordered[:args.history_keep]
    for d in ordered[args.history_keep:]:
        old_file = history_dir / f"{d}.json"
        if old_file.exists():
            try:
                old_file.unlink()
            except OSError:
                pass
    index_payload = {
        "updatedAt": payload["generatedAt"],
        "dates": [dates[d] for d in keep],
    }
    index_path.write_text(json.dumps(index_payload, ensure_ascii=False, indent=1), encoding="utf-8")

    elapsed = time.time() - t_start
    print(f"[done] 저장 완료 ({elapsed:.1f}초)")
    print(f"      기준일 {base_date} · 스캔 {len(pool)} → 수급 통과 {len(stocks)} → 🎯 초입 {early_count} → 🔥 최우선 {top_count}")
    print(f"      ⚡ 장중 +5~6.99% {len(intraday_5_7)} · 📈 +5~10% {len(close_5_10)} · 🔥 상한가 {len(limit_up)}")
    for s in (intraday_5_7 + limit_up)[:12]:
        print(f"      · {s['name']}({s['code']}) {s['close']:,}원 {s['changeRate']:+.2f}% 거래대금 {s['tradingValueEok']:,}억"
              f" 외인 {s.get('foreign1AmtEok')}억 · 기관 {s.get('organ1AmtEok')}억")
    for t in cond_tables:
        stars = [r["name"] for r in t["rows"] if r.get("turnover200bCount", 0) > 0]
        print(f"      {t['badge']} {t['title']}: {t['count']}종목"
              + (f" · ★2,000억↑ {', '.join(stars)}" if stars else ""))
        for r in t["rows"][:8]:
            star = "★" if r.get("turnover200bCount", 0) > 0 else " "
            sig = r.get("signalTime") or r.get("signalDate") or ""
            print(f"         {star} {r['name']}({r['code']}) {r['close']:,}원 {r['changePct']:+.2f}% "
                  f"[{r['cloud']}] 2천억×{r['turnover200bCount']} {sig} "
                  f"외인 {r['foreignPosDays']}/5 {r['foreignSum5d']:+,} · 기관 {r['organPosDays']}/5 {r['organSum5d']:+,}")
    print(f"      {latest_path}")
    print(f"      {hist_path}")
    print(f"      {index_path}")
    for s in stocks[:10]:
        mark = "🎯" if s.get("early_entry") else ("🔥" if s["isTop"] else "  ")
        cloud = (s.get("cloud") or {}).get("status", "-")
        print(f"   {mark} {s['name']}({s['code']}) {s['close']:,}원 {s['changeRate']:+.2f}% "
              f"[{cloud}] {' | '.join(s['badges'])}")
        if s.get("early_entry"):
            print(f"      ↳ {s.get('early_entry_reason', '')}")

    # 7) 텔레그램
    if not args.no_telegram:
        msg = build_telegram_message(payload)
        send_telegram(msg, dry_run=args.telegram_dry_run)

    return 0


if __name__ == "__main__":
    sys.exit(main())
