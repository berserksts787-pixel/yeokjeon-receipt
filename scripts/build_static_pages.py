#!/usr/bin/env python3
"""역전영수증 (Yeokjeon Receipt) — 정적 카테고리 페이지 + 실측 발견 + index 정적 블록 빌더.

data/catalog.json (GenRank.com API v2 응답 스냅샷, 읽기 전용)과 data/fx.json 을 입력으로:

  1) c/{key}.html          — 157개 카테고리 정적 HTML (JS 없이도 검색엔진·AI 크롤러가 전체 내용을 읽음)
  2) sitemap.xml           — 메인 1 + 카테고리 157 = 158개 URL
  3) data/insights.json    — 157개 카테고리 × 3,140행 전수 실측 집계 (1위 표기 일치율, TOP10 교차 일치,
                             일본 TOP10 단독 관측 후보, 한쪽 AI 전용 브랜드, 한국 주간 급상승)
  4) index.html 의 마커 블록 주입 (모두 idempotent — 같은 입력이면 같은 바이트):
       <!-- STATIC_DIRECTORY:START/END --> 157개 카테고리 정적 색인 (+ GenRank.com KO/JA 카테고리 직링크)
       <!-- STATIC_INSIGHTS:START/END -->  157개 카테고리 실측 발견 섹션
       <!-- STATIC_VERDICT:START/END -->   기본 예시의 실제 판정·실측 근거·교차 프레임 (빌드 타임 계산)
       <!-- STATIC_RULE:START/END -->      기본 예시의 리펀드·세관 체크 결과
       <!-- STATIC_CROSS:START/END -->     카테고리 선택 + 교차 순위 근거 (기본 예시)
       <!-- STATIC_ALT:START/END -->       일본 TOP10 단독 관측 대체 후보 + 손익분기 가격 (기본 예시)
       <!-- STATIC_ACTIONS:START/END -->   다음 행동(일본 구매처/한국 최저가 검색) 링크 (기본 예시)

외부 API를 호출하지 않는다. catalog.json / fx.json 은 건드리지 않는다.

교차 표기 매칭 규칙 (한·일 브랜드 표기 오집계 방지):
  - 영문·숫자 토큰(3자 이상, 단위·일반어 제외)이 같은 이름에 등장하면 일치로 본다.
  - 영문 토큰에 연결된 한글·가나·한자 별칭(ALIASES)이 상대 이름에 있으면 일치로 본다.
  - 별칭 사전과 영문 토큰 어느 쪽으로도 확인되지 않으면 "표기 매칭 미확인"으로 표시하고
    단독 추천으로 단정하지 않는다.
  - ko 주간 v7.2 / ja 월간 v6.1 은 측정 주·버전이 달라 순위 차를 단정하지 않고
    "TOP10 관측 여부 참고 비교"로만 표기한다. "TOP10 밖 ≠ 추천 안 함 / 품질 낮음".

사용법:
  python3 scripts/build_static_pages.py
  python3 scripts/build_static_pages.py --lastmod 2026-12-27 --no-index
"""
from __future__ import annotations

import argparse
import hashlib
import html
import json
import re
import sys
import unicodedata
from datetime import date, timedelta
from pathlib import Path
from urllib.parse import quote, quote_plus

SITE_URL = "https://berserksts787-pixel.github.io/yeokjeon-receipt"
GENRANK_BASE = "https://www.genrank.com"
OG_IMAGE = SITE_URL + "/assets/og-yeokjeon-receipt.png"
DEFAULT_LASTMOD = "2026-12-28"
LANG_PREFIX = {"ko": "ko-kr", "ja": "ja-jp"}
LANG_LABEL = {"ko": "한국", "ja": "일본"}
DEFAULT_TITLE = "역전영수증 · 한·일 AI 쇼핑 & 공항 리펀드 판정기"

# 기본 예시 (index.html 입력 기본값과 동일: 일본 세전가 2700엔 · 한국가 21,900원 · 같은 매장 합계 5,400엔 ·
# 총 입국 구매액 $320 · 소비세 10% · 출국 전 미개봉 유지)
DEFAULT_CAT_KEY = "products-beauty-base-makeup"
DEFAULT_INPUT = {"jp": 2700, "kr": 21900, "bag": 5400, "usd": 320, "tax": 0.10, "open": False}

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

# ---------------------------------------------------------------------------
# 교차 표기 매칭 (영문 토큰 + 한글/가나/한자 별칭)
# ---------------------------------------------------------------------------
STOP_TOKENS = {
    "the", "and", "for", "pro", "plus", "max", "mini", "air", "set", "new",
    "pack", "white", "black", "series", "gen", "edition", "size", "premium",
    "ex", "sp", "na", "uv", "ii", "iii", "iv", "ring", "switch", "extreme",
    "deco", "apple", "mx", "neo", "dji", "pcx", "ezone", "100", "200", "300",
    "500", "45w", "20w", "65w", "wifi", "usb", "type", "color", "soft",
}

# 영문 단일 토큰 키 → 한국어/일본어(가나·한자) 표기 별칭.
# 영문 별칭은 단어 경계 검사 + 3자 이상, 한/일 별칭은 2자 이상만 유효.
ALIASES = {
    "tirtir": ["티르티르", "ティルティル"],
    "ohora": ["오호라", "オホーラ"],
    "torriden": ["토리든", "トリデン"],
    "medicube": ["메디큐브", "メディキューブ"],
    "innisfree": ["이니스프리", "イニスフリー"],
    "cosrx": ["코스알엑스"],
    "laneige": ["라네즈", "ラネージュ"],
    "anua": ["아누아"],
    "romand": ["로만드", "ロムアンド"],
    "roundlab": ["라운드랩", "ラウンドラブ"],
    "daiso": ["다이소", "ダイソー"],
    "uniqlo": ["유니클로", "ユニクロ"],
    "canon": ["캐논", "キヤノン"],
    "nikon": ["니콘", "ニコン"],
    "sony": ["소니", "ソニー"],
    "shiseido": ["시세이도", "資生堂"],
    "dhc": ["디에이치씨", "ディーエイチシー"],
    "yamaha": ["야마하", "ヤマハ"],
    "honda": ["혼다", "ホンダ"],
    "seiko": ["세이코", "セイコー"],
    "casio": ["카시오", "カシオ"],
    "citizen": ["시티즌", "シチズン"],
    "asics": ["아식스", "アシックス"],
    "mizuno": ["미즈노", "ミズノ"],
    "shimano": ["시마노", "シマノ"],
    "daiwa": ["다이와", "ダイワ"],
    "dyson": ["다이슨", "ダイソン"],
    "yonex": ["요넥스", "ヨネックス"],
    "panasonic": ["파나소닉", "パナソニック"],
    "sharp": ["샤프", "シャープ"],
    "toshiba": ["도시바", "東芝"],
    "hitachi": ["히타치", "日立"],
    "nitori": ["니토리", "ニトリ"],
    "samsung": ["삼성", "サムスン"],
    "nike": ["나이키", "ナイキ"],
    "adidas": ["아디다스", "アディダス"],
    "salomon": ["살로몬", "サロモン"],
    "anker": ["앤커", "アンカー"],
    "bose": ["보스", "ボーズ"],
    "logitech": ["로지텍", "ロジクール"],
    "logicool": ["로지텍", "ロジクール"],
    "switchbot": ["스위치봇"],
    "kate": ["케이트", "ケイト"],
    "cezanne": ["세잔느", "セザンヌ"],
    "sofina": ["소피나", "ソフィーナ"],
    "elixir": ["엘릭서", "エリクシール"],
    "pola": ["폴라", "ポーラ"],
    "haku": ["하쿠"],
    "orbis": ["오르비스", "オルビス"],
    "jins": ["진스", "ジンズ"],
    "toto": ["토토"],
    "lixil": ["리퀴실"],
    "sandisk": ["샌디스크", "サンディスク"],
    "bridgestone": ["브리지스톤", "ブリヂストン"],
    "mytrex": ["마이트렉스"],
    "aladdin": ["알라딘", "アラジン"],
    "pixel": ["픽셀", "ピクセル"],
    "aquos": ["아쿠오스"],
    "omron": ["오므론", "オムロン"],
    "suntory": ["산토리", "サントリー"],
    "asahi": ["아사히", "アサヒ"],
    "kirin": ["기린", "キリン"],
    "meiji": ["메이지"],
    "morinaga": ["모리나가"],
    "calbee": ["칼비"],
    "kikkoman": ["키코만"],
    "nissin": ["닛신", "日清"],
    "toyota": ["토요타", "トヨタ"],
    "nissan": ["닛산", "日産"],
    "suzuki": ["스즈키", "スズキ"],
    "mazda": ["마쓰다", "マツダ"],
    "subaru": ["스바루", "スバル"],
    "mitsubishi": ["미쓰비시", "三菱"],
    "daikin": ["다이킨", "ダイキン"],
    "zebra": ["제브라", "ゼブラ"],
    "pilot": ["파일럿", "パイロット"],
    "muji": ["무인양품", "無印良品"],
    "snowpeak": ["스노우피크", "スノーピーク"],
    "coleman": ["콜맨", "コールマン"],
    "stanley": ["스탠리", "スタンレー"],
    "garmin": ["가민", "ガーミン"],
    "airpods": ["에어팟"],
    "galaxy": ["갤럭시", "ギャラクシー"],
    "macbook": ["맥북"],
    "lenovo": ["레노버", "レノボ"],
    "dell": ["델"],
    "brother": ["브라더", "ブラザー"],
    "epson": ["엡손", "エプソン"],
    "echo": ["에코", "エコー"],
    "kindle": ["킨들", "キンドル"],
    "kobo": ["코보"],
    "fujifilm": ["후지필름", "フジフイルム"],
    "ricoh": ["리코", "リコー"],
    "leica": ["라이카", "ライカ"],
    "sigma": ["시그마", "シグマ"],
    "tamron": ["탐론", "タムロン"],
    "nintendo": ["닌텐도", "ニンテンドー"],
    "playstation": ["플레이스테이션", "プレイステーション"],
    "xbox": ["엑스박스"],
    "microsoft": ["마이크로소프트", "マイクロソフト"],
    "razer": ["레이저"],
    "corsair": ["커세어"],
    "asus": ["에이수스", "エイスー"],
    "acer": ["에이서", "エイサー"],
    "xiaomi": ["샤오미", "シャオミ"],
    "huawei": ["화웨이", "ファーウェイ"],
    "motorola": ["모토로라"],
    "olay": ["올레이"],
    "loreal": ["로레알", "ロレアル"],
    "maybelline": ["메이블린", "メイベリン"],
    "clio": ["클리오"],
    "hera": ["헤라"],
    "iope": ["아이오페"],
    "sulwhasoo": ["설화수"],
    "missha": ["미샤"],
    "etude": ["에뛰드"],
    "skin1004": ["스킨천사"],
    "numbuzin": ["넘버즈인"],
    "isntree": ["이즈앤트리"],
    "abib": ["아비브"],
    "aestura": ["에스트라"],
    "kundal": ["쿤달"],
    "elastine": ["엘라스틴"],
    "ryo": ["려"],
    "goodal": ["구달"],
    "manyo": ["마녀공장"],
    "dalba": ["달바", "ダルバ"],
    "belif": ["빌리프"],
    "primera": ["프리메라"],
    "hanyul": ["한율"],
    "mamonde": ["마몽드"],
    "holika": ["홀리카홀리카"],
    "peripera": ["페리페라"],
    "dasique": ["데이지크"],
    "amuse": ["아뮤즈"],
    "hince": ["힌스"],
    "wakemake": ["웨이크메이크"],
    "espoir": ["에스쁘아"],
    "banila": ["바닐라코"],
    "tonymoly": ["토니모리"],
    "mediheal": ["메디힐"],
    "apieu": ["어퓨"],
    "milktouch": ["밀크터치"],
    "laka": ["라카"],
    "fwee": ["퓌"],
    "celimax": ["셀리맥스"],
    "skinfood": ["스킨푸드"],
    "newbalance": ["뉴발란스", "ニューバランス"],
    "underarmour": ["언더아머", "アンダーアーマー"],
    "northface": ["노스페이스", "ノースフェイス"],
    "patagonia": ["파타고니아", "パタゴニア"],
    "columbia": ["컬럼비아", "コロンビア"],
    "blackyak": ["블랙야크"],
    "montbell": ["몽벨", "モンベル"],
    "eider": ["아이더"],
    "nepa": ["네파"],
    "descente": ["데상트", "デサント"],
    "fila": ["휠라"],
    "puma": ["푸마", "プーマ"],
    "reebok": ["리복", "リーボック"],
    "converse": ["컨버스", "コンバース"],
    "vans": ["반스", "ヴァンズ"],
    "crocs": ["크록스", "クロックス"],
    "birkenstock": ["버켄스탁", "ビルケンシュトック"],
    "clarks": ["클락스"],
    "zara": ["자라"],
    "stussy": ["스투시"],
    "carhartt": ["카하트"],
    "dickies": ["디키즈"],
    "champion": ["챔피언"],
    "coach": ["코치"],
    "gucci": ["구찌", "グッチ"],
    "prada": ["프라다", "プラダ"],
    "miumiu": ["미우미우"],
    "loewe": ["로에베"],
    "celine": ["셀린느"],
    "dior": ["디올", "ディオール"],
    "chanel": ["샤넬", "シャネル"],
    "hermes": ["에르메스"],
    "cartier": ["카르티에", "カルティエ", "까르띠에"],
    "rolex": ["롤렉스", "ロレックス"],
    "omega": ["오메가", "オメガ"],
    "tissot": ["티쏘"],
    "swatch": ["스와치"],
    "amazon": ["아마존", "アマゾン"],
    "wacom": ["와콤"],
    "canva": ["캔바"],
    "ikea": ["이케아", "イケア"],
    "lowya": ["로위아"],
    "thermos": ["서모스", "サーモス"],
    "zojirushi": ["조지루시", "象印"],
    "balmuda": ["발뮤다", "バルミューダ"],
    "recolte": ["레콜테", "レコルト"],
    "shiro": ["시로"],
    "celvoke": ["셀복크"],
    "addiction": ["어딕션", "アディクション"],
    "lunasol": ["루나솔", "ルナソル"],
    "majolica": ["마죠리카", "マジョリカ"],
    "visee": ["비세", "ヴィセ"],
    "kose": ["고세", "コーセー"],
    "albion": ["알비온", "アルビオン"],
    "dejavu": ["데자뷰", "デジャヴ"],
    "fujiko": ["후지코", "フジコ"],
    "canmake": ["캔메이크", "キャンメイク"],
    "mudspa": ["머드스파"],
    "ottogi": ["오뚜기"],
    "nongshim": ["농심"],
    "lotte": ["롯데"],
    "haitai": ["해태"],
    "binggrae": ["빙그레"],
    "orion": ["오리온"],
    "emart": ["이마트"],
    "coupang": ["쿠팡"],
    "costco": ["코스트코", "コストコ"],
    "listerine": ["리스테린", "リステリン"],
    "colgate": ["콜게이트", "コルゲート"],
    "sensodyne": ["센소다인", "センソダイン"],
    "gillette": ["질레트", "ジレット"],
    "schick": ["쉬크", "シック"],
    "braun": ["브라운", "ブラウン"],
    "philips": ["필립스", "フィリップス"],
    "oralb": ["오랄비"],
    "downy": ["다우니", "ダウニー"],
    "ariel": ["아리엘", "アリエール"],
    "pigeon": ["피존", "ピジョン"],
    "medela": ["메델라"],
    "combi": ["콤비", "コンビ"],
    "aprica": ["아프리카", "アップリカ"],
    "graco": ["그라코"],
    "chicco": ["치코", "チッコ"],
    "pampers": ["팸퍼스", "パンパース"],
    "huggies": ["하기스", "ハギーズ"],
    "moony": ["무니", "ムーニー"],
    "merries": ["메리즈", "メリーズ"],
    "purina": ["퓨리나", "ピュリナ"],
    "orijen": ["오리젠", "オリジン"],
    "acana": ["아카나"],
    "royalcanin": ["로얄캐닌", "ロイヤルカナン"],
    "ciao": ["차오"],
    "irobot": ["아이로봇", "アイロボット"],
    "roomba": ["룸바", "ルンバ"],
    "hanssem": ["한샘"],
    "iloom": ["일룸"],
    "acebed": ["에이스침대"],
    "simons": ["시몬스"],
    "tempur": ["템퍼", "テンピュール"],
    "3m": ["쓰리엠"],
    "goodsmile": ["good smile", "グッドスマイル", "굿스마일"],
    "bandai": ["반다이", "バンダイ", "バンダイスピリッツ"],
    "jellycat": ["젤리캣", "ジェリーキャット"],
    "banpresto": ["반프레스토", "バンプレスト"],
    "barbie": ["바비", "バービー"],
    "pokemon": ["포켓몬", "ポケモン"],
    "takara": ["타카라", "タカラ"],
    "tamiya": ["타미야", "タミヤ"],
    "kotobukiya": ["코토부키야", "コトブキヤ"],
    "steiff": ["슈타이프", "シュタイフ"],
    "hasegawa": ["하세가와", "ハセガワ"],
    "sanrio": ["산리오", "サンリオ"],
    "popmart": ["팝마트", "ポップマート"],
    "labubu": ["라부부", "ラブブ"],
    "melchan": ["메루짱", "メルちゃん"],
    "nishimatsuya": ["니시마쓰야", "西松屋"],
    "familiar": ["파밀리아", "ファミリア"],
    "mikihouse": ["미키하우스", "ミキハウス"],
    "petitbateau": ["쁘띠바토", "プチバトー"],
    "bornelund": ["보네룬드", "ボーネルンド"],
    "seiban": ["세이반", "セイバン"],
    "magformers": ["맥포머스", "マグフォーマー"],
    "toryburch": ["토리버치", "トリーバーチ"],
    "converse": ["컨버스", "コンバース"],
    "rockport": ["락포트", "ロックポート"],
    "regal": ["리갈", "リーガル"],
    "hushpuppies": ["허시파피", "ハッシュパピー"],
    "camper": ["캠퍼", "カンペール"],
    "moomin": ["무민", "ムーミン"],
    "disney": ["디즈니", "ディズニー"],
    "marvel": ["마블", "マーベル"],
    "lego": ["레고", "レゴ"],
    "holbein": ["홀베인", "ホルベイン"],
    "craypas": ["사쿠라크레파스", "サクラクレパス"],
    "kokuyo": ["코쿠요", "コクヨ"],
    "mitsubishi": ["미쓰비시", "三菱"],
    "tombow": ["톰보", "トンボ"],
    "pentel": ["펜텔", "ぺんてる"],
    "lamy": ["라미", "ラミー"],
    "midori": ["미도리", "ミドリ"],
    "pilot": ["파일럿", "パイロット"],
    "winsor": ["윈저", "ウィンザー"],
    "newton": ["뉴턴", "ニュートン"],
    "danielsmith": ["대니얼 스미스"],
    "shinhan": ["신한", "신한화구"],
    "morningglory": ["모닝글로리"],
    "ergotron": ["에르고트론", "エルゴトロン"],
    "curel": ["큐렐", "キュレル"],
    "naturie": ["나츄리에", "ナチュリエ"],
    "cosmedecorte": ["코스메데코르테", "コスメデコルテ"],
    "illiyoon": ["일리윤"],
    "laroche": ["라로슈포제", "ラ ロッシュ ポゼ", "ラロッシュポゼ"],
    "oliveyoung": ["올리브영"],
    "phonak": ["포낙", "フォナック"],
    "oticon": ["오티콘", "オーティコン"],
    "signia": ["시그니아", "シグニア"],
    "starkey": ["스타키", "スターキー"],
    "dexcom": ["덱스콤", "デックスコム"],
    "tylenol": ["타이레놀"],
    "loxin": ["록소닌", "ロキソニン"],
    "allegra": ["알레그라", "アレグラ"],
    "fanc": ["팡켈", "ファンケル"],
    "otsuka": ["오츠카", "大塚製薬"],
    "dianatura": ["디아나추라", "ディアナチュラ"],
    "naturemade": ["네이처메이드", "ネイチャーメイド"],
    "dailies": ["데일리즈", "デイリーズ"],
}

# 한쪽 AI TOP10 전용 브랜드 집계에서 제외하는 일반어·품목어·모델명 토큰
NON_BRAND_KEYS = {
    "electronics", "cream", "ultra", "day", "atobarrier", "evo", "link", "lite", "baby",
    "tokyo", "japan", "auto", "one", "select", "power", "snow", "suit", "bank", "fine",
    "bubble", "gps", "phev", "ssd", "portable", "mechanical", "value", "magic", "sky",
    "ice", "pet", "work", "pod", "duo", "bar", "dot", "s10", "apparel", "oled", "led",
    "amd", "ryzen", "kitten", "science", "diet", "indoor", "classic", "express", "bambino",
    "original", "bean", "brand", "coding", "age", "mle", "oasys", "castell", "faber",
    "galaxy", "sony", "samsung",
}
# 실측 카드에서 쓰는 대표 브랜드 표기 (없으면 키 대문자)
BRAND_LABEL = {
    "samsung": "Samsung", "daiso": "다이소", "roundlab": "Round Lab", "torriden": "Torriden",
    "aestura": "Aestura", "northface": "The North Face", "philips": "Philips",
    "adidas": "Adidas", "nike": "Nike", "clio": "CLIO", "tonymoly": "TONYMOLY",
    "panasonic": "Panasonic", "muji": "MUJI (無印良品)", "orbis": "ORBIS", "cezanne": "CEZANNE",
    "montbell": "mont-bell", "nitori": "Nitori", "shiseido": "SHISEIDO", "canmake": "CANMAKE",
    "pigeon": "Pigeon", "uniqlo": "UNIQLO", "suntory": "Suntory", "mitsubishi": "Mitsubishi",
    "honda": "Honda", "dior": "Dior", "elixir": "ELIXIR", "dhc": "DHC", "kate": "KATE",
    "schick": "Schick", "mizuno": "Mizuno", "amazon": "Amazon", "tirtir": "TIRTIR",
    "torriden": "Torriden", "innisfree": "innisfree", "medicube": "Medicube", "ohora": "ohora",
}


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


def _variant_ok(v: str) -> bool:
    n = _norm(v)
    if re.search(r"[a-z]", n):
        return len(n.replace(" ", "")) >= 3 and re.fullmatch(r"[a-z0-9' \-]+", n) is not None
    return len(n) >= 2


SAFE_ALIASES: dict[str, list[str]] = {}
for _k, _vs in ALIASES.items():
    _kk = _k.lower()
    if not re.fullmatch(r"[a-z0-9'\-]+", _kk) or len(_kk) < 3:
        continue
    SAFE_ALIASES[_kk] = [_norm(v) for v in _vs if _variant_ok(v)]


def variant_in(v: str, low: str) -> bool:
    if re.search(r"[a-z]", v):
        return re.search(r"(?<![a-z0-9])" + re.escape(v) + r"(?![a-z0-9])", low) is not None
    return v in low


def match_pair(a: str, b: str) -> bool:
    """두 제품/브랜드 이름이 같은 브랜드로 볼 수 있는지 (영문 토큰 또는 별칭 양방향)."""
    ka, kb = brand_keys(a), brand_keys(b)
    return bool(ka & kb)


def brand_keys(name: str) -> set:
    """이름에서 확인 가능한 브랜드 키: 영문 토큰 + 별칭 사전에 걸린 키."""
    ks = set(token_set(name))
    low = _norm(name)
    for k, vs in SAFE_ALIASES.items():
        for v in vs:
            if variant_in(v, low):
                ks.add(k)
                break
    return ks


def key_in_name(k: str, low: str) -> bool:
    if re.search(r"(?<![a-z0-9])" + re.escape(k) + r"(?![a-z0-9])", low):
        return True
    for v in SAFE_ALIASES.get(k, ()):
        if variant_in(v, low):
            return True
    return False


def brand_label(k: str) -> str:
    return BRAND_LABEL.get(k, k.upper() if k.isascii() else k)


def r10(cat: dict, lang: str) -> list:
    return (((cat.get("top10") or {}).get(lang) or {}).get("rankings") or [])


def fmt_int(n) -> str:
    try:
        return f"{int(round(float(n))):,}"
    except (TypeError, ValueError):
        return "0"


def rank_move(prev, rank) -> str:
    if prev is None:
        return "NEW"
    try:
        p, r = int(prev), int(rank)
    except (TypeError, ValueError):
        return "—"
    if p > r:
        return f"▲{p - r}"
    if p < r:
        return f"▼{r - p}"
    return "유지"


# ---------------------------------------------------------------------------
# 실측 집계
# ---------------------------------------------------------------------------
def analyze_category(cat: dict) -> dict:
    ko, ja = r10(cat, "ko"), r10(cat, "ja")
    ko_lows = [_norm(x.get("name")) for x in ko]
    ja_lows = [_norm(y.get("name")) for y in ja]

    match_count = 0
    ko_unmatched = []
    for x in ko:
        if any(match_pair(x.get("name", ""), y.get("name", "")) for y in ja):
            match_count += 1
        else:
            ko_unmatched.append(x)
    ja_unmatched = [y for y in ja if not any(match_pair(x.get("name", ""), y.get("name", "")) for x in ko)]
    r1_match = bool(ko and ja and match_pair(ko[0].get("name", ""), ja[0].get("name", "")))

    # 일본 TOP10에만 관측되는 후보: 영문 토큰/별칭으로 한국 TOP10에 없음을 확인할 수 있는 첫 항목
    ja_only = None
    unverified_candidate = None
    for y in ja:
        ks = brand_keys(y.get("name", ""))
        if not ks:
            if unverified_candidate is None:
                unverified_candidate = y
            continue
        if all(not key_in_name(k, low) for k in ks for low in ko_lows):
            ja_only = {
                "rank": y.get("rank"),
                "name": y.get("name"),
                "slug": y.get("slug"),
                "score": y.get("score"),
                "keys": sorted(ks),
                "verified": True,
            }
            break
    if ja_only is None:
        ref = ja[0] if ja else None
        if ref is not None:
            ja_only = {
                "rank": ref.get("rank"),
                "name": ref.get("name"),
                "slug": ref.get("slug"),
                "score": ref.get("score"),
                "keys": sorted(brand_keys(ref.get("name", ""))),
                "verified": False,
            }

    ko1 = ko[0] if ko else {}
    ja1 = ja[0] if ja else {}
    return {
        "match": match_count,
        "r1Match": r1_match,
        "ko1": {
            "name": ko1.get("name"), "slug": ko1.get("slug"), "score": ko1.get("score"),
            "prev": ko1.get("previous_rank"), "move": rank_move(ko1.get("previous_rank"), ko1.get("rank")),
        },
        "ja1": {"name": ja1.get("name"), "slug": ja1.get("slug"), "score": ja1.get("score")},
        "jaOnly": ja_only,
        "koUnmatchedKeys": sorted({k for x in ko_unmatched for k in brand_keys(x.get("name", ""))} - NON_BRAND_KEYS),
        "jaUnmatchedKeys": sorted({k for y in ja_unmatched for k in brand_keys(y.get("name", ""))} - NON_BRAND_KEYS),
    }


def compute_insights(catalog: dict, catalog_bytes: bytes) -> tuple[dict, dict]:
    cats = catalog.get("categories") or []
    meta = catalog.get("meta") or {}
    ed = meta.get("editions") or {}
    analyses: dict[str, dict] = {}
    r1_match = 0
    match_sum = 0
    zero_cats = []
    gainers = []
    ja_only_cats = 0
    ja_only_unverified = 0
    ko_brand_cats: dict[str, set] = {}
    ja_brand_cats: dict[str, set] = {}

    for c in cats:
        a = analyze_category(c)
        analyses[c["key"]] = a
        if a["r1Match"]:
            r1_match += 1
        match_sum += a["match"]
        if a["match"] == 0:
            zero_cats.append(c)
        if a["jaOnly"] and a["jaOnly"]["verified"]:
            ja_only_cats += 1
        elif a["jaOnly"]:
            ja_only_unverified += 1
        for k in a["koUnmatchedKeys"]:
            ko_brand_cats.setdefault(k, set()).add(c.get("name_ko") or c["key"])
        for k in a["jaUnmatchedKeys"]:
            ja_brand_cats.setdefault(k, set()).add(c.get("name_ko") or c["key"])
        for x in r10(c, "ko"):
            prev, rank = x.get("previous_rank"), x.get("rank")
            if isinstance(prev, (int, float)) and isinstance(rank, (int, float)) and prev > rank:
                if x.get("slug") and VERIFIED_BRAND_SLUG.match(x["slug"]):
                    brand_url = f"{GENRANK_BASE}/ko-kr/e/{quote(x['slug'], safe='')}"
                else:
                    brand_url = None
                gainers.append({
                    "key": c["key"], "name_ko": c.get("name_ko"), "cat_url": f"{SITE_URL}/c/{c['key']}.html",
                    "genrank_url": category_url_verified(c, "ko"),
                    "item": x.get("name"), "slug": x.get("slug"), "rank": int(rank), "prev": int(prev),
                    "gain": int(prev - rank), "score": x.get("score"), "brand_url": brand_url,
                })

    total = len(cats)
    r1_mismatch = total - r1_match

    zero_cats.sort(key=lambda c: -((c.get("ko") or {}).get("brands") or 0) - ((c.get("ja") or {}).get("brands") or 0))
    zero_top = []
    for c in zero_cats[:5]:
        a = analyses[c["key"]]
        zero_top.append({
            "key": c["key"], "name_ko": c.get("name_ko"), "name_ja": c.get("name_ja"),
            "ko1": a["ko1"]["name"], "ko1_score": a["ko1"]["score"],
            "ja1": a["ja1"]["name"], "ja1_score": a["ja1"]["score"],
            "ko1_url": _brand_link("ko", a["ko1"].get("slug")) or category_url_verified(c, "ko"),
            "ja1_url": _brand_link("ja", a["ja1"].get("slug")) or category_url_verified(c, "ja"),
            "ko_brands": (c.get("ko") or {}).get("brands"), "ja_brands": (c.get("ja") or {}).get("brands"),
            "ko_url": category_url_verified(c, "ko"), "ja_url": category_url_verified(c, "ja"),
            "page": f"c/{c['key']}.html",
        })

    # 역수입 역전: 일본 AI TOP3에 한국 브랜드가 관측된 카테고리 (signals.ja_top3_kr_brands)
    reversal_top = []
    for c in cats:
        sig = c.get("signals") or {}
        for h in sig.get("ja_top3_kr_brands") or []:
            leader = h.get("leader") or ""
            hit = next((r for r in r10(c, "ja") if r.get("name") == leader), None)
            if not hit and r10(c, "ja"):
                hit = r10(c, "ja")[0]
            if not hit:
                continue
            reversal_top.append({
                "key": c["key"], "name_ko": c.get("name_ko"), "name_ja": c.get("name_ja"),
                "brand": h.get("brand"), "leader": hit.get("name"), "rank": hit.get("rank"),
                "score": hit.get("score"), "slug": hit.get("slug"),
                "brand_url": _brand_link("ja", hit.get("slug")),
                "ko_url": category_url_verified(c, "ko"), "ja_url": category_url_verified(c, "ja"),
                "page": f"c/{c['key']}.html",
            })

    gainers.sort(key=lambda g: (-g["gain"], g["key"], g["rank"]))
    gainers_top = gainers[:5]

    def top_brands(store: dict[str, set], n: int = 5) -> list:
        items = sorted(store.items(), key=lambda kv: (-len(kv[1]), kv[0]))
        return [{
            "key": k, "label": brand_label(k), "count": len(v),
            "categories": sorted(v)[:5],
        } for k, v in items[:n]]

    insights = {
        "meta": {
            "source": "GenRank.com API v2 snapshot (data/catalog.json)",
            "catalog_md5": hashlib.md5(catalog_bytes).hexdigest(),
            "categories": total,
            "rows": sum(len(r10(c, "ko")) + len(r10(c, "ja")) for c in cats),
            "ko": {"edition": (ed.get("ko") or {}).get("week_start"), "version": (ed.get("ko") or {}).get("methodology_version"), "cadence": (ed.get("ko") or {}).get("cadence")},
            "ja": {"edition": (ed.get("ja") or {}).get("week_start"), "version": (ed.get("ja") or {}).get("methodology_version"), "cadence": (ed.get("ja") or {}).get("cadence")},
            "method": "영문·숫자 토큰(3자 이상, 단위·일반어 제외) + 한글·가나·한자 별칭 사전 매칭. 별칭·토큰으로 확인되지 않으면 '표기 매칭 미확인'.",
            "caveat": f"ko {(ed.get('ko') or {}).get('week_start')} {(ed.get('ko') or {}).get('cadence')} v{(ed.get('ko') or {}).get('methodology_version')} / ja {(ed.get('ja') or {}).get('week_start')} {(ed.get('ja') or {}).get('cadence')} v{(ed.get('ja') or {}).get('methodology_version')} — 측정 주·버전이 달라 'TOP10 관측 여부 참고 비교'이며 순위 차 단정이 아님. TOP10 밖이라도 추천하지 않는다거나 품질이 낮다는 뜻이 아님."
        },
        "r1": {"total": total, "match": r1_match, "mismatch": r1_mismatch, "mismatch_pct": round(r1_mismatch / total * 100, 1) if total else 0},
        "top10": {
            "avg_matched": round(match_sum / total, 2) if total else 0,
            "zero_categories": len(zero_cats),
            "zero_pct": round(len(zero_cats) / total * 100, 1) if total else 0,
        },
        "ja_only": {"categories": ja_only_cats, "unverified": ja_only_unverified},
        "zero_top": zero_top,
        "reversal_top": reversal_top,
        "gainers_top": gainers_top,
        "one_sided_brands": {"ko_only": top_brands(ko_brand_cats), "ja_only": top_brands(ja_brand_cats)},
        "categories": analyses,
    }
    return insights, analyses


# ---------------------------------------------------------------------------
# 정적 판정 (기본 예시)
# ---------------------------------------------------------------------------
def calc_verdict(jp: float, kr: float, bag: float, usd: float, tax: float, opened: bool, fx100: float) -> dict:
    fx = fx100 / 100.0
    jp_tax_in = jp * (1 + tax)
    bag_invalid = jp > 0 and bag < jp
    judge = (jp > 0 and kr > 0) and not bag_invalid
    eligible = (not bag_invalid) and bag >= 5000 and not opened
    refund = jp * tax if eligible else 0.0
    jp_eff = jp if eligible else jp_tax_in
    jp_eff_krw = jp_eff * fx
    jp_tax_in_krw = jp_tax_in * fx
    diff = kr - jp_eff_krw
    if judge:
        if abs(diff) < 300:
            stamp_cls, title = "stamp jp", f"가격 거의 동일 (±₩{fmt_int(abs(diff))})"
        elif diff > 0:
            stamp_cls, title = "stamp", f"일본 구매 유리 (+₩{fmt_int(diff)})"
        else:
            stamp_cls, title = "stamp warn", f"한국 구매 유리 (+₩{fmt_int(abs(diff))})"
    else:
        stamp_cls, title = "stamp jp", ""
    breakeven = kr / fx if eligible else kr / (fx * (1 + tax))
    notes, bad = [], False
    if opened:
        bad = True
        notes.append("여행 중 개봉·사용 시 소모품은 해당 영수증 전체 환급 취소 — 출국 전까지 미개봉 유지 필요")
    elif bag < 5000:
        bad = True
        notes.append(f"동일 매장·같은 날 세전 기준 ¥5,000 미달 — 세전 ¥{fmt_int(5000 - bag)} 더 담아야 리펀드 대상")
    else:
        notes.append(f"리펀드 조건 충족: 같은 매장·같은 날 세전 ¥{fmt_int(bag)} (≥¥5,000) · 수하물 위탁 전 공항 단말기 여권 스캔(90일 내)")
    if usd > 800:
        bad = True
        notes.append(f"한국 기본 면세 $800 초과 (+${fmt_int(usd - 800)}) · 자진신고 시 관세 30% 감면(20만 원 한도) / 미신고 적발 시 가산세 40%(2년 내 2회 이상 60%)")
        notes.append("별도 면세(1인): 술 2L·$400 / 담배 200개비 / 향수 100ml — 관세·부가세율은 품목별로 달라요")
    else:
        notes.append(f"한국 기본 면세 여유 ${fmt_int(800 - usd)} (1인 $800 이내) · 별도 면세: 술 2L·$400 / 담배 200개비 / 향수 100ml")
    return {
        "priced": jp > 0 and kr > 0, "judge": judge, "bag_invalid": bag_invalid, "mode": "before",
        "jp_pre": jp, "bag": bag,
        "stamp_cls": stamp_cls, "title": title, "eligible": eligible, "refund": refund, "jp_tax_in": jp_tax_in,
        "jp_eff_krw": jp_eff_krw, "jp_tax_in_krw": jp_tax_in_krw, "diff": diff if judge else 0.0,
        "breakeven": breakeven if judge else 0.0,
        "tax_status_label": "리펀드 후 세전가" if eligible else "소비세 포함 · 환급 불가",
        "bad": bad, "notes": notes, "jp_favorable": diff > 300, "tax": tax, "fx": fx,
    }

def _editions(insights: dict) -> dict:
    return insights["meta"]


def frame_label(a: dict, v: dict) -> tuple[str, str]:
    """v4: 현재 모드(BEFORE=한국 AI 1위 / AFTER=일본 AI TOP10 관측 후보)의 단일 판정 v 만으로 프레임을 만든다."""
    jo = a.get("jaOnly") or {}
    cand = ((jo.get("name") if jo else None) or ((a.get("ja1") or {}).get("name")) or "") if v.get("mode") == "after" else ((a.get("ko1") or {}).get("name") or "")
    who = ("AFTER 후보 " if v.get("mode") == "after" else "BEFORE 후보 ") + (cand or "")
    jo_txt = ""
    if jo.get("name") and jo.get("verified"):
        jo_txt = f" · JA TOP10 관측 · KO TOP10 미관측 후보: {jo['name']} (JA {jo['rank']}위 · 한국 AI TOP10엔 없음)"
    elif jo.get("name"):
        jo_txt = f" · 일본 AI TOP10 단독 관측 후보: {jo['name']} (표기 매칭 미확인)"
    if v.get("bag_invalid"):
        return ("합계 확인 필요", f"같은 매장 합계(¥{fmt_int(v.get('bag', 0))})는 상품 세전가(¥{fmt_int(v.get('jp_pre', 0))}) 이상이어야 합니다 — 합계를 맞추면 판정합니다")
    if not v.get("priced"):
        return ("가격 입력 후 판정", f"{who}의 일본·한국 가격을 입력해야 판정할 수 있어요{jo_txt}")
    if v["diff"] > 300:
        return ("일본에서 사면 유리", f"{who} 가격 계산 일본 +₩{fmt_int(v['diff'])} 유리 · 손익분기 ¥{fmt_int(v['breakeven'])} 이하이면 일본 구매 유리{jo_txt}")
    if v["diff"] < -300:
        return ("한국에서 구매 권장", f"{who} 가격 계산 한국 +₩{fmt_int(abs(v['diff']))} 유리 · 손익분기 ¥{fmt_int(v['breakeven'])} 이하이면 일본 구매 유리{jo_txt}")
    return ("가격 거의 동일", f"{who} 가격 차이 ±₩{fmt_int(abs(v['diff']))} (±₩300 이내) · 손익분기 ¥{fmt_int(v['breakeven'])}{jo_txt}")


def _has_batchim(word: str) -> bool:
    if not word:
        return False
    o = ord(word[-1])
    return 0xAC00 <= o <= 0xD7A3 and (o - 0xAC00) % 28 != 0


def _product_label(cat: dict, ja1name: str) -> str:
    if "クッション" in (ja1name or ""):
        return "쿠션"
    if "nails" in (cat.get("key") or "") or "ネイル" in (cat.get("name_ja") or ""):
        return "네일"
    if "masks" in (cat.get("key") or ""):
        return "마스크팩"
    return cat.get("name_ko") or "이 품목"


def _ja_ranking_info(cat: dict, name: str) -> dict:
    for r in r10(cat, "ja"):
        if r.get("name") == name:
            return r
    return {"name": name}


def _src_chip(url: str | None, label: str) -> str:
    if not url:
        return ""
    return f'<a class="src-chip" href="{esc(url)}" target="_blank" rel="noopener noreferrer">{esc(label)}</a>'


def build_reversal_fact(cat: dict, a: dict, ins: dict, v: dict) -> tuple[str, str]:
    """v4: '역수입 역전 팩트'는 순수 데이터 사실만 — 교차 상품 손익분기·조건부 이득 문구 금지. (main_html, fine)"""
    ed = ins["meta"]
    fine = (
        f'※ ko {esc(ed["ko"]["edition"])} 주간 v{esc(ed["ko"]["version"])} / ja {esc(ed["ja"]["edition"])} 월간 v{esc(ed["ja"]["version"])} '
        f'측정 주·버전 차이 · 표기 매칭 기준 참고 비교 · 예시 가격'
    )
    sig = cat.get("signals") or {}
    kr_brands = sig.get("ja_top3_kr_brands") or []
    jp_brands = sig.get("ko_top3_jp_brands") or []
    ko1 = a.get("ko1") or {}
    ja1 = a.get("ja1") or {}
    ja1name = ja1.get("name") or ""
    jo = a.get("jaOnly") or {}
    compare_txt = "가격을 각각 넣어 비교하세요"

    # 1) 일본 AI 1위가 한국 브랜드 (역수입 역전)
    for h in kr_brands:
        brand = h.get("brand") or ""
        leader = h.get("leader") or ""
        if brand and (leader == ja1name or (brand.lower() in ja1name.lower())):
            info = _ja_ranking_info(cat, leader or ja1name)
            link = _brand_link("ja", info.get("slug") or ja1.get("slug"))
            brand_html = (
                f'<a href="{esc(link)}" target="_blank" rel="noopener noreferrer">{esc(brand)}</a>' if link else esc(brand)
            )
            label = _product_label(cat, ja1name)
            particle = "이" if _has_batchim(label) else "가"
            return (
                f'일본 AI 1위로 민 {esc(label)}{particle} 한국 브랜드({brand_html}) — '
                f'한국 AI TOP10엔 없음 · {compare_txt}',
                fine,
            )

    # 2) 일본 TOP3에 한국 브랜드가 보이지만 1위는 다른 카테고리
    if kr_brands:
        h = kr_brands[0]
        brand = h.get("brand") or ""
        info = _ja_ranking_info(cat, h.get("leader") or "")
        link = _brand_link("ja", info.get("slug"))
        brand_html = (
            f'<a href="{esc(link)}" target="_blank" rel="noopener noreferrer">{esc(brand)}</a>' if link else esc(brand)
        )
        rank = info.get("rank") or 3
        return (
            f'일본 AI TOP{rank}에 한국 브랜드({brand_html}) · 일본 1위 {esc(ja1name)} — {compare_txt}',
            fine,
        )

    # 3) 한국 AI TOP3가 일본 브랜드를 미는 카테고리
    if jp_brands:
        names = []
        for h in jp_brands:
            b = h.get("brand")
            if b and b not in names:
                names.append(b)
        return (
            f'한국 AI TOP3도 일본 브랜드({"·".join(names)})를 민다 · 일본 1위 {esc(ja1name)} — {compare_txt}',
            fine,
        )

    # 4) 일본 TOP10에만 관측된 후보
    if jo.get("name"):
        jl = _brand_link("ja", jo.get("slug"))
        nm = f'<a href="{esc(jl)}" target="_blank" rel="noopener noreferrer">{esc(jo.get("name"))}</a>' if jl else esc(jo.get("name"))
        return (
            f'일본 AI TOP10 관측 후보 {nm} (JA {jo.get("rank")}위) — 한국 AI TOP10엔 없음 · {compare_txt}',
            fine,
        )

    if a.get("r1Match") and ko1.get("name"):
        return f'한·일 AI 1위는 모두 {esc(ko1.get("name"))} — 1위는 같아도 {compare_txt}', fine
    return (
        f'한국 1위 {esc(ko1.get("name"))} vs 일본 1위 {esc(ja1name)} · TOP10 브랜드 일치 {a.get("match", 0)}/10 — {compare_txt}',
        fine,
    )


def build_alt_inline(cat: dict, a: dict, ins: dict, v: dict) -> str:
    """영수증 안 1줄 일본 단독 대체 후보 + GenRank 직링크 + 손익분기."""
    jo = a.get("jaOnly") or {}
    ko1 = a.get("ko1") or {}
    be = fmt_int(v["breakeven"])
    if not jo.get("name"):
        return (
            f'한국 1위 <strong>{esc(ko1.get("name"))}</strong> · 손익분기 <strong>¥{be}</strong> 이하이면 일본 구매 유리 '
            f'{_src_chip(category_url_verified(cat, "ko"), "GenRank KO ↗")} {_src_chip(category_url_verified(cat, "ja"), "GenRank JA ↗")}'
        )
    jl = _brand_link("ja", jo.get("slug"))
    nm = f'<a href="{esc(jl)}" target="_blank" rel="noopener noreferrer">{esc(jo["name"])}</a>' if jl else esc(jo["name"])
    tag = "" if jo.get("verified") else " (표기 매칭 미확인 참고 후보)"
    src = _src_chip(jl or category_url_verified(cat, "ja"), "GenRank ↗")
    return (
        f'일본 단독 대체 후보 <strong>{nm}</strong> · JA {jo.get("rank")}위{tag} {src} · '
        f'<strong>¥{be}</strong> 이하이면 일본 구매 유리'
    )


def build_reversal_switch_html(cat: dict, a: dict, ins: dict, v: dict) -> str:
    """v4.1 BEFORE(한국 AI 1위) 상태의 BEFORE ↔ AFTER 역전 스위치 정적 HTML (기본 예시).
    JS renderReversalSwitch() 와 같은 문구·구조를 유지한다: 활성 후보 요약(rs-money)을 후보 이름 바로 아래 두고,
    대체품 소개(rs-rank)는 구분선 라벨(.rs-sublabel)로 분리한다. 환급 문구는 v['tax_status_label'] 하나만 쓴다."""
    ko1 = a.get("ko1") or {}
    ja1 = a.get("ja1") or {}
    jo = a.get("jaOnly") or {}
    usable = bool(jo.get("name") and jo.get("verified"))
    kl = _brand_link("ko", ko1.get("slug"))
    ko_name = f'<a href="{esc(kl)}" target="_blank" rel="noopener noreferrer">{esc(ko1.get("name"))}</a>' if kl else esc(ko1.get("name"))
    jl = _brand_link("ja", jo.get("slug") or ja1.get("slug"))
    ja_name = f'<a href="{esc(jl)}" target="_blank" rel="noopener noreferrer">{esc(jo.get("name") or ja1.get("name"))}</a>' if jl else esc(jo.get("name") or ja1.get("name"))
    jp = fmt_int(DEFAULT_INPUT["jp"]); kr = fmt_int(DEFAULT_INPUT["kr"]); eff = fmt_int(v["jp_eff_krw"]); be = fmt_int(v["breakeven"])
    tax_label = v.get("tax_status_label") or ("리펀드 후 세전가" if v.get("eligible") else "소비세 포함 · 환급 불가")
    diff = v["diff"]
    if diff > 300:
        head = "일본 구매 +₩" + fmt_int(diff)
    elif diff < -300:
        head = "한국 구매 +₩" + fmt_int(abs(diff))
    else:
        head = "가격 거의 동일 (±₩" + fmt_int(abs(diff)) + ")"
    ko_line = f"<strong>BEFORE 후보 {ko_name} 기준</strong>"
    cand = f'한국 AI 1위 {ko_name}'
    saving = '<div class="rs-saving" id="rsSaving" hidden></div>'
    head_html = f'<div class="rs-head"><span class="rs-badge" id="rsBadge">BEFORE</span> <span class="rs-cand" id="rsCand">{cand}</span></div>'
    if not usable:
        money = f'{ko_line} · ¥{jp} <span class="ex-badge">(예시 가격)</span> → 일본 실부담 ₩{eff} ({esc(tax_label)}) · 한국 구매가 ₩{kr} <span class="ex-badge">(예시 가격)</span> → {esc(v["title"])}'
        rank = f'이 카테고리는 일본 AI TOP10 단독 후보의 표기 매칭이 확인되지 않아 대체품 전환을 제공하지 않습니다 · JA 1위 {esc(ja1.get("name"))}'
        return (
            '<div class="reversal-switch" id="reversalSwitch" data-mode="before"><div class="rs-panel" id="rsPanel">'
            + head_html
            + f'<div class="rs-money" id="rsMoney">{money}</div>'
            + f'<div class="rs-rank" id="rsRank">{rank}</div>'
            + saving
            + '</div><button type="button" class="rs-toggle" id="reversalBtn" aria-pressed="false" disabled>일본 AI TOP10 단독 후보 매칭 없음</button></div>'
        )
    money = f'{ko_line} · ¥{jp} <span class="ex-badge">(예시 가격)</span> → 일본 실부담 ₩{eff} ({esc(tax_label)}) vs 한국 구매가 ₩{kr} <span class="ex-badge">(예시 가격)</span> → {head} · 손익분기 ¥{be}'
    rank = (
        '<span class="rs-sublabel">대체품 소개 · 별도 가격 입력</span> '
        f'일본 AI TOP10 관측 후보: {ja_name} (JA {jo.get("rank")}위 · KO TOP10 미관측 · 한국 AI TOP10엔 없음) '
        + _src_chip(category_url_verified(cat, "ja"), "GenRank JA ↗")
    )
    return (
        '<div class="reversal-switch" id="reversalSwitch" data-mode="before"><div class="rs-panel" id="rsPanel">'
        + head_html
        + f'<div class="rs-money" id="rsMoney">{money}</div>'
        + f'<div class="rs-rank" id="rsRank">{rank}</div>'
        + saving
        + '</div><button type="button" class="rs-toggle" id="reversalBtn" aria-pressed="false">일본 AI TOP10 관측 후보로 바꾸기 ⇄</button></div>'
    )


def build_static_verdict_html(cat: dict, a: dict, ins: dict, fx: dict) -> str:
    fx100 = round(float(fx.get("jpy_to_krw") or 8.2416) * 100, 2)
    d = DEFAULT_INPUT
    v = calc_verdict(d["jp"], d["kr"], d["bag"], d["usd"], d["tax"], d["open"], fx100)
    ed = ins["meta"]
    r1 = ins["r1"]
    tax_label = v.get("tax_status_label") or ("리펀드 후 세전가" if v["eligible"] else "소비세 포함 · 환급 불가")
    detail = (
        f"일본 실부담 ₩{fmt_int(v['jp_eff_krw'])} <span class=\"ex-badge\">(예시 가격)</span> ({esc(tax_label)})"
        f" · <strong class=\"be\">손익분기 ¥{fmt_int(v['breakeven'])}</strong>"
        f"<br>선결제 ¥{fmt_int(v['jp_tax_in'])} · 환급 ¥{fmt_int(v['refund'])}"
        f"{' (₩' + fmt_int(v['refund'] * v['fx']) + ')' if v['refund'] > 0 else ''}"
    )
    fact_main, _fact_fine = build_reversal_fact(cat, a, ins, v)
    switch_html = build_reversal_switch_html(cat, a, ins, v)
    note = (
        f"※ 예시 가격(시뮬레이션) · ko {esc(ed['ko']['edition'])} {esc(ed['ko']['cadence'])} v{esc(ed['ko']['version'])} / "
        f"ja {esc(ed['ja']['edition'])} {esc(ed['ja']['cadence'])} v{esc(ed['ja']['version'])} 측정 주·버전 차이 · 표기 매칭 기준 참고 비교 · "
        "AI 추천 순위(판매량·품질 순위 아님)"
    )
    ko_url = category_url_verified(cat, "ko")
    ja_url = category_url_verified(cat, "ja")
    evidence = (
        f'<strong>실측 근거</strong> · 1위 불일치 <strong>{r1["mismatch"]}/{r1["total"]}({r1["mismatch_pct"]}%)</strong>'
        f' · TOP10 일치 <strong>{a["match"]}/10</strong>'
        f' {_src_chip(ko_url, "GenRank KO ↗")} {_src_chip(ja_url, "GenRank JA ↗")}'
        f' · ko {esc(ed["ko"]["edition"][5:])} / ja {esc(ed["ja"]["edition"][5:])}'
        f' · <a href="#detailsInsights">실측 ↓</a>'
    )
    lk = _store_links(cat, a)

    def _sa(sa_id: str, name: str, url: str, ok: bool, need: str) -> str:
        if ok and url:
            return f'<a class="sa-link" id="{sa_id}" href="{esc(url)}" target="_blank" rel="noopener noreferrer">{esc(name)} ↗</a>'
        return f'<span class="sa-link" id="{sa_id}" aria-disabled="true">{esc(need)}</span>'

    quick = (
        '<div class="stamp-actions" id="stampActions">'
        + _sa("saDonki", lk["jp"][0][0], lk["jp"][0][1], lk["jp_ok"], "영문/일본어명 필요")
        + _sa("saRakuten", lk["jp"][1][0], lk["jp"][1][1], lk["jp_ok"], "영문/일본어명 필요")
        + _sa("saNaver", lk["kr"][0][0], lk["kr"][0][1], lk["kr_ok"], "한국어명 필요")
        + _sa("saCoupang", lk["kr"][1][0], lk["kr"][1][1], lk["kr_ok"], "한국어명 필요")
        + '<button type="button" class="sa-link sa-btn js-cart-add" id="stampCartBtn">캐리어에 담기</button>'
        + '</div>'
    )
    return (
        f'<div class="{v["stamp_cls"]}" id="stampBox">\n'
        f'          <div class="stamp-kicker">계산대 앞 10초 판정 · 2026-11-01 리펀드 반영</div>\n'
        f'          <div class="big" id="verdictTitle">{esc(v["title"])}</div>\n'
        f'          <div class="detail" id="verdictDetail">{detail}</div>\n'
        f'          <div class="reversal-fact" id="reversalFact"><span class="rf-k">역수입 역전 팩트</span><p class="rf-main" id="reversalMain">{fact_main}</p></div>\n'
        f'          {switch_html}\n'
        f'          {quick}\n'
        f'          <p class="evidence-line" id="evidenceLine">{evidence}</p>\n'
        f'          <p class="stamp-note" id="stampNote">{esc(note)}</p>\n'
        f'        </div>'
    )


def build_static_rule_html(cat: dict, fx: dict) -> str:
    fx100 = round(float(fx.get("jpy_to_krw") or 8.2416) * 100, 2)
    d = DEFAULT_INPUT
    v = calc_verdict(d["jp"], d["kr"], d["bag"], d["usd"], d["tax"], d["open"], fx100)
    notes = "".join(f'<div class="note">{esc(n)}</div>' for n in v["notes"])
    title = "RED FLAG · 환급/세관 주의" if v["bad"] else "GREEN · 리펀드·면세 통과"
    cls = "rule-box" if v["bad"] else "rule-box ok"
    return (
        f'<div class="{cls}" id="ruleBox">\n'
        f'          <strong id="ruleTitle">{esc(title)}</strong>\n'
        f'          <div id="ruleDetail">{notes}</div>\n'
        f'        </div>'
    )


HANGUL_RE = re.compile(r"[\uac00-\ud7a3]")


def _latin_brand_token(name: str) -> str:
    """v4.1: 한국어 상품명에서 일본 몰에 쓸 수 있는 영문 브랜드 토큰만 보수적으로 추출."""
    n = str(name or "")
    m = re.match(r"^([A-Za-z][A-Za-z0-9&+.\-]*)(?=\s|$)", n)
    if m:
        t = m.group(1)
        if len(t) >= 3 or (len(t) == 2 and t.isupper()):
            return t
    m = re.search(r"\(([A-Za-z][A-Za-z0-9&+.\- ]*)\)", n)
    if m and not HANGUL_RE.search(m.group(1)) and len(m.group(1).strip()) >= 2:
        return m.group(1).strip()
    return ""


def _jp_store_query(cat: dict, a: dict, mode: str) -> tuple[str, str]:
    """일본 쇼핑몰 검색어 — 한글 상품명을 그대로 넘기지 않는다.
    우선순위: ① JA 후보 상품명(AFTER) ② 영문 상품명(한글 없음) ③ 상품명 속 영문 브랜드 토큰 ④ 카테고리 日本語名. 없으면 빈 문자열(링크 비활성)."""
    if mode == "after":
        name = (a.get("jaOnly") or {}).get("name") or (a.get("ja1") or {}).get("name") or ""
        if name:
            return name, "JA 후보 상품명"
        if cat.get("name_ja"):
            return cat["name_ja"], "카테고리 日本語名"
        return "", ""
    ko_name = (a.get("ko1") or {}).get("name") or ""
    if ko_name and not HANGUL_RE.search(ko_name):
        return ko_name, "한국 후보 영문 상품명"
    tok = _latin_brand_token(ko_name)
    if tok:
        return tok, "한국 후보 영문 브랜드"
    if cat.get("name_ja"):
        return cat["name_ja"], "카테고리 日本語名 · 상품 일본어명 없음"
    return "", ""


def _kr_store_query(cat: dict, a: dict, mode: str) -> tuple[str, str]:
    """한국 쇼핑몰 검색어 — 한국어/영문 브랜드를 유지한다."""
    if mode == "after":
        name = (a.get("jaOnly") or {}).get("name") or (a.get("ja1") or {}).get("name") or ""
        tok = _latin_brand_token(name)
        if tok:
            return tok, "JA 후보 영문 브랜드"
        if cat.get("name_ko"):
            return cat["name_ko"], "카테고리 한국어명"
        return "", ""
    ko_name = (a.get("ko1") or {}).get("name") or cat.get("name_ko") or ""
    if ko_name:
        return ko_name, "한국 후보 상품명"
    return "", ""


def _store_links(cat: dict, a: dict, mode: str = "before") -> dict:
    """v4.1: 모드별 후보의 검색어를 쓰되, 일본 몰에는 일본어/영문 검색어만 넣는다."""
    q_ja, q_ja_src = _jp_store_query(cat, a, mode)
    q_ko, q_ko_src = _kr_store_query(cat, a, mode)
    jp_ok = bool(q_ja)
    kr_ok = bool(q_ko)
    return {
        "q_ja": q_ja, "q_ko": q_ko, "q_ja_src": q_ja_src, "q_ko_src": q_ko_src, "jp_ok": jp_ok, "kr_ok": kr_ok,
        "jp": [
            ("돈키호테", f"https://www.donki.com/search/?q={quote_plus(q_ja)}" if jp_ok else ""),
            ("라쿠텐", f"https://search.rakuten.co.jp/search/mall/{quote(q_ja, safe='')}/" if jp_ok else ""),
            ("아마존JP", f"https://www.amazon.co.jp/s?k={quote_plus(q_ja)}" if jp_ok else ""),
            ("Google 쇼핑", f"https://www.google.com/search?tbm=shop&q={quote_plus(q_ja)}" if jp_ok else ""),
        ],
        "kr": [
            ("네이버쇼핑", f"https://search.shopping.naver.com/search/all?query={quote_plus(q_ko)}" if kr_ok else ""),
            ("쿠팡", f"https://www.coupang.com/np/search?q={quote_plus(q_ko)}" if kr_ok else ""),
            ("올리브영", f"https://www.oliveyoung.co.kr/store/search/getSearchMain.do?query={quote_plus(q_ko)}" if kr_ok else ""),
        ],
    }


def _brand_link(lang: str, slug: str | None) -> str | None:
    slug = (slug or "").strip()
    if not slug or not VERIFIED_BRAND_SLUG.match(slug):
        return None
    return f"{GENRANK_BASE}/{LANG_PREFIX[lang]}/e/{quote(slug, safe='')}"


def build_static_cross_html(cat: dict, a: dict, catalog: dict, ins: dict, fx: dict | None = None) -> str:
    fx100 = round(float((fx or {}).get("jpy_to_krw") or 8.2416) * 100, 2)
    d = DEFAULT_INPUT
    v = calc_verdict(d["jp"], d["kr"], d["bag"], d["usd"], d["tax"], d["open"], fx100)
    # 157개 <option> 중복 블록을 제거하고 JS가 catalog.json으로 채운다(첫 HTML은 기본 카테고리 1개만).
    opts = f'<option value="{esc(cat["key"])}" selected>{esc(cat.get("name_ko") or cat["key"])} ({esc(cat.get("name_ja") or "")})</option>'
    ko1 = a["ko1"]
    ja1 = a["ja1"]
    jo = a.get("jaOnly") or {}
    ko_url = category_url_verified(cat, "ko")
    ja_url = category_url_verified(cat, "ja")
    kl = _brand_link("ko", ko1.get("slug"))
    jl = _brand_link("ja", ja1.get("slug"))
    r1_txt = "1위 일치" if a["r1Match"] else "1위 불일치"
    if jo:
        jo_txt = (
            f"JA TOP10 관측 · KO TOP10 미관측 후보: {esc(jo.get('name'))} (JA {jo.get('rank')}위) — "
            + ("한국 AI TOP10엔 없음(표기 매칭 확인)" if jo.get("verified") else "표기 매칭 미확인(단독 추천 단정 안 함)")
        )
    else:
        jo_txt = "JA TOP10 관측 · KO TOP10 미관측 후보 없음(표기 매칭 기준)"
    links = []
    links.append(f'<a href="c/{esc(cat["key"])}.html">카테고리 시트 →</a>')
    if ko_url:
        links.append(f'<a href="{esc(ko_url)}" target="_blank" rel="noopener noreferrer">GenRank KO 원본 ↗</a>')
    if ja_url:
        links.append(f'<a href="{esc(ja_url)}" target="_blank" rel="noopener noreferrer">GenRank JA 원본 ↗</a>')
    links.append('<a href="#detailsInsights">실측 발견 ↓</a>')
    ko_name = f'<a href="{esc(kl)}" target="_blank" rel="noopener noreferrer">{esc(ko1.get("name"))}</a>' if kl else esc(ko1.get("name"))
    ja_name = f'<a href="{esc(jl)}" target="_blank" rel="noopener noreferrer">{esc(ja1.get("name"))}</a>' if jl else esc(ja1.get("name"))
    frame_label_txt, frame_reason = frame_label(a, v)
    cross_ev = (
        f'<div class="frame-line" id="crossFrame" data-label="{esc(frame_label_txt)}"><span class="frame-badge">{esc(frame_label_txt)}</span> {esc(frame_reason)}</div>'
        f'<div class="cross-line"><strong>{esc(cat.get("name_ko"))}</strong> · TOP10 브랜드 표기 일치 <strong>{a["match"]}/10</strong> · {r1_txt}'
        f' {_src_chip(ko_url, "GenRank KO ↗")} {_src_chip(ja_url, "GenRank JA ↗")}'
        f' · ko {esc(ins["meta"]["ko"]["edition"])} 주간 v{esc(ins["meta"]["ko"]["version"])} / ja {esc(ins["meta"]["ja"]["edition"])} 월간 v{esc(ins["meta"]["ja"]["version"])}</div>'
        f'<div>한국 1위 {ko_name} (전주 대비 {esc(ko1.get("move"))}) {_src_chip(kl or ko_url, "GenRank KO ↗")}</div>'
        f'<div>일본 1위 {ja_name} {_src_chip(jl or ja_url, "GenRank JA ↗")}</div>'
        f'<div class="cross-note">{jo_txt}</div>'
        f'<div class="cross-links">{" · ".join(links)}</div>'
    )
    return (
        '<div class="cross-head">'
        '<label for="catSelect">교차 비교 카테고리</label>'
        f'<select id="catSelect" aria-label="교차 비교 카테고리 선택">{opts}</select>'
        '</div>\n'
        f'      <div id="crossEvidence" class="cross-evidence">{cross_ev}</div>'
    )


def build_alt_html(cat: dict, a: dict, ins: dict, fx: dict) -> str:
    """v4.1 BEFORE(한국 AI 1위) 상태 기본 예시: BEFORE 요약·손익분기는 BEFORE 후보 카드 안에
    'BEFORE 후보 <상품명> 기준' 문장으로 귀속하고, 대체품 소개는 구분선 라벨(.alt-sep)로 분리한다.
    대체 후보(AFTER)는 가격이 따로 필요하므로 미입력 안내만 표시한다 (교차 상품 가격 혼합 금지)."""
    fx100 = round(float(fx.get("jpy_to_krw") or 8.2416) * 100, 2)
    d = DEFAULT_INPUT
    v = calc_verdict(d["jp"], d["kr"], d["bag"], d["usd"], d["tax"], d["open"], fx100)
    ko1, ja1, jo = a["ko1"], a["ja1"], a.get("jaOnly") or {}
    kl = _brand_link("ko", ko1.get("slug"))
    jl = _brand_link("ja", ja1.get("slug"))
    jo_label = (
        "JA TOP10 관측 · KO TOP10 미관측 (한국 AI TOP10엔 없음 · 표기 매칭 확인)"
        if jo.get("verified") else "표기 매칭 미확인 참고 후보 (단독 추천 단정 안 함)"
    )
    orig_name = esc(ko1.get("name"))
    orig_html = f'<a href="{esc(kl)}" target="_blank" rel="noopener noreferrer">{orig_name}</a>' if kl else orig_name
    sub_name_raw = jo.get("name") or ja1.get("name")
    sub_name = esc(sub_name_raw)
    sub_html = f'<a href="{esc(jl)}" target="_blank" rel="noopener noreferrer">{sub_name}</a>' if jl else sub_name
    ko_url = category_url_verified(cat, "ko")
    ja_url = category_url_verified(cat, "ja")
    src_links = []
    if ko_url:
        src_links.append(f'<a href="{esc(ko_url)}" target="_blank" rel="noopener noreferrer">GenRank KO 카테고리 ↗</a>')
    if ja_url:
        src_links.append(f'<a href="{esc(ja_url)}" target="_blank" rel="noopener noreferrer">GenRank JA 카테고리 ↗</a>')
    tax_label = v.get("tax_status_label") or ("리펀드 후 세전가" if v.get("eligible") else "소비세 포함 · 환급 불가")
    be_ok = v["breakeven"]
    be_bad = d["kr"] / (v["fx"] * (1 + v["tax"]))
    be_html = (
        f'    <p class="alt-breakeven" id="altBreakeven"><strong>BEFORE 후보 {orig_name} 기준</strong> · 손익분기 일본 세전가 <strong>¥{fmt_int(be_ok)}</strong> — '
        f'리펀드 조건(같은 매장·같은 날 세전 ¥5,000 이상 · 미개봉) 충족 시 이 가격 이하이면 일본 구매 유리. '
        f'환급 불가(합계 미달·개봉) 시 손익분기 ¥{fmt_int(be_bad)}. 현재 입력 ¥{fmt_int(d["jp"])}는 {esc(v["title"])}.</p>\n'
    )
    body = (
        '<div class="alt-grid">\n'
        '  <article class="alt-card" id="altOriginal">\n'
        f'    <div class="alt-tag">원래 후보 · 한국 AI TOP10 | 1위 {_src_chip(kl or ko_url, "GenRank KO ↗")}</div>\n'
        f'    <h3>{orig_html}</h3>\n'
        f'    <p class="alt-sub">KO 전주 대비: {esc(ko1.get("move"))} · ¥{fmt_int(d["jp"])} <span class="ex-badge">(예시 가격)</span> / ₩{fmt_int(d["kr"])} <span class="ex-badge">(예시 가격)</span> 기준</p>\n'
        f'    <div class="alt-receipt">일본 실부담 ₩{fmt_int(v["jp_eff_krw"])} ({esc(tax_label)}) → <strong>{esc(v["title"])}</strong></div>\n'
        + be_html +
        '  </article>\n'
        '  <article class="alt-card" id="altSubstitute">\n'
        '    <div class="alt-sep"><span>대체품 소개 · 가격은 AFTER에서 별도 입력</span></div>\n'
        f'    <div class="alt-tag">대체 후보 · {esc(jo_label)} | JA {jo.get("rank")}위 {_src_chip(jl or ja_url, "GenRank JA ↗")}</div>\n'
        f'    <h3>{sub_html}</h3>\n'
        f'    <p class="alt-sub">JA {jo.get("rank")}위 · JA TOP10 관측 · KO TOP10 미관측(한국 AI TOP10엔 없음) — {esc(sub_name_raw)}의 일본·한국 가격을 입력해야 판정할 수 있어요 (AFTER로 전환해 입력)</p>\n'
        '    <div class="alt-receipt">가격 입력 후 판정</div>\n'
        '  </article>\n'
        '</div>\n'
        f'<p class="alt-meta" id="altMeta">가격은 후보별로 입력한 값을 그 후보에만 적용하며 실제 매장가가 아닙니다. 손익분기 = 한국 구매가 ÷ 적용 환율(100 JPY = ₩{fx100}). '
        f'측정 주·버전 차이(ko {esc(ins["meta"]["ko"]["edition"])} 주간 v{esc(ins["meta"]["ko"]["version"])} / ja {esc(ins["meta"]["ja"]["edition"])} 월간 v{esc(ins["meta"]["ja"]["version"])})로 '
        f'<strong>TOP10 관측 여부 참고 비교</strong>이며 순위 차 단정이 아닙니다. TOP10 밖이라도 추천하지 않거나 품질이 낮다는 뜻이 아닙니다. '
        f'{" · ".join(src_links)}</p>'
    )
    return '<div id="altBody">' + body + '</div>'


def build_actions_html(cat: dict, a: dict) -> str:
    lk = _store_links(cat, a)

    def links(arr, ok: bool, need: str) -> str:
        if ok:
            return "".join(
                f'<a class="na-link" href="{esc(u)}" target="_blank" rel="noopener noreferrer">{esc(n)} ↗</a>'
                for n, u in arr if u
            )
        return "".join(f'<span class="na-link" aria-disabled="true">{esc(n)} · {esc(need)}</span>' for n, _ in arr)

    q_ja = (
        f'<strong>{esc(lk["q_ja"])}</strong> <span class="na-src">({esc(lk["q_ja_src"])})</span>'
        if lk["q_ja"] else '<span class="na-src">영문/일본어명 필요 — 일본어·영문 상품명이 없어 일본 몰 검색을 비활성화했습니다</span>'
    )
    q_ko = (
        f'<strong>{esc(lk["q_ko"])}</strong> <span class="na-src">({esc(lk["q_ko_src"])})</span>'
        if lk["q_ko"] else '<span class="na-src">한국어명 필요</span>'
    )
    jp = links(lk["jp"], lk["jp_ok"], "영문/일본어명 필요")
    kr = links(lk["kr"], lk["kr_ok"], "한국어명 필요")
    return '<div id="naBody">' + (
        f'<div class="na-query">일본 검색어: {q_ja} · 한국 검색어: {q_ko}</div>\n'
        '<div class="na-grid">\n'
        f'  <div class="na-group"><div class="na-label">일본 구매처 검색 (새 창)</div><div class="na-links">{jp}</div></div>\n'
        f'  <div class="na-group"><div class="na-label">한국 최저가 비교 (새 창)</div><div class="na-links">{kr}</div></div>\n'
        '  <div class="na-group"><div class="na-label">이 영수증 이어가기</div><div class="na-links">'
        '<button type="button" class="na-link na-btn" id="cartAddBtn">내 장바구니에 담기 ($800 누적)</button>'
        '<a class="na-link" href="#cartSection">공항 리펀드 체크리스트 &amp; .ics 알림</a>'
        '</div></div>\n'
        '</div>'
    ) + '</div>'


def _hist_top10_obs(ko_history: dict, key: str, slug: str):
    """v5.2: KO v7 4회차 히스토리에서 해당 항목이 TOP10 안에 든 회차 수(관측 없으면 None)."""
    cats = (ko_history or {}).get("categories") or {}
    c = cats.get(key) or {}
    if not slug:
        return None
    for e in c.get("e") or []:
        if e.get("s") == slug:
            r = e.get("r") or []
            if not r:
                return None
            return sum(1 for x in r if isinstance(x, (int, float)) and x <= 10)
    return None


def build_insights_html(ins: dict, ko_history: dict = None) -> str:
    r1 = ins["r1"]
    t10 = ins["top10"]
    jo = ins["ja_only"]
    m = ins["meta"]
    out = []
    out.append('  <section id="staticInsights" class="insights" aria-labelledby="insightsTitle">')
    out.append('    <div class="list-head">')
    out.append('      <h2 id="insightsTitle">02 · 157개 카테고리 실측 발견 — 한·일 AI가 엇갈린 지점</h2>')
    out.append(f'      <span>catalog.json {m["categories"]}개 × {m["rows"]:,}행 전수 집계 · <a href="https://www.genrank.com" target="_blank" rel="noopener noreferrer">GenRank.com API v2 ↗</a> 스냅샷</span>')
    out.append('    </div>')
    out.append(
        f'    <p class="dir-lead">키워드 추측이 아니라 <strong>실제 API 응답 {m["rows"]:,}행을 전수 집계</strong>한 값입니다. '
        f'표기 매칭은 영문·숫자 토큰과 한글·가나·한자 별칭 사전으로 확인하고, 확인되지 않으면 ‘표기 매칭 미확인’으로 남깁니다. '
        f'측정 주·버전이 다른 두 인덱스(ko {esc(m["ko"]["edition"])} 주간 v{esc(m["ko"]["version"])} / ja {esc(m["ja"]["edition"])} 월간 v{esc(m["ja"]["version"])})라 '
        f'<strong>TOP10 관측 여부 참고 비교</strong>이며 순위 차 단정이 아닙니다. TOP10 밖이라도 추천하지 않거나 품질이 낮다는 뜻이 아닙니다.</p>'
    )
    out.append('    <div class="stat-row">')
    out.append(
        f'      <div class="stat"><span class="k">KO·JA 1위 표기 불일치</span><span class="v">{r1["mismatch"]} / {r1["total"]}</span>'
        f'<span class="d">{r1["mismatch_pct"]}% · 1위 일치 {r1["match"]}개</span></div>'
    )
    out.append(
        f'      <div class="stat"><span class="k">KO↔JA TOP10 평균 브랜드 일치</span><span class="v">{t10["avg_matched"]} / 10</span>'
        f'<span class="d">KO TOP10 항목 중 JA TOP10에 같은 브랜드가 관측된 수</span></div>'
    )
    out.append(
        f'      <div class="stat"><span class="k">TOP10 완전 별개 카테고리</span><span class="v">{t10["zero_categories"]}개</span>'
        f'<span class="d">{t10["zero_pct"]}% · 표기 매칭 기준</span></div>'
    )
    out.append(
        f'      <div class="stat"><span class="k">일본 TOP10에만 관측 후보 있는 카테고리</span><span class="v">{jo["categories"]} / {r1["total"]}</span>'
        f'<span class="d">표기 매칭 확인 {jo["categories"]}개 · 미확인 {jo["unverified"]}개</span></div>'
    )
    out.append('    </div>')

    # 먼저 보여 주는 '오?' 카드 3장 — 구체적 반전 사례
    out.append('    <div class="wow-grid">')
    rev = ins.get("reversal_top") or []
    if rev:
        rev_lis = []
        for x in rev[:3]:
            extra = []
            if x.get("brand_url"):
                extra.append(f'<a class="src-chip" href="{esc(x["brand_url"])}" target="_blank" rel="noopener noreferrer">GenRank ↗</a>')
            if x.get("page"):
                extra.append(f'<a href="{esc(x["page"])}">시트 →</a>')
            rev_lis.append(
                f'<li><strong>{esc(x.get("name_ko"))}</strong> JA {x.get("rank")}위 {esc(x.get("leader"))} '
                f'· <span class="wow-brand">{esc(x.get("brand"))}</span> {" ".join(extra)}</li>'
            )
        out.append(
            '      <article class="wow-card"><span class="wow-k">① 역수입 역전</span>'
            f'<h3>한국 브랜드인데 일본 AI TOP3에 뜬 {len(rev)}곳</h3>'
            f'<ul class="wow-list">{"".join(rev_lis)}</ul></article>'
        )
    if ins.get("gainers_top"):
        g = ins["gainers_top"][0]
        glinks = []
        if g.get("brand_url"):
            glinks.append(f'<a class="src-chip" href="{esc(g["brand_url"])}" target="_blank" rel="noopener noreferrer">GenRank 브랜드 ↗</a>')
        if g.get("genrank_url"):
            glinks.append(f'<a class="src-chip" href="{esc(g["genrank_url"])}" target="_blank" rel="noopener noreferrer">GenRank 카테고리 ↗</a>')
        glinks.append(f'<a href="{esc(g["cat_url"])}">카테고리 시트 →</a>')
        g_obs = _hist_top10_obs(ko_history, g["key"], g.get("slug"))
        g_obs_span = f' <span class="gain-obs">· 4회 중 TOP10 {g_obs}회</span>' if g_obs is not None else ''
        out.append(
            '      <article class="wow-card"><span class="wow-k">② 한국 주간 급상승 1위</span>'
            f'<h3>{esc(g["item"])} {g["prev"]}위 → {g["rank"]}위 <span class="gain-num">▲{g["gain"]}</span>{g_obs_span}</h3>'
            f'<p class="wow-sub">{esc(g["name_ko"])} · 점수 {g["score"]} · ko 주간 v{esc(m["ko"]["version"])} {" ".join(glinks)}</p></article>'
        )
    jb = ins["one_sided_brands"]["ja_only"]
    kb = ins["one_sided_brands"]["ko_only"]
    if jb and kb:
        jtxt = " · ".join(f'{esc(b["label"])} <strong>{b["count"]}개</strong>' for b in jb[:2])
        ktxt = " · ".join(f'{esc(b["label"])} <strong>{b["count"]}개</strong>' for b in kb[:2])
        out.append(
            '      <article class="wow-card"><span class="wow-k">③ 한쪽 AI TOP10에만 관측된 브랜드</span>'
            f'<h3>일본 AI: {jtxt} <span class="wow-vs">vs</span> 한국 AI: {ktxt}</h3>'
            f'<p class="wow-sub">카테고리 관측 수 기준 · GenRank.com API v2 스냅샷 · '
            f'<a href="#dirTitle">157개 카테고리 색인 ↓</a></p></article>'
        )
    out.append('    </div>')

    # ① 완전 별개 시장 TOP 5
    out.append('    <div class="insight-block">')
    out.append('      <h3>① TOP10 겹침 0/10 ‘별개 시장’ 후보 TOP 5 <small>별칭 사전 기준 일치 0/10 · 브랜드 풀 합계 큰 순</small></h3>')
    out.append('      <div class="insight-cards">')
    for z in ins["zero_top"]:
        # v5.1: KO·JA 원점수를 나란히 표시하지 않는다(점수 직접 비교·합산 금지). 순위·포함 여부와 회차 영구주소만.
        ko_ws, ja_ws = (m.get("ko") or {}).get("edition") or "", (m.get("ja") or {}).get("edition") or ""
        links = [f'<a href="{esc(z["page"])}">카테고리 시트 →</a>']
        if ko_ws:
            links.append(f'<a href="{esc(week_permalink("ko", ko_ws, z["key"]))}" target="_blank" rel="noopener noreferrer">KO w/{esc(week_code_of(ko_ws))} 영구주소 ↗</a>')
        if ja_ws:
            links.append(f'<a href="{esc(week_permalink("ja", ja_ws, z["key"]))}" target="_blank" rel="noopener noreferrer">JA w/{esc(week_code_of(ja_ws))} 영구주소 ↗</a>')
        out.append(
            '        <article class="ins-card">'
            f'<div class="ins-badge">일치 0/10 · 1위 불일치</div>'
            f'<h4>{esc(z["name_ko"])}</h4>'
            f'<div class="ins-vs"><span class="ins-side">KO 1위 <strong>{esc(z["ko1"])}</strong> {_src_chip(z.get("ko1_url"), "GenRank KO ↗")}</span>'
            f'<span class="ins-side">JA 1위 <strong>{esc(z["ja1"])}</strong> {_src_chip(z.get("ja1_url"), "GenRank JA ↗")}</span></div>'
            f'<div class="ins-meta">점수 비교 없이 TOP10 포함 여부만 · KO 브랜드 {fmt_int(z["ko_brands"])} / JA 브랜드 {fmt_int(z["ja_brands"])} · {" · ".join(links)}</div>'
            '</article>'
        )
    out.append('      </div>')
    out.append('    </div>')

    # ② 한쪽 AI TOP10에만 관측된 브랜드
    out.append('    <div class="insight-block">')
    out.append('      <h3>② 한쪽 AI TOP10에만 관측된 브랜드 TOP 5 <small>카테고리 관측 수 · 영문 토큰·별칭 매칭 기준</small></h3>')
    out.append('      <div class="insight-cols">')
    for side_key, side_title in (("ko_only", "한국 AI TOP10에만"), ("ja_only", "일본 AI TOP10에만")):
        out.append(f'        <div class="ins-col"><div class="ins-col-t">{side_title}</div><ol class="ins-rank">')
        for b in ins["one_sided_brands"][side_key]:
            cats_txt = " · ".join(b["categories"])
            out.append(
                f'<li><span class="rk">{b["count"]}개 카테고리</span> <strong>{esc(b["label"])}</strong> '
                f'<span class="ins-cats">예: {esc(cats_txt)}</span></li>'
            )
        out.append('        </ol></div>')
    out.append('      </div>')
    out.append('    </div>')

    # ③ 한국 주간 급상승 TOP 5
    out.append('    <div class="insight-block">')
    ko_m = (ins.get("meta") or {}).get("ko") or {}
    out.append(f'      <h3>③ 한국 주간 순위 급상승 TOP 5 <small>previous_rank → rank · ko {esc(ko_m.get("edition") or "")} 주간 v{esc(ko_m.get("version") or "")}</small></h3>')
    out.append('      <ol class="gain-list">')
    for g in ins["gainers_top"]:
        g_links = []
        if g["brand_url"]:
            g_links.append(f'<a href="{esc(g["brand_url"])}" target="_blank" rel="noopener noreferrer">GenRank 브랜드 페이지 ↗</a>')
        if g["genrank_url"]:
            g_links.append(f'<a href="{esc(g["genrank_url"])}" target="_blank" rel="noopener noreferrer">GenRank 카테고리 ↗</a>')
        g_links.append(f'<a href="{esc(g["cat_url"])}">카테고리 시트 →</a>')
        g_obs = _hist_top10_obs(ko_history, g["key"], g.get("slug"))
        g_obs_txt = f' · 4회 중 TOP10 {g_obs}회' if g_obs is not None else ''
        out.append(
            f'<li><div class="gain-top"><strong>{esc(g["item"])}</strong> — {esc(g["name_ko"])} '
            f'<span class="gain-num">▲{g["gain"]}</span> ({g["prev"]}위 → {g["rank"]}위 · 점수 {g["score"]}{g_obs_txt})'
            f' {_src_chip(g.get("brand_url") or g.get("genrank_url"), "GenRank ↗")}</div>'
            f'<div class="ins-meta">{" · ".join(g_links)}</div></li>'
        )
    out.append('      </ol>')
    out.append('    </div>')
    out.append(
        '    <p class="fine">집계 정의: ① “일치”는 KO TOP10 항목 이름과 JA TOP10 항목 이름 사이에 같은 영문·숫자 토큰(3자 이상) 또는 별칭(한글·가나·한자)이 있을 때만 셉니다. '
        '두 언어 표기 특성상 실제 같은 브랜드라도 표기가 다르면 일치로 잡히지 않을 수 있어 <strong>보수적</strong>이며, ‘0/10’은 “별칭 사전 기준으로 겹침이 확인된 브랜드가 없다”는 뜻으로 완전한 시장 분리를 증명하지 않습니다. '
        '② “한쪽 TOP10에만 관측”은 그 카테고리 TOP10 안에서만의 관측이며 다른 카테고리나 TOP10 밖에서 그 브랜드를 추천하지 않는다는 뜻이 아닙니다. '
        '③ 급상승은 한국 주간 인덱스가 제공하는 previous_rank 값 그대로이며 일본 월간 인덱스는 전월 순위를 제공하지 않아 비교하지 않습니다. '
        f'데이터 출처: <a href="https://www.genrank.com" target="_blank" rel="noopener noreferrer">GenRank.com</a> · {esc(FIXED_DISCLOSURE)}</p>'
    )
    out.append('  </section>')
    return "\n".join(out)


# ---------------------------------------------------------------------------
# 카테고리 정적 페이지 (c/*.html)
# ---------------------------------------------------------------------------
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
  .memo.cross { background: var(--paper); font-family: var(--mono); font-size: 11.5px; }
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
    wk_url = (det.get("url") or "").strip() or week_permalink(lang, ws, cat.get("key") or "")
    wc = det.get("week_code") or (week_code_of(ws) if ws else "")
    wk_link = (f' · <a class="week-link" href="{esc(wk_url)}" target="_blank" rel="noopener noreferrer">w/{esc(wc)} 영구주소 ↗</a>'
               if wc and wk_url else "")
    head = (
        f'<h2>{LANG_LABEL[lang]} AI 추천 TOP 10 '
        f'<span>{esc("ko" if lang == "ko" else "ja")} {esc(ws)} {esc(cad)} · v{esc(ver)}{wk_link}</span></h2>'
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
    ko_r = r10(cat, "ko")
    ja_r = r10(cat, "ja")
    ko1 = clip(ko_r[0].get("name"), 34) if ko_r else "-"
    ja1 = clip(ja_r[0].get("name"), 34) if ja_r else "-"
    return clean(
        f"{nk}({nj}) 한·일 AI 추천 TOP 10 비교. 한국 1위 {ko1}, 일본 1위 {ja1}. "
        f"{edition_line(meta, 'ko')} / {edition_line(meta, 'ja')} · "
        "AI 추천 순위이며 판매량·품질 순위 아님 · 출처 GenRank.com"
    )


def build_category_page(cat: dict, meta: dict, cross: dict) -> str:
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

    jo = cross.get("jaOnly") or {}
    if jo:
        jo_txt = (
            f'JA TOP10 관측 · KO TOP10 미관측 후보: {esc(jo.get("name"))} (JA {jo.get("rank")}위) — '
            + ("한국 AI TOP10엔 없음(표기 매칭 확인)" if jo.get("verified") else "표기 매칭 미확인(단독 추천 단정 안 함)")
        )
    else:
        jo_txt = "JA TOP10 관측 · KO TOP10 미관측 후보 없음(표기 매칭 기준)"
    cross_html = (
        '    <section class="memo cross" aria-label="교차 관측">'
        f'<div><strong>교차 관측</strong>TOP10 브랜드 표기 일치 {cross.get("match", 0)}/10 · 1위 '
        f'{"일치" if cross.get("r1Match") else "불일치"} · {jo_txt}</div>'
        f'<div><strong>참고</strong>{esc(ko_ed)} / {esc(ja_ed)} — 측정 주·버전이 달라 TOP10 관측 여부 참고 비교이며 순위 차 단정이 아님. '
        'TOP10 밖이라도 추천하지 않거나 품질이 낮다는 뜻이 아님.</div>'
        '</section>'
    )

    ko_url = category_url_verified(cat, "ko")
    ja_url = category_url_verified(cat, "ja")
    ctas = ['<a class="cta solid" href="../index.html">역전영수증 계산기에서 비교하기 →</a>']
    ctas.append('<a class="cta ghost" href="../index.html#cartSection">내 장바구니·저장함</a>')
    if ko_url:
        ctas.append(f'<a class="cta ghost" href="{esc(ko_url)}" target="_blank" rel="noopener noreferrer">KO 원본 카테고리 ↗</a>')
    if ja_url:
        ctas.append(f'<a class="cta ghost" href="{esc(ja_url)}" target="_blank" rel="noopener noreferrer">JA 원본 카테고리 ↗</a>')
    ko_det = ((cat.get("top10") or {}).get("ko") or {})
    ja_det = ((cat.get("top10") or {}).get("ja") or {})
    ko_wk = ko_det.get("url") or (week_permalink("ko", ko_det.get("week_start") or "", key) if ko_det.get("week_start") else None)
    ja_wk = ja_det.get("url") or (week_permalink("ja", ja_det.get("week_start") or "", key) if ja_det.get("week_start") else None)
    if ko_wk and WEEK_CODE_RE.match(str(ko_det.get("week_code") or week_code_of(ko_det.get("week_start") or "2026-12-27"))):
        ctas.append(f'<a class="cta ghost" href="{esc(ko_wk)}" target="_blank" rel="noopener noreferrer">KO w/{esc(ko_det.get("week_code") or week_code_of(ko_det.get("week_start") or ""))} 주차 영구주소 ↗</a>')
    if ja_wk and WEEK_CODE_RE.match(str(ja_det.get("week_code") or week_code_of(ja_det.get("week_start") or "2026-11-29"))):
        ctas.append(f'<a class="cta ghost" href="{esc(ja_wk)}" target="_blank" rel="noopener noreferrer">JA w/{esc(ja_det.get("week_code") or week_code_of(ja_det.get("week_start") or ""))} 주차 영구주소 ↗</a>')
    ctas.append('<a class="cta ghost" href="../index.html#staticDirectory">전체 157개 카테고리 색인</a>')

    details = f"기준일: {esc(ko_ed)} · {esc(ja_ed)} 캐시"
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
{cross_html}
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
    parts.append('      <h2 id="dirTitle">06 · 전체 카테고리 정적 색인</h2>')
    parts.append(f'      <span>{len(cats)}개 카테고리 · JS 없이 열리는 카테고리 시트 · GenRank.com 직링크 {len(cats) * 2}개</span>')
    parts.append("    </div>")
    parts.append(
        f'    <p class="dir-lead">한·일 AI 추천 {len(cats)}개 카테고리를 대분류별로 정리했습니다. '
        "각 항목은 JavaScript 없이도 읽히는 정적 HTML 페이지로 연결되며, 한국·일본 TOP 10 실측 표와 "
        "측정 주·기준일을 담고 있습니다. 함께 붙은 <strong>GenRank KO / JA</strong> 링크는 이 카테고리 순위가 나온 "
        "GenRank.com 원본 카테고리 페이지 직링크입니다. "
        f"{esc(FIXED_DISCLOSURE)} · "
        f'{esc(edition_line(meta, "ko"))} / {esc(edition_line(meta, "ja"))} 캐시 · 예시 가격은 시뮬레이션입니다.</p>'
    )
    for g in groups:
        items = by_group.get(g) or []
        if not items:
            continue
        lis = []
        for c in items:
            key = c["key"]
            sm = re.fullmatch(r"[a-z0-9-]+", key)
            ko_url = category_url_verified(c, "ko") if sm else None
            ja_url = category_url_verified(c, "ja") if sm else None
            src = ""
            if ko_url:
                src += f'<a class="dir-src" href="{esc(ko_url)}" target="_blank" rel="noopener noreferrer">GenRank KO ↗</a>'
            if ja_url:
                src += f'<a class="dir-src" href="{esc(ja_url)}" target="_blank" rel="noopener noreferrer">JA ↗</a>'
            lis.append(
                f'<li><a href="c/{esc(key)}.html">{esc(c.get("name_ko") or key)}</a>'
                f'<span class="dir-ja">{esc(c.get("name_ja") or "")}</span>{src}</li>'
            )
        parts.append(f'    <div class="dir-group">')
        parts.append(f'      <h3>{esc(g)} <small>{len(items)}</small></h3>')
        parts.append(f'      <ul class="dir-list">{"".join(lis)}</ul>')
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


def inject_between(index_path: Path, start_mark: str, end_mark: str, inner: str) -> tuple[bool, bool]:
    """마커 사이 내용을 inner 로 교체. 반환: (마커 존재, 변경 여부)."""
    text = index_path.read_text(encoding="utf-8")
    if start_mark not in text or end_mark not in text:
        return False, False
    a = text.index(start_mark) + len(start_mark)
    b = text.index(end_mark)
    if b < a:
        return False, False
    new_text = text[:a] + "\n" + inner + "\n  " + text[b:]
    if new_text != text:
        index_path.write_text(new_text, encoding="utf-8")
        return True, True
    return True, False


# ---------------------------------------------------------------------------
# v5: week permalinks · discovery spotlight · KO history static blocks
# ---------------------------------------------------------------------------
WEEK_CODE_RE = re.compile(r"^\d{4}-\d{2}$")


def week_code_of(ws: str) -> str:
    d = date.fromisoformat(ws) + timedelta(days=1)
    y, w, _ = d.isocalendar()
    return f"{y}-{w:02d}"


def week_permalink(lang: str, ws: str, key: str) -> str:
    return f"{GENRANK_BASE}/{LANG_PREFIX[lang]}/w/{week_code_of(ws)}/c/{key}"


def _ed_parts(meta: dict, lang: str) -> tuple[str, str, str, str]:
    e = (meta.get("editions") or {}).get(lang) or {}
    return (str(e.get("week_start") or ""), str(e.get("methodology_version") or ""),
            str(e.get("cadence") or ""), str(e.get("week_code") or ""))


def _fmt_score(v) -> str:
    return f"{float(v):.1f}" if isinstance(v, (int, float)) else ""


def build_method_html(meta: dict) -> str:
    ko_ws, ko_ver, _, _ = _ed_parts(meta, "ko")
    ja_ws, ja_ver, _, _ = _ed_parts(meta, "ja")
    line1 = (f"한국 {ko_ws}(v{ko_ver}) · 일본 {ja_ws}(v{ja_ver}) 관측: 시점·질문 세트·버전이 달라 "
             "순위 우열이 아니라 각 TOP10 포함 여부만 참고 비교합니다.")
    line2 = ("'KO TOP10 미관측'은 매칭 가능한 해당 회차 TOP10에 없었다는 뜻이며, "
             "한국 AI 전체의 미추천이나 일본 독점 추천을 뜻하지 않습니다.")
    return (
        '<div class="method-banner" id="methodBanner" role="note" aria-label="데이터 비교 기준">'
        f'<p class="mb-line" id="methodLine1">{esc(line1)}</p>'
        f'<p class="mb-line" id="methodLine2">{esc(line2)}</p>'
        '</div>'
    )


def build_hero_stats_html(meta: dict, kr: dict) -> str:
    c = ((kr or {}).get("meta") or {}).get("counts") or {}
    ko_ws, ko_ver, _, _ = _ed_parts(meta, "ko")
    ja_ws, ja_ver, _, _ = _ed_parts(meta, "ja")
    if not c or not c.get("rows"):
        return '<p class="hero-stats" id="heroStats">일본 AI가 고른 한국 브랜드 &amp; AI 추천 변화 추적기</p>'
    u = c.get("ko_unobserved") or {}
    return (
        f'<p class="hero-stats" id="heroStats">일본 AI(JA {esc(ja_ws)} v{esc(ja_ver)}) TOP10에 오른 국적 검증 한국 브랜드 '
        f'<strong>{c.get("rows")}행 · {c.get("categories")}개 카테고리 · {c.get("brands")}개 브랜드</strong> — 그중 '
        f'<strong class="hl">{u.get("rows")}행({u.get("categories")}개 카테고리 · {u.get("brands")}개 브랜드)</strong>은 '
        f'한국 AI 최신 TOP10(KO {esc(ko_ws)} v{esc(ko_ver)})에 관측되지 않았습니다.</p>'
        '<p class="hero-sub" id="heroSub">한국 AI 주간 추천 변화 4회차 추적 · 일본 현지가 vs 한국가 · 공항 리펀드 계산기 포함 · '
        'GenRank.com API v2 스냅샷</p>'
    )


def _spot_handoff(r: dict, a: dict) -> tuple[str, bool]:
    """v5.1: 스포트라이트 카드 → 계산기 인계 시 이 카드의 브랜드·상품이
    계산기의 BEFORE(한국 AI 1위) / AFTER(일본 AI TOP10 단독 관측 후보) 후보와
    같은지 판정한다. 반환 (mode, exact). mode='none'이면 카테고리 대표 비교임을 알린다."""
    if not a:
        return "none", False
    ko1 = a.get("ko1") or {}
    jo = a.get("jaOnly") or {}
    brand = str(r.get("brand") or "").strip()
    bko = str(r.get("brand_ko") or "").strip()
    ja_nm = str(r.get("ja_name") or "").strip()
    ko1_nm = str(ko1.get("name") or "").strip()
    after_nm = str(jo.get("name") or "").strip()

    def norm(x: str) -> str:
        return re.sub(r"\s+", " ", (x or "").lower()).strip()

    if after_nm and norm(ja_nm) == norm(after_nm):
        return "after", True
    if ko1_nm and r.get("ko_v73_name") and r.get("ko_match_level") == "exact" and norm(str(r.get("ko_v73_name"))) == norm(ko1_nm):
        return "before", True
    if after_nm and jo.get("verified"):
        keys = [str(k).lower() for k in (jo.get("keys") or []) if k]
        a_low = after_nm.lower()
        for q in (brand.lower(), bko.lower(), ja_nm.lower()):
            if not q:
                continue
            if any(k in q for k in keys):
                return "after", False
            if q in a_low:
                return "after", False
    if ko1_nm:
        k_low = ko1_nm.lower()
        for q in (brand.lower(), bko.lower()):
            if q and len(q) >= 2 and (q in k_low or k_low in q):
                return "before", False
    return "none", False


def build_spotlight_html(kr: dict, meta: dict, analyses: dict | None = None) -> str:
    m = (kr or {}).get("meta") or {}
    c = m.get("counts") or {}
    rows = (kr or {}).get("rows") or []
    ko_ws, ko_ver, _, ko_wc = _ed_parts(meta, "ko")
    ja_ws, ja_ver, _, ja_wc = _ed_parts(meta, "ja")
    u = c.get("ko_unobserved") or {}
    t1 = c.get("ja_top1_rows") or 0
    cards = []
    for r in rows:
        key = esc(r.get("category_key"))
        brand = esc(r.get("brand"))
        unobs = bool(r.get("ko_unobserved"))
        unavailable = r.get("ko_status") == "unavailable"
        top1 = bool(r.get("ja_top1"))
        top3 = bool(r.get("ja_top3"))
        badges = []
        if top1:
            badges.append('<span class="sc-badge sc-top1">JA 1위</span>')
        elif top3:
            badges.append(f'<span class="sc-badge sc-top3">JA {esc(r.get("ja_rank"))}위</span>')
        if unobs:
            badges.append('<span class="sc-badge sc-unobs">KO TOP10 미관측</span>')
        elif unavailable:
            badges.append('<span class="sc-badge sc-unavail">비교 불가</span>')
        else:
            badges.append(f'<span class="sc-badge sc-obs">KO #{esc(r.get("ko_v73_rank"))} 관측</span>')
            # v5.1: KO 관측이 동일 제품(SKU)인지 브랜드 표기 매칭인지 명시
            lvl = r.get("ko_match_level")
            if lvl == "exact":
                badges.append('<span class="sc-badge sc-match sc-match-exact" title="KO 관측과 같은 제품 모델 토큰 일치">제품 일치</span>')
            else:
                badges.append('<span class="sc-badge sc-match sc-match-brand" title="KO 관측은 브랜드 표기 일치 기준 — 동일 제품(SKU) 일치 여부는 확인하지 않았습니다">브랜드 매칭</span>')
        if r.get("strict"):
            badges.append('<span class="sc-badge sc-strict">엄격 기준</span>')
        # KO latest status line
        if unobs:
            extra = ""
            pr = r.get("ko_prev_week_rank")
            if pr is not None:
                extra = f' <span class="sc-ko-note">· 직전 회차 {esc(pr)}위</span>'
            ko_line = f'KO 최신({esc(ko_ws)} v{esc(ko_ver)}): <strong>TOP10 미관측</strong>{extra}'
        elif unavailable:
            ko_line = f'KO 최신({esc(ko_ws)} v{esc(ko_ver)}): <strong>비교 불가</strong> (해당 카테고리 KO TOP10 데이터 없음)'
        else:
            ranks = r.get("ko_ranks") or []
            multi = (f' <span class="sc-ko-note">· TOP10 내 {len(ranks)}개 행 ' + esc(", ".join("#" + str(x) for x in ranks)) + '</span>') if len(ranks) > 1 else ""
            # v5.1: JA 점수와 나란히 보이지 않도록 KO 원점수는 표시하지 않는다(순위·이름만).
            ko_line = (f'KO 최신({esc(ko_ws)} v{esc(ko_ver)}): <strong>#{esc(r.get("ko_v73_rank"))} '
                       f'{esc(r.get("ko_v73_name"))}</strong>{multi}')
        links = [
            f'<a class="deep-link" href="{esc(r.get("ja_category_url"))}" target="_blank" rel="noopener noreferrer">JA w/{esc(r.get("ja_week_code") or ja_wc)} 원본 ↗</a>',
            f'<a class="deep-link" href="{esc(r.get("ko_category_url"))}" target="_blank" rel="noopener noreferrer">KO w/{esc(r.get("ko_week_code") or ko_wc)} 원본 ↗</a>',
        ]
        if r.get("ja_entity_url"):
            links.append(f'<a class="deep-link" href="{esc(r.get("ja_entity_url"))}" target="_blank" rel="noopener noreferrer">JA 브랜드 페이지 ↗</a>')
        if r.get("ko_entity_url"):
            links.append(f'<a class="deep-link" href="{esc(r.get("ko_entity_url"))}" target="_blank" rel="noopener noreferrer">KO 브랜드 페이지 ↗</a>')
        links.append(f'<a class="deep-link" href="c/{key}.html">카테고리 시트 →</a>')
        evidence = ""
        if r.get("evidence_url"):
            # v5.2: 식약처 허가정보 제3자 미러(aesthetic-intelligence.ai)는 '공식'이 아니라 '제3자 미러 근거'로 표기
            ev_url = str(r.get("evidence_url") or "")
            ev_label = "제3자 미러 근거 ↗" if "aesthetic-intelligence.ai" in ev_url else "국적 공식 근거 ↗"
            evidence = (f' <a class="src-chip" href="{esc(r.get("evidence_url"))}" target="_blank" rel="noopener noreferrer">'
                        f'{ev_label}</a>')
        brand_ko = f' <small>{esc(r.get("brand_ko"))}</small>' if r.get("brand_ko") and r.get("brand_ko") != r.get("brand") else ""
        watch_id = f'brand|{r.get("category_key")}|{r.get("brand")}'
        watch_label = f'{r.get("brand")} · {r.get("category_name_ko")}'
        h_mode, h_exact = _spot_handoff(r, (analyses or {}).get(r.get("category_key")) or {})
        calc_lbl = "계산기에서 보기 →" if h_mode in ("after", "before") else "카테고리 비교 계산기 →"
        cards.append(
            f'<article class="spot-card{" is-strict" if r.get("strict") else ""}" '
            f'data-id="{esc(r.get("id"))}" data-key="{key}" data-brand="{brand}" '
            f'data-unobserved="{1 if unobs else 0}" data-top1="{1 if top1 else 0}" data-strict="{1 if r.get("strict") else 0}" '
            f'data-ja-rank="{esc(r.get("ja_rank"))}">'
            f'<div class="sc-top"><span class="sc-rank">JA #{esc(r.get("ja_rank"))}</span>{"".join(badges)}</div>'
            f'<h3 class="sc-brand">{brand}{brand_ko}</h3>'
            f'<p class="sc-prod">JA: {esc(r.get("ja_name"))} <span class="sc-score">{esc(_fmt_score(r.get("ja_score")))}</span></p>'
            f'<p class="sc-cat"><a href="c/{key}.html">{esc(r.get("category_name_ko"))}</a> · {esc(r.get("category_name_ja"))}</p>'
            f'<p class="sc-ko">{ko_line}</p>'
            f'<p class="sc-parent">국적 검증: {esc(r.get("nationality"))} · {esc(r.get("parent"))}{evidence}</p>'
            f'<div class="sc-links">{"".join(links)}</div>'
            f'<div class="sc-actions">'
            f'<button type="button" class="watch-btn" data-watch-id="{esc(watch_id)}" data-watch-kind="brand" '
            f'data-watch-key="{key}" data-watch-brand="{brand}" data-watch-label="{esc(watch_label)}" '
            f'data-watch-ko="{1 if unobs else 0}" aria-pressed="false">☆ 관심</button>'
            f'<a class="calc-link" href="#calc" data-calc-key="{key}" data-calc-label="{esc(r.get("category_name_ko"))}" '
            f'data-calc-brand="{brand}" data-calc-brand-ko="{esc(r.get("brand_ko") or "")}" data-calc-name="{esc(r.get("ja_name") or "")}" '
            f'data-calc-mode="{h_mode}" data-calc-exact="{1 if h_exact else 0}">{calc_lbl}</a>'
            f'</div>'
            f'</article>'
        )
    excluded = (kr or {}).get("excluded_lookalikes") or []
    excl_items = "".join(
        '<li><strong>' + esc(x.get("name")) + '</strong> <span>' + esc(x.get("ja_context")) + '</span> — '
        + esc(x.get("actual"))
        + (" " + " ".join(f'<a class="deep-link" href="{esc(u_)}" target="_blank" rel="noopener noreferrer">근거 ↗</a>' for u_ in (x.get("evidence_urls") or [])) if x.get("evidence_urls") else "")
        + '</li>'
        for x in excluded
    )
    return (
        '<section id="spotlight" class="v5-block" aria-labelledby="spotlightTitle">'
        '<div class="list-head">'
        '<h2 id="spotlightTitle">① 일본 AI가 고른 한국 브랜드</h2>'
        f'<span class="head-meta">JA TOP10 국적 검증 {c.get("rows")}행 · {c.get("categories")}개 카테고리 · {c.get("brands")}개 브랜드 · JA {esc(ja_ws)} v{esc(ja_ver)}</span>'
        '</div>'
        '<p class="block-lead">일본어 인덱스(JA) TOP10 1,570행을 전수 스캔해 <strong>브랜드·모기업 공식 페이지로 확인</strong>(NudyCoco 1건은 식약처 허가정보 제3자 미러 근거)한 한국 브랜드입니다. '
        f'최신 한국어 인덱스(KO <strong>{esc(ko_ws)} v{esc(ko_ver)}</strong>) TOP10에 관측되는지는 동기화 때마다 다시 대조했습니다. '
        f'현재 <strong>{u.get("rows")}행({u.get("categories")}개 카테고리 · {u.get("brands")}개 브랜드)</strong>이 KO TOP10에 관측되지 않습니다.</p>'
        '<div class="spot-filter" role="group" aria-label="한국 브랜드 필터">'
        f'<button type="button" class="spot-chip is-active" data-spot-filter="all" aria-pressed="true">전체 한국 브랜드 <b>{c.get("rows")}</b></button>'
        f'<button type="button" class="spot-chip" data-spot-filter="unobserved" aria-pressed="false">KO TOP10 미관측 <b>{u.get("rows")}</b></button>'
        f'<button type="button" class="spot-chip" data-spot-filter="top1" aria-pressed="false">JA 1위 <b>{t1}</b></button>'
        f'<span class="spot-count" id="spotCount" aria-live="polite">{c.get("rows")}행 표시</span>'
        '</div>'
        f'<div class="spot-grid" id="spotGrid">{"".join(cards)}</div>'
        '<p class="spot-empty" id="spotEmpty" hidden>조건에 맞는 한국 브랜드가 없습니다. <button type="button" class="link-btn" id="spotReset">필터 초기화</button></p>'
        f'<details class="spot-excl"><summary>한국처럼 보이지만 한국이 아닌 후보 {len(excluded)}건 — 제외 근거</summary><ul>{excl_items}</ul></details>'
        '<p class="block-note">※ JA TOP10은 2026-11-29 월간 v6.1 보관 회차 1개뿐입니다. 국적 검증은 2026-12-28 게이트 리포트의 근거(브랜드·모기업 공식 페이지로 확인, NudyCoco 1건은 허가정보 제3자 미러)를 그대로 유지했고, '
        'KO 관측 여부만 최신 KO 회차와 자동 대조합니다. 코스메틱·패션 등 한국 브랜드 표기가 언어별로 달라 별칭(TIRTIR/티르티르/ティルティル 등)까지 확인했습니다.</p>'
        '</section>'
    )


def _pick_example_new(hist: dict):
    """v5.1: 첫 방문 예시 변동 — 신규 진입(TOP10) 중 4회 중 TOP10 관측 2회 이상인 항목만.
    (1회만 TOP10에 든 급등 항목은 '4회 중 TOP10 1회'로 낡아 보여 예시로 쓰지 않는다.)
    정렬: 상승폭 큰 순 → 현재 순위 높은 순 → key → 이름 (JS exampleBest와 동일 규칙)."""
    cats = (hist or {}).get("categories") or {}
    weeks = ((hist or {}).get("meta") or {}).get("weeks") or []
    if len(weeks) < 2:
        return None
    cands = []
    for k, c in cats.items():
        for e in c.get("e") or []:
            r = e.get("r") or []
            if len(r) < 2:
                continue
            pr, nr = r[-2], r[-1]
            if nr is not None and nr <= 10 and (pr is None or pr > 10):
                obs = sum(1 for x in r if x is not None and x <= 10)
                if obs < 2:
                    continue
                delta = (pr - nr) if pr is not None else None
                cands.append({"key": k, "category": c.get("name_ko"), "name": e.get("n"), "slug": e.get("s"),
                              "r": r, "sc": e.get("sc") or [], "prev_rank": pr, "rank": nr, "delta": delta,
                              "obs": obs,
                              "_sort": (-(delta if delta is not None else -1), nr, k, str(e.get("n") or ""))})
    if not cands:
        return None
    cands.sort(key=lambda x: x["_sort"])
    best = cands[0]
    best.pop("_sort", None)
    return best


def _spark_svg(ranks, weeks) -> str:
    W, H, pad = 108, 26, 4
    n = max(1, len(ranks))
    pts = []
    for i, v in enumerate(ranks):
        x = pad + (W - 2 * pad) * (i / max(1, n - 1)) if n > 1 else W / 2
        if v is None:
            pts.append((round(x, 1), None, "none"))
        elif v <= 10:
            y = pad + (H - 2 * pad) * ((v - 1) / 9.0)
            pts.append((round(x, 1), round(y, 1), "in"))
        else:
            pts.append((round(x, 1), H - 4, "out"))
    segs = []
    cur = []
    for x, y, kind in pts:
        if kind == "in":
            cur.append(f"{x},{y}")
        else:
            if len(cur) >= 2:
                segs.append(cur)
            cur = []
    if len(cur) >= 2:
        segs.append(cur)
    shapes = []
    for seg in segs:
        shapes.append(f'<polyline points="{" ".join(seg)}" fill="none" stroke="#0E6944" stroke-width="1.6"/>')
    for x, y, kind in pts:
        if kind == "in":
            shapes.append(f'<circle cx="{x}" cy="{y}" r="2.4" fill="#0E6944"/>')
        elif kind == "out":
            shapes.append(f'<circle cx="{x}" cy="{y}" r="2.1" fill="#FFFDF7" stroke="#B42329" stroke-width="1.2"/>')
        else:
            shapes.append(f'<circle cx="{x}" cy="{H - 4}" r="1.1" fill="#9A9384"/>')
    title = " · ".join(("\u00b7" if v is None else ("TOP10 밖 " + str(v) + "위" if v > 10 else "#" + str(v))) for v in ranks)
    return (f'<svg class="spark" viewBox="0 0 {W} {H}" width="{W}" height="{H}" role="img" aria-label="4회 순위: {esc(title)}">'
            f'<title>{esc(title)}</title>{"".join(shapes)}</svg>')


def _week_cells(r: list, weeks: list, e: dict) -> str:
    out = []
    for i, w in enumerate(weeks):
        v = r[i] if i < len(r) else None
        if v is None:
            txt = '<span class="rk-none">미관측</span>'
            cls = "rk-none"
        elif v <= 10:
            txt = f'<span class="rk-in">#{esc(v)}</span>'
            cls = "rk-in"
        else:
            txt = f'<span class="rk-out">밖 {esc(v)}위</span>'
            cls = "rk-out"
        sc = (e.get("sc") or [None] * len(weeks))[i]
        out.append(f'<td class="{cls}">{txt}<small>{esc(_fmt_score(sc))}</small></td>')
    return "".join(out)


def build_changes_summary_html(hist: dict, meta: dict, catalog: dict) -> str:
    hm = (hist or {}).get("meta") or {}
    s = hm.get("summary") or {}
    weeks = hm.get("weeks") or []
    if not s:
        return '<section id="changesPreview" class="v5-block"><h2>② 이번 주 AI 추천 변화</h2><p>변화 데이터가 없습니다.</p></section>'
    ex = _pick_example_new(hist)
    ko_ws, ko_ver, _, ko_wc = _ed_parts(meta, "ko")
    riser = (s.get("risers") or [{}])[0]
    ex_html = ""
    if ex:
        wk = weeks[-1]
        wkc = wk.get("week_code")
        sc = ex["sc"][-1] if ex.get("sc") else None
        d_txt = f' <b class="delta up">▲{ex["delta"]}</b>' if ex.get("delta") is not None else ""
        prev_txt = f'{ex["prev_rank"]}위' if ex.get("prev_rank") is not None else "미관측"
        ex_html = (
            '<div class="example-change" id="exampleChangeStatic">'
            '<span class="ex-k">첫 방문 예시 변동</span> '
            f'<strong>{esc(ex["name"])}</strong> · {esc(ex["category"])} — {esc(s.get("prev_week"))} v{esc(s.get("prev_version"))} {esc(prev_txt)} → '
            f'{esc(s.get("now_week"))} v{esc(s.get("now_version"))} <strong>#{esc(ex["rank"])}</strong>{d_txt} · 점수 {esc(_fmt_score(sc))} · '
            f'4회 중 TOP10 {ex["obs"]}회 '
            f'<a class="src-chip" href="{GENRANK_BASE}/ko-kr/w/{esc(wkc)}/c/{esc(ex["key"])}" target="_blank" rel="noopener noreferrer">KO w/{esc(wkc)} 원본 ↗</a> '
            f'<a class="src-chip" href="c/{esc(ex["key"])}.html">카테고리 시트 →</a>'
            '</div>'
        )
    stat_html = (
        '<div class="stat-row">'
        f'<div class="stat"><span class="k">신규 진입 (TOP10)</span><span class="v">{s.get("new_entries_count", 0)}건</span><span class="d">{s.get("new_entry_categories", 0)}개 카테고리 · {esc(s.get("prev_week"))} → {esc(s.get("now_week"))}</span></div>'
        f'<div class="stat"><span class="k">TOP10 이탈</span><span class="v">{s.get("exits_count", 0)}건</span><span class="d">{s.get("exit_categories", 0)}개 카테고리</span></div>'
        f'<div class="stat"><span class="k">TOP10 내 최대 상승</span><span class="v">#{esc(riser.get("prev_rank"))} → #{esc(riser.get("rank"))}</span><span class="d">{esc(riser.get("name"))} · {esc(riser.get("category"))} (+{esc(riser.get("delta"))})</span></div>'
        f'<div class="stat"><span class="k">히스토리 커버리지</span><span class="v">{hm.get("categories", 0)} / {hm.get("categories", 0)}</span><span class="d">같은 major v{esc(hm.get("edition_major"))}.x · {len(weeks)}개 회차</span></div>'
        '</div>'
    )
    wk_chips = "".join(
        f'<a class="wk-chip" href="{GENRANK_BASE}/ko-kr/w/{esc(w.get("week_code"))}/c/products-beauty-base-makeup" target="_blank" rel="noopener noreferrer">'
        f'{esc(str(w.get("week_start"))[5:])} v{esc(w.get("methodology_version"))} · w/{esc(w.get("week_code"))} ↗</a>'
        for w in weeks
    )
    return (
        '<section id="changesPreview" class="v5-block" aria-labelledby="chgPrevTitle">'
        '<div class="list-head">'
        '<h2 id="chgPrevTitle">② 이번 주 AI 추천 변화 — 한국 AI 주간 v' + esc(hm.get("edition_major")) + ' 4회차</h2>'
        f'<span class="head-meta">KO {esc(ko_ws)} 주간 v{esc(ko_ver)} · 같은 major 버전 {len(weeks)}개 회차만 비교</span>'
        '</div>'
        f'<div class="wk-chips" aria-label="비교 회차">{wk_chips}</div>'
        + stat_html + ex_html +
        '<p class="block-note">순위 변동은 같은 major(v' + esc(hm.get("edition_major")) + '.x) 회차끼리만 계산했고, 어느 한쪽 회차라도 관측되지 않으면 순위 차를 계산하지 않습니다. TOP10 밖 순위는 11위로 치환하지 않고 API가 준 실제 순위(예: 276위)를 그대로 씁니다.</p>'
        '<button type="button" class="cta solid" id="goChanges">변화·관심 탭에서 전체 보기 →</button>'
        '</section>'
    )


def build_timeline_static_html(hist: dict, meta: dict, default_key: str) -> str:
    hm = (hist or {}).get("meta") or {}
    weeks = hm.get("weeks") or []
    cats = (hist or {}).get("categories") or {}
    c = cats.get(default_key) or {}
    if not weeks or not c:
        return '<div id="timelineBody"><p class="block-note">타임라인 데이터가 없습니다.</p></div>'
    name = esc(c.get("name_ko") or default_key)
    wks = "".join(
        f'<a class="wk-chip" href="{GENRANK_BASE}/ko-kr/w/{esc(w.get("week_code"))}/c/{esc(default_key)}" target="_blank" rel="noopener noreferrer">'
        f'{esc(str(w.get("week_start"))[5:])} v{esc(w.get("methodology_version"))} · w/{esc(w.get("week_code"))} ↗</a>'
        for w in weeks
    )
    rows = []
    for e in (c.get("e") or [])[:12]:
        r = e.get("r") or []
        obs = sum(1 for x in r if x is not None and x <= 10)
        href = brand_url("ko", e.get("s"))
        nm = f'<a href="{esc(href)}" target="_blank" rel="noopener noreferrer">{esc(e.get("n"))}</a>' if href else esc(e.get("n"))
        rows.append(
            f'<tr><td class="tl-name">{nm}</td>{_week_cells(r, weeks, e)}'
            f'<td class="tl-obs"><strong>4회 중 TOP10 {obs}회</strong></td><td class="tl-spark">{_spark_svg(r, weeks)}</td></tr>'
        )
    head = "".join(f'<th>{esc(str(w.get("week_start"))[5:])}<small>v{esc(w.get("methodology_version"))}</small></th>' for w in weeks)
    return (
        f'<div class="tl-head"><strong>{name}</strong> <span class="tl-links">{wks}</span></div>'
        '<div class="tl-scroll"><table class="tl-table"><thead><tr><th>항목</th>'
        + head + '<th>관측</th><th>4주 흐름</th></tr></thead><tbody>'
        + "".join(rows) + '</tbody></table></div>'
        '<p class="tl-note">· <span class="rk-in">#N</span> = 해당 회차 TOP10 안 순위 · <span class="rk-out">밖 N위</span> = TOP10 밖 실제 순위 · <span class="rk-none">미관측</span> = 그 회차 데이터에 없음(순위 0·11위로 치환하지 않음) · 점수는 같은 카테고리 안에서만 비교.</p>'
    )


def build_ja_status_html(meta: dict) -> str:
    ja_ws, ja_ver, ja_cad, ja_wc = _ed_parts(meta, "ja")
    e = (meta.get("editions") or {}).get("ja") or {}
    lr = e.get("latest_run") or {}
    lines = [f'일본(JA): 보관 회차 1개({ja_ws} v{ja_ver} · w/{ja_wc}) · 다음 월간 회차 공개 시 자동 비교 예정 — 임의 추세 없음.']
    if lr and not lr.get("served_as_edition"):
        lines.append(
            f'최신 JA run {lr.get("week_start")}는 {lr.get("status")}({lr.get("questions_completed")}/{lr.get("questions_total")}문항)이지만 '
            f'/rankings?week={lr.get("week_start")} 요청이 {lr.get("week_probe_http")} {lr.get("week_probe_code")}로 아직 에디션 서빙 전입니다. '
            '서빙이 시작되면 다음 동기화 때 자동으로 비교 대상이 됩니다.'
        )
    return (
        '<section id="jaStatusCard" class="ja-status" aria-label="일본 인덱스 회차 상태">'
        '<span class="ja-k">일본(JA) 회차 상태</span>'
        + "".join(f'<p>{esc(x)}</p>' for x in lines) +
        '</section>'
    )


def main() -> int:
    root = Path(__file__).resolve().parent.parent
    ap = argparse.ArgumentParser(description="역전영수증 정적 카테고리 페이지·실측 발견·index 블록 생성")
    ap.add_argument("--catalog", default=str(root / "data" / "catalog.json"), help="입력 catalog.json 경로")
    ap.add_argument("--fx", default=str(root / "data" / "fx.json"), help="입력 fx.json 경로")
    ap.add_argument("--out", default=str(root / "c"), help="c/*.html 출력 디렉터리")
    ap.add_argument("--sitemap", default=str(root / "sitemap.xml"), help="sitemap.xml 출력 경로")
    ap.add_argument("--insights", default=str(root / "data" / "insights.json"), help="insights.json 출력 경로")
    ap.add_argument("--index", default=str(root / "index.html"), help="정적 블록을 주입할 index.html 경로")
    ap.add_argument("--kr-brands", default=str(root / "data" / "kr_brands_ja.json"), help="일본 AI 한국 브랜드 스포트라이트 JSON")
    ap.add_argument("--ko-history", default=str(root / "data" / "ko_history.json"), help="한국 AI v7 다회차 히스토리 JSON")
    ap.add_argument("--lastmod", default=DEFAULT_LASTMOD, help="sitemap lastmod (YYYY-MM-DD)")
    ap.add_argument("--no-index", action="store_true", help="index.html 주입 생략")
    args = ap.parse_args()

    cat_path = Path(args.catalog)
    catalog_bytes = cat_path.read_bytes()
    catalog = json.loads(catalog_bytes.decode("utf-8"))
    fx_path = Path(args.fx)
    fx = json.loads(fx_path.read_text(encoding="utf-8"))
    cats = catalog.get("categories") or []
    meta = catalog.get("meta") or {}
    if not cats:
        print("catalog.json 에 categories 가 없습니다", file=sys.stderr)
        return 1

    kr_brands = json.loads(Path(args.kr_brands).read_text(encoding="utf-8")) if Path(args.kr_brands).exists() else {}
    ko_history = json.loads(Path(args.ko_history).read_text(encoding="utf-8")) if Path(args.ko_history).exists() else {}

    insights, analyses = compute_insights(catalog, catalog_bytes)
    ins_path = Path(args.insights)
    ins_path.write_text(json.dumps(insights, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")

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
        (out_dir / f"{key}.html").write_text(build_category_page(c, meta, analyses[key]), encoding="utf-8")
        for lang in ("ko", "ja"):
            for r in r10(c, lang):
                if not brand_url(lang, r.get("slug")):
                    skipped_slug += 1

    removed = 0
    for p in out_dir.glob("*.html"):
        if p.stem not in keys:
            p.unlink()
            removed += 1

    sitemap_txt = build_sitemap(catalog, args.lastmod)
    Path(args.sitemap).write_text(sitemap_txt, encoding="utf-8")
    n_urls = sitemap_txt.count("<loc>")

    changed = {"directory": False, "insights": False, "verdict": False, "rule": False, "cross": False, "alt": False, "actions": False,
               "method": False, "hero_stats": False, "spotlight": False, "changes_summary": False, "timeline": False, "ja_status": False}
    missing = []
    if not args.no_index:
        index_path = Path(args.index)
        default_cat = next((c for c in cats if c["key"] == DEFAULT_CAT_KEY), cats[0])
        default_a = analyses[default_cat["key"]]
        blocks = [
            ("STATIC_DIRECTORY", build_directory_html(catalog)),
            ("STATIC_INSIGHTS", build_insights_html(insights, ko_history)),
            ("STATIC_VERDICT", build_static_verdict_html(default_cat, default_a, insights, fx)),
            ("STATIC_RULE", build_static_rule_html(default_cat, fx)),
            ("STATIC_CROSS", build_static_cross_html(default_cat, default_a, catalog, insights, fx)),
            ("STATIC_ALT", build_alt_html(default_cat, default_a, insights, fx)),
            ("STATIC_ACTIONS", build_actions_html(default_cat, default_a)),
            ("STATIC_METHOD", build_method_html(meta)),
            ("STATIC_HERO_STATS", build_hero_stats_html(meta, kr_brands)),
            ("STATIC_SPOTLIGHT", build_spotlight_html(kr_brands, meta, analyses)),
            ("STATIC_CHANGES_SUMMARY", build_changes_summary_html(ko_history, meta, catalog)),
            ("STATIC_TIMELINE", build_timeline_static_html(ko_history, meta, (_pick_example_new(ko_history) or {}).get("key") or DEFAULT_CAT_KEY)),
            ("STATIC_JA_STATUS", build_ja_status_html(meta)),
        ]
        for name, inner in blocks:
            ok, ch = inject_between(index_path, f"<!-- {name}:START -->", f"<!-- {name}:END -->", inner)
            if not ok:
                missing.append(name)
            if name == "STATIC_DIRECTORY":
                changed["directory"] = ch
            else:
                changed[name.replace("STATIC_", "").lower()] = ch

    print(f"built {len(keys)} category pages -> {out_dir}")
    print(f"sitemap: {n_urls} urls -> {args.sitemap} (lastmod {args.lastmod})")
    print(f"insights: {ins_path} — 1위 불일치 {insights['r1']['mismatch']}/{insights['r1']['total']} ({insights['r1']['mismatch_pct']}%), "
          f"TOP10 평균 일치 {insights['top10']['avg_matched']}/10, 완전 별개 {insights['top10']['zero_categories']}개 ({insights['top10']['zero_pct']}%), "
          f"일본 단독 후보 {insights['ja_only']['categories']}개 (미확인 {insights['ja_only']['unverified']})")
    print("index blocks: " + ", ".join(f"{k}={'updated' if v else 'unchanged'}" for k, v in changed.items()))
    if missing:
        print(f"  ! index.html 에 없는 마커: {', '.join(missing)}", file=sys.stderr)
    if removed:
        print(f"removed {removed} orphan pages")
    if skipped_slug:
        print(f"brand links skipped (unverified slug chars): {skipped_slug}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
