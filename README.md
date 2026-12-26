# 역전영수증 (Yeokjeon Receipt)

**KO ↔ JP AI Shopping & Airport Refund Check** — 한국·일본 AI 추천 브랜드와 2026-11-01 개정 일본 소비세 리펀드제, 한국 휴대품 면세 규정을 한 화면에서 계산하는 정적 웹앱입니다.

- 라이브: https://berserksts787-pixel.github.io/yeokjeon-receipt/
- 저장소: https://github.com/berserksts787-pixel/yeokjeon-receipt
- 제작: **영수증의뒷면 (BackOfReceipt)**

> 정보 제공용 도구이며 법률·세무 조언이 아닙니다. 예시 품목 가격은 시뮬레이션용으로 실제 매장가·환율·환급 수수료·세관 판정에 따라 달라집니다.

---

## 왜 이 도구인가

"한국서 살까, 일본서 살까?"를 묻는 순간은 보통 **일본 여행 전날 밤**입니다. 기존의 순위 대시보드는 "무엇이 몇 위인지"만 보여 주고, 정작 그 브랜드를 어디서 사야 하는지는 계산해 주지 않습니다. 역전영수증은 두 가지를 결합합니다.

1. **한·일 AI 추천 교차 지수** — GenRank.com API v2의 한국어 인덱스(주간)와 일본어 인덱스(월간)에서 **동일 슬러그로 1:1 매칭되는 622개 카테고리** 중, 양쪽 모두 브랜드가 있는 **쇼핑 카테고리 157개**를 나란히 놓고 TOP 3와 TOP 10(4–10위)을 비교합니다.
2. **현실 제약 1개: 2026-11-01 일본 리펀드제 + 한국 휴대품 면세** — 매장 즉시 면세가 사라지고 "출국 시 공항 환급"으로 바뀐 제도 아래에서, 세전가·동일 매장 합계·총 입국 구매액·개봉 여부를 넣으면 실부담가와 환급 가능 여부를 즉시 판정합니다.

대표적인 교차 신호(2026-12-26 스냅샷 기준, 157개 중 신호 36개):

- 일본 AI TOP 3에 한국 브랜드가 보이는 카테고리 3곳 — `베이스 메이크업` 1위 **TIRTIR**, `네일` 1위 **ohora**, `마스크팩` 1위 **innisfree**.
- 한국 AI TOP 3에 일본 브랜드가 보이는 카테고리 17곳 — 소니, 캐논, 유니클로, 아식스, 시마노, 다이와, 세이코, 야마하, 혼다, 아사히, 다이소, 무인양품, 스노우피크 등.
- 양쪽 TOP 3에 같은 브랜드/제품 토큰이 겹치는 카테고리 19곳 — Canon EOS R50, Nintendo Switch 2, KONG, Garmin, Yonex, Salomon, Godiva, JBL, Gillette 등.

## 기능

### 01 · 실구매·리펀드 계산기
- 입력: 일본 매장가(세전 ¥) / 한국 구매가(₩) / 같은 매장·같은 날 합계(세전 ¥) / 총 입국 구매액(USD, 기본 면세 $800)
- 조건: 소비세 **10%(일반·화장품)** 또는 **8%(주류 제외 식품·음료)**, **출국 전 미개봉 유지** 또는 **여행 중 개봉·사용 예정**
- 환율: ECB 기준환율(2026-12-24, 100 JPY = 824.16원)을 기본값으로 두고 **직접 조정 가능**·기본값 복원 버튼
- 판정: `일본 구매 유리 / 가격 거의 동일 / 한국 구매 유리` 스탬프 + `GREEN · 리펀드·면세 통과` / `RED FLAG · 환급/세관 주의`
  - 같은 매장·같은 날 세전 ¥5,000 미달, 개봉 시 영수증 전체 환급 취소, $800 초과 시 자진신고 30% 감면·미신고 40%(반복 60%) 가산세 경고
- **영수증 판정 복사**와 **공유 링크 복사** — 현재 입력값이 쿼리 파라미터(`?jp=&kr=&bag=&usd=&tax=&open=&fx=`)로 URL에 복원됩니다.
- 예시 프리셋 4종(더미/시뮬레이션 예시 표기)

### 02 · 한·일 AI 추천 교차 도감 (157개)
- 키워드 검색(한국어·日本語·English·브랜드명) + 대분류 필터(뷰티·향수·패션·전자·식품·음료·건강·생활·키즈·반려·기타)
- 토글: `공통·역전 신호 있는 것만`, `소비세 8%만` — TOP 10이 157개 전부에 포함된 스냅샷에서는 `TOP 10 상세 있는 것만` 필터를 숨기고 `전체 157개 TOP 10 포함` 안내 배지로 대체(일부 카테고리만 TOP 10을 가진 스냅샷이면 토글이 다시 표시됨)
- 카드: 양쪽 브랜드 수, KO TOP 3 / JA TOP 3(각 에디션·방법론 버전 표기), 157개 카테고리 전부의 **TOP 10 펼치기(4–10위)**, GenRank 원본 카테고리 페이지 직행 링크, 브랜드 엔티티 페이지 링크
- 순위 변동 배지(`▲`/`▼`/`NEW`)는 해당 언어의 TOP 10 데이터에 `previous_rank`가 하나라도 수치로 있을 때만 표시: 한국(주간)은 전량 제공되어 그대로 표시, 일본(월간)은 전량 미제공이라 변동 배지 없이 순위·이름·점수만 표시하고 헤더에 `월간 인덱스 · 전월 대비 미제공`이라 안내
- 대표 16개 카테고리의 교차 메모·규정 주의 표시

### 03 · 공항 리펀드·한국 세관 체크리스트 (접힘 섹션)
- 일본 소비세 리펀드제(2026-11-01 시행) 요약 및 Japan Customs 원문 링크
- 한국 입국자 휴대품 면세(관세청고시 제2026-16호, 2026-04-01 시행) 요약 및 원문 링크
- 데이터 판본·출처 표기

## 데이터

| 항목 | 값 |
| --- | --- |
| 출처 | [GenRank.com](https://www.genrank.com) API v2 |
| 한국어 인덱스 | `2026-12-20` 주간 · 방법론 `v7.2` |
| 일본어 인덱스 | `2026-11-29` 월간 · 방법론 `v6.1` |
| 공통 카테고리 슬러그 | 622 / 622 (100% 1:1 일치) |
| 쇼핑 카테고리(양쪽 브랜드 보유) | **157개** |
| 대표 16개(교차 메모·규정 주의 수동 검수) | 16개 |
| TOP 10 상세 보강(GenRank `/rankings`, limit 10) | **157개 (전체 100%)** — 쇼핑 카테고리 157개 모두 KO·JA 각각 4–10위 포함. 순위 변동(`previous_rank`)은 KO만 제공, JA 월간 인덱스는 미제공 |
| 환율 | ECB 기준환율(frankfurter.dev) · `2026-12-24` · 100 JPY = 824.16 KRW · 1 USD = 1,334.75 KRW · 1 USD = 161.95 JPY |

한국 인덱스는 주간, 일본 인덱스는 월간이라 주기와 방법론 버전이 다릅니다. 그래서 두 순위를 합산하지 않고 항상 각 인덱스의 에디션을 따로 표기합니다.

### 교차 신호 산출 방법 (과장 없이)

- **공통 · TOP3 토큰 겹침**: 양쪽 TOP 3 이름에서 영문/숫자 고유 토큰(3자 이상, 단위·일반 품목어 제외)이 겹칠 때만 배지로 표시합니다. 예: `Canon EOS R50` ↔ `キヤノン EOS R50` → `EOS · R50`.
- **역전 · JA TOP3 한국 브랜드 / KO TOP3 일본 브랜드**: TOP 3 이름에서 소규모 키워드 사전(브랜드명 표기 목록)이 보일 때만 붙는 **참고 표시**입니다. 모든 엔티티의 국적을 판정한 것이 아니며, 사전에 없는 브랜드는 표시하지 않습니다.
- 브랜드 수·순위·점수는 모두 API 응답값 그대로입니다.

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
index.html                 정적 단일 페이지(인라인 CSS/JS, 외부 CDN·추적 스크립트 0건)
data/catalog.json          157개 카테고리 스냅샷 (순위·브랜드 수·신호·TOP 10 상세)
data/fx.json               ECB 환율 스냅샷
scripts/sync_genrank.py    스냅샷 재생성 스크립트 (API 키는 환경변수에서만 읽음)
.nojekyll                  GitHub Pages 가 파일을 그대로 서빙하도록 하는 빈 마커
```

**배포**: GitHub Pages가 저장소 `main` 브랜치 루트에서 정적 파일을 그대로 게시합니다(push 시 자동 재배포). 빌드 단계나 서버가 없어 데이터 파일을 갱신해 push하면 사이트에 바로 반영됩니다.

**API 키 노출 0건 구조**: 브라우저는 GenRank API를 직접 호출하지 않습니다. `scripts/sync_genrank.py`가 로컬에서 API를 호출해 만든 정적 JSON 스냅샷만 GitHub Pages가 제공하며, 키는 `GENRANK_API_KEY` 환경변수로만 읽고 파일·로그 어디에도 기록하지 않습니다.

### 스냅샷 재생성

```bash
# 1) 전체 갱신 (키는 환경변수로만 전달)
GENRANK_API_KEY=... python3 scripts/sync_genrank.py --out data

# 2) 이미 받아 둔 /categories 응답으로 오프라인 재빌드 + 기존 TOP 10 유지
python3 scripts/sync_genrank.py --out data --reuse-categories ../raw

# 3) 카테고리 TOP 10 보강 (한도에 맞춰 --sleep 조절, HTTP 429 시 즉시 중단)
GENRANK_API_KEY=... python3 scripts/sync_genrank.py --out data --reuse-categories ../data --no-fx \
  --sleep 2.2 --top10 products-beauty-base-makeup,products-beauty-serum
```

GenRank API v2 한도는 개발 트랙 30건/분·1,000건/일, 기본 10건/분·100건/일입니다. 스크립트는 호출 간 `--sleep`(기본 7.5초)을 쉬며, 429 응답을 받으면 남은 호출을 멈추고 이미 받은 데이터로 저장합니다. 기존 `top10` 항목은 배치 실행 때마다 자동으로 유지되며, 카테고리당 KO·JA 2콜이 소요됩니다.

### 로컬 실행

```bash
cd yeokjeon-receipt
python3 -m http.server 8000
# 브라우저에서 http://localhost:8000/ 열기
```

## 디렉터리

```
.
├── index.html
├── data/
│   ├── catalog.json
│   └── fx.json
├── scripts/sync_genrank.py
├── .nojekyll
├── .gitignore
├── LICENSE
└── README.md
```

> GitHub Actions 워크플로(`actions/deploy-pages`)로 배포하고 싶다면 저장소 Settings → Pages → Source를 `GitHub Actions`로 바꾸고 `actions/configure-pages` + `actions/upload-pages-artifact`(path: `.`) + `actions/deploy-pages` 3단계 워크플로를 추가하면 됩니다. 기본 구성은 브랜치 게시만으로 동작합니다.

## English

**Yeokjeon Receipt (역전영수증)** is a static single-page web app that pairs the Korean and Japanese GenRank.com AI recommendation indexes (622/622 matched category slugs; 157 shopping categories with brands on both sides) with Japan's 2026-11-01 tax-free refund regime and Korea's 2026-04-01 customs allowance notice. Enter a pre-tax Japanese price, a Korean price, the same-store/day total, total entry purchases and whether consumables stay sealed, and it returns a receipt-style verdict (buy in Japan / buy in Korea) with refund and customs flags, a copyable receipt text, and a shareable URL. It is generated from a static snapshot (`data/catalog.json`) by `scripts/sync_genrank.py`; the GenRank API key is read only from the `GENRANK_API_KEY` environment variable and is never exposed to the browser.

Built by **영수증의뒷면 (BackOfReceipt)**.

## License

MIT — see [LICENSE](LICENSE). Data shown is sourced from GenRank.com; please credit GenRank.com when reusing the rankings.
