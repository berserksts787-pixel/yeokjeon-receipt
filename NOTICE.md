# NOTICE — 데이터 출처 및 이용 안내

역전영수증 (Yeokjeon Receipt)의 **소스코드**(HTML/CSS/JS, `scripts/*.py`)는 [LICENSE](LICENSE)의 MIT License를 따릅니다.
반면 화면에 표시되는 **순위·브랜드 수·점수** 등 데이터는 GenRank.com이 제공한 것으로, MIT License의 적용 대상이 아닙니다.

## 데이터 출처

- 출처: **GenRank.com** — https://www.genrank.com (API v2)
- 인용 표기: `Source: GenRank.com`
- 데이터 판본: `ko 2026-12-20 주간 v7.2` / `ja 2026-11-29 월간 v6.1` (스냅샷 생성 `2026-12-26T14:39:22Z`)
- 데이터 이용 조건·라이선스 문의: https://www.genrank.com/terms (데이터 라이선스 문의 hello@genrank.com)

## 이 프로젝트가 데이터를 다루는 방식

- 이 사이트는 **실시간 API 호출이 아니라** GenRank.com API v2 응답 스냅샷(`data/catalog.json`)을 정적 파일로 보관해 계산기 웹앱을 구동합니다.
- `data/catalog.json`은 GenRank.com 전체 622개 카테고리 중 브랜드 순위가 있는 561개 카테고리에서, 쇼핑 관련 **157개(약 28%)만** API 키 한도 안에서 읽어 보관한 **이 계산기 웹앱 구동용 캐시**입니다. 독립 데이터셋이나 데이터 재배포 상품이 아닙니다.
- 순위는 **AI 모델 추천 순위이며 판매량·품질 순위가 아닙니다**. 역전·공통 교차 신호는 토큰·키워드 사전 기반 참고 표시이며, 브랜드 국적 전수 판정이나 품질·판매 순위가 아닙니다.
- 카테고리·브랜드 상세는 GenRank.com 원본 페이지(`/ko-kr/c/{key}`, `/ja-jp/c/{key}`, `/ko-kr/e/{slug}`, `/ja-jp/e/{slug}`)로 연결하며, 정적 카테고리 페이지(`c/*.html`)에도 같은 출처·판본·고지를 함께 표기합니다.
- 예시 품목 가격(프리셋)은 시뮬레이션입니다. 환율은 ECB 기준환율(frankfurter.dev, `2026-12-24`)입니다.
- 규정 요약은 Japan Customs(2026-11-01 리펀드제)와 관세청고시 제2026-16호(2026-04-01 시행) 원문을 근거로 한 정보 제공용 안내이며 법률·세무 조언이 아닙니다.
