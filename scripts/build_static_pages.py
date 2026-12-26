#!/usr/bin/env python3
"""역전영수증 (Yeokjeon Receipt) — 정적 카테고리 페이지 + sitemap + index 색인 빌더.

data/catalog.json (GenRank.com API v2 응답 스냅샷, 읽기 전용)을 입력으로:
  1) c/{key}.html  — 157개 카테고리 정적 HTML (JS 없이도 검색엔진·AI 크롤러가 전체 내용을 읽음)
  2) sitemap.xml   — 메인 1 + 카테고리 157 = 158개 URL
  3) index.html 의 <!-- STATIC_DIRECTORY:START --> ... <!-- STATIC_DIRECTORY:END --> 사이에
     전체 157개 카테고리 정적 링크 목록(<section id="staticDirectory">) 주입

catalog.json / fx.json / index.html 외 다른 파일은 건드리지 않으며, 외부 API를 호출하지 않는다.

외부 링크 규칙 (2026-12-27 확인):
  - 카테고리 원본: catalog.json 의 ko.url / ja.url 그대로 사용
    (https://www.genrank.com/ko-kr/c/{key}, https://www.genrank.com/ja-jp/c/{key})
  - 브랜드 원본:   https://www.genrank.com/{ko-kr|ja-jp}/e/{encodeURIComponent(slug)}
  두 형식 모두 실제 페이지 200 로드(페이지 제목 확인)와, 없는 slug 는 "찾을 수 없습니다"
  soft-404 로 갈리는 것을 샘플 확인한 뒤에만 링크를 만든다. 형식이 다른 URL 은 링크하지 않는다.

사용법:
  python3 scripts/build_static_pages.py
  python3 scripts/build_static_pages.py --lastmod 2026-12-27 --no-index
"""
from __future__ import annotations

import argparse
import html
import json
import re
import sys
from datetime import date
from pathlib import Path
from urllib.parse import quote

SITE_URL = "https://berserksts787-pixel.github.io/yeokjeon-receipt"
GENRANK_BASE = "https://www.genrank.com"
OG_IMAGE = SITE_URL + "/assets/og-yeokjeon-receipt.png"
DEFAULT_LASTMOD = "2026-12-27"
LANG_PREFIX = {"ko": "ko-kr", "ja": "ja-jp"}
LANG_LABEL = {"ko": "한국", "ja": "일본"}
DEFAULT_TITLE = "역전영수증 · 한·일 AI 쇼핑 & 공항 리펀드 판정기"

# 2026-12-27 curl/브라우저 샘플 확인된 GenRank.com 원본 URL 형식
VERIFIED_CATEGORY_URL = re.compile(r"^https://www\.genrank\.com/(ko-kr|ja-jp)/c/([a-z0-9-]+)$")
VERIFIED_BRAND_SLUG = re.compile(r"^[\w\-]+$", re.UNICODE)

FIXED_DISCLOSURE = "AI 모델 추천 순위이며 판매량·품질 순위가 아닙니다. · 데이터 출처: GenRank.com"

ICON_SVG = (
    "data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 64 64'%3E"
    "%3Crect width='64' height='64' fill='%23F4EFE4'/%3E"
    "%3Crect x='10' y='6' width='44' height='52' fill='%23FFFDF7' stroke='%23161513' stroke-width='4'/%3E"
    "%3Cpath d='M18 18h28M18 28h28M18 38h18' stroke='%23161513' stroke-width='4'/%3E"
    "%3Crect x='34' y='40' width='16' height='12' fill='%230E6944'/%3E%3C/svg%3E"
)
FAVICON = '<link rel="icon" href="' + ICON_SVG + '">'

PAGE_CSS = """
  :root {
    --paper: #F4EFE4;
    --sheet: #FFFDF7;
    --ink: #161513;
    --muted: #625C52;
    --line: #CFC6B4;
    --soft: #ECE5D6;
    --green: #0E6944;
    --green-bg: #E4F2EB;
    --red: #B42329;
    --red-bg: #FCE9EA;
    --mono: ui-monospace, "JetBrains Mono", "SFMono-Regular", Menlo, Consolas, "Liberation Mono", monospace;
    --sans: "Pretendard", "Noto Sans KR", "Apple SD Gothic Neo", "Malgun Gothic", -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
  }
  * { box-sizing: border-box; -webkit-tap-highlight-color: transparent; }
  html, body { margin: 0; padding: 0; background: var(--paper); color: var(--ink); font-family: var(--sans); }
  body { line-height: 1.45; padding: 12px 12px calc(32px + env(safe-area-inset-bottom)); }
  a { color: var(--ink); }
  .wrap { max-width: 900px; margin: 0 auto; }
  .topnav { display: flex; justify-content: space-between; align-items: center; gap: 8px; flex-wrap: wrap; margin-bottom: 10px; }
  .back {
    display: inline-flex; align-items: center; min-height: 44px; padding: 8px 12px;
    border: 1.5px solid var(--ink); background: var(--sheet); color: var(--ink);
    font-size: 13.5px; font-weight: 800; text-decoration: none;
  }
  .back:active { background: var(--soft); }
  .nav-meta { font-family: var(--mono); font-size: 10.5px; color: var(--muted); }
  .sheet { background: var(--sheet); border: 1.5px solid var(--ink); }
  .hero { padding: 16px 16px 14px; border-bottom: 1.5px dashed var(--ink); }
  .hero-top {
    display: flex; justify-content: space-between; gap: 8px; flex-wrap: wrap;
    font-family: var(--mono); font-size: 10.5px; color: var(--muted);
    padding-bottom: 8px; border-bottom: 1px dashed var(--line); margin-bottom: 12px;
  }
  .tag {
    display: inline-block; font-family: var(--mono); font-size: 10.5px; font-weight: 700;
    border: 1px solid var(--ink); background: var(--paper); padding: 2px 6px;
  }
  .kicker { font-family: var(--mono); font-size: 11px; color: var(--muted); margin: 0 0 6px; }
  h1 { margin: 0; font-size: 28px; font-weight: 800; letter-spacing: -0.03em; line-height: 1.15; word-break: keep-all; }
  .sub { margin: 4px 0 0; font-size: 13px; color: var(--muted); word-break: keep-all; }
  .sub .en { font-family: var(--mono); font-size: 10.5px; margin-left: 6px; }
  .lead { margin: 10px 0 0; font-size: 13.5px; color: #2F2B25; line-height: 1.55; word-break: keep-all; }
  .meta-row {
    display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 8px;
    margin-top: 12px; padding-top: 10px; border-top: 1.5px solid var(--ink); font-family: var(--mono);
  }
  .meta-row .k { display: block; font-size: 10px; color: var(--muted); margin-bottom: 2px; }
  .meta-row .v { font-size: 12.5px; font-weight: 700; }
  @media (max-width: 520px) { .meta-row { grid-template-columns: minmax(0, 1fr); } }
  .disclosure {
    margin: 0; padding: 10px 16px; border-bottom: 1.5px dashed var(--ink);
    background: var(--paper); font-family: var(--mono); font-size: 11.5px; line-height: 1.55; color: #2F2B25;
  }
  .disclosure strong { display: inline-block; margin-right: 6px; }
  .memo { padding: 10px 16px; border-bottom: 1.5px dashed var(--ink); font-size: 12.5px; line-height: 1.5; display: grid; gap: 4px; }
  .memo strong { font-family: var(--mono); font-size: 10.5px; margin-right: 6px; }
  .memo .r { color: var(--red); }
  .board { display: grid; grid-template-columns: minmax(0, 1fr); padding: 12px 16px 6px; }
  @media (min-width: 640px) { .board { grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 16px; } }
  .col { padding-bottom: 10px; }
  .col + .col { border-top: 1px dashed var(--line); }
  @media (min-width: 640px) { .col + .col { border-top: none; border-left: 1px dashed var(--line); padding-left: 16px; } }
  .col h2 {
    margin: 0 0 6px; font-size: 15px; font-weight: 800;
    display: flex; justify-content: space-between; align-items: baseline; gap: 6px; flex-wrap: wrap;
  }
  .col h2 span { font-family: var(--mono); font-size: 10px; font-weight: 400; color: var(--muted); }
  table.rank { width: 100%; border-collapse: collapse; font-size: 13px; }
  table.rank th {
    font-family: var(--mono); font-size: 10px; font-weight: 700; color: var(--muted); text-align: left;
    padding: 4px 4px; border-bottom: 1.5px solid var(--ink); white-space: nowrap;
  }
  table.rank td { padding: 5px 4px; border-bottom: 1px dotted #E2DBD0; vertical-align: top; line-height: 1.35; }
  table.rank tr:last-child td { border-bottom: none; }
  table.rank .num { font-family: var(--mono); font-weight: 700; color: var(--muted); text-align: right; white-space: nowrap; width: 1%; }
  table.rank .nm { word-break: keep-all; }
  table.rank .nm a { text-decoration: none; border-bottom: 1px dotted var(--line); }
  table.rank .nm a:hover { border-bottom-color: var(--ink); }
  table.rank .sc, table.rank .ch { font-family: var(--mono); font-size: 11px; text-align: right; white-space: nowrap; width: 1%; }
  table.rank .sc { color: var(--muted); }
  .up { color: var(--green); }
  .down { color: var(--red); }
  .new { color: var(--green); font-weight: 700; }
  .same { color: var(--muted); }
  .notes { margin: 6px 0 0; font-family: var(--mono); font-size: 10px; color: var(--muted); line-height: 1.5; }
  .sources { padding: 12px 16px 14px; border-top: 1.5px dashed var(--ink); }
  .sources h2 { margin: 0 0 8px; font-size: 15px; font-weight: 800; }
  .cta-row { display: flex; flex-wrap: wrap; gap: 8px; }
  .cta {
    display: inline-flex; align-items: center; justify-content: center; min-height: 44px; padding: 8px 12px;
    border: 1.5px solid var(--ink); font-size: 13px; font-weight: 800; text-decoration: none;
  }
  .cta.solid { background: var(--ink); color: var(--sheet); }
  .cta.ghost { background: var(--sheet); color: var(--ink); }
  .cta:active { transform: scale(0.99); }
  .fine { margin: 10px 0 0; font-family: var(--mono); font-size: 11px; color: var(--muted); line-height: 1.55; }
  footer {
    margin-top: 14px; padding-top: 10px; border-top: 1px dashed var(--ink);
    font-family: var(--mono); font-size: 10.5px; color: var(--muted); line-height: 1.7;
  }
  footer .byline { margin-top: 6px; font-size: 11.5px; color: var(--ink); font-weight: 700; }
"""


def esc(s) -> str:
    return html.escape("" if s is None else str(s), quote=True)


def clip(s: str, n: int) -> str:
    s = " ".join(str(s or "").split())
    return s if len(s) <= n else s[: n - 1].rstrip() + "…"


def clean(s: str) -> str:
    return " ".join(str(s or "").split())


def edition_line(meta: dict, lang: str) -> str:
    """'ko 2026-12-20 주간 v7.2' 형태의 측정 주·기준일."""
    ed = (meta.get("editions") or {}).get(lang) or {}
    ws = ed.get("week_start") or ""
    cad = ed.get("cadence") or ""
    ver = ed.get("methodology_version") or ""
    return f"{lang} {ws} {cad} v{ver}".strip()


def edition_short(meta: dict, lang: str) -> str:
    ed = (meta.get("editions") or {}).get(lang) or {}
    ws = (ed.get("week_start") or "").replace("-", "/")
    cad = ed.get("cadence") or ""
    ver = ed.get("methodology_version") or ""
    return f"{ws} · v{ver} {cad}".strip()


def category_url_verified(cat: dict, lang: str) -> str | None:
    url = ((cat.get(lang) or {}).get("url") or "").strip()
    m = VERIFIED_CATEGORY_URL.match(url)
    if not m or m.group(1) != LANG_PREFIX[lang] or m.group(2) != cat.get("key"):
        return None
    return url


def brand_url(lang: str, slug: str | None) -> str | None:
    slug = (slug or "").strip()
    if not slug or not VERIFIED_BRAND_SLUG.match(slug):
        return None
    return f"{GENRANK_BASE}/{LANG_PREFIX[lang]}/e/{quote(slug, safe='')}"


def kind_label(cat: dict) -> str:
    tax = round(float(cat.get("tax_rate") or 0) * 100)
    kind = cat.get("kind") or ""
    extra = {
        "consumable": "소모품",
        "general": "일반 물품",
        "alcohol": "주류",
        "perfume": "향수",
    }.get(kind, "")
    base = f"소비세 {tax}%"
    return f"{base} · {extra}" if extra else base


def change_cell(lang: str, r: dict, has_prev: bool) -> str:
    if not has_prev:
        return '<span class="same">—</span>'
    prev = r.get("previous_rank")
    rank = r.get("rank")
    if prev is None:
        return '<span class="new">NEW</span>'
    try:
        prev_i, rank_i = int(prev), int(rank)
    except (TypeError, ValueError):
        return '<span class="same">—</span>'
    if prev_i > rank_i:
        return f'<span class="up">▲{prev_i - rank_i}</span>'
    if prev_i < rank_i:
        return f'<span class="down">▼{rank_i - prev_i}</span>'
    return '<span class="same">—</span>'


def rank_table(cat: dict, meta: dict, lang: str) -> str:
    ed = (meta.get("editions") or {}).get(lang) or {}
    det = ((cat.get("top10") or {}).get(lang)) or {}
    rows = det.get("rankings") or []
    ws = det.get("week_start") or ed.get("week_start") or ""
    ver = det.get("methodology_version") or ed.get("methodology_version") or ""
    cad = ed.get("cadence") or ""
    brands = ((cat.get(lang) or {}).get("brands"))
    has_prev = any(r.get("previous_rank") is not None for r in rows)
    head = (
        f'<h2>{LANG_LABEL[lang]} AI 추천 TOP 10 '
        f'<span>{esc("ko" if lang == "ko" else "ja")} {esc(ws)} {esc(cad)} · v{esc(ver)}</span></h2>'
    )
    if not rows:
        body = '<p class="notes">TOP 10 데이터가 없습니다.</p>'
        return f'<div class="col">{head}{body}</div>'
    trs = []
    for r in rows:
        nm = esc(r.get("name") or "")
        href = brand_url(lang, r.get("slug"))
        if href:
            nm_html = f'<a href="{esc(href)}" target="_blank" rel="noopener noreferrer">{nm}</a>'
        else:
            nm_html = nm
        score = r.get("score")
        score_txt = f"{float(score):.1f}" if isinstance(score, (int, float)) else esc(score or "")
        trs.append(
            "<tr>"
            f'<td class="num">{esc(r.get("rank"))}</td>'
            f'<td class="nm">{nm_html}</td>'
            f'<td class="sc">{score_txt}</td>'
            f'<td class="ch">{change_cell(lang, r, has_prev)}</td>'
            "</tr>"
        )
    prev_note = (
        "변동: 전 에디션 대비 순위 (▲상승 · ▼하락 · NEW)"
        if has_prev
        else "변동: 월간 인덱스 · 전월 대비 미제공"
    )
    brands_txt = f"{int(brands):,}개" if isinstance(brands, (int, float)) else esc(brands or "-")
    table = (
        '<table class="rank">'
        "<thead><tr>"
        '<th scope="col" style="text-align:right">순위</th>'
        '<th scope="col">브랜드 / 제품</th>'
        '<th scope="col" style="text-align:right">점수</th>'
        '<th scope="col" style="text-align:right">변동</th>'
        "</tr></thead><tbody>"
        + "".join(trs)
        + "</tbody></table>"
        f'<p class="notes">브랜드 {brands_txt} 중 상위 {len(rows)} · 점수는 GenRank.com 점수(같은 카테고리 안에서만 비교) · {esc(prev_note)}</p>'
    )
    return f'<div class="col">{head}{table}</div>'


def jsonld_page(cat: dict, meta: dict, key: str) -> str:
    canonical = f"{SITE_URL}/c/{key}.html"
    title = page_title(cat)
    desc = page_description(cat, meta)
    data = {
        "@context": "https://schema.org",
        "@graph": [
            {
                "@type": "WebPage",
                "@id": canonical + "#webpage",
                "url": canonical,
                "name": title,
                "description": desc,
                "inLanguage": "ko",
                "isPartOf": {
                    "@type": "WebSite",
                    "name": "역전영수증 (Yeokjeon Receipt)",
                    "url": SITE_URL + "/",
                },
                "about": {
                    "@type": "Thing",
                    "name": f"{cat.get('name_ko')} / {cat.get('name_ja')}",
                },
                "dateModified": DEFAULT_LASTMOD,
                "datePublished": DEFAULT_LASTMOD,
                "creditText": "GenRank.com",
                "isBasedOn": "https://www.genrank.com",
            },
            {
                "@type": "BreadcrumbList",
                "@id": canonical + "#breadcrumb",
                "itemListElement": [
                    {"@type": "ListItem", "position": 1, "name": "역전영수증", "item": SITE_URL + "/"},
                    {
                        "@type": "ListItem",
                        "position": 2,
                        "name": "전체 카테고리 색인",
                        "item": SITE_URL + "/#staticDirectory",
                    },
                    {"@type": "ListItem", "position": 3, "name": cat.get("name_ko"), "item": canonical},
                ],
            },
        ],
    }
    raw = json.dumps(data, ensure_ascii=False, indent=2).replace("</", "<\\/")
    return f'<script type="application/ld+json">\n{raw}\n</script>'


def page_title(cat: dict) -> str:
    nk = clean(cat.get("name_ko") or cat.get("key"))
    nj = clean(cat.get("name_ja") or "")
    if nj and nj != nk:
        return f"{nk} ({nj}) 한·일 AI 추천 TOP 10 | 역전영수증"
    return f"{nk} 한·일 AI 추천 TOP 10 | 역전영수증"


def page_description(cat: dict, meta: dict) -> str:
    nk = clean(cat.get("name_ko") or cat.get("key"))
    nj = clean(cat.get("name_ja") or "")
    ko_r = (((cat.get("top10") or {}).get("ko") or {}).get("rankings") or [])
    ja_r = (((cat.get("top10") or {}).get("ja") or {}).get("rankings") or [])
    ko1 = clip(ko_r[0].get("name"), 34) if ko_r else "-"
    ja1 = clip(ja_r[0].get("name"), 34) if ja_r else "-"
    return clean(
        f"{nk}({nj}) 한·일 AI 추천 TOP 10 비교. 한국 1위 {ko1}, 일본 1위 {ja1}. "
        f"{edition_line(meta, 'ko')} / {edition_line(meta, 'ja')} · "
        "AI 추천 순위이며 판매량·품질 순위 아님 · 출처 GenRank.com"
    )


def build_category_page(cat: dict, meta: dict) -> str:
    key = cat["key"]
    canonical = f"{SITE_URL}/c/{key}.html"
    title = page_title(cat)
    desc = page_description(cat, meta)
    nk = clean(cat.get("name_ko") or key)
    nj = clean(cat.get("name_ja") or "")
    ne = clean(cat.get("name_en") or "")
    group = clean(cat.get("group") or "")
    ko_ed = edition_line(meta, "ko")
    ja_ed = edition_line(meta, "ja")
    ko_brands = (cat.get("ko") or {}).get("brands")
    ja_brands = (cat.get("ja") or {}).get("brands")
    try:
        brands_txt = f"KO {int(ko_brands):,} · JA {int(ja_brands):,}"
    except (TypeError, ValueError):
        brands_txt = "—"

    sub_bits = []
    if nj:
        sub_bits.append(f'<span class="ja">{esc(nj)}</span>')
    if ne:
        sub_bits.append(f'<span class="en">{esc(ne)}</span>')
    sub_html = f'<p class="sub">{" ".join(sub_bits)}</p>' if sub_bits else ""

    memo_rows = []
    if cat.get("insight"):
        memo_rows.append(f"<div><strong>교차 메모</strong>{esc(cat.get('insight'))}</div>")
    if cat.get("rule"):
        memo_rows.append(f'<div class="r"><strong>규정 주의</strong>{esc(cat.get("rule"))}</div>')
    memo_html = f'<div class="memo">{"".join(memo_rows)}</div>' if memo_rows else ""

    ko_url = category_url_verified(cat, "ko")
    ja_url = category_url_verified(cat, "ja")
    ctas = ['<a class="cta solid" href="../index.html">역전영수증 계산기에서 비교하기 →</a>']
    if ko_url:
        ctas.append(f'<a class="cta ghost" href="{esc(ko_url)}" target="_blank" rel="noopener noreferrer">KO 원본 카테고리 ↗</a>')
    if ja_url:
        ctas.append(f'<a class="cta ghost" href="{esc(ja_url)}" target="_blank" rel="noopener noreferrer">JA 원본 카테고리 ↗</a>')
    ctas.append('<a class="cta ghost" href="../index.html#staticDirectory">전체 157개 카테고리 색인</a>')

    details = (
        f"기준일: {esc(ko_ed)} · {esc(ja_ed)} 캐시"
    )
    return f"""<!doctype html>
<html lang="ko">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover">
<title>{esc(title)}</title>
<meta name="description" content="{esc(desc)}">
<link rel="canonical" href="{esc(canonical)}">
<meta property="og:type" content="website">
<meta property="og:site_name" content="역전영수증 (Yeokjeon Receipt)">
<meta property="og:title" content="{esc(title)}">
<meta property="og:description" content="{esc(desc)}">
<meta property="og:url" content="{esc(canonical)}">
<meta property="og:image" content="{esc(OG_IMAGE)}">
<meta property="og:image:width" content="1200">
<meta property="og:image:height" content="630">
<meta property="og:image:alt" content="{esc(nk)} — 한·일 AI 추천 TOP 10 · 역전영수증">
<meta property="og:locale" content="ko_KR">
<meta name="twitter:card" content="summary_large_image">
<meta name="twitter:title" content="{esc(title)}">
<meta name="twitter:description" content="{esc(desc)}">
<meta name="twitter:image" content="{esc(OG_IMAGE)}">
<meta name="theme-color" content="#F4EFE4">
{FAVICON}
{jsonld_page(cat, meta, key)}
<style>{PAGE_CSS}</style>
</head>
<body>
<div class="wrap">
  <nav class="topnav" aria-label="상단 이동">
    <a class="back" href="../index.html">← 역전영수증 계산기로 돌아가기</a>
    <span class="nav-meta">역전영수증 · 카테고리 시트 · {esc(key)}</span>
  </nav>
  <main class="sheet">
    <header class="hero">
      <div class="hero-top">
        <span>CATEGORY SHEET · {esc(group)}</span>
        <span>KO ↔ JP AI SHOPPING &amp; AIRPORT REFUND CHECK</span>
      </div>
      <p class="kicker"><span class="tag">{esc(group)}</span> {esc(kind_label(cat))}</p>
      <h1>{esc(nk)}</h1>
      {sub_html}
      <p class="lead">이 카테고리의 한국·일본 AI 추천 브랜드 TOP 10을 나란히 비교합니다. GenRank.com API v2 응답 스냅샷을 바탕으로 하며, 2026-11-01 일본 리펀드제·한국 휴대품 면세 기준 계산에 바로 넣어 볼 수 있습니다.</p>
      <div class="meta-row">
        <div><span class="k">한국 인덱스 측정 주</span><span class="v">{esc(edition_line(meta, "ko"))}</span></div>
        <div><span class="k">일본 인덱스 측정 주</span><span class="v">{esc(edition_line(meta, "ja"))}</span></div>
        <div><span class="k">브랜드 수 (KO · JA)</span><span class="v">{esc(brands_txt)}</span></div>
      </div>
    </header>
    <section class="disclosure" aria-label="고지">
      <strong>고지</strong> {esc(FIXED_DISCLOSURE)} · {esc(details)} · 예시 가격은 시뮬레이션입니다. · 실시간 API 호출이 아닌 GenRank.com API v2 응답 스냅샷입니다. · 주기·버전이 달라 두 순위를 합산하지 않고 각각 표기합니다.
    </section>
    {memo_html}
    <section class="board" aria-label="한국·일본 AI 추천 TOP 10">
      {rank_table(cat, meta, "ko")}
      {rank_table(cat, meta, "ja")}
    </section>
    <section class="sources" aria-label="원본 출처와 계산기">
      <h2>원본·계산기</h2>
      <div class="cta-row">
        {"".join(ctas)}
      </div>
      <p class="fine">순위·브랜드 수·점수는 GenRank.com API v2 응답값 그대로이며 측정 주·기준일을 함께 표시합니다. {esc(FIXED_DISCLOSURE)}. 이 페이지는 정보 제공용이며 법률·세무 조언이 아닙니다.</p>
    </section>
  </main>
  <footer>
    데이터 출처: <a href="https://www.genrank.com" target="_blank" rel="noopener noreferrer">GenRank.com</a> API v2 ({esc(ko_ed)} / {esc(ja_ed)})<br>
    {esc(FIXED_DISCLOSURE)} · 예시 품목가는 시뮬레이션용이며 실제 매장가·환율·환급 대행 수수료·세관 판정에 따라 달라집니다.<br>
    <span class="byline">Built by 영수증의뒷면 (BackOfReceipt)</span> · <a href="https://github.com/berserksts787-pixel/yeokjeon-receipt" target="_blank" rel="noopener noreferrer">GitHub 저장소 ↗</a>
  </footer>
</div>
</body>
</html>
"""


def build_directory_html(catalog: dict) -> str:
    meta = catalog.get("meta") or {}
    cats = catalog.get("categories") or []
    groups = list(catalog.get("groups") or [])
    for c in cats:
        g = c.get("group") or ""
        if g and g not in groups:
            groups.append(g)
    by_group: dict[str, list[dict]] = {g: [] for g in groups}
    for c in cats:
        by_group.setdefault(c.get("group") or "", []).append(c)

    parts = []
    parts.append('  <section id="staticDirectory" class="directory" aria-labelledby="dirTitle">')
    parts.append('    <div class="list-head">')
    parts.append('      <h2 id="dirTitle">03 · 전체 카테고리 정적 색인</h2>')
    parts.append(f'      <span>{len(cats)}개 카테고리 · JS 없이 열리는 카테고리 시트</span>')
    parts.append("    </div>")
    parts.append(
        f'    <p class="dir-lead">한·일 AI 추천 {len(cats)}개 카테고리를 대분류별로 정리했습니다. '
        "각 링크는 JavaScript 없이도 읽히는 정적 HTML 페이지로 연결되며, 한국·일본 TOP 10 실측 표와 "
        "측정 주·기준일을 담고 있습니다. "
        f"{esc(FIXED_DISCLOSURE)} · "
        f'{esc(edition_line(meta, "ko"))} / {esc(edition_line(meta, "ja"))} 캐시 · 예시 가격은 시뮬레이션입니다.</p>'
    )
    for g in groups:
        items = by_group.get(g) or []
        if not items:
            continue
        lis = "".join(
            f'<li><a href="c/{esc(c["key"])}.html">{esc(c.get("name_ko") or c["key"])}</a>'
            f'<span class="dir-ja">{esc(c.get("name_ja") or "")}</span></li>'
            for c in items
        )
        parts.append(f'    <div class="dir-group">')
        parts.append(f'      <h3>{esc(g)} <small>{len(items)}</small></h3>')
        parts.append(f'      <ul class="dir-list">{lis}</ul>')
        parts.append("    </div>")
    parts.append("  </section>")
    return "\n".join(parts)


def build_sitemap(catalog: dict, lastmod: str) -> str:
    cats = catalog.get("categories") or []
    lines = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">',
        "  <url>",
        f"    <loc>{SITE_URL}/</loc>",
        f"    <lastmod>{lastmod}</lastmod>",
        "    <changefreq>weekly</changefreq>",
        "    <priority>1.0</priority>",
        "  </url>",
    ]
    for c in cats:
        key = c["key"]
        lines += [
            "  <url>",
            f"    <loc>{SITE_URL}/c/{key}.html</loc>",
            f"    <lastmod>{lastmod}</lastmod>",
            "    <changefreq>weekly</changefreq>",
            "    <priority>0.8</priority>",
            "  </url>",
        ]
    lines.append("</urlset>")
    return "\n".join(lines) + "\n"


START_MARK = "<!-- STATIC_DIRECTORY:START -->"
END_MARK = "<!-- STATIC_DIRECTORY:END -->"


def inject_directory(index_path: Path, directory_html: str) -> bool:
    text = index_path.read_text(encoding="utf-8")
    if START_MARK not in text or END_MARK not in text:
        print("  ! index.html 에 STATIC_DIRECTORY 마커가 없어 색인 주입을 건너뜁니다", file=sys.stderr)
        return False
    a = text.index(START_MARK) + len(START_MARK)
    b = text.index(END_MARK)
    if b < a:
        print("  ! index.html STATIC_DIRECTORY 마커 순서가 잘못되었습니다", file=sys.stderr)
        return False
    new_text = text[:a] + "\n" + directory_html + "\n  " + text[b:]
    if new_text != text:
        index_path.write_text(new_text, encoding="utf-8")
        return True
    return False


def main() -> int:
    root = Path(__file__).resolve().parent.parent
    ap = argparse.ArgumentParser(description="역전영수증 정적 카테고리 페이지·sitemap·index 색인 생성")
    ap.add_argument("--catalog", default=str(root / "data" / "catalog.json"), help="입력 catalog.json 경로")
    ap.add_argument("--out", default=str(root / "c"), help="c/*.html 출력 디렉터리")
    ap.add_argument("--sitemap", default=str(root / "sitemap.xml"), help="sitemap.xml 출력 경로")
    ap.add_argument("--index", default=str(root / "index.html"), help="색인을 주입할 index.html 경로")
    ap.add_argument("--lastmod", default=DEFAULT_LASTMOD, help="sitemap lastmod (YYYY-MM-DD)")
    ap.add_argument("--no-index", action="store_true", help="index.html 색인 주입 생략")
    args = ap.parse_args()

    cat_path = Path(args.catalog)
    catalog = json.loads(cat_path.read_text(encoding="utf-8"))
    cats = catalog.get("categories") or []
    meta = catalog.get("meta") or {}
    if not cats:
        print("catalog.json 에 categories 가 없습니다", file=sys.stderr)
        return 1

    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)

    keys = set()
    skipped_slug = 0
    for c in cats:
        key = c["key"]
        if not re.fullmatch(r"[a-z0-9-]+", key):
            print(f"  ! 안전하지 않은 key 건너뜀: {key!r}", file=sys.stderr)
            continue
        keys.add(key)
        (out_dir / f"{key}.html").write_text(build_category_page(c, meta), encoding="utf-8")
        for lang in ("ko", "ja"):
            for r in (((c.get("top10") or {}).get(lang) or {}).get("rankings") or []):
                if not brand_url(lang, r.get("slug")):
                    skipped_slug += 1

    # 이전 실행에서 남은 고아 페이지 정리 (catalog 에 없는 key)
    removed = 0
    for p in out_dir.glob("*.html"):
        if p.stem not in keys:
            p.unlink()
            removed += 1

    sitemap_txt = build_sitemap(catalog, args.lastmod)
    Path(args.sitemap).write_text(sitemap_txt, encoding="utf-8")
    n_urls = sitemap_txt.count("<loc>")

    changed = False
    if not args.no_index:
        changed = inject_directory(Path(args.index), build_directory_html(catalog))

    print(f"built {len(keys)} category pages -> {out_dir}")
    print(f"sitemap: {n_urls} urls -> {args.sitemap} (lastmod {args.lastmod})")
    print(f"index directory: {'updated' if changed else ('skipped' if args.no_index else 'unchanged')}")
    if removed:
        print(f"removed {removed} orphan pages")
    if skipped_slug:
        print(f"brand links skipped (unverified slug chars): {skipped_slug}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
