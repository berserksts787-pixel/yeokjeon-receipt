#!/usr/bin/env python3
"""
역전영수증 (Yeokjeon Receipt) — GenRank.com API v2 snapshot builder.

Builds the static data snapshot the site reads:
  data/catalog.json  157 KO x JA matched shopping categories, TOP 3 leaders of both
                     indexes, cross-signals, and optional TOP 10 detail.
  data/fx.json       ECB reference rates via frankfurter.dev (no key needed).

The GenRank API key is read ONLY from the GENRANK_API_KEY environment variable.
It is never written to disk, never printed, and never sent anywhere except the
Authorization header of https://www.genrank.com/api/v2 requests.

Examples
--------
  # Full refresh from the live API (key stays in the environment):
  GENRANK_API_KEY=... python3 scripts/sync_genrank.py --out data

  # Rebuild from cached /categories responses (no GenRank API call), keeping
  # any TOP 10 detail already present in data/catalog.json:
  python3 scripts/sync_genrank.py --out data --reuse-categories ../data

  # Also fetch TOP 10 rankings for a few categories (spaced to respect the
  # free-plan limit of 10 requests/minute; stops immediately on HTTP 429):
  GENRANK_API_KEY=... python3 scripts/sync_genrank.py --out data \
      --top10 products-beauty-base-makeup,products-beauty-serum

Notes
-----
* The public API's free plan is 10 requests/minute and 100 requests/day.
  Every GenRank API call is spaced by --sleep seconds (default 7.5).
* Editions: the Korean index is weekly, the Japanese index is monthly and is
  kept from the 2026-11-29 edition onward. Update EDITIONS when a new edition
  is published (check GET /runs?language=ko and /runs?language=ja).
* When showing these numbers, name GenRank.com as the source.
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
from datetime import datetime, timezone
from pathlib import Path

API_BASE = "https://www.genrank.com/api/v2"
FX_URL_JPY = "https://api.frankfurter.dev/v1/latest?base=JPY&symbols=KRW,USD"
FX_URL_USD = "https://api.frankfurter.dev/v1/latest?base=USD&symbols=KRW,JPY"
USER_AGENT = "yeokjeon-receipt-sync/1.0 (static snapshot builder)"

# Latest completed editions at the time this snapshot was built.
# ko: weekly (week starts Sunday 00:00 KST) / ja: monthly (kept from 2026-11-29).
EDITIONS = {
    "ko": {"week_start": "2026-12-20", "methodology_version": "7.2", "cadence": "주간"},
    "ja": {"week_start": "2026-11-29", "methodology_version": "6.1", "cadence": "월간"},
}

GROUP_ORDER = ["뷰티", "향수", "패션", "전자", "식품·음료", "건강·생활", "키즈·반려", "기타"]

# Alcohol is taxed at the standard 10%; everything else in products-food uses
# the reduced 8% rate (eating out and alcohol excluded).
ALCOHOL_KEYS = {
    "products-food-beer",
    "products-food-wine",
    "products-food-spirits",
}
FOOD_08_EXTRA = {"products-baby-food", "products-baby-formula"}

# Curated notes for the 16 featured categories (hand-checked against GenRank
# KO/JA rankings on 2026-12-26). These are the only hand-written claims shown
# on the site; every rank and brand count comes straight from the API.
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
# Featured categories listed in the same reading order the prototype used.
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
# signals in TOP 3 names. They are keyword lists, not a claim about every
# entity's nationality. Anything not matched is left unflagged.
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
# Latin spellings that can appear in Korean/Japanese leader names too.
KR_BRAND_LATIN = {"tirtir", "ohora", "torriden", "medicube", "innisfree", "cosrx"}
JP_BRAND_LATIN = {"canon", "nikon", "sony", "dyson", "yonex", "shimano",
                  "yamaha", "honda", "uniqlo", "seiko", "casio", "citizen",
                  "fujifilm", "ricoh", "brother", "nitori", "daiwa"}

# Tokens that are product types / units rather than brand names.
STOP_TOKENS = {
    "the", "and", "for", "pro", "plus", "max", "mini", "air", "set", "new",
    "pack", "white", "black", "series", "gen", "edition", "size", "premium",
    "ex", "sp", "na", "uv", "ii", "iii", "iv", "ring", "switch", "extreme",
    "deco", "apple", "mx", "neo", "dji", "pcx", "ezone", "100", "200", "300",
    "500", "45w", "20w", "65w", "wifi", "usb", "type", "color", "soft",
}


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
        if re.fullmatch(r"\d+[a-z]+", t):  # 45w, 20w ...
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


def make_leader_list(cat: dict) -> list:
    out = []
    for i, l in enumerate(cat.get("leaders") or []):
        out.append({
            "rank": i + 1,
            "name": l.get("name"),
            "slug": l.get("slug"),
            "score": round(float(l.get("score") or 0), 1),
        })
    return out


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
    def __init__(self, key: str, sleep_s: float):
        self.key = key
        self.sleep_s = sleep_s
        self.calls = 0
        self.last = 0.0
        self.stopped = False

    def get(self, path: str, params: dict):
        """GET path?params. Returns None if stopped or on 429 (stops all further calls)."""
        if self.stopped:
            return None
        wait = self.sleep_s - (time.monotonic() - self.last)
        if self.last and wait > 0:
            time.sleep(wait)
        qs = urllib.parse.urlencode(params)
        url = f"{API_BASE}{path}?{qs}"
        req = urllib.request.Request(url, headers={
            "Authorization": f"Bearer {self.key}",
            "User-Agent": USER_AGENT,
            "Accept": "application/json",
        })
        self.last = time.monotonic()
        self.calls += 1
        try:
            with urllib.request.urlopen(req, timeout=40) as res:
                body = json.loads(res.read().decode("utf-8"))
                print(f"  ok   GET {path} ({qs})", file=sys.stderr)
                return body
        except urllib.error.HTTPError as e:
            if e.code == 429:
                print(f"  HTTP 429 on {path} — rate limit hit, stopping API calls", file=sys.stderr)
                self.stopped = True
                return None
            print(f"  HTTP {e.code} on {path}", file=sys.stderr)
            return None
        except Exception as e:  # network errors
            print(f"  error on {path}: {type(e).__name__}", file=sys.stderr)
            return None


def main() -> int:
    ap = argparse.ArgumentParser(description="Build the 역전영수증 static data snapshot from GenRank API v2.")
    ap.add_argument("--out", default="data", help="output directory (default: data)")
    ap.add_argument("--reuse-categories", metavar="DIR", default=None,
                    help="read categories_ko.json / categories_ja.json from DIR instead of calling /categories")
    ap.add_argument("--top10", default="", metavar="KEYS",
                    help="comma-separated category keys to fetch TOP 10 rankings for (spaced by --sleep)")
    ap.add_argument("--sleep", type=float, default=7.5, help="seconds between GenRank API calls (default 7.5)")
    ap.add_argument("--no-fx", action="store_true", help="skip the FX fetch and reuse existing fx.json")
    args = ap.parse_args()

    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)

    prev_catalog = {}
    if (out_dir / "catalog.json").exists():
        try:
            prev_catalog = json.loads((out_dir / "catalog.json").read_text(encoding="utf-8"))
        except Exception:
            prev_catalog = {}
    prev_top10 = {c["key"]: c.get("top10") for c in prev_catalog.get("categories", []) if c.get("top10")}

    fx = None
    if not args.no_fx:
        fx = fetch_fx(out_dir, reuse=False)
    elif (out_dir / "fx.json").exists():
        fx = json.loads((out_dir / "fx.json").read_text(encoding="utf-8"))

    key = os.environ.get("GENRANK_API_KEY", "")
    api = Api(key, args.sleep)

    if args.reuse_categories:
        d = Path(args.reuse_categories)
        ko = json.loads((d / "categories_ko.json").read_text(encoding="utf-8"))
        ja = json.loads((d / "categories_ja.json").read_text(encoding="utf-8"))
        if "categories" not in ko:
            ko = ko.get("data", ko)
        if "categories" not in ja:
            ja = ja.get("data", ja)
    else:
        if not key:
            print("GENRANK_API_KEY is not set (needed unless --reuse-categories is given)", file=sys.stderr)
            return 2
        ko = api.get("/categories", {"language": "ko", "limit": 1000})
        ja = api.get("/categories", {"language": "ja", "limit": 1000})
        if not ko or not ja:
            print("Could not fetch /categories for both languages", file=sys.stderr)
            return 1

    ja_by_key = {c["key"]: c for c in ja.get("categories", [])}
    ko_keys = {c["key"] for c in ko.get("categories", [])}
    ja_keys = set(ja_by_key)
    common_slugs = len(ko_keys & ja_keys)

    categories = []
    for c in ko.get("categories", []):
        k = c.get("key", "")
        if not k.startswith("products-"):
            continue
        j = ja_by_key.get(k)
        if not j:
            continue
        if not (c.get("brands") or 0) > 0 or not (j.get("brands") or 0) > 0:
            continue

        featured = k in FEATURED_NOTES
        note = FEATURED_NOTES.get(k, {})
        kind = note.get("kind") or kind_of(k)
        tax_rate = tax_rate_of(k)

        ko_top = make_leader_list(c)
        ja_top = make_leader_list(j)
        ko_names = [x["name"] for x in ko_top]
        ja_names = [x["name"] for x in ja_top]

        # 1) token-level overlap between the two TOP 3 lists
        common = set()
        pairs = []
        for a in ko_top:
            for b in ja_top:
                t = common_tokens(a["name"], b["name"])
                if t:
                    common |= t
                    pairs.append({"ko": a["name"], "ja": b["name"], "tokens": sorted(t)})
        # 2) curated brand-name hits (visible nationality cross-signals)
        ja_kr = brand_hits(ja_names, KR_BRAND_KEYWORDS, KR_BRAND_LATIN)
        ko_jp = brand_hits(ko_names, JP_BRAND_KEYWORDS, JP_BRAND_LATIN)

        signals = {
            "common": sorted(common),
            "common_pairs": pairs,
            "ja_top3_kr_brands": ja_kr,
            "ko_top3_jp_brands": ko_jp,
        }

        item = {
            "key": k,
            "group": group_of(k),
            "name_ko": c.get("name_ko") or j.get("name_ko") or k,
            "name_ja": j.get("name_ja") or c.get("name_ja") or "",
            "name_en": c.get("name_en") or "",
            "tax_rate": tax_rate,
            "kind": kind,
            "rule": note.get("rule") or default_rule(k, kind, tax_rate),
            "insight": note.get("insight"),
            "featured": featured,
            "ko": {
                "brands": c.get("brands"),
                "top3": ko_top,
                "url": f"https://www.genrank.com/ko-kr/c/{k}",
            },
            "ja": {
                "brands": j.get("brands"),
                "top3": ja_top,
                "url": f"https://www.genrank.com/ja-jp/c/{k}",
            },
            "signals": signals,
        }
        if k in prev_top10:
            item["top10"] = prev_top10[k]
        categories.append(item)

    # Optional TOP 10 detail (live API only)
    top10_enriched = sum(1 for c in categories if c.get("top10"))
    keys_wanted = [x.strip() for x in args.top10.split(",") if x.strip()]
    if keys_wanted:
        if not key:
            print("GENRANK_API_KEY is not set — skipping --top10", file=sys.stderr)
        by_key = {c["key"]: c for c in categories}
        for k in keys_wanted:
            if k not in by_key:
                print(f"  skip {k}: not in the 157 categories", file=sys.stderr)
                continue
            detail = by_key[k].get("top10") or {}
            for lang in ("ko", "ja"):
                r = api.get(f"/categories/{k}/rankings", {"language": lang, "limit": 10})
                if r and r.get("rankings"):
                    detail[lang] = {
                        "week_start": r.get("meta", {}).get("week_start") if isinstance(r.get("meta"), dict) else None,
                        "methodology_version": r.get("meta", {}).get("methodology_version") if isinstance(r.get("meta"), dict) else None,
                        "rankings": [
                            {
                                "rank": x.get("rank"),
                                "name": x.get("name"),
                                "slug": x.get("slug"),
                                "score": round(float(x.get("score") or 0), 1),
                                "previous_rank": x.get("previous_rank"),
                            }
                            for x in r["rankings"]
                        ],
                    }
                if api.stopped:
                    break
            if detail:
                by_key[k]["top10"] = detail
            if api.stopped:
                break
        top10_enriched = sum(1 for c in categories if c.get("top10"))

    # Order: featured first (prototype order), then group order, then Korean name.
    gidx = {g: i for i, g in enumerate(GROUP_ORDER)}
    fidx = {k: i for i, k in enumerate(FEATURED_ORDER)}

    def sort_key(c):
        if c["featured"]:
            return (0, fidx.get(c["key"], 999), 0, c["name_ko"])
        return (1, gidx.get(c["group"], 99), 0, c["name_ko"])

    categories.sort(key=sort_key)

    catalog = {
        "meta": {
            "service": "역전영수증 (Yeokjeon Receipt)",
            "tagline": "KO ↔ JP AI Shopping & Airport Refund Check",
            "source": "GenRank.com API v2",
            "source_url": "https://www.genrank.com",
            "api_version": "v2",
            "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "editions": EDITIONS,
            "counts": {
                "ko_categories": len(ko_keys),
                "ja_categories": len(ja_keys),
                "matched_categories": common_slugs,
                "shopping_categories": len(categories),
                "featured": sum(1 for c in categories if c["featured"]),
                "top10_enriched": top10_enriched,
            },
            "notes": [
                "한국 인덱스는 주간(일요일 00:00 KST 시작), 일본 인덱스는 월간(2026-11-29 에디션부터 보관)입니다. 주기·버전이 달라 두 순위를 합산하지 않고 각각 표기합니다.",
                "공통 브랜드 신호는 양쪽 TOP 3 이름의 고유 토큰이 겹칠 때만 표시합니다.",
                "한국/일본 브랜드 표시는 TOP 3 이름에서 사전 키워드가 보일 때만 붙는 참고 표시입니다.",
                "예시 품목 가격은 시뮬레이션용이며 실제 매장가·환율·환급 대행 수수료에 따라 달라집니다.",
            ],
        },
        "fx": fx,
        "groups": GROUP_ORDER,
        "categories": categories,
    }
    (out_dir / "catalog.json").write_text(json.dumps(catalog, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8")

    print(json.dumps({
        "ok": True,
        "categories": len(categories),
        "matched_categories": common_slugs,
        "top10_enriched": top10_enriched,
        "api_calls": api.calls,
        "stopped_on_429": api.stopped,
        "out": str(out_dir / "catalog.json"),
    }, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
