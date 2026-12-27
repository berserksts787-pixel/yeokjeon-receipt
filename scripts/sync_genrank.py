#!/usr/bin/env python3
"""
역전영수증 (Yeokjeon Receipt) v5 — GenRank.com API v2 snapshot builder.

Builds the static data the site reads (no API key ever reaches the browser):
  data/catalog.json     157 KO x JA matched shopping categories: TOP 10 of both
                        indexes (rankings + week-pinned permanent URLs), TOP 3
                        leaders, cross-signals and edition metadata resolved
                        DYNAMICALLY from the live API (/runs + /rankings meta).
  data/ko_history.json  KO same-major multi-week TOP 10 history (from
                        /categories/{key}/history?language=ko) + this week's movers.
  data/kr_brands_ja.json  Verified Korean brands in the JA TOP 10 (nationality
                        evidence curated in scripts/kr_brands_seed.json), with
                        KO-observed status recalculated against the latest KO TOP 10.
  data/fx.json          ECB reference rates via frankfurter.dev (no key needed).

The GenRank API key is read ONLY from the GENRANK_API_KEY environment variable.
It is never written to disk, never printed, and only sent in the Authorization
header of https://www.genrank.com/api/v2 requests.

Rate limits (observed 2026-12-28): 30 req/min, 1,000 req/day per key. Requests
are paced by --sleep (default 2.3s) and 429 responses back off exponentially.

Examples
--------
  # Full refresh from the live API (key stays in the environment):
  GENRANK_API_KEY=... python3 scripts/sync_genrank.py --out data --top10 all

  # Rebuild from an on-disk raw response cache (same file names as the live
  # calls, zero network calls — used to verify the builder offline):
  python3 scripts/sync_genrank.py --out data --raw-cache ../raw --no-fx

  # Reuse cached /categories responses (no GenRank API call):
  python3 scripts/sync_genrank.py --out data --reuse-categories ../raw --no-fx
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

API_BASE = "https://www.genrank.com/api/v2"
FX_URL_JPY = "https://api.frankfurter.dev/v1/latest?base=JPY&symbols=KRW,USD"
FX_URL_USD = "https://api.frankfurter.dev/v1/latest?base=USD&symbols=KRW,JPY"
USER_AGENT = "yeokjeon-receipt-sync/2.0 (static snapshot builder)"
LANG_PREFIX = {"ko": "ko-kr", "ja": "ja-jp"}
CADENCE = {"ko": "주간", "ja": "월간"}
DEFAULT_FIRST_KEY = "products-beauty-base-makeup"

GROUP_ORDER = ["뷰티", "향수", "패션", "전자", "식품·음료", "건강·생활", "키즈·반려", "기타"]

ALCOHOL_KEYS = {
    "products-food-beer",
    "products-food-wine",
    "products-food-spirits",
}
FOOD_08_EXTRA = {"products-baby-food", "products-baby-diapering", "products-baby-formula"}

# Curated notes for the 16 featured categories (hand-checked; the only hand-written
# claims on the site — every rank and brand count comes straight from the API).
FEATURED_NOTES = {
    "products-beauty-base-makeup": {
        "kind": "consumable",
        "insight": "일본 AI 1위 TIRTIR는 한국 브랜드! 한국 올리브영 세일 vs 일본 현지 세금포함가 비교 필수",
        "rule": "출국 전 개봉 시 영수증 전체 환급 취소",
    },
    "products-beauty-nails": {
        "kind": "consumable",
        "insight": "일본 AI 1위 ohora는 한국 브랜드 — 일본 현지 역수입 주의",
        "rule": "출국 전 사용 시 영수증 전체 환급 취소",
    },
    "products-beauty-toner": {
        "kind": "consumable",
        "insight": "일본 AI 4~5위(토리든·메디큐브)는 한국 브랜드, 나츄리에·무인양품은 일본 현지 구매 유리",
        "rule": "100ml 초과 시 위탁수하물 · 개봉 금지",
    },
    "products-beauty-haircare": {
        "kind": "consumable",
        "insight": "한국 AI 상위권 피노 등 일본 브랜드는 현지 드럭스토어 구매가 보통 유리",
        "rule": "대용량 오일/샴푸 위탁수하물 필수",
    },
    "products-beauty-serum": {
        "kind": "consumable",
        "insight": "멜라노CC·HAKU 등 일본 현지 주력 vs 한국 아이오페·토리든",
        "rule": "100ml 초과 시 위탁수하물 · 개봉 금지",
    },
    "products-beauty-lip": {
        "kind": "consumable",
        "insight": "립몬스터·세잔느 등 일본 드럭스토어 vs 한국 틴트",
        "rule": "출국 전 사용 시 영수증 전체 환급 취소",
    },
    "products-beauty-suncare": {
        "kind": "consumable",
        "insight": "큐렐·미논·아넷사 등 일본 현지 주력",
        "rule": "스프레이형 기내 반입 제한 · 개봉 금지",
    },
    "products-beauty-fragrance": {
        "kind": "perfume",
        "insight": "향수는 기본 $800와 별도로 100ml까지 면세 (100ml 초과 1병이면 전체 과세 주의)",
        "rule": "별도 면세 100ml(1인) · 초과 시 전체 과세",
    },
    "products-electronics-cameras": {
        "kind": "general",
        "insight": "한·일 AI 1·2위 모두 Canon EOS R50 · Nikon Z50 II 만장일치! 한국 입국 시 $800 초과면 자진신고 30% 감면",
        "rule": "기본 $800 초과 여부 필수 · 1대 합산 불가",
    },
    "products-fashion-bags": {
        "kind": "general",
        "insight": "한·일 AI 상위권 셀린느·루이 비통 일치! 1개 가격 $800 초과 시 자진신고 필수",
        "rule": "동반가족 합산 불가 · $800 초과 시 과세",
    },
    "products-food-snacks": {
        "kind": "consumable",
        "insight": "식품은 10%가 아니라 8% 환급! 햄·소시지 등 육가공 포함 과자 반입 불가",
        "rule": "소비세 8% 환급 · 육류 성분 반입 절대 금지",
    },
    "products-food-coffee": {
        "kind": "consumable",
        "insight": "인스턴트·드립백은 일본 현지 8% 환급, 개봉 시 영수증 전체 취소",
        "rule": "소비세 8% 환급 · 출국 전 개봉 금지",
    },
    "products-health-vitamins": {
        "kind": "consumable",
        "insight": "의약품 성분 포함 시 반입 제한 가능 — 구매 전 식약처 성분 확인",
        "rule": "건기식 자가사용 통상 6병 이내 · 성분 확인",
    },
    "products-baby-dolls": {
        "kind": "general",
        "insight": "한국 산리오·젤리캣·팝마트 vs 일본 코토부야·굿스마일·타미야",
        "rule": "동일 매장 세전 ¥5,000 이상 리펀드 대상",
    },
    "products-baby-educational-toys": {
        "kind": "general",
        "insight": "맥포머스(한국) = マグフォーマー(일본) 동일 브랜드 교차 추천",
        "rule": "부피 큰 박스 위탁수하물 크기 주의",
    },
    "products-baby-diapering": {
        "kind": "consumable",
        "insight": "팸퍼스(한국) = パンパース(일본) 교차 추천",
        "rule": "출국 전 개봉 시 환급 취소 · 부피 큼",
    },
}
FEATURED_ORDER = [
    "products-beauty-base-makeup",
    "products-beauty-nails",
    "products-beauty-toner",
    "products-beauty-haircare",
    "products-beauty-serum",
    "products-beauty-lip",
    "products-beauty-suncare",
    "products-beauty-fragrance",
    "products-electronics-cameras",
    "products-fashion-bags",
    "products-food-snacks",
    "products-food-coffee",
    "products-health-vitamins",
    "products-baby-dolls",
    "products-baby-educational-toys",
    "products-baby-diapering",
]

# Conservative brand-name dictionaries used ONLY to flag visible cross-index
# signals in TOP 3 names (keyword lists, not a nationality judgement).
KR_BRAND_KEYWORDS = [
    "tirtir", "ohora", "torriden", "medicube", "cosrx", "laneige", "innisfree",
    "etude", "missha", "ahc", "dr.jart", "abib", "anua", "numbuzin", "rom&nd",
    "romand", "peripera", "3ce", "dasique", "clio", "kahi", "sulwhasoo",
    "hera", "iope", "aestura", "round lab", "skin1004", "some by mi",
    "isntree", "beauty of joseon", "parnell", "wishtrend", "belif", "banila",
    "토리든", "메디큐브", "티르티르", "오호라", "라운드랩", "아누아", "구달",
    "넘버즈인", "메이크프렘", "에스트라", "아이소이", "닥터지", "달바",
    "메디힐", "마녀공장", "비플레인", "스킨푸드", "더페이스샵", "홀리카",
    "네이처리퍼블릭", "에뛰드", "미샤", "프리메라", "설화수", "헤라",
    "라네즈", "닥터자르트", "아비브", "조선미녀", "코스알엑스", "이니스프리",
]
JP_BRAND_KEYWORDS = [
    "시세이도", "하쿠", "캐논", "니콘", "소니", "파나소닉", "루믹스",
    "유니클로", "니토리", "카오", "고바야시", "산토리", "아사히", "기린",
    "메이지", "모리나가", "칼비", "카메다", "요넥스", "브라더", "세이코",
    "카시오", "시티즌", "후지필름", "리코", "다이슨", "발뮤다", "이리야",
    "시로", "세잔느", "캔메이크", "케이트", "엑셀", "원정요", "데쟈뷰",
    "시엘로", "사나", "나츄리에", "무인양품", "루루룬", "다이소", "세리아",
    "스즈란", "유니참", "피죤", "베타", "와카도", "미키하우스", "패밀리어",
    "산텐", "로토", "코와", "다케다", "다이쇼", "오츠카", "사토", "히사미츠",
    "니치반", "어스", "후마킬라", "킨초", "미쓰비시", "히타치", "도시바",
    "샤프", "다이킨", "조지루시", "타이거", "서모스", "린나이", "노리츠",
    "릭실", "토토", "이나스", "시마노", "다이와", "고센", "미즈노", "아식스",
    "오니츠카", "데상트", "몽벨", "스노우피크", "캡틴스택", "소토", "콜맨",
    "스탠리", "야마하", "혼다", "브리지스톤", "무라타", "리코", "유니버설",
]
KR_BRAND_LATIN = {"tirtir", "ohora", "torriden", "medicube", "innisfree", "cosrx"}
JP_BRAND_LATIN = {"canon", "nikon", "sony", "dyson", "yonex", "shimano",
                  "yamaha", "honda", "uniqlo", "seiko", "casio", "citizen",
                  "fujifilm", "ricoh", "brother", "nitori", "daiwa"}

STOP_TOKENS = {
    "the", "and", "for", "pro", "plus", "max", "mini", "air", "set", "new",
    "pack", "white", "black", "series", "gen", "edition", "size", "premium",
    "ex", "sp", "na", "uv", "ii", "iii", "iv", "ring", "switch", "extreme",
    "deco", "apple", "mx", "neo", "dji", "pcx", "ezone", "100", "200", "300",
    "500", "45w", "20w", "65w", "wifi", "usb", "type", "color", "soft",
}


# ---------------------------------------------------------------------------
# helpers
# ---------------------------------------------------------------------------
def iso_week_code(week_start: str) -> str:
    """GenRank permanent-address week code: ISO week of the Monday inside the
    Sunday-start week (e.g. 2026-12-27 -> 2026-53, 2026-11-29 -> 2026-49)."""
    d = date.fromisoformat(week_start) + timedelta(days=1)
    y, w, _ = d.isocalendar()
    return f"{y}-{w:02d}"


def week_url(lang: str, week_start: str, key: str) -> str:
    return f"https://www.genrank.com/{LANG_PREFIX[lang]}/w/{iso_week_code(week_start)}/c/{key}"


def entity_url(lang: str, slug: str | None) -> str | None:
    slug = (slug or "").strip()
    if not slug or not re.fullmatch(r"[\w\-]+", slug, re.UNICODE):
        return None
    return f"https://www.genrank.com/{LANG_PREFIX[lang]}/e/{urllib.parse.quote(slug, safe='')}"


def group_of(key: str) -> str:
    if key == "products-beauty-fragrance":
        return "향수"
    if key.startswith("products-beauty"):
        return "뷰티"
    if key.startswith("products-fashion"):
        return "패션"
    if key.startswith("products-electronics"):
        return "전자"
    if key.startswith("products-food"):
        return "식품·음료"
    if key.startswith(("products-health", "products-home", "products-sports")):
        return "건강·생활"
    if key.startswith(("products-baby", "products-pets")):
        return "키즈·반려"
    return "기타"


def tax_rate_of(key: str) -> float:
    if key.startswith("products-food") and key not in ALCOHOL_KEYS:
        return 0.08
    if key in FOOD_08_EXTRA:
        return 0.08
    return 0.10


def kind_of(key: str) -> str:
    if key == "products-beauty-fragrance":
        return "perfume"
    if key in ALCOHOL_KEYS:
        return "alcohol"
    if key.startswith(("products-beauty", "products-health", "products-food")):
        return "consumable"
    if key in ("products-baby-feeding", "products-baby-formula", "products-baby-food",
               "products-baby-diapering", "products-baby-care"):
        return "consumable"
    return "general"


def default_rule(key: str, kind: str, tax_rate: float) -> str:
    if kind == "perfume":
        return "향수 별도 면세 100ml(1인) — 초과 시 해당 품목 과세"
    if kind == "alcohol":
        return "주류 별도 면세 2L·$400(1인) — 초과 시 과세"
    if key.startswith("products-vehicles"):
        return "차량·이륜차는 별도 통관 절차 확인 · 기본 $800 면세 별도 검토"
    if kind == "consumable" and tax_rate == 0.08:
        return "식품·음료 소비세 8% 환급 · 출국 전 개봉 시 영수증 전체 취소"
    if kind == "consumable":
        return "출국 전 개봉·사용 시 해당 영수증 전체 환급 취소 (2026-11-01 개정)"
    return "동일 매장·같은 날 세전 ¥5,000 이상 · 출국 시 공항 세관 확인 후 환급"


def _norm(s: str) -> str:
    s = unicodedata.normalize("NFKD", s or "")
    s = "".join(ch for ch in s if not unicodedata.combining(ch))
    s = unicodedata.normalize("NFKC", s).lower()
    return s


def token_set(name: str) -> set:
    s = _norm(name)
    s = re.sub(r"[^a-z0-9]+", " ", s)
    out = set()
    for t in s.split():
        if len(t) < 3 or t.isdigit():
            continue
        if re.fullmatch(r"\d+[a-z]+", t):
            continue
        if t in STOP_TOKENS:
            continue
        out.add(t)
    return out


def common_tokens(ko_name: str, ja_name: str) -> set:
    return token_set(ko_name) & token_set(ja_name)


def brand_hits(names, keywords, latin):
    hits = []
    for n in names:
        low = _norm(n)
        for kw in keywords:
            if kw.isascii():
                if re.search(r"(?<![a-z0-9])" + re.escape(kw) + r"(?![a-z0-9])", low):
                    hits.append({"brand": kw.upper() if kw in latin else kw, "leader": n})
                    break
            elif kw in low:
                hits.append({"brand": kw, "leader": n})
                break
    return hits


def http_get_json(url: str, headers: dict | None = None, timeout: int = 30):
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "application/json", **(headers or {})})
    with urllib.request.urlopen(req, timeout=timeout) as res:
        return json.loads(res.read().decode("utf-8"))


def fetch_fx(out_dir: Path, reuse: bool) -> dict:
    if reuse and (out_dir / "fx.json").exists():
        return json.loads((out_dir / "fx.json").read_text(encoding="utf-8"))
    jpy = http_get_json(FX_URL_JPY)
    usd = http_get_json(FX_URL_USD)
    jpy_to_krw = float(jpy["rates"]["KRW"])
    usd_to_krw = float(usd["rates"]["KRW"])
    usd_to_jpy = float(usd["rates"]["JPY"])
    fx = {
        "base": "JPY",
        "jpy_to_krw": round(jpy_to_krw, 4),
        "jpy_to_usd": round(float(jpy["rates"]["USD"]), 6),
        "usd_to_krw": round(usd_to_krw, 2),
        "usd_to_jpy": round(usd_to_jpy, 2),
        "date": jpy.get("date"),
        "source": "ECB reference rates via frankfurter.dev",
        "source_url": "https://api.frankfurter.dev/v1/latest?base=JPY&symbols=KRW,USD",
        "fetched_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
    }
    (out_dir / "fx.json").write_text(json.dumps(fx, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return fx


class Api:
    """Paced GenRank API client with optional on-disk raw response cache."""

    def __init__(self, key: str, sleep_s: float, cache_dir: Path | None = None):
        self.key = key
        self.sleep_s = sleep_s
        self.cache_dir = cache_dir
        self.calls = 0
        self.cache_hits = 0
        self.rate_limited = 0
        self.last = 0.0
        self.stopped = False
        self.last_headers: dict = {}

    def _read_cache(self, tag: str):
        if not self.cache_dir or not tag:
            return None
        p = self.cache_dir / f"{tag}.json"
        if not p.exists():
            return None
        try:
            d = json.loads(p.read_text(encoding="utf-8"))
        except Exception:
            return None
        if isinstance(d, dict) and "error" in d and d.get("code") != "WEEK_NOT_MEASURED":
            return None
        self.cache_hits += 1
        return d

    def get(self, path: str, params: dict, tag: str | None = None):
        """GET path?params. Returns (data, http_status). On persistent 429 stops
        all further calls. 404 WEEK_NOT_MEASURED is returned, not fatal."""
        cached = self._read_cache(tag or "")
        if cached is not None:
            if isinstance(cached, dict) and "error" in cached:
                return cached, (404 if cached.get("code") == "WEEK_NOT_MEASURED" else 500)
            return cached, 200
        if self.stopped:
            return None, 0
        if not self.key:
            print("GENRANK_API_KEY is not set (needed unless --raw-cache / --reuse-categories is given)", file=sys.stderr)
            return None, 0
        qs = urllib.parse.urlencode(params)
        url = f"{API_BASE}{path}?{qs}"
        req = urllib.request.Request(url, headers={
            "Authorization": f"Bearer {self.key}",
            "User-Agent": USER_AGENT,
            "Accept": "application/json",
        })
        attempt = 0
        while True:
            attempt += 1
            wait = self.sleep_s - (time.monotonic() - self.last)
            if self.last and wait > 0:
                time.sleep(wait)
            self.last = time.monotonic()
            self.calls += 1
            try:
                with urllib.request.urlopen(req, timeout=45) as res:
                    body = res.read().decode("utf-8")
                    self.last_headers = {k: v for k, v in res.headers.items() if k.lower().startswith("x-ratelimit")}
                    d = json.loads(body)
                    if self.cache_dir and tag:
                        (self.cache_dir / f"{tag}.json").write_text(body, encoding="utf-8")
                    return d, res.status
            except urllib.error.HTTPError as e:
                body = e.read().decode("utf-8", "replace")
                self.last_headers = {k: v for k, v in e.headers.items() if k.lower().startswith("x-ratelimit")}
                if e.code == 429:
                    self.rate_limited += 1
                    if attempt <= 4:
                        ra = 30 * attempt
                        try:
                            ra = max(ra, int(float(e.headers.get("Retry-After", 0))))
                        except Exception:
                            pass
                        print(f"  HTTP 429 on {path} — backoff {ra}s (attempt {attempt})", file=sys.stderr)
                        time.sleep(ra)
                        continue
                    print(f"  HTTP 429 on {path} — stopping API calls", file=sys.stderr)
                    self.stopped = True
                    return None, 429
                try:
                    d = json.loads(body)
                except Exception:
                    d = {"error": body[:300], "code": f"HTTP_{e.code}"}
                if e.code != 404:
                    print(f"  HTTP {e.code} on {path}", file=sys.stderr)
                return d, e.code
            except Exception as e:
                print(f"  error on {path}: {type(e).__name__}", file=sys.stderr)
                if attempt <= 3:
                    time.sleep(3 * attempt)
                    continue
                return None, 0


# ---------------------------------------------------------------------------
# edition resolution (no hardcoded week / version)
# ---------------------------------------------------------------------------
def resolve_edition(api: Api, lang: str, first_rank_resp: dict, runs_resp: dict):
    """Resolve the serving (latest kept) edition from the /rankings meta and
    compare it against the latest completed run in /runs."""
    meta = (first_rank_resp or {}).get("meta") or {}
    ws = (first_rank_resp or {}).get("week_start") or meta.get("week_start")
    ver = (first_rank_resp or {}).get("methodology_version") or meta.get("methodology_version")
    prev = (first_rank_resp or {}).get("previous_week")
    if not ws or not ver:
        raise SystemExit(f"could not resolve serving edition for language={lang}")
    runs = (runs_resp or {}).get("runs") or []
    completed = [r for r in runs if r.get("status") == "completed" and r.get("week_start")]
    completed.sort(key=lambda r: r["week_start"], reverse=True)
    latest_run = completed[0] if completed else (runs[0] if runs else None)
    ed = {
        "week_start": ws,
        "methodology_version": ver,
        "cadence": CADENCE[lang],
        "week_code": iso_week_code(ws),
        "previous_week": prev,
        "previous_week_code": iso_week_code(prev) if prev else None,
    }
    if latest_run:
        served = latest_run.get("week_start") == ws
        ed["latest_run"] = {
            "week_start": latest_run.get("week_start"),
            "status": latest_run.get("status"),
            "questions_total": latest_run.get("questions_total"),
            "questions_completed": latest_run.get("questions_completed"),
            "served_as_edition": served,
        }
        if not served:
            probe, code = api.get(
                f"/categories/{DEFAULT_FIRST_KEY}/rankings",
                {"language": lang, "week": latest_run.get("week_start"), "limit": 10},
                tag=f"{lang}_{str(latest_run.get('week_start'))[5:7]}{str(latest_run.get('week_start'))[8:10]}_base",
            )
            ed["latest_run"]["week_probe_http"] = code
            ed["latest_run"]["week_probe_code"] = (probe or {}).get("code") if isinstance(probe, dict) else None
            ed["latest_run"]["note"] = (
                "최신 completed run이 있으나 아직 에디션으로 서빙되지 않음"
                + (f" ({code} {ed['latest_run']['week_probe_code']})" if code else "")
                + " — 서빙 중인 최신 kept 회차를 유지"
            )
    return ed


def make_ranking(r: dict) -> dict:
    return {
        "rank": r.get("rank"),
        "name": r.get("name"),
        "slug": r.get("slug"),
        "score": round(float(r.get("score") or 0), 1),
        "previous_rank": r.get("previous_rank"),
    }


def make_top3(rankings: list) -> list:
    out = []
    for x in rankings[:3]:
        out.append({"rank": x["rank"], "name": x["name"], "slug": x["slug"], "score": x["score"]})
    return out


# ---------------------------------------------------------------------------
# KO multi-week history (same major version only)
# ---------------------------------------------------------------------------
def build_ko_history(hist_by_key: dict, keys: list, names: dict, ko_edition: dict):
    major = str(ko_edition["methodology_version"]).split(".")[0]
    weeks_set = {}
    excluded_set = {}
    for k in keys:
        h = hist_by_key.get(k) or {}
        for w in h.get("weeks") or []:
            wv = str(w.get("methodology_version") or "")
            rec = {"week_start": w["week_start"], "methodology_version": wv,
                   "week_code": iso_week_code(w["week_start"])}
            if wv.split(".")[0] == major:
                weeks_set[w["week_start"]] = rec
            else:
                excluded_set[w["week_start"]] = rec
    weeks = sorted(weeks_set.values(), key=lambda x: x["week_start"])
    excluded = sorted(excluded_set.values(), key=lambda x: x["week_start"])
    w_ws = [w["week_start"] for w in weeks]

    cats = {}
    new_entries, exits, risers, fallers = [], [], [], []
    for k in keys:
        h = hist_by_key.get(k) or {}
        pts = [p for p in (h.get("points") or []) if p.get("week_start") in w_ws]
        ent_meta = {e["id"]: e for e in (h.get("entities") or [])}
        ranks = {}
        for p in pts:
            ranks.setdefault(p["entity_id"], {})[p["week_start"]] = (p.get("rank"), p.get("score"))
        keep = []
        for eid, rmap in ranks.items():
            if any(rmap.get(w, (None, None))[0] is not None and rmap[w][0] <= 10 for w in w_ws):
                keep.append(eid)
        # sort: best latest rank, then best rank overall, then name
        def sort_e(eid):
            rmap = ranks[eid]
            last = rmap.get(w_ws[-1], (9999, 0))[0] if w_ws else 9999
            best = min(v[0] for v in rmap.values() if v[0] is not None)
            nm = (ent_meta.get(eid) or {}).get("name") or ""
            return (last, best, nm)
        keep.sort(key=sort_e)
        ents = []
        idx_of = {}
        for i, eid in enumerate(keep):
            em = ent_meta.get(eid) or {}
            rmap = ranks[eid]
            ents.append({
                "n": em.get("name") or "",
                "s": em.get("slug") or "",
                "r": [rmap.get(w, (None, None))[0] for w in w_ws],
                "sc": [round(float(rmap[w][1]), 1) if rmap.get(w, (None, None))[1] is not None else None for w in w_ws],
            })
            idx_of[eid] = i
        cats[k] = {"name_ko": names.get(k, {}).get("ko", k), "name_ja": names.get(k, {}).get("ja", ""), "e": ents}

        # movers: previous included week -> latest included week
        if len(w_ws) >= 2:
            pw, nw = w_ws[-2], w_ws[-1]
            for i, e in enumerate(ents):
                pr = e["r"][w_ws.index(pw)]
                nr = e["r"][w_ws.index(nw)]
                sc = e["sc"][w_ws.index(nw)]
                item = {
                    "key": k, "category": names.get(k, {}).get("ko", k), "name": e["n"], "slug": e["s"],
                    "prev_rank": pr, "rank": nr, "score": sc,
                }
                if nr is not None and nr <= 10 and (pr is None or pr > 10):
                    item["delta"] = None if pr is None else pr - nr
                    item["type"] = "new" if pr is not None else "new_unknown"
                    new_entries.append(item)
                elif pr is not None and pr <= 10 and (nr is None or nr > 10):
                    item["delta"] = None if nr is None else pr - nr
                    item["type"] = "exit"
                    exits.append(item)
                elif pr is not None and nr is not None and nr <= 10 and pr <= 10:
                    if nr < pr:
                        item["delta"] = pr - nr
                        item["type"] = "up"
                        risers.append(item)
                    elif nr > pr:
                        item["delta"] = pr - nr
                        item["type"] = "down"
                        fallers.append(item)
                    elif i >= 0:
                        item["delta"] = 0
                        item["type"] = "same"
                        # not listed as mover

    def clean(it):
        d = dict(it)
        if d.get("delta") is None:
            d.pop("delta", None)
        return d

    risers.sort(key=lambda x: (-x["delta"], x["key"], x["rank"]))
    fallers.sort(key=lambda x: (x["delta"], x["key"], x["rank"]))  # delta is negative
    new_entries.sort(key=lambda x: (x["rank"], -(x["delta"] or 0), x["key"]))
    exits.sort(key=lambda x: (x["prev_rank"], x["key"]))

    summary = {
        "prev_week": w_ws[-2] if len(w_ws) >= 2 else None,
        "now_week": w_ws[-1] if w_ws else None,
        "prev_week_code": weeks[-2]["week_code"] if len(weeks) >= 2 else None,
        "now_week_code": weeks[-1]["week_code"] if weeks else None,
        "prev_version": weeks[-2]["methodology_version"] if len(weeks) >= 2 else None,
        "now_version": weeks[-1]["methodology_version"] if weeks else None,
        "new_entries_count": len(new_entries),
        "exits_count": len(exits),
        "new_entry_categories": len({x["key"] for x in new_entries}),
        "exit_categories": len({x["key"] for x in exits}),
        "risers": [clean(x) for x in risers[:20]],
        "fallers": [clean(x) for x in fallers[:20]],
        "new_entries": [clean(x) for x in new_entries[:20]],
        "exits": [clean(x) for x in exits[:20]],
    }

    hist = {
        "meta": {
            "source": "GenRank.com API v2 /categories/{key}/history?language=ko&weeks=8&top=10",
            "source_url": "https://www.genrank.com",
            "language": "ko",
            "edition_major": major,
            "weeks": weeks,
            "url_template": "https://www.genrank.com/ko-kr/w/{week_code}/c/{key}",
            "excluded_editions": [
                dict(w, reason=f"major {w['methodology_version'].split('.')[0]}.x — {major}.x와 비교 불가")
                for w in excluded
            ],
            "categories": len(cats),
            "summary": summary,
            "method": "같은 major 버전(" + major + ".x) 회차만 비교. 순위는 history points의 rank 그대로이며, TOP10 밖 순위(11위 이하)도 확인 가능한 항목은 실제 순위를 표기.",
            "caveat": "한국 주간 인덱스(v" + str(ko_edition["methodology_version"]) + ") 내부 비교이며 일본 인덱스와는 비교하지 않습니다. TOP10 밖은 추천하지 않거나 품질이 낮다는 뜻이 아닙니다.",
            "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        },
        "categories": cats,
    }
    return hist


# ---------------------------------------------------------------------------
# KR brands in JA TOP10 spotlight (seed + fresh KO observation check)
# ---------------------------------------------------------------------------
def match_terms_in(name: str, terms: list) -> bool:
    low = _norm(name)
    for t in terms:
        t2 = _norm(t)
        if t2.isascii():
            if re.search(r"(?<![a-z0-9])" + re.escape(t2) + r"(?![a-z0-9])", low):
                return True
        elif t2 in low:
            return True
    return False


def ko_match_level(ja_name: str, ko_name: str, terms: list) -> str:
    """v5.1: KO 관측이 '같은 제품(SKU)'인지 '브랜드 매칭'인지 보수적으로 판정한다.
    브랜드 표기(terms)를 뺀 뒤 영문·숫자 모델 토큰(2자 이상 & 숫자 포함 또는 4자 이상)이
    양쪽에 공통으로 남을 때만 exact, 그 외에는 brand(브랜드 표기만 일치)로 본다."""
    def toks(name: str) -> set:
        low = _norm(name)
        for t in terms or []:
            t2 = _norm(t)
            if t2:
                low = low.replace(t2, " ")
        out = set()
        for tk in re.findall(r"[a-z0-9]+", low):
            if len(tk) >= 2 and (any(ch.isdigit() for ch in tk) or len(tk) >= 4):
                if tk not in STOP_TOKENS:
                    out.add(tk)
        return out
    common = toks(ja_name) & toks(ko_name)
    return "exact" if common else "brand"


def build_kr_brands_ja(seed: dict, catalog: dict, hist: dict | None):
    cats = {c["key"]: c for c in catalog.get("categories") or []}
    meta = catalog.get("meta") or {}
    ed_ko = (meta.get("editions") or {}).get("ko") or {}
    ed_ja = (meta.get("editions") or {}).get("ja") or {}
    brand_map = {b["brand"]: b for b in seed.get("brands") or []}
    weeks = ((hist or {}).get("meta") or {}).get("weeks") or []
    prev_i = None
    if len(weeks) >= 2:
        prev_i = len(weeks) - 2  # index of previous v-major week (before latest)
    hist_cats = (hist or {}).get("categories") or {}

    rows = []
    missing = []
    for r in seed.get("rows") or []:
        k = r["category_key"]
        cat = cats.get(k)
        if not cat:
            missing.append({"category_key": k, "brand": r["brand"], "reason": "category missing"})
            continue
        ja_rankings = (((cat.get("top10") or {}).get("ja") or {}).get("rankings") or [])
        ja_hit = next((x for x in ja_rankings if x.get("name") == r["ja_name"]), None)
        if not ja_hit:
            missing.append({"category_key": k, "brand": r["brand"], "ja_name": r["ja_name"], "reason": "ja_name not in JA TOP10"})
            continue
        ko_rankings = (((cat.get("top10") or {}).get("ko") or {}).get("rankings") or [])
        b = brand_map.get(r["brand"]) or {}
        terms = b.get("match_terms") or [r["brand"]]
        ko_matches = [x for x in ko_rankings if match_terms_in(x.get("name", ""), terms)]
        ko_best = min(ko_matches, key=lambda x: x["rank"]) if ko_matches else None
        ko_prev_rank = None
        if prev_i is not None:
            hc = hist_cats.get(k) or {}
            for e in hc.get("e") or []:
                if e["n"] == (ko_best["name"] if ko_best else None) or match_terms_in(e.get("n", ""), terms):
                    rv = (e.get("r") or [None] * (prev_i + 1))[prev_i]
                    if rv is not None and (ko_prev_rank is None or rv < ko_prev_rank):
                        ko_prev_rank = rv
        ja_rank = int(ja_hit["rank"])
        row = {
            "id": f"{k}|{r['brand']}|{ja_rank}",
            "category_key": k,
            "category_name_ko": cat.get("name_ko"),
            "category_name_ja": cat.get("name_ja"),
            "brand": r["brand"],
            "brand_ko": b.get("brand_ko") or "",
            "parent": b.get("parent") or "",
            "nationality": b.get("nationality") or "",
            "evidence_url": b.get("evidence_url") or "",
            "brand_note": b.get("note") or "",
            "ja_rank": ja_rank,
            "ja_score": ja_hit.get("score"),
            "ja_name": ja_hit.get("name"),
            "ja_slug": ja_hit.get("slug"),
            "ja_week_start": ed_ja.get("week_start"),
            "ja_week_code": ed_ja.get("week_code"),
            "ja_category_url": week_url("ja", ed_ja["week_start"], k),
            "ja_entity_url": entity_url("ja", ja_hit.get("slug")),
            "ko_week_start": ed_ko.get("week_start"),
            "ko_week_code": ed_ko.get("week_code"),
            "ko_category_url": week_url("ko", ed_ko["week_start"], k),
            "ko_v73_rank": ko_best["rank"] if ko_best else None,
            "ko_v73_name": ko_best["name"] if ko_best else None,
            "ko_v73_score": ko_best["score"] if ko_best else None,
            "ko_ranks": [x["rank"] for x in ko_matches],
            "ko_entity_url": entity_url("ko", ko_best.get("slug")) if ko_best else None,
            "ko_prev_week_rank": ko_prev_rank,
            "ko_status": "observed" if ko_best is not None else ("unobserved" if len(ko_rankings) >= 10 else "unavailable"),
            "ko_unobserved": ko_best is None and len(ko_rankings) >= 10,
            "ko_match_level": (ko_match_level(ja_hit.get("name", ""), ko_best.get("name", ""), terms) if ko_best else None),
            "ja_top1": ja_rank == 1,
            "ja_top3": ja_rank <= 3,
            "note": r.get("note") or "",
        }
        row["strict"] = bool(row["ja_top3"] or row["ko_unobserved"])
        rows.append(row)

    rows.sort(key=lambda x: (0 if x["ko_unobserved"] else 1, 0 if x["ja_top1"] else 1, x["ja_rank"], x["category_key"], x["brand"]))

    def counts(rows_sub):
        return {
            "rows": len(rows_sub),
            "categories": len({x["category_key"] for x in rows_sub}),
            "brands": len({x["brand"] for x in rows_sub}),
        }

    unobs = [x for x in rows if x["ko_unobserved"]]
    top1 = [x for x in rows if x["ja_top1"]]
    top3 = [x for x in rows if x["ja_top3"]]
    strict = [x for x in rows if x["strict"]]
    allc = counts(rows)
    unavailable = [x for x in rows if x.get("ko_status") == "unavailable"]
    counts_out = {
        **allc,
        "ja_top1_rows": len(top1),
        "ja_top1_categories": len({x["category_key"] for x in top1}),
        "ja_top1_brands": len({x["brand"] for x in top1}),
        "ja_top3": counts(top3),
        "ko_unobserved": counts(unobs),
        "ko_unavailable": counts(unavailable),
        "strict": counts(strict),
        "ko_observed": counts([x for x in rows if not x["ko_unobserved"]]),
    }

    brands_out = []
    for b in seed.get("brands") or []:
        br = [x for x in rows if x["brand"] == b["brand"]]
        if not br:
            continue
        brands_out.append({
            "brand": b["brand"],
            "brand_ko": b.get("brand_ko") or "",
            "parent": b.get("parent") or "",
            "nationality": b.get("nationality") or "",
            "evidence_url": b.get("evidence_url") or "",
            "note": b.get("note") or "",
            "rows": len(br),
            "categories": len({x["category_key"] for x in br}),
            "best_ja_rank": min(x["ja_rank"] for x in br),
            "ja_top1_rows": sum(1 for x in br if x["ja_top1"]),
            "ko_unobserved_rows": sum(1 for x in br if x["ko_unobserved"]),
        })
    brands_out.sort(key=lambda x: (x["best_ja_rank"], -x["ko_unobserved_rows"], x["brand"]))

    return {
        "meta": {
            "title": (seed.get("meta") or {}).get("title") or "일본 AI(JA TOP10)가 고른 한국 브랜드",
            "verified_on": (seed.get("meta") or {}).get("verified_on"),
            "verified_method": (seed.get("meta") or {}).get("verified_method"),
            "caveat": (seed.get("meta") or {}).get("caveat"),
            "ja_edition": {
                "week_start": ed_ja.get("week_start"), "methodology_version": ed_ja.get("methodology_version"),
                "cadence": ed_ja.get("cadence"), "week_code": ed_ja.get("week_code"),
            },
            "ko_edition": {
                "week_start": ed_ko.get("week_start"), "methodology_version": ed_ko.get("methodology_version"),
                "cadence": ed_ko.get("cadence"), "week_code": ed_ko.get("week_code"),
            },
            "counts": counts_out,
            "missing_seed_rows": missing,
            "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        },
        "brands": brands_out,
        "rows": rows,
        "excluded_lookalikes": seed.get("excluded_lookalikes") or [],
    }


# ---------------------------------------------------------------------------
# main
# ---------------------------------------------------------------------------
def main() -> int:
    root = Path(__file__).resolve().parent.parent
    ap = argparse.ArgumentParser(description="Build the 역전영수증 v5 static data snapshot from GenRank API v2.")
    ap.add_argument("--out", default=str(root / "data"), help="output directory (default: data)")
    ap.add_argument("--raw-cache", metavar="DIR", default=None,
                    help="read/write raw API responses in DIR (reuses cached files, zero re-fetch)")
    ap.add_argument("--reuse-categories", metavar="DIR", default=None,
                    help="read categories_ko.json / categories_ja.json from DIR (legacy cache helper)")
    ap.add_argument("--top10", default="all", metavar="KEYS",
                    help="'all' (default: refresh TOP 10 for every category) or comma-separated keys")
    ap.add_argument("--sleep", type=float, default=2.3, help="seconds between GenRank API calls (default 2.3)")
    ap.add_argument("--no-fx", action="store_true", help="skip the FX fetch and reuse existing fx.json")
    ap.add_argument("--seed", default=str(root / "scripts" / "kr_brands_seed.json"), help="curated KR-brand seed JSON")
    args = ap.parse_args()

    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)
    cache_dir = Path(args.raw_cache) if args.raw_cache else None
    if cache_dir:
        cache_dir.mkdir(parents=True, exist_ok=True)

    prev_catalog = {}
    if (out_dir / "catalog.json").exists():
        try:
            prev_catalog = json.loads((out_dir / "catalog.json").read_text(encoding="utf-8"))
        except Exception:
            prev_catalog = {}
    prev_by_key = {c["key"]: c for c in prev_catalog.get("categories", [])}
    prev_order = [c["key"] for c in prev_catalog.get("categories", [])]

    fx = None
    if not args.no_fx:
        fx = fetch_fx(out_dir, reuse=False)
    elif (out_dir / "fx.json").exists():
        fx = json.loads((out_dir / "fx.json").read_text(encoding="utf-8"))

    key = os.environ.get("GENRANK_API_KEY", "")
    api = Api(key, args.sleep, cache_dir=cache_dir)

    # 1) categories
    if args.reuse_categories:
        d = Path(args.reuse_categories)
        ko = json.loads((d / "categories_ko.json").read_text(encoding="utf-8"))
        ja = json.loads((d / "categories_ja.json").read_text(encoding="utf-8"))
    else:
        ko, _ = api.get("/categories", {"language": "ko", "limit": 1000}, tag="cats_ko")
        ja, _ = api.get("/categories", {"language": "ja", "limit": 1000}, tag="cats_ja")
    if not ko or not ja:
        print("Could not fetch /categories for both languages", file=sys.stderr)
        return 1
    ko_by = {c["key"]: c for c in ko.get("categories", [])}
    ja_by = {c["key"]: c for c in ja.get("categories", [])}
    live_keys = [k for k in ko_by if k.startswith("products-") and k in ja_by
                 and (ko_by[k].get("brands") or 0) > 0 and (ja_by[k].get("brands") or 0) > 0]
    if len(live_keys) < 100 and prev_order:
        live_keys = list(prev_order)
    # stable scope + ordering: keep the previous catalog's category scope (157)
    # and order; brand-new live categories are recorded but not auto-added here.
    live_set = set(live_keys)
    if prev_order:
        keys = [k for k in prev_order if k in live_set]
    else:
        keys = sorted(live_set)
    if DEFAULT_FIRST_KEY not in keys:
        keys.insert(0, DEFAULT_FIRST_KEY)
    key_set = set(keys)
    print(f"categories: {len(keys)} matched shopping categories", file=sys.stderr)

    # 2) /runs for dynamic edition check
    runs_ko, _ = api.get("/runs", {"language": "ko", "weeks": 26}, tag="runs_ko")
    runs_ja, _ = api.get("/runs", {"language": "ja", "weeks": 26}, tag="runs_ja")

    # 3) rankings for both languages
    top10_arg = (args.top10 or "all").strip()
    wanted = None if top10_arg == "all" else {x.strip() for x in top10_arg.split(",") if x.strip()}
    rank_resp = {"ko": {}, "ja": {}}
    for k in keys:
        for lang in ("ko", "ja"):
            if wanted is not None and k not in wanted and k != DEFAULT_FIRST_KEY:
                continue
            r, code = api.get(f"/categories/{k}/rankings", {"language": lang, "limit": 10}, tag=f"rank_{lang}__{k}")
            if r and r.get("rankings"):
                rank_resp[lang][k] = r
            else:
                print(f"  ! rankings missing for {lang}:{k} (HTTP {code})", file=sys.stderr)
            if api.stopped:
                break
        if api.stopped:
            break

    first_ko = rank_resp["ko"].get(DEFAULT_FIRST_KEY)
    first_ja = rank_resp["ja"].get(DEFAULT_FIRST_KEY)
    if not first_ko or not first_ja:
        print("Could not fetch the first-key rankings for edition resolution", file=sys.stderr)
        return 1
    editions = {
        "ko": resolve_edition(api, "ko", first_ko, runs_ko),
        "ja": resolve_edition(api, "ja", first_ja, runs_ja),
    }
    print(f"editions: ko {editions['ko']['week_start']} v{editions['ko']['methodology_version']} "
          f"(w/{editions['ko']['week_code']}) | ja {editions['ja']['week_start']} v{editions['ja']['methodology_version']} "
          f"(w/{editions['ja']['week_code']})", file=sys.stderr)

    # 4) KO multi-week history (same major only)
    hist_by_key = {}
    for k in keys:
        h, code = api.get(f"/categories/{k}/history", {"language": "ko", "weeks": 8, "top": 10}, tag=f"hist_ko__{k}")
        if h and h.get("points") is not None:
            hist_by_key[k] = h
        else:
            print(f"  ! history missing for {k} (HTTP {code})", file=sys.stderr)
        if api.stopped:
            break

    # 5) build catalog
    categories = []
    top10_fallback = 0
    for k in keys:
        kc = ko_by.get(k) or {}
        jc = ja_by.get(k) or {}
        prev = prev_by_key.get(k) or {}
        note = FEATURED_NOTES.get(k, {})
        kind = note.get("kind") or kind_of(k)
        tax_rate = tax_rate_of(k)

        built = {}
        for lang, resp in (("ko", rank_resp["ko"].get(k)), ("ja", rank_resp["ja"].get(k))):
            ed = editions[lang]
            if resp and resp.get("rankings"):
                rk = [make_ranking(x) for x in resp["rankings"][:10]]
                ws = resp.get("week_start") or ed["week_start"]
                ver = resp.get("methodology_version") or ed["methodology_version"]
                brands = resp.get("total")
            else:
                # keep previous TOP 10 for that language if this call failed
                det = ((prev.get("top10") or {}).get(lang)) or {}
                rk = det.get("rankings") or ((prev.get(lang) or {}).get("top3") or [])
                ws = det.get("week_start") or ed["week_start"]
                ver = det.get("methodology_version") or ed["methodology_version"]
                brands = (prev.get(lang) or {}).get("brands")
                top10_fallback += 1
            built[lang] = {
                "brands": brands,
                "top3": make_top3(rk),
                "url": f"https://www.genrank.com/{LANG_PREFIX[lang]}/c/{k}",
                "week_url": week_url(lang, ws, k),
                "week_code": iso_week_code(ws),
                "top10": {
                    "week_start": ws,
                    "methodology_version": ver,
                    "week_code": iso_week_code(ws),
                    "url": week_url(lang, ws, k),
                    "rankings": rk,
                },
            }
        ko_b, ja_b = built["ko"], built["ja"]

        # signals from TOP 3 names (keyword/token reference only)
        ko_top, ja_top = ko_b["top3"], ja_b["top3"]
        ko_names = [x["name"] for x in ko_top]
        ja_names = [x["name"] for x in ja_top]
        common, pairs = set(), []
        for a in ko_top:
            for b in ja_top:
                t = common_tokens(a["name"], b["name"])
                if t:
                    common |= t
                    pairs.append({"ko": a["name"], "ja": b["name"], "tokens": sorted(t)})
        signals = {
            "common": sorted(common),
            "common_pairs": pairs,
            "ja_top3_kr_brands": brand_hits(ja_names, KR_BRAND_KEYWORDS, KR_BRAND_LATIN),
            "ko_top3_jp_brands": brand_hits(ko_names, JP_BRAND_KEYWORDS, JP_BRAND_LATIN),
        }

        categories.append({
            "key": k,
            "group": group_of(k),
            "name_ko": kc.get("name_ko") or prev.get("name_ko") or jc.get("name_ko") or k,
            "name_ja": jc.get("name_ja") or prev.get("name_ja") or kc.get("name_ja") or "",
            "name_en": kc.get("name_en") or prev.get("name_en") or "",
            "tax_rate": tax_rate,
            "kind": kind,
            "rule": note.get("rule") or prev.get("rule") or default_rule(k, kind, tax_rate),
            "insight": note.get("insight") or prev.get("insight"),
            "featured": k in FEATURED_NOTES,
            "ko": {"brands": ko_b["brands"], "top3": ko_top, "url": ko_b["url"], "week_url": ko_b["week_url"], "week_code": ko_b["week_code"]},
            "ja": {"brands": ja_b["brands"], "top3": ja_top, "url": ja_b["url"], "week_url": ja_b["week_url"], "week_code": ja_b["week_code"]},
            "signals": signals,
            "top10": {"ko": ko_b["top10"], "ja": ja_b["top10"]},
        })

    # Order: featured first (prototype order), then group order, then Korean name.
    gidx = {g: i for i, g in enumerate(GROUP_ORDER)}
    fidx = {k: i for i, k in enumerate(FEATURED_ORDER)}

    def sort_key(c):
        if c["featured"]:
            return (0, fidx.get(c["key"], 999), 0, c["name_ko"])
        return (1, gidx.get(c["group"], 99), 0, c["name_ko"])

    categories.sort(key=sort_key)
    top10_enriched = sum(1 for c in categories if c["top10"]["ko"]["rankings"] and c["top10"]["ja"]["rankings"])

    catalog = {
        "meta": {
            "service": "역전영수증 (Yeokjeon Receipt)",
            "tagline": "일본 AI가 고른 한국 브랜드 & AI 추천 변화 추적기",
            "source": "GenRank.com API v2",
            "source_url": "https://www.genrank.com",
            "api_version": "v2",
            "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "editions": editions,
            "counts": {
                "ko_categories": len(ko_by),
                "ja_categories": len(ja_by),
                "matched_categories": len([k for k in ko_by if k in ja_by]),
                "shopping_categories": len(categories),
                "featured": sum(1 for c in categories if c["featured"]),
                "top10_enriched": top10_enriched,
                "top10_fallback": top10_fallback,
            },
            "files": {"history_ko": "data/ko_history.json", "kr_brands_ja": "data/kr_brands_ja.json"},
            "notes": [
                "에디션(측정 주·방법론 버전)은 /runs?language=ko|ja&weeks=26의 최신 completed run과 /rankings 응답의 meta에서 매 동기화마다 동적으로 읽습니다.",
                "한국 인덱스는 주간, 일본 인덱스는 월간(2026-11-29 에디션부터 보관)입니다. 측정 주·major 버전·질문 세트가 달라 두 순위의 점수를 직접 비교·합산하지 않고 'TOP10 관측 여부 참고 비교'만 합니다.",
                "TOP10 밖이라도 추천하지 않거나 품질이 낮다는 뜻이 아닙니다.",
                "GenRank 공개 영구주소: 카테고리별 /{lang}/w/{week_code}/c/{key} (회차 고정) · 브랜드 /{lang}/e/{slug}.",
                "예시 품목 가격은 시뮬레이션용이며 실제 매장가·환율·환급 대행 수수료에 따라 달라집니다.",
            ],
        },
        "fx": fx,
        "groups": GROUP_ORDER,
        "categories": categories,
    }
    (out_dir / "catalog.json").write_text(json.dumps(catalog, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8")

    # 6) ko_history.json
    names = {c["key"]: {"ko": c["name_ko"], "ja": c["name_ja"]} for c in categories}
    ko_hist = build_ko_history(hist_by_key, [c["key"] for c in categories], names, editions["ko"])
    (out_dir / "ko_history.json").write_text(json.dumps(ko_hist, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8")

    # 7) kr_brands_ja.json
    seed_path = Path(args.seed)
    kr_out = None
    if seed_path.exists():
        seed = json.loads(seed_path.read_text(encoding="utf-8"))
        kr_out = build_kr_brands_ja(seed, catalog, ko_hist)
        (out_dir / "kr_brands_ja.json").write_text(json.dumps(kr_out, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8")

    print(json.dumps({
        "ok": True,
        "categories": len(categories),
        "top10_enriched": top10_enriched,
        "top10_fallback": top10_fallback,
        "ko_edition": editions["ko"],
        "ja_edition": editions["ja"],
        "history_weeks": [w["week_start"] for w in ko_hist["meta"]["weeks"]],
        "history_new_entries": ko_hist["meta"]["summary"]["new_entries_count"],
        "kr_brands_counts": (kr_out or {}).get("meta", {}).get("counts"),
        "api_calls": api.calls,
        "cache_hits": api.cache_hits,
        "rate_limited_429": api.rate_limited,
        "stopped": api.stopped,
        "out": str(out_dir),
    }, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
