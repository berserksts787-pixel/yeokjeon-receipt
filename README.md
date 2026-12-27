# 역전영수증 (Yeokjeon Receipt) — v5 발견형

**일본 AI가 고른 한국 브랜드 &amp; AI 추천 변화 추적기** — GenRank.com API v2 응답 스냅샷으로 ① 일본어 인덱스(JA) TOP10에 오른 **국적 검증 한국 브랜드**와 최신 한국어 인덱스(KO) TOP10 관측 여부, ② 한국어 인덱스 주간 **v7 4회차 추천 변화**(신규 진입·TOP10 이탈·순위 변동), ③ 기존 **계산대 앞 10초 구매판정·공항 리펀드 계산기**(v4.1 무회귀)를 한 화면 3탭(`발견` / `변화·관심` / `계산기·환급`)으로 제공하는 정적 웹앱입니다.

- 라이브: https://berserksts787-pixel.github.io/yeokjeon-receipt/
- 저장소: https://github.com/berserksts787-pixel/yeokjeon-receipt
- 제작: **영수증의뒷면 (BackOfReceipt)**

> **v5 핵심 고지(첫 화면 상단 고정 2줄)** — `한국 2026-12-27(v7.3) · 일본 2026-11-29(v6.1) 관측: 시점·질문 세트·버전이 달라 순위 우열이 아니라 각 TOP10 포함 여부만 참고 비교합니다.` / `'KO TOP10 미관측'은 매칭 가능한 해당 회차 TOP10에 없었다는 뜻이며, 한국 AI 전체의 미추천이나 일본 독점 추천을 뜻하지 않습니다.`
> 에디션 값은 `/runs`와 `/rankings` 응답 meta에서 매 동기화마다 동적으로 읽어 빌드 시 index.html 고지·카드·카테고리 페이지에 주입합니다.

## 사용 GenRank.com API v2 경로 · 실행 방법

```
GET /api/v2/categories?language=ko|ja&limit=1000
GET /api/v2/runs?language=ko|ja&weeks=26
GET /api/v2/categories/{key}/rankings?language=ko|ja&limit=10[&week=YYYY-MM-DD]
GET /api/v2/categories/{key}/history?language=ko&weeks=8&top=10
python3 -m http.server 8000                                        # 로컬 실행 → http://localhost:8000/
GENRANK_API_KEY=... python3 scripts/sync_genrank.py --out data --top10 all --sleep 2.3   # v5 동기화: 카탈로그+KO 히스토리+한국 브랜드 재계산 (키는 환경변수로만)
python3 scripts/build_static_pages.py                              # c/*.html 157 · sitemap 158 · insights.json · index.html 정적 블록(스포트라이트·변화 요약·타임라인·고지) (2회 실행 idempotent)
```

- 상태 재현 URL: `/?debug_state=error` (로딩 실패 + 다시 불러오기) · `/?debug_state=empty` (검색 0건 + 필터 초기화) · `/?debug_state=fx_error` (fx.json 실패 → 내장 ECB 환율 폴백 안내). 상태 UI 코드는 `app.js` 최상단 `STATUS_UI`.
- 스냅샷: `data/catalog.json` (ko 2026-12-27 주간 v7.3 / ja 2026-11-29 월간 v6.1 · 157개 카테고리 × 3,140행 · 2026-12-28 생성) · `data/fx.json` (ECB 2026-12-24 · 100 JPY = 824.16원).

> 정보 제공용 도구이며 법률·세무 조언이 아닙니다. 예시 품목 가격은 시뮬레이션용으로 실제 매장가·환율·환급 수수료·세관 판정에 따라 달라집니다.
>
> **데이터 안내** — 이 사이트는 실시간 API 호출이 아니라 **GenRank.com API v2 응답 스냅샷**(`ko 2026-12-27 주간 v7.3 / ja 2026-11-29 월간 v6.1` 캐시, 157개 카테고리 × 3,140행)으로 동작합니다. 순위는 **AI 모델 추천 순위이며 판매량·품질 순위가 아닙니다**. 핵심 발견 지표는 `data/catalog.json` 전체 전수 집계값이며, 기존 도감 배지(역전·공통)는 토큰·키워드 사전 기반 보조 **참고 표시**로 구분해 표기합니다. 데이터 출처: GenRank.com.

### 핵심 실측 발견 (157개 카테고리 · 3,140행 전수 집계)

| 지표 | 실측값 |
| --- | --- |
| 한·일 AI **1위 표기 불일치** | **145 / 157개 (92.4%)** (1위 일치 13개) |
| KO↔JA **TOP 10 평균 브랜드 일치** | **1.45 / 10개** |
| **겹침 0건(‘별개 시장’ 후보)** | **72 / 157개 (45.9%)** |
| **일본 TOP 10 단독 관측 후보 보유** | **150 / 157개** (표기 매칭 확인 기준, 미확인 7개) |

---

## 실행 방법 (자세히)

```bash
# 1) 로컬 정적 서버로 바로 열기 (별도 빌드 단계 없음 — 정적 HTML/CSS/JS/JSON)
cd yeokjeon-receipt
python3 -m http.server 8000
# 브라우저: http://localhost:8000/   → 첫 화면이 '계산대 앞 10초 구매판정 영수증' 카드 1장
# 카테고리 시트 예: http://localhost:8000/c/products-beauty-base-makeup.html

# 2) GenRank.com API v2 스냅샷 동기화 (키는 환경변수로만 전달, 파일·로그에 기록하지 않음)
GENRANK_API_KEY=... python3 scripts/sync_genrank.py --out data

# 3) 정적 페이지(157)·실측 통계(insights.json)·index.html 정적 블록·sitemap 재생성 (외부 API 호출 없음, idempotent)
python3 scripts/build_static_pages.py

# 4) 상태 UI 확인용 로컬 훅 (index.html 첫 HTML에는 '계산 중' 문구 0건)
#    http://localhost:8000/?debug_state=error     → 로딩 실패 안내 + '다시 불러오기'
#    http://localhost:8000/?debug_state=empty     → 검색 0건 빈 결과 안내 + '필터 초기화'
#    http://localhost:8000/?debug_state=fx_error  → 환율(fx.json) 실패 폴백 안내 (내장 ECB 환율 사용)
```

- **첫 화면 구조(v4)** — 히어로(`역전영수증` + 핵심 문장 `한국 AI TOP10엔 없고, 일본 AI는 추천` + `근거 →` 링크 + **증거 카드 1개** + `1분 투어 ▶`) → 상태 1줄 → 영수증 카드 1장(`선택 1`: 품목·브랜드 검색/예시 칩 → `판정 1`: 사라/말아라 스탬프 + 손익분기 ¥ + `BEFORE ↔ AFTER` 역전 스위치 → `행동 버튼 1`: 캐리어 담기·출국 .ics·변동 체크·공유 카드). **모바일 390×844 첫 화면**에서 `선택 1 → 판정 1 → 행동 버튼 1`과 리펀드·면세 판정(GREEN/RED)까지 스크롤 없이 들어오도록 압축했습니다. 교차 근거·대체품 비교·실측 발견·157개 도감·157개 색인은 `<details>` 접힘 안에 원문 그대로 두어 정적 크롤러가 모두 읽습니다.
- **상태 UI (`app.js` 최상단 `STATUS_UI`)** — `loading` → 5초 경과 시 `slow` → `ready` 컴팩트 1줄 / 검색 0건 `empty`(#emptySearchState + 필터 초기화) / 요청 실패·15초 타임아웃 `error`(#errorRetryState + 다시 불러오기, AbortController) / `fx-fail`(#fxFallbackNote, `data/fx.json` 실패 시 `data/catalog.json` 내장 ECB 환율로 계산). 개발자용 재현 링크는 페이지 하단 '상태 확인'에 있습니다.
- **GitHub Actions 주간 자동 갱신** — `.github/workflows/weekly-sync.yml`이 저장소에 활성화되어 매주 월요일 03:00 UTC(`cron: '0 3 * * 1'`)와 수동 실행(`workflow_dispatch`)으로 `scripts/sync_genrank.py --out data` → `scripts/build_static_pages.py` → 변경이 있을 때만 자동 커밋·푸시를 실행합니다. 저장소 Settings → Secrets and variables → Actions에 `GENRANK_API_KEY`를 등록하면 켜지고, **미설정이면 오류 없이 건너뜁니다(graceful skip)**. (기존 `top10` 157개 상세는 `sync_genrank.py`가 보존하며, 새 주 `top10` 재수집은 `--top10` 인자로 지정합니다.)
- **데이터 무변조** — `build_static_pages.py`는 `data/catalog.json`·`data/fx.json`을 읽기 전용 입력으로만 쓰고 수정하지 않습니다. 실제로 바뀌는 파일은 `c/*.html`, `sitemap.xml`, `data/insights.json`, `index.html` 마커 블록뿐입니다.
- **요구 사항** — Python 3.10+ 표준 라이브러리만 사용(추가 설치 패키지 없음).

---

## 왜 이 도구인가

"한국서 살까, 일본서 살까?"를 묻는 순간은 보통 **일본 여행 전날 밤**입니다. 기존의 순위 대시보드는 "무엇이 몇 위인지"만 보여 주고, 정작 그 브랜드를 어디서 사야 하는지는 계산해 주지 않습니다. 역전영수증은 두 가지를 결합합니다.

1. **한·일 AI 추천 교차 지수** — GenRank.com API v2의 한국어 인덱스(주간)와 일본어 인덱스(월간)에서 **동일 슬러그로 1:1 매칭되는 622개 카테고리** 중, 양쪽 모두 브랜드가 있는 **쇼핑 카테고리 157개**를 나란히 놓고 TOP 3와 TOP 10(4–10위)을 비교합니다.
2. **현실 제약 1개: 2026-11-01 일본 리펀드제 + 한국 휴대품 면세** — 매장 즉시 면세가 사라지고 "출국 시 공항 환급"으로 바뀐 제도 아래에서, 세전가·동일 매장 합계·총 입국 구매액·개봉 여부를 넣으면 실부담가와 환급 가능 여부를 즉시 판정합니다.

대표적인 교차 신호(2026-12-26 스냅샷 기준, 157개 중 신호 36개):

- 일본 AI TOP 3에 한국 브랜드가 보이는 카테고리 3곳 — `베이스 메이크업` 1위 **TIRTIR**, `네일` 1위 **ohora**, `마스크팩` 1위 **innisfree**.
- 한국 AI TOP 3에 일본 브랜드가 보이는 카테고리 17곳 — 소니, 캐논, 유니클로, 아식스, 시마노, 다이와, 세이코, 야마하, 혼다, 아사히, 다이소, 무인양품, 스노우피크 등.
- 양쪽 TOP 3에 같은 브랜드/제품 토큰이 겹치는 카테고리 19곳 — Canon EOS R50, Nintendo Switch 2, KONG, Garmin, Yonex, Salomon, Godiva, JBL, Gillette 등.

## v5 — 발견 우선 3탭 (발견 / 변화·관심 / 계산기·환급)

- **`발견`(기본 탭)** — ① **일본 AI가 고른 한국 브랜드 스포트라이트**: JA TOP10 1,570행 전수 스캔 후 브랜드·모기업 공식 페이지로 국적을 직접 검증한 **24행 / 16개 카테고리 / 16개 브랜드**(`data/kr_brands_ja.json`, 근거 시드 `scripts/kr_brands_seed.json`). 필터 칩 `전체 한국 브랜드(24)` / `KO TOP10 미관측(9)` / `JA 1위(3)`. 카드마다 JA 순위·점수, 최신 KO(`2026-12-27 v7.3`) TOP10 관측 여부(`#N 관측` 또는 `TOP10 미관측`, 데이터 없으면 `비교 불가`), 국적 검증 모기업·공식 근거 링크, **JA·KO 주차 영구주소**(`/{lang}/w/{week_code}/c/{key}`, 예: `ja-jp/w/2026-49/...`, `ko-kr/w/2026-53/...`), 브랜드 엔티티 페이지, `☆ 관심` 토글, `계산기에서 보기 →` 원탭 이동을 담습니다. ② **이번 주 AI 추천 변화(KO v7 4회차) 미리보기**: 신규 진입 206건(126개 카테고리)·TOP10 이탈 206건·TOP10 내 최대 상승·첫 방문 예시 변동(신규 진입 중 **4회 중 TOP10 2회 이상** 항목만: 몽제 에어네트 펫 베드 · 반려동물 하우스 — `12-20 v7.2` 20위 → `12-27 v7.3` #5 ▲15 · 4회 중 TOP10 2회).
- **`변화·관심`** — 한국어 인덱스 **같은 major(v7.x) 4개 회차**(`2026-12-06 v7.0` → `12-13 v7.1` → `12-20 v7.2` → `12-27 v7.3`)만 비교하는 변동 목록(필터 `전체 변동` / `신규 진입` / `TOP10 이탈` / `급등락`(순위 상승·하락, 모바일 390px 한 줄) / `내 관심`). 각 행에 **`4회 중 TOP10 {k}회`**, 4개 회차 셀(`#N` = TOP10 안 / `밖 N위` = TOP10 밖 실제 순위 / `미관측` = 그 회차 데이터에 없음 — 11위·0점으로 치환하지 않음), 순위 차는 양쪽 회차에 모두 있을 때만 계산, 주차 영구주소·엔티티 링크·카테고리 시트·계산기 이동을 표시합니다. **카테고리 4주 타임라인**(SVG 스파크라인: TOP10 안은 실선·실점, TOP10 밖은 빨간 빈 원). **일본(JA) 회차 상태 카드**: 보관 회차 1개(`2026-11-29 v6.1`)뿐이라 임의 추세를 그리지 않으며, 2026-12-27 JA run은 completed(138/138)이지만 `/rankings?week=2026-12-27`이 `404 WEEK_NOT_MEASURED`로 아직 서빙 전임을 그대로 표기합니다.
- **`변화·관심`의 관심 목록(localStorage, 계정·서버 저장 없음)** — 스포트라이트의 **한국 브랜드**(한국 TOP10 진입 여부 추적), 변동 행의 **개별 항목**, 타임라인의 **카테고리**를 ☆ 관심으로 저장합니다. 요약에 `관심 항목 N건 · 추적 카테고리 N / 157개 카테고리 · 이번 회차 변동 N건 · 신규 배지 N건`을 표시하며, `lastSeenKoWeek`를 기록해 **같은 회차(2026-12-27) 재방문이면 신규 배지 0건**입니다. 모든 localStorage 접근은 try/catch로 감싸 저장소 차단·손상 JSON에서도 화면이 계속 동작합니다.
- **`계산기·환급`** — v4.1(`2eedbb5`) 계산기 무회귀 이식: `priceByMode` 후보별 가격 분리, `bag &lt; jpPre` 합계 모순 가드 + 원클릭 보정, `¥4,999/¥5,000` 경계, 단일 `taxStatusLabel`, 일본 몰 검색어(`ベースメイク` 등), `이 대체품을 한국 대신 일본에서 사면 ₩N 절약`, `담기 대기` / `$0 / $800`, 장바구니, `.ics`, 1분 투어 그대로.
- **커버리지 고지** — `157개 카테고리 × KO·JA TOP 10` 정적 페이지 `c/*.html` 157개, `sitemap.xml` 158 URL, `robots.txt`, `LICENSE`, `NOTICE.md` 유지. 히스토리는 `data/ko_history.json`에 같은 major 4회차 157/157 커버리지로 저장합니다.

### v5.1 — 카드→계산기 인계 정합성 · 표기 정직성 패치
- **카드→계산기 인계**: 스포트라이트·변동 카드의 `계산기에서 보기 →` / `카테고리 비교 계산기 →`는 카테고리 전환 시 **후보별 가격과 같은 매장 합계(bag)를 함께 비우고**, 선택한 카드의 브랜드·상품이 그 카테고리 계산기의 BEFORE(한국 AI 1위) / AFTER(일본 AI TOP10 단독 후보)와 같으면 그 모드로 전환합니다. 어느 쪽도 아니면 카드에 `카테고리 비교 계산기 →`로 표시하고 계산기 안에 `선택한 항목: {X} → 아래는 해당 카테고리 대표 비교(다른 상품일 수 있음) · 가격 직접 입력` 안내를 띄웁니다.
- **`(예시 가격)` 인라인 배지**: 예시(시뮬레이션) 가격 숫자 바로 옆(입력칸·판정 스탬프·BEFORE/AFTER 요약·대체품 카드)에 `(예시 가격)` 배지를 붙입니다.
- **표기 정직성**: `4회 중 {k}회 관측` → **`4회 중 TOP10 {k}회`**, 첫 방문 예시를 TOP10 2회 이상 관측 변동으로 교체, KO 관측이 동일 제품이 아니면 스포트라이트 카드에 **`브랜드 매칭`** 배지(동일 제품만 `제품 일치`).
- **KO·JA 점수 나란히 표시 제거**: `’별개 시장’ TOP5` 카드·교차 관측·BEFORE/AFTER 카드·스포트라이트 KO 줄에서 KO·JA 원점수를 나란히 보여 주지 않고 순위·포함 여부만 표시합니다(각 인덱스 내부 점수만 별도 표·타임라인에 유지).
- **NudyCoco 국적 근거 교체**: 렌즈타운 상품 상세 → 식약처 의료기기 품목허가 공공데이터 레코드(품목기준코드 `2013009039` · 제허 13-2003호 · 허가권자(제조업) ㈜비에스코퍼레이션(경북 경산) · 허가 브랜드명 `NUDY COCO(누디코코)`), 제조사 공식 `bs-lens.com`, 렌즈타운 운영 ㈜코코엘(공정위 정보공개서) 병기.

### v5.2 — 예시 가격 배지 필드별 분리 · 제3자 미러 근거 문구 통일
- **예시 가격 배지 필드별 분리**: `jpIsExample` / `krIsExample`로 일본가·한국가 예시 상태를 따로 관리합니다. 한쪽만 직접 수정하면 그 필드 배지만 해제되고 반대쪽 `(예시 가격)` 배지는 유지되며, 결과 요약·대체품 카드 고지는 둘 다 예시일 때 `(예시 가격)`, 한쪽만 예시일 때 `(예시 포함)`으로 표시합니다. 둘 다 직접 입력하거나 카드→계산기 인계로 가격을 비우면 모든 예시 배지·고지가 해제됩니다.
- **제3자 미러 근거 문구 통일**: 상단·하단·푸터 문구를 `브랜드·모기업 공식 페이지로 확인(NudyCoco 1건은 …허가정보 제3자 미러…)` 기준으로 통일하고, NudyCoco 카드 링크는 `제3자 미러 근거 ↗`로 표기합니다.
- **급상승 표기**: 급상승 카드·TOP5의 `▲` 옆에 KO v7 4회차 기준 `4회 중 TOP10 k회`를 표시합니다.

## 기능

### 01 · 계산대 앞 10초 구매판정 영수증 (첫 화면 = 카드 1장)
- 첫 화면은 **영수증 카드 1장**뿐입니다: 히어로(`역전영수증` + `한국 AI TOP10엔 없고, 일본 AI는 추천` + `근거 →` + 증거 카드 1개 + `1분 투어 ▶`) → 상품 검색(`#quickPick`: 품목·브랜드명 입력 → 후보 선택 시 바로 재판정) → 일본 현지가(¥)·한국 구매가(₩) → 사라/말아라 스탬프 + 손익분기 ¥ + **BEFORE ↔ AFTER 역전 스위치** + 구매처 검색(돈키호테·라쿠텐·네이버쇼핑·쿠팡)/캐리어 담기.
- **v4.1 — 합계 모순 가드 · 과장 문구 0건 · 일본 몰 검색어 · 손익분기 귀속** — 같은 매장 합계(`bag`)가 상품 세전가(`jpPre`)보다 작으면 모순으로 보고 환급·유불리·GREEN·담기 버튼을 전부 보류하며, `같은 매장 합계(¥5,400)는 상품 세전가(¥10,000) 이상이어야 합니다` 경고와 `합계를 ¥10,000로 맞추기` 원클릭 보조 버튼을 보여 줍니다. 버튼 라벨은 `일본 AI TOP10 관측 후보로 바꾸기`, 미매칭 7개는 `일본 AI TOP10 단독 후보 매칭 없음`으로 통일하고, 특정 국가·AI만을 강조하던 과장 문구(메타 설명·히어로·인사이트 카드 포함)를 0건으로 정리했습니다. 일본 쇼핑몰 검색은 한글 상품명을 그대로 넘기지 않고 JA 후보 상품명 → 영문 상품명 → 영문 브랜드 토큰 → 카테고리 日本語名 순으로 쓰며(없으면 비활성), 한국 몰은 한국어/영문 검색어를 유지합니다. AFTER 절약 문구는 `이 대체품을 한국 대신 일본에서 사면 ₩N 절약`이고, 손익분기 요약 줄은 활성 후보 카드 안에 `BEFORE/AFTER 후보 <상품명> 기준`으로 귀속되며 대체품 소개는 `.alt-sep` 구분선으로 분리됩니다. 모바일 재방문 바 좌측 버튼은 `담기 대기` + `$0 / $800` 2줄로 정리했습니다.
- **v4 — `일본 AI TOP10 관측 후보로 바꾸기` (`BEFORE ↔ AFTER` 토글) · 후보별 가격 완전 분리** — `data/insights.json`의 실제 `jaOnly`(일본 TOP10에만 관측 후보)를 근거로, 현재 선택한 카테고리의 **한국 AI 1위(ko1) ↔ 일본 AI TOP10 관측 후보(jaOnly)**를 버튼 한 번으로 바꿔 비교합니다. 가격은 `priceByMode = { before, after }` 로 후보별로 따로 기억하며, **AFTER로 처음 전환하면 일본·한국 가격 입력칸이 빈 상태로 시작**합니다. 미입력 상태에서는 손익분기·유불리·차액·조건부 이득 문구·GREEN/RED 판정을 숨기고 `{AFTER 후보}의 일본·한국 가격을 입력해야 판정할 수 있어요` + AI 순위 근거(`JA TOP10 관측 · KO TOP10 미관측 · 한국 AI TOP10엔 없음`)와 그 후보 상품명 기준 검색 바로가기(돈키호테·라쿠텐·네이버쇼핑·쿠팡)만 보여 줍니다. 두 가격을 모두 입력하면 단일 `calcVerdict()` 객체로 상단 스탬프·AFTER 카드·손익분기·차액·캐리어 담기·공유 문구가 같은 숫자로 표시되고, **BEFORE로 돌아가면 원래 후보의 가격(예: ¥2,700 / ₩21,900)이 그대로 복원**됩니다. 카테고리를 바꾸면 두 후보의 가격을 모두 비웁니다. 환급 문구는 전 화면이 계산 객체의 `taxStatusLabel`(`리펀드 후 세전가` / `소비세 포함 · 환급 불가`) 하나만 씁니다. **일본 AI 단독 후보의 표기 매칭이 확인되지 않은 7개 카테고리**(150/157 확인)에서는 버튼이 비활성화됩니다. `quickPick`에 일본 AI 단독 후보 브랜드(예: `TIRTIR`)를 입력하면 자동으로 AFTER 상태로 열립니다(`?rev=after` 공유 링크에도 반영).
- **v4 첫 화면 핵심 문장 + 증거 카드 1개** — 히어로에 `한국 AI TOP10엔 없고, 일본 AI는 추천 — 계산대 앞 10초 구매판정. 근거 →`(카테고리 시트 링크)를 두고, 바로 아래 **증거 카드 1개**에 현재 카테고리의 순위·데이터 사실만(`KO 1위 vs JA 1위 · KO TOP10 미관측 · JA TOP10 관측` + GenRank JA/KO 직링크)을 넣습니다. 서로 다른 상품의 가격을 섞은 손익분기 문구는 넣지 않습니다(비교표 확장 없음).
- **v3.5 모바일 390×844 압축 + 1분 투어** — v3의 예시 칩 잘림(`스낵 :`), 하단 행동/공유 버튼 이탈, 스탬프 안 `예시 가격` 고지 중복을 제거하고, 판정 스탬프 안 고지는 하단 1줄(`#stampNote`)로 통일했습니다. 우측 상단 `1분 투어 ▶`는 3단계 하이라이트(① 품목 선택 → ② 판정·역전 스위치 → ③ 행동 버튼)만 보여 주는 경량 안내이며 `×`·`건너뛰기`·`Esc`로 언제든 닫힙니다.
- **역수입 역전 팩트** — 현재 카테고리의 실제 1위·단독 관측 후보를 조합한 **순수 데이터 사실** 한 줄(예: `일본 AI 1위로 민 쿠션이 한국 브랜드(TIRTIR) — 한국 AI TOP10엔 없음 · 가격을 각각 넣어 비교하세요`). 교차 상품 손익분기나 조건부 이득 문구는 쓰지 않습니다. `예시 가격`·측정 주·버전 차이·표기 매칭 기준 고지는 스탬프 하단 1줄로 유지합니다.
- **재방문 바** — `내 캐리어에 담기 ($0/$800)` · `출국 .ics 알림` · `이번 주 변동 체크` · `공유 카드`(미리보기·복사).
- **실데이터 vs 예시 가격 구분** — 순위·브랜드·점수·일치율·손익분기 ¥은 `data/catalog.json`(GenRank.com API v2 스냅샷)과 `data/insights.json`의 실측값입니다. **가격(¥·₩·$ 입력값)은 시뮬레이션용 예시 가격**이며 화면의 금액 숫자 바로 옆에 `(예시 가격)` 배지로, 스탬프 하단에 `예시 가격(시뮬레이션)`으로 표기합니다. `c/*.html` 정적 시트의 순위·기준일도 같은 스냅샷 기준입니다.
- **접힘 섹션** — 교차 순위 근거·대체품 비교·구매처 검색(`detailsResearch`), 데이터·기준·상태 확인(`detailsData`), 실측 발견(`detailsInsights`), 157개 도감(`detailsCatalog`), 157개 정적 색인(`detailsDirectory`)은 네이티브 `<details>` 안에 원문 그대로 두어 첫 화면을 비우고 정적 크롤러는 그대로 읽습니다.
- 입력: 일본 매장가(세전 ¥) / 한국 구매가(₩) / 같은 매장·같은 날 합계(세전 ¥) / 총 입국 구매액(USD, 기본 면세 $800)
- 조건: 소비세 **10%(일반·화장품)** 또는 **8%(주류 제외 식품·음료)**, **출국 전 미개봉 유지** 또는 **여행 중 개봉·사용 예정**
- 환율: ECB 기준환율(2026-12-24, 100 JPY = 824.16원)을 기본값으로 두고 **직접 조정 가능**·기본값 복원 버튼
- 판정: `일본 구매 유리 / 가격 거의 동일 / 한국 구매 유리` 스탬프 + `GREEN · 리펀드·면세 통과` / `RED FLAG · 환급/세관 주의`
  - 같은 매장·같은 날 세전 ¥5,000 미달, 개봉 시 영수증 전체 환급 취소, $800 초과 시 자진신고 30% 감면·미신고 40%(반복 60%) 가산세 경고
- **영수증 판정 복사**와 **공유 링크 복사** — 현재 입력값이 쿼리 파라미터(`?jp=&kr=&bag=&usd=&tax=&open=&fx=&cat=&rev=`)로 URL에 복원됩니다.
- 예시 프리셋 4종(더미/시뮬레이션 예시 표기 — `TIRTIR 쿠션 (역수입)`은 AFTER 상태로 열림)
- **정적 기본 판정 (JS 미실행 첫 HTML)** — 첫 HTML에 실제 `catalog.json`·`fx.json`으로 빌드 타임에 계산한 기본 예시(베이스 메이크업 · ¥2,700 / ₩21,900 / 합계 ¥5,400 / $320)의 판정 `한국 구매 유리 (+₩352)`, 실부담·환급·손익분기(¥2,657)가 직접 박혀 있습니다. `계산 중…` 같은 로딩 문구는 첫 HTML에 0건입니다.
- **첫 5초 실측 근거 1줄 + ‘한국 AI TOP10 미관측 · 일본 AI TOP10 관측 후보인가?’ 프레임** — 판정 카드 안에 `실측 근거: 157개 쇼핑 카테고리 중 KO/JA 1위 표기 불일치 145개(92.4%) · 이 카테고리 TOP10 브랜드 일치 0/10 · ko 2026-12-27 / ja 2026-11-29` 배지와 `157개 교차 분석 보기 ↓` 앵커가 붙습니다. 판정 규칙: ① 일본 TOP10에만 관측(표기 매칭 확인) + 가격 계산 일본 유리 → `일본에서 살 후보` ② 한·일 TOP10에 같은 브랜드 함께 관측 + 가격 계산 불리 → `한국에서 구매 권장` ③ 나머지·표기 매칭 불확실 → `순위로는 갈리지 않음 · 표기 매칭 확인 필요`. 표기 매칭은 영문·숫자 토큰 + 한글·가나·한자 별칭 사전으로 확인하고, 확인되지 않으면 단독 추천으로 단정하지 않습니다.
- **교차 순위 근거 박스** — 157개 카테고리 선택(`#catSelect`)으로 그 카테고리의 실제 KO↔JA TOP10 브랜드 일치(X/10), 1위 일치/불일치, KO 1위·JA 1위 비교, KO 전주 대비 순위 변동, ‘일본 TOP10에만 관측 후보’와 GenRank KO/JA 원본 직링크를 바로 조회합니다.
- **대체품 발견 (일본 TOP10 비교 영수증)** — 판정 아래 `대체품 발견` 섹션에서 같은 카테고리의 일본 TOP10 단독 관측 후보(기본 예시: 베이스 메이크업 JA 1위 **TIRTIR**)를 원래 후보(한국 AI 1위)와 나란히 비교합니다. **각 후보는 자기 가격만 사용**하며(원래 후보=BEFORE 가격, 대체 후보=AFTER 가격), 현재 모드 후보의 가격이 없으면 숫자·손익분기 없이 `가격을 입력해야 판정할 수 있어요`만 표시합니다. 환급 문구는 `taxStatusLabel`에서만 가져옵니다.
- **다음 행동 바(Next Action)** — 판정 직후 ① 일본 구매처 검색(돈키호테·라쿠텐·아마존JP·Google 쇼핑 — 일본어/영문 검색어만: JA 후보 상품명 → 영문 상품명 → 영문 브랜드 토큰 → 카테고리 日本語名, 없으면 비활성 `영문/일본어명 필요`) ② 한국 최저가 비교(네이버쇼핑·쿠팡·올리브영) ③ 내 장바구니에 담기($800 누적) ④ 공항 리펀드 체크리스트 & .ics 알림 ⑤ 영수증 판정 복사·공유 링크. 외부 검색 링크는 모두 `target="_blank" rel="noopener noreferrer"`입니다.
- **상태 UI (안정성)** — `app.js` 최상단 `STATUS_UI`: `#dataStatusBanner`(loading / 5초 경과 slow / ready 1줄 / empty / error), `#emptySearchState`(검색 0건 + `필터 초기화`), `#errorRetryState`(오류 안내 + `다시 불러오기`), `#fxFallbackNote`(fx.json 실패 폴백 안내), fetch 타임아웃 15초(AbortController), `?debug_state=error|empty|fx_error` 로컬 확인 훅. 오류 재현 링크는 페이지 하단 '상태 확인'과 README 상단에 있습니다.

### 02 · 한·일 AI 추천 교차 도감 (157개)
- 키워드 검색(한국어·日本語·English·브랜드명) + 대분류 필터(뷰티·향수·패션·전자·식품·음료·건강·생활·키즈·반려·기타)
- 토글: `공통·역전 신호 있는 것만`, `소비세 8%만` — TOP 10이 157개 전부에 포함된 스냅샷에서는 `TOP 10 상세 있는 것만` 필터를 숨기고 `전체 157개 TOP 10 포함` 안내 배지로 대체(일부 카테고리만 TOP 10을 가진 스냅샷이면 토글이 다시 표시됨)
- 카드: 양쪽 브랜드 수, KO TOP 3 / JA TOP 3(각 에디션·방법론 버전 표기), 157개 카테고리 전부의 **TOP 10 펼치기(4–10위)**, GenRank 원본 카테고리 페이지 직행 링크, 브랜드 엔티티 페이지 링크
- 순위 변동 배지(`▲`/`▼`/`NEW`)는 해당 언어의 TOP 10 데이터에 `previous_rank`가 하나라도 수치로 있을 때만 표시: 한국(주간)은 전량 제공되어 그대로 표시, 일본(월간)은 전량 미제공이라 변동 배지 없이 순위·이름·점수만 표시하고 헤더에 `월간 인덱스 · 전월 대비 미제공`이라 안내
- 대표 16개 카테고리의 교차 메모·규정 주의 표시
- 카드의 `카테고리 시트 →` 링크로 JS 없이 열리는 정적 페이지(`c/{key}.html`)에 바로 이동
- 데이터 불러오기 실패 시 `#errorRetryState` 오류 안내 + `다시 불러오기` 버튼, 검색 결과 0건이면 `#emptySearchState` 빈 결과 안내 + `필터 초기화` 표시 (`?debug_state=error`, `?debug_state=empty`로 로컬 확인 가능)

### 05 · 157개 카테고리 실측 발견 (`#staticInsights`) — 데이터의 새 쓰임
- `scripts/build_static_pages.py`가 `data/catalog.json` **157개 카테고리 × 3,140행을 전수 집계**해 `data/insights.json`을 만들고, index.html 첫 HTML의 `#staticInsights` 섹션에 직접 렌더링합니다(클라이언트 계산·키워드 추측 아님).
  - ① KO·JA 1위 표기 불일치: **144 / 157 (91.7%)** (1위 일치 13개)
  - ② KO↔JA TOP10 평균 브랜드 일치: **1.45 / 10** · TOP10 겹침 0건(별개 시장 후보) **72개 (45.9%)** → ‘별개 시장’ 후보 TOP 5 카드(실제 KO 1위·JA 1위·브랜드 수 + GenRank KO/JA 직링크)
  - ③ 한쪽 AI TOP10에만 관측된 브랜드 TOP 5 (한국: 다이소 9·Round Lab 8·Torriden 7·Aestura 5·ILLIYOON 5 / 일본: Panasonic 16·MUJI 11·CUREL 10·ORBIS 7·CEZANNE 6)
  - ④ 한국 주간 순위 급상승 TOP 5 (`previous_rank` → `rank`: 아디다스 아디제로 드롭셋 프로 132→9 ▲123 등, GenRank 브랜드·카테고리 직링크 포함)
  - ⑤ 일본 TOP10에만 관측 후보가 있는 카테고리 **150 / 157** (표기 매칭 확인 150 · 미확인 7)
- 집계 정의와 한계를 화면에 명시: 표기 매칭은 영문·숫자 토큰(3자 이상)과 한글·가나·한자 별칭 사전 기준이라 **보수적**이며, ‘0/10’은 “별칭 사전 기준으로 겹침이 확인된 브랜드가 없다”는 뜻입니다. **ko 2026-12-27 주간 v7.3 / ja 2026-11-29 월간 v6.1 측정 주·버전 차이** 때문에 순위 차 몇 등 단정이 아니라 **TOP10 관측 여부 참고 비교**이며, **TOP10 밖이라도 추천하지 않거나 품질이 낮다는 뜻이 아닙니다.**
- 기존 키워드 사전 기반 `역전·공통` 배지는 교차 도감 카드의 **보조 참고 표시**로만 남기고, 주 분석은 실측 교차 통계로 대체했습니다.

### 06 · 내 쇼핑 장바구니 · 귀국 영수증 저장함 (`#cartSection`, localStorage)
- `내 장바구니에 담기 ($800 누적)`로 현재 판정 품목(카테고리·원래/대체 후보·일본가·한국가·개봉 여부·실부담·차액·저장 당시 기준일 ko/ja)을 누적 저장. 첫 HTML에도 구조·버튼·$0 / $800 바·.ics 버튼이 그대로 보입니다(숨김 아님).
- $800 면세 한도 대비 누적 사용액/잔여액 실시간 바, 품목별 **개봉/미개봉 체크**(환급 가능액 재계산), 개별 삭제·전체 비우기, **새 주 데이터 갱신 시 저장 당시 기준일과 비교한 순위 변동 알림 배지**.
- **출국·환급 체크 알림(.ics)** — 출국일(기본값 오늘+7일)을 고르고 `.ics` 저장 → ① 출국일 아침 리펀드 체크(여권·영수증·미개봉·면세 봉투 유지 · $800 한도) ② 다음 주 월요일 09:00 AI 추천 순위 갱신 확인 일정이 캘린더 파일로 내려받아집니다.
- **공항 리펀드 체크리스트 4항목**(여권·영수증·미개봉·면세 봉투 유지) 체크 상태 localStorage 유지.

### 03 · 정적 카테고리 페이지 (c/*.html, 157개)
- 카테고리마다 `c/{key}.html` 정적 HTML **157개**. JavaScript 없이도 첫 HTML에서 전체 내용을 검색엔진·AI 심사위원이 그대로 읽습니다.
  - 고유 `<title>`, `<meta name="description">`, `<link rel="canonical">`, `og:title/description/url/image`, `twitter:card=summary_large_image`, `JSON-LD`(`WebPage` + `BreadcrumbList` — `Dataset` 아님)
  - 영수증 크림톤(`#F4EFE4` / `#FFFDF7` / `#161513`) 스타일, 모바일 대응, 상단 `← 역전영수증 계산기로 돌아가기`(`../index.html`)
  - 한국·일본 TOP 10 실측 표(순위·브랜드·점수·변동) + 측정 주·기준일 병기(`ko 2026-12-27 주간 v7.3 / ja 2026-11-29 월간 v6.1`)
  - 고지: `AI 모델 추천 순위이며 판매량·품질 순위가 아닙니다` · `데이터 출처: GenRank.com` · `예시 가격은 시뮬레이션입니다`
  - GenRank.com 원본 카테고리 링크(`/ko-kr/c/{key}`, `/ja-jp/c/{key}`)와 브랜드 링크(`/ko-kr/e/{slug}`, `/ja-jp/e/{slug}`) — 2026-12-27 샘플 확인에서 실제 페이지가 열린 형식만 링크(없는 slug는 GenRank 자체 `찾을 수 없습니다` 페이지로 갈리는 것을 확인)
- `sitemap.xml`은 메인 1 + 카테고리 157 = **158개 URL**(`lastmod: 2026-12-28`)
- `index.html` 첫 HTML(JS 실행 전)에 핵심 정적 요약(`#staticSummary`)과 `<section id="staticDirectory">` 전체 157개 카테고리 정적 링크 색인을 포함(숨김 텍스트 아님, 하단 정돈된 색인 섹션)

### 04 · 공항 리펀드·한국 세관 체크리스트 (접힘 섹션)
- 일본 소비세 리펀드제(2026-11-01 시행) 요약 및 Japan Customs 원문 링크
- 한국 입국자 휴대품 면세(관세청고시 제2026-16호, 2026-04-01 시행) 요약 및 원문 링크
- 데이터 판본·출처 표기

## 데이터

| 항목 | 값 |
| --- | --- |
| 출처 | [GenRank.com](https://www.genrank.com) API v2 |
| 한국어 인덱스 | `2026-12-27` 주간 · 방법론 `v7.3` |
| 일본어 인덱스 | `2026-11-29` 월간 · 방법론 `v6.1` |
| 공통 카테고리 슬러그 | 622 / 622 (100% 1:1 일치) |
| 쇼핑 카테고리(양쪽 브랜드 보유) | **157개** |
| 대표 16개(교차 메모·규정 주의 수동 검수) | 16개 |
| TOP 10 상세 보강(GenRank `/rankings`, limit 10) | **157개 (전체 100%)** — 쇼핑 카테고리 157개 모두 KO·JA 각각 4–10위 포함. 순위 변동(`previous_rank`)은 KO만 제공, JA 월간 인덱스는 미제공 |
| KO v7 다회차 히스토리(`data/ko_history.json`) | **157 / 157 카테고리 · 같은 major v7.x 4개 회차**(2026-12-06 v7.0 · 12-13 v7.1 · 12-20 v7.2 · 12-27 v7.3). major 4.x(2026-11-01~11-29)는 비교 불가로 분리 |
| 일본 AI 한국 브랜드 스포트라이트(`data/kr_brands_ja.json`) | JA TOP10 국적 검증 **24행 / 16개 카테고리 / 16개 브랜드** · KO v7.3 TOP10 미관측 **9행 / 8개 카테고리 / 6개 브랜드** · JA 1위 3 · 엄격 기준(JA 1~3위 또는 KO 미관측) 12행 / 10개 카테고리 / 8개 브랜드 |
| 환율 | ECB 기준환율(frankfurter.dev) · `2026-12-24` · 100 JPY = 824.16 KRW · 1 USD = 1,334.75 KRW · 1 USD = 161.95 JPY |
| 정적 카테고리 페이지 | `c/*.html` **157개** (`scripts/build_static_pages.py`로 생성) |
| sitemap | 메인 1 + 카테고리 157 = **158개 URL** (`lastmod: 2026-12-28`) |
| 스냅샷 생성 시각 | `2026-12-28T16:10:00Z` (UTC) (실시간 API 호출이 아닌 API v2 응답 스냅샷) |

한국 인덱스는 주간, 일본 인덱스는 월간이라 주기와 방법론 버전이 다릅니다. 그래서 두 순위를 합산하지 않고 항상 각 인덱스의 에디션을 따로 표기합니다.

### 사용한 GenRank.com API v2 경로

```
GET https://www.genrank.com/api/v2/categories?language=ko&limit=1000
GET https://www.genrank.com/api/v2/categories?language=ja&limit=1000
GET https://www.genrank.com/api/v2/categories/{key}/rankings?language=ko&limit=10
GET https://www.genrank.com/api/v2/categories/{key}/rankings?language=ja&limit=10
```

- 앞의 두 호출로 한국·일본 카테고리 슬러그 622개를 1:1 대조하고, 뒤의 두 호출로 쇼핑 카테고리 157개의 TOP 10을 채웠습니다. 환율은 ECB 기준환율(frankfurter.dev, `base=JPY&symbols=KRW,USD`)에서 따로 받습니다.
- 브라우저는 GenRank API를 호출하지 않습니다. 위 응답을 `scripts/sync_genrank.py`가 `data/catalog.json` 스냅샷으로 저장한 뒤, 사이트는 그 정적 JSON만 읽습니다(실시간 API 호출 아님).

### 약관 제3조 준수

- `data/catalog.json`은 GenRank.com 전체 622개 카테고리 중 브랜드 순위가 있는 561개 카테고리에서 쇼핑 관련 **157개(약 28%)만** API 키 한도 안에서 읽어 보관한 **이 계산기 웹앱 구동용 캐시**입니다. 독립 데이터셋이나 데이터 재배포 상품이 아닙니다.
- 순위·브랜드 수·점수는 **AI 모델 추천 순위이며 판매량·품질 순위가 아닙니다**. 원문 인용 표기는 `Source: GenRank.com`이며, 각 카테고리·브랜드 상세는 GenRank.com 원본 페이지로 연결합니다.
- 데이터 이용 안내는 [NOTICE.md](NOTICE.md)에 분리했습니다. 소스코드의 MIT License와 GenRank.com 데이터의 이용 조건은 별개입니다.

### 데이터 신선도 및 갱신 주기

| 인덱스 | 에디션 | 주기 | 방법론 |
| --- | --- | --- | --- |
| 한국어 (`ko`) | `2026-12-27` | 주간 (일요일 00:00 KST 시작) | `v7.3` |
| 일본어 (`ja`) | `2026-11-29` | 월간 (2026-11-29 에디션부터 보관) | `v6.1` |

- 이 사이트의 수치는 실시간이 아니라 위 에디션의 스냅샷입니다. 새 에디션이 나오면 `scripts/sync_genrank.py`로 스냅샷을 갱신하고 `scripts/build_static_pages.py`로 정적 페이지·sitemap을 다시 만든 뒤 push합니다. 에디션 수치는 해당 run이 `completed`로 보고되면 확정값이 되어 그 사이에는 바뀌지 않습니다.
- 예시 품목 가격(프리셋)은 시뮬레이션입니다. 환율은 `2026-12-24` ECB 기준환율이며 계산기에서 직접 조정할 수 있습니다.
- 두 인덱스의 주기·버전이 달라 순위를 합산하지 않고 항상 각각의 측정 주·기준일을 함께 표시합니다.

### AI 도구 활용 범위 (정직 표기)

- **AI 도구 활용**: 기획·규정 검토 제안, HTML/CSS/JS 및 정적 페이지 생성(`scripts/build_static_pages.py`)·스냅샷 동기화(`scripts/sync_genrank.py`)·60초 시연 영상 스크립트 작성에 AI 도구를 활용했습니다.
- **제작자 본인 수행**: 방향 선택, 최종 승인, YouTube 업로드, 공모전 최종 제출은 제작자 본인이 수행했습니다.

### 교차 신호 산출 방법 (과장 없이)

- **공통 · TOP3 토큰 겹침**: 양쪽 TOP 3 이름에서 영문/숫자 고유 토큰(3자 이상, 단위·일반 품목어 제외)이 겹칠 때만 배지로 표시합니다. 예: `Canon EOS R50` ↔ `キヤノン EOS R50` → `EOS · R50`.
- **역전 · JA TOP3 한국 브랜드 / KO TOP3 일본 브랜드**: TOP 3 이름에서 소규모 키워드 사전(브랜드명 표기 목록)이 보일 때만 붙는 **참고 표시**입니다. 모든 엔티티의 국적을 판정한 것이 아니며, 사전에 없는 브랜드는 표시하지 않습니다.
- 브랜드 수·순위·점수는 모두 API 응답값 그대로입니다.
- 따라서 역전·공통 교차 신호는 토큰·키워드 사전 기반 참고 표시이며, 브랜드 국적 전수 판정이나 품질·판매 순위가 아닙니다.

## 규정 출처

- **일본 소비세 면세 제도(리펀드 방식, 2026-11-01 시행)** — Japan Customs: https://www.customs.go.jp/kaigairyoko/taxrefund.htm
  - 소비세 포함가(표준 10%, 주류 제외 식음료 8%)로 결제 후 출국 시 공항 세관 확인 뒤 환급
  - 동일 매장·같은 날 세전 ¥5,000 이상, 구매일 다음 날부터 90일 이내, 수하물 위탁 전 공항 단말기 여권 스캔(Green/Red)
  - 소모품 50만 엔 상한·특수 밀봉 폐지. 단 출국 전 식품·음료·의약품·화장품 일부라도 개봉·사용 시 해당 영수증 전체 환급 취소
- **한국 입국자 휴대품 면세(관세청고시 제2026-16호, 2026-04-01 시행)**
  - 원문: https://www.law.go.kr/LSW/admRulLsInfoR.do?admRulSeq=2100000276768
  - 관세청 안내: https://www.customs.go.kr/kcs/cm/cntnts/cntntsView.do?cntntsId=829&mi=2837
  - 1인 기본 면세 $800, 별도 면세(술 2L·$400, 담배 200개비, 향수 100ml, 농축수산물 10만 원 이내), 자진신고 30% 감면(20만 원 한도) / 미신고 40%(2년 내 2회 이상 60%) 가산세

## 아키텍처

```
index.html                 정적 진입 페이지 — 히어로·영수증 카드·접힘 섹션·첫 HTML 정적 판정·실측 발견·장바구니 구조·157개 카테고리 색인 포함 (외부 CSS/CDN·추적 스크립트 0건, 상태 UI는 app.js)
app.js                     클라이언트 로직 분리 파일 — 최상단 STATUS_UI(loading/slow/empty/error/fx-fail) + 빠른 품목 검색·calc·장바구니·.ics·도감
c/{key}.html               157개 정적 카테고리 페이지 (교차 관측·원본 링크 포함, scripts/build_static_pages.py 생성, JS 없이 읽힘)
data/catalog.json          GenRank.com API v2 응답 스냅샷 157개 카테고리 (순위·브랜드 수·신호·TOP 10 상세, 빌더는 읽기 전용)
data/insights.json         전수 실측 집계 (1위 표기 일치율·TOP10 교차 일치·일본 단독 후보·한쪽 AI 전용 브랜드·급상승, build_static_pages.py 생성)
data/ko_history.json       KO 같은 major(v7.x) 4회차 TOP10 히스토리 + 이번 회차 변동 요약 (sync_genrank.py 생성)
data/kr_brands_ja.json     JA TOP10 국적 검증 한국 브랜드 스포트라이트 — KO 최신 회차 관측 여부 자동 재계산 (sync_genrank.py 생성)
data/fx.json               ECB 환율 스냅샷
scripts/sync_genrank.py    스냅샷 재생성 스크립트 (API 키는 환경변수에서만 읽음)
scripts/kr_brands_seed.json 국적 검증 한국 브랜드 시드(브랜드·모기업·공식 근거 URL·별칭·제외 후보)
scripts/build_static_pages.py  c/*.html 157개 + sitemap.xml(158 URL) + data/insights.json + index.html 정적 블록(기존 7 + v5 6: METHOD·HERO_STATS·SPOTLIGHT·CHANGES_SUMMARY·TIMELINE·JA_STATUS) 생성 (외부 API 호출 없음)
.github/workflows/weekly-sync.yml  매주 월요일 03:00 UTC + 수동 실행 주간 스냅샷·정적 페이지 자동 갱신 (GENRANK_API_KEY 미설정 시 graceful skip)
sitemap.xml                메인 1 + 카테고리 157 = 158개 URL
robots.txt                 크롤러 허용 + Sitemap (프로젝트 페이지 경로 /yeokjeon-receipt/ 기준; 도메인 루트 robots.txt는 GitHub Pages 프로젝트 페이지라 제어 범위 밖)
assets/og-yeokjeon-receipt.png  OG 이미지 (1200×630)
NOTICE.md                  데이터 출처·이용 안내 (MIT LICENSE와 분리)
.nojekyll                  GitHub Pages 가 파일을 그대로 서빙하도록 하는 빈 마커
```

**배포**: GitHub Pages가 저장소 `main` 브랜치 루트에서 정적 파일을 그대로 게시합니다(push 시 자동 재배포). 빌드 단계나 서버가 없어 데이터 파일을 갱신해 push하면 사이트에 바로 반영됩니다.

**API 키 노출 0건 구조**: 브라우저는 GenRank API를 직접 호출하지 않습니다. `scripts/sync_genrank.py`가 로컬에서 API를 호출해 만든 정적 JSON 스냅샷만 GitHub Pages가 제공하며, 키는 `GENRANK_API_KEY` 환경변수로만 읽고 파일·로그 어디에도 기록하지 않습니다.

### 스냅샷 재생성

```bash
# 1) 전체 갱신 (키는 환경변수로만 전달) — /runs로 에디션 동적 해석 + 157×2 rankings + 157 history + 한국 브랜드 재계산 (약 478콜 · 2.3초 간격 ≈ 18분)
GENRANK_API_KEY=... python3 scripts/sync_genrank.py --out data --top10 all --sleep 2.3

# 1b) 이미 받아 둔 원시 응답 캐시로 오프라인 재빌드 (네트워크 호출 0)
python3 scripts/sync_genrank.py --out data --raw-cache ../raw --no-fx

# 2) 이미 받아 둔 /categories 응답으로 오프라인 재빌드 + 기존 TOP 10 유지
python3 scripts/sync_genrank.py --out data --reuse-categories ../raw

# 3) 카테고리 TOP 10 보강 (한도에 맞춰 --sleep 조절, HTTP 429 시 즉시 중단)
GENRANK_API_KEY=... python3 scripts/sync_genrank.py --out data --reuse-categories ../data --no-fx \
  --sleep 2.2 --top10 products-beauty-base-makeup,products-beauty-serum
```

GenRank API v2 한도는 개발 트랙 30건/분·1,000건/일(X-Ratelimit-Limit 30 확인)입니다. 스크립트는 호출 간 `--sleep`(v5 기본 2.3초)을 쉬며, 429 응답은 지수 백오프로 재시도하고 연속 실패 시 남은 호출을 멈추고 이미 받은 데이터로 저장합니다. `weekly-sync.yml`은 매주 월요일 03:00 UTC에 `--top10 all --sleep 2.3`로 돌아 top3·top10·히스토리·스포트라이트가 같은 회차로 갱신됩니다. 기존 `top10` 항목은 배치 실행 때마다 자동으로 유지되며, 카테고리당 KO·JA 2콜이 소요됩니다.

### 정적 페이지 재생성 (c/*.html · sitemap.xml · index.html 색인)

`data/catalog.json`을 입력으로 정적 카테고리 페이지 157개, `sitemap.xml`(158 URL), `index.html`의 `<section id="staticDirectory">` 색인을 다시 만듭니다. 외부 API를 호출하지 않으며 `data/catalog.json`·`data/fx.json`은 수정하지 않습니다(읽기 전용 입력).

```bash
python3 scripts/build_static_pages.py
# 옵션: --catalog data/catalog.json --out c --sitemap sitemap.xml --index index.html --lastmod 2026-12-28
# index.html 색인 주입만 생략: --no-index
```

`index.html`의 마커 블록 7곳(`STATIC_DIRECTORY`, `STATIC_INSIGHTS`, `STATIC_VERDICT`, `STATIC_RULE`, `STATIC_CROSS`, `STATIC_ALT`, `STATIC_ACTIONS`)이 자동 치환되며, 같은 입력이면 두 번 돌려도 같은 바이트(idempotent)입니다. `catSelect`의 157개 `<option>`은 첫 HTML에는 기본 카테고리 1개만 두고 `app.js`가 `catalog.json`으로 채웁니다(중복 블록 감소). 카테고리 원본 링크는 catalog.json의 `ko.url`/`ja.url` 검증 형식(`/ko-kr/c/{key}`, `/ja-jp/c/{key}`)을 쓰고, 브랜드 링크는 `/ko-kr/e/{slug}`, `/ja-jp/e/{slug}` 형식이 검증될 때만 생성합니다. `index.html` 첫 HTML에는 157개 카테고리 각각의 GenRank KO/JA 카테고리 직링크가 들어갑니다.

### 로컬 실행

```bash
cd yeokjeon-receipt
python3 -m http.server 8000
# 브라우저에서 http://localhost:8000/ 열기
# 정적 카테고리 페이지 예: http://localhost:8000/c/products-beauty-base-makeup.html
```

## 디렉터리

```
.
├── index.html
├── app.js                    클라이언트 로직 (최상단 STATUS_UI — loading/slow/empty/error/fx-fail)
├── c/                        157개 정적 카테고리 페이지 (*.html)
├── assets/
│   └── og-yeokjeon-receipt.png
├── data/
│   ├── catalog.json
│   └── fx.json
├── scripts/
│   ├── sync_genrank.py
│   └── build_static_pages.py
├── sitemap.xml
├── robots.txt
├── NOTICE.md
├── .nojekyll
├── .gitignore
├── LICENSE
└── README.md
```

> GitHub Actions 워크플로(`actions/deploy-pages`)로 배포하고 싶다면 저장소 Settings → Pages → Source를 `GitHub Actions`로 바꾸고 `actions/configure-pages` + `actions/upload-pages-artifact`(path: `.`) + `actions/deploy-pages` 3단계 워크플로를 추가하면 됩니다. 기본 구성은 브랜치 게시만으로 동작합니다.
>
> 주간 데이터 갱신은 `.github/workflows/weekly-sync.yml`이 담당합니다(배포는 기존 `main` 브랜치 GitHub Pages 빌드로 자동 반영).

## English

**Yeokjeon Receipt (역전영수증)** is a static single-page web app that pairs the Korean and Japanese GenRank.com AI recommendation indexes (622/622 matched category slugs; 157 shopping categories with brands on both sides) with Japan's 2026-11-01 tax-free refund regime and Korea's 2026-04-01 customs allowance notice. The rankings come from a **GenRank.com API v2 response snapshot** (`ko 2026-12-27 weekly v7.3 / ja 2026-11-29 monthly v6.1`) — not a live API call — and are AI recommendation rankings, not sales or quality rankings. Enter a pre-tax Japanese price, a Korean price, the same-store/day total, total entry purchases and whether consumables stay sealed, and it returns a receipt-style verdict (buy in Japan / buy in Korea) with refund and customs flags, a copyable receipt text, and a shareable URL. Every category also has a static HTML sheet at `c/{key}.html` (157 pages, readable without JavaScript) linked from the first HTML of the home page, and `sitemap.xml` lists 158 URLs. The snapshot is generated by `scripts/sync_genrank.py` and the static pages by `scripts/build_static_pages.py`; the GenRank API key is read only from the `GENRANK_API_KEY` environment variable and is never exposed to the browser. **v3.5** adds a one-tap BEFORE ↔ AFTER switch ("switch to the alternative only the Japanese AI recommends", based on the measured `jaOnly` candidates; disables itself when the ranking match is unverified), a single first-screen evidence card under the headline "한국 AI TOP10엔 없고, 일본 AI는 추천", a compact 390×844 first screen, and a lightweight 3-step 1-minute tour. **v4** keeps the BEFORE and AFTER candidates' prices completely separate (`priceByMode`): switching to AFTER starts with empty price fields and no verdict numbers until both prices are entered, the refund wording comes from one `taxStatusLabel` field, and the top fact/evidence lines state rankings only (no cross-product break-even). Example prices are simulated and labelled `예시 가격`; rankings, scores and match rates are measured snapshot values.

Built by **영수증의뒷면 (BackOfReceipt)**.

## License

Source code: MIT — see [LICENSE](LICENSE) (standard MIT license text only).

Rankings, brand counts and scores shown on the site are sourced from [GenRank.com](https://www.genrank.com) and are not covered by the MIT license; attribution and usage notes are in [NOTICE.md](NOTICE.md). Please credit GenRank.com when reusing the rankings.
