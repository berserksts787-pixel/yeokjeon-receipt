/* ============================================================================
 * 역전영수증 (Yeokjeon Receipt) — app.js
 * index.html 에서 분리한 클라이언트 스크립트. 상태 UI(STATUS_UI)가 파일 최상단에 있다.
 *
 * STATUS_UI — 화면 상태 전환 한 곳에서 관리
 *   loading  : #dataStatusBanner  "카탈로그 불러오는 중…" (정적 판정은 즉시 사용)
 *   slow(5s) : 5초 경과 시 "응답이 느립니다 (5초 경과)" 안내 (SLOW_MS = 5000)
 *   ready    : 컴팩트 1줄 "준비됨 · 157개 카테고리 로드 완료 · ko/ja 에디션"
 *   empty    : #emptySearchState  "검색 결과가 없습니다" + [필터 초기화]
 *   error    : #errorRetryState   "카탈로그를 불러오지 못했습니다" + [다시 불러오기]
 *   fx-fail  : #fxFallbackNote    "환율 파일(fx.json) 실패 — 내장 ECB 환율로 계산" 폴백 안내
 *
 * 재현 URL (로컬·라이브 동일):
 *   ?debug_state=error     → data/catalog.json 로딩 실패 화면 + 다시 불러오기
 *   ?debug_state=empty     → 검색 0건 빈 결과 화면 + 필터 초기화
 *   ?debug_state=fx_error  → data/fx.json 실패 폴백 안내 (카탈로그 내장 환율 사용)
 * 타임아웃: SLOW_MS 5000ms · TIMEOUT_MS 15000ms (AbortController)
 * ========================================================================== */
var STATUS_UI = (function () {
  'use strict';
  var SLOW_MS = 5000;
  var TIMEOUT_MS = 15000;
  var current = 'loading';
  var retryHandler = null;
  var resetHandler = null;

  function byId(id) { return document.getElementById(id); }
  function esc(s) {
    return String(s == null ? '' : s).replace(/[&<>"']/g, function (c) {
      return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c];
    });
  }

  function setState(st, detail) {
    current = st;
    var b = byId('dataStatusBanner');
    if (!b) return;
    b.setAttribute('data-state', st === 'loading-slow' ? 'loading' : st);
    if (st === 'loading') {
      b.innerHTML = '<span class="status-dot"></span><strong>카탈로그 불러오는 중…</strong> 정적 영수증 판정은 먼저 쓸 수 있습니다.';
    } else if (st === 'loading-slow') {
      b.innerHTML = '<span class="status-dot"></span><strong>응답이 느립니다 (5초 경과)</strong> 15초 안에 응답이 없으면 오류 안내와 <em>다시 불러오기</em> 버튼을 표시합니다.';
    } else if (st === 'ready') {
      var rd = detail || '157개 카테고리 로드 완료';
      if (window.innerWidth < 520) rd = rd.split('·')[0].trim();
      b.innerHTML = '<span class="status-dot ok"></span><strong>준비됨</strong> · ' + esc(rd) +
        ' · <a class="status-link" href="#detailsCatalog">도감 열기</a>' +
        (byId('fxFallbackNote') && !byId('fxFallbackNote').hidden ? ' · <span class="status-fx">환율 폴백 사용 중</span>' : '');
    } else if (st === 'empty') {
      b.innerHTML = '<span class="status-dot"></span><strong>빈 결과</strong> · ' + esc(detail || '조건에 맞는 카테고리가 없습니다.') +
        ' · <button type="button" class="link-btn" data-status-reset>필터 초기화</button>';
    } else if (st === 'error') {
      b.innerHTML = '<span class="status-dot err"></span><strong>오류</strong> · ' + esc(detail || '카탈로그를 불러오지 못했습니다.') +
        ' · 정적 판정·색인은 계속 사용할 수 있습니다.';
    }
  }

  function showError(detail) {
    setState('error', detail);
    var ep = byId('errorRetryState'); if (ep) ep.hidden = false;
    var ed = byId('errorDetail'); if (ed) ed.textContent = detail || '';
    var es = byId('emptySearchState'); if (es) es.hidden = true;
    var dc = byId('detailsCatalog'); if (dc) dc.open = true;
    var cm = byId('catalogMeta'); if (cm) cm.textContent = '불러오기 실패 · 정적 색인은 아래 157개 색인에 그대로 있습니다';
    var cl = byId('catList'); if (cl) cl.innerHTML = '';
    var lf = byId('listFoot'); if (lf) lf.innerHTML = '';
  }

  function showEmpty(detail) {
    setState('empty', detail);
    var es = byId('emptySearchState'); if (es) es.hidden = false;
    var ed = byId('emptyDetail'); if (ed) ed.textContent = detail || '조건에 맞는 카테고리 0개';
    var ep = byId('errorRetryState'); if (ep) ep.hidden = true;
    var dc = byId('detailsCatalog'); if (dc) dc.open = true;
  }

  function hideEmpty() {
    var es = byId('emptySearchState'); if (es) es.hidden = true;
    var ep = byId('errorRetryState'); if (ep) ep.hidden = true;
  }

  function setFxFallback(msg) {
    var n = byId('fxFallbackNote');
    if (n) { n.textContent = msg; n.hidden = false; }
    var b = byId('dataStatusBanner');
    if (b && current === 'ready') setState('ready', b.getAttribute('data-detail') || '157개 카테고리 로드 완료');
  }

  function clearFxFallback() {
    var n = byId('fxFallbackNote'); if (n) { n.hidden = true; n.textContent = ''; }
  }

  function onRetry(fn) { retryHandler = fn; }
  function onReset(fn) { resetHandler = fn; }

  function bind() {
    var rb = byId('retryLoad');
    if (rb) rb.addEventListener('click', function () { if (retryHandler) retryHandler(); else location.reload(); });
    var er = byId('emptyReset');
    if (er) er.addEventListener('click', function () { if (resetHandler) resetHandler(); });
    document.addEventListener('click', function (ev) {
      var t = ev.target;
      if (t && t.hasAttribute && t.hasAttribute('data-status-reset')) { if (resetHandler) resetHandler(); }
    });
  }

  return {
    SLOW_MS: SLOW_MS, TIMEOUT_MS: TIMEOUT_MS,
    state: function () { return current; },
    setState: setState, showError: showError, showEmpty: showEmpty, hideEmpty: hideEmpty,
    setFxFallback: setFxFallback, clearFxFallback: clearFxFallback,
    onRetry: onRetry, onReset: onReset, bind: bind
  };
})();

(function () {
  'use strict';

  var CATALOG = null;
  var PRESETS = [
    { name: 'TIRTIR 쿠션 (역수입)', cat: 'products-beauty-base-makeup', jp: 2700, kr: 21900, bag: 5400, usd: 120, tax: 0.10, mode: 'after' },
    { name: '헤어케어 (오일·왁스)', cat: 'products-beauty-haircare', jp: 980, kr: 14900, bag: 6200, usd: 150, tax: 0.10, mode: 'before' },
    { name: 'Canon EOS R50 ($800 초과)', cat: 'products-electronics-cameras', jp: 105000, kr: 990000, bag: 105000, usd: 920, tax: 0.10, mode: 'before' },
    { name: '스낵 (소비세 8%)', cat: 'products-food-snacks', jp: 220, kr: 4500, bag: 3200, usd: 80, tax: 0.08, mode: 'before' }
  ];

  var taxRate = 0.10;
  var willOpen = false;
  var presetLabel = '직접 입력';
  var fxBase100 = 824.16;
  var fxDate = '2026-12-24';
  var FX_BUILTIN = { jpy_to_krw: 8.2416, usd_to_krw: 1334.75, date: '2026-12-24', source: 'ECB reference rates via frankfurter.dev' };

  var state = { q: '', group: '전체', onlySignal: false, onlyTax8: false, onlyTop10: false, shown: 24, expanded: {} };
  var langChangeCache = {};

  /* ---------- state / insights / cart ---------- */
  var DEFAULT_CAT_KEY = 'products-beauty-base-makeup';
  var selectedCatKey = DEFAULT_CAT_KEY;
  var reversalMode = 'before'; // v3.5: BEFORE(KO 1위) ↔ AFTER(일본 AI TOP10 관측 대체 후보)
  var INSIGHTS = null;
  var USD_KRW = 1334.75;
  var DEBUG_EMPTY = false;
  var lastCalc = null;
  var calcInited = false;
  // v4: 후보별 독립 가격 상태 — BEFORE(한국 AI 1위)와 AFTER(일본 AI TOP10 관측 후보)의 가격을 절대 섞지 않는다.
  // { jp, kr, jpIsExample, krIsExample } — 빈 문자열이면 미입력. 카테고리 전환 시마다 초기화한다.
  // v5.2: 예시 상태를 일본가·한국가 필드별로 따로 관리한다(한쪽만 직접 입력하면 그 필드만 예시 해제).
  var priceByMode = { before: { jp: '', kr: '', jpIsExample: false, krIsExample: false }, after: { jp: '', kr: '', jpIsExample: false, krIsExample: false } };
  var priceStateInited = false;
  var CART_KEY = 'yeokjeon_cart_v2';
  var CHK_KEY = 'yeokjeon_checklist_v2';
  var SEEN_KEY = 'yeokjeon_seen_edition_v1';
  var cart = [];
  var QUICK_INDEX = null;

  function $(id) { return document.getElementById(id); }
  function esc(s) {
    return String(s == null ? '' : s).replace(/[&<>"']/g, function (c) {
      return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c];
    });
  }
  function fmt(n) {
    if (!isFinite(n)) return '0';
    return Math.round(n).toLocaleString('ko-KR');
  }
  function fmtDec(n, d) {
    if (!isFinite(n)) return '0';
    return Number(n).toLocaleString('ko-KR', { minimumFractionDigits: d, maximumFractionDigits: d });
  }
  function srcChip(url, label) {
    if (!url) return '';
    return ' <a class="src-chip" href="' + esc(url) + '" target="_blank" rel="noopener noreferrer">' + label + '</a>';
  }
  function catUrl(cat, lang) {
    if (cat && cat[lang] && cat[lang].url) return cat[lang].url;
    var prefix = lang === 'ja' ? 'ja-jp' : 'ko-kr';
    return 'https://www.genrank.com/' + prefix + '/c/' + encodeURIComponent(cat.key);
  }
  function rankings(cat, lang) {
    if (cat && cat.top10 && cat.top10[lang] && cat.top10[lang].rankings) return cat.top10[lang].rankings;
    return (cat && cat[lang] && cat[lang].top3) || [];
  }

  var toastTimer = null;
  function toast(msg) {
    var t = $('toast');
    if (!t) return;
    t.textContent = msg;
    t.classList.add('show');
    clearTimeout(toastTimer);
    toastTimer = setTimeout(function () { t.classList.remove('show'); }, 2200);
  }

  function copyText(text, okMsg) {
    function fallback() {
      try {
        var ta = document.createElement('textarea');
        ta.value = text;
        ta.setAttribute('readonly', '');
        ta.style.position = 'fixed';
        ta.style.top = '-1000px';
        document.body.appendChild(ta);
        ta.select();
        var ok = document.execCommand('copy');
        document.body.removeChild(ta);
        toast(ok ? okMsg : '복사에 실패했습니다 — 길게 눌러 직접 복사해 주세요');
      } catch (e) {
        toast('복사에 실패했습니다 — 길게 눌러 직접 복사해 주세요');
      }
    }
    if (navigator.clipboard && navigator.clipboard.writeText) {
      navigator.clipboard.writeText(text).then(function () { toast(okMsg); }, fallback);
    } else {
      fallback();
    }
  }

  function num(id) {
    var el = $(id); if (!el) return 0;
    var v = Number(el.value);
    return isFinite(v) && v > 0 ? v : 0;
  }
  function fxPerYen() {
    var el = $('fxRate');
    return Math.max(0, Number(el ? el.value : 0) || 0) / 100;
  }

  /* ---------- v4: 후보별 가격 상태 헬퍼 ---------- */
  function emptyPriceState() { return { jp: '', kr: '', jpIsExample: false, krIsExample: false }; }
  function readInputVal(id) {
    var el = $(id); if (!el) return '';
    var raw = String(el.value == null ? '' : el.value).trim();
    if (raw === '') return '';
    var n = Number(raw);
    return isFinite(n) && n > 0 ? n : '';
  }
  function priceNumber(v) {
    if (v === '' || v == null) return 0;
    var n = Number(v);
    return isFinite(n) && n > 0 ? n : 0;
  }
  /* v5.1: 예시(시뮬레이션) 가격 숫자 바로 옆에 (예시 가격) 배지 — 실제 매장가로 오인되지 않게.
     v5.2: 필드별 예시 상태 — 둘 다 예시면 (예시 가격), 한쪽만 예시면 결과 요약 고지는 (예시 포함). */
  function exBadge(v) {
    if (!v) return '';
    if (v.jpEx && v.krEx) return ' <span class="ex-badge">(예시 가격)</span>';
    if (v.jpEx || v.krEx) return ' <span class="ex-badge">(예시 포함)</span>';
    return '';
  }
  function exBadgeField(v, field) {
    var ex = v && (field === 'jp' ? v.jpEx : v.krEx);
    return ex ? ' <span class="ex-badge">(예시 가격)</span>' : '';
  }
  function priceTag(v, sym, num, field) {
    return sym + fmt(num) + (field ? exBadgeField(v, field) : exBadge(v));
  }
  function priceExampleFlags(st) {
    var jpEx = !!(st && st.jpIsExample) && priceNumber(st.jp) > 0;
    var krEx = !!(st && st.krIsExample) && priceNumber(st.kr) > 0;
    return { jp: jpEx, kr: krEx, any: jpEx || krEx, both: jpEx && krEx };
  }
  function priceSourceText(v) {
    if (v.jpEx && v.krEx) return '예시 가격은 시뮬레이션입니다';
    if (v.jpEx || v.krEx) return '예시 가격이 포함된 시뮬레이션입니다';
    return '입력 가격은 사용자 입력값입니다';
  }
  function priceSourceNote(v) {
    if (v.jpEx && v.krEx) return '※ 예시 가격(시뮬레이션)';
    if (v.jpEx || v.krEx) return '※ 예시 가격 포함(시뮬레이션)';
    return '※ 입력 가격(사용자 직접 입력)';
  }
  function updatePriceBadges() {
    var st = priceByMode[reversalMode] || emptyPriceState();
    var f = priceExampleFlags(st);
    var jp = $('jpExBadge'); if (jp) jp.hidden = !f.jp;
    var kr = $('krExBadge'); if (kr) kr.hidden = !f.kr;
  }
  function setHandoffNote(text, kind) {
    var el = $('handoffNote');
    if (!el) return;
    if (!text) { el.hidden = true; el.textContent = ''; el.removeAttribute('data-kind'); return; }
    el.hidden = false;
    el.setAttribute('data-kind', kind || 'info');
    el.innerHTML = esc(text);
  }
  function writePriceInputs(mode) {
    var st = priceByMode[mode] || emptyPriceState();
    var jp = $('jpPrice'), kr = $('krPrice');
    if (jp) jp.value = (st.jp === '' || st.jp == null) ? '' : st.jp;
    if (kr) kr.value = (st.kr === '' || st.kr == null) ? '' : st.kr;
  }
  function initPriceState() {
    if (priceStateInited) return;
    priceStateInited = true;
    var jp = readInputVal('jpPrice'), kr = readInputVal('krPrice');
    priceByMode = { before: emptyPriceState(), after: emptyPriceState() };
    if (jp || kr) priceByMode.before = { jp: jp, kr: kr, jpIsExample: !!jp, krIsExample: !!kr };
  }
  function currentCandidate(a, mode) {
    var m = mode || reversalMode;
    if (!a) return { name: '', mode: m };
    if (m === 'after') return { name: ((a.jaOnly || {}).name) || ((a.ja1 || {}).name) || '', mode: m };
    return { name: ((a.ko1 || {}).name) || '', mode: m };
  }
  function candidateName(mode) {
    return currentCandidate(getAnalysis(selectedCatKey), mode).name;
  }

  function currentState() {
    return {
      jp: num('jpPrice'), kr: num('krPrice'), bag: num('bagTotal'), usd: num('tripUsd'),
      tax: taxRate, open: willOpen ? 1 : 0, fx: Number($('fxRate') ? $('fxRate').value : 0) || 0
    };
  }

  function buildShareUrl() {
    var s = currentState();
    var p = new URLSearchParams();
    p.set('jp', String(s.jp));
    p.set('kr', String(s.kr));
    p.set('bag', String(s.bag));
    p.set('usd', String(s.usd));
    p.set('tax', Math.abs(s.tax - 0.08) < 0.001 ? '8' : '10');
    p.set('open', String(s.open));
    p.set('fx', String(Math.round(s.fx * 100) / 100));
    p.set('cat', selectedCatKey);
    p.set('rev', reversalMode);
    var q = p.toString();
    try {
      var cur = new URLSearchParams(location.search);
      if (cur.has('spot')) q += '&spot=' + encodeURIComponent(cur.get('spot'));
    } catch (e) {}
    var h = '';
    try { h = location.hash && /^#[a-z0-9_-]+$/i.test(location.hash) ? location.hash : ''; } catch (e2) {}
    return location.origin + location.pathname + '?' + q + h;
  }

  function setTax(v) {
    taxRate = v;
    var is10 = Math.abs(v - 0.10) < 0.001;
    $('tax10').classList.toggle('active', is10);
    $('tax8').classList.toggle('active', !is10);
    $('tax10').setAttribute('aria-pressed', is10 ? 'true' : 'false');
    $('tax8').setAttribute('aria-pressed', is10 ? 'false' : 'true');
  }
  function setOpen(v) {
    willOpen = !!v;
    $('open0').classList.toggle('active', !willOpen);
    $('open1').classList.toggle('active', willOpen);
    $('open0').setAttribute('aria-pressed', !willOpen ? 'true' : 'false');
    $('open1').setAttribute('aria-pressed', willOpen ? 'true' : 'false');
  }

  function updateCondSummary(res) {
    var el = $('condSummary');
    if (!el || !res) return;
    el.textContent = '합계 ¥' + fmt(res.bag) + ' · $' + fmt(res.tripUsd) + ' · ' +
      Math.round(res.tax * 100) + '% · ' + (res.open ? '개봉' : '미개봉');
  }

  /* v4.1: 합계 모순 가드 — 같은 매장 합계가 상품 세전가보다 작으면 환급·유불리·GREEN·담기를 전부 보류한다. */
  function bagGuardMsg(v) {
    return '같은 매장 합계(¥' + fmt(v.bag) + ')는 상품 세전가(¥' + fmt(v.jpPre) + ') 이상이어야 합니다';
  }
  /* v4: 단일 계산 객체 — 상단 스탬프 · 후보 카드 · 손익분기 · 유불리 · 캐리어 담기가 모두 이 객체 하나를 쓴다. */
  function calcVerdict(jpIn, krIn, bag, tripUsd, tax, open, fx, jpEx, krEx, mode) {
    var jpPre = priceNumber(jpIn), kr = priceNumber(krIn);
    var priced = jpPre > 0 && kr > 0;
    var bagInvalid = jpPre > 0 && bag < jpPre;
    var judge = priced && !bagInvalid;
    var jpTaxIn = jpPre * (1 + tax);
    var eligible = !bagInvalid && bag >= 5000 && !open;
    var refundYen = eligible ? jpPre * tax : 0;
    var jpEffective = eligible ? jpPre : jpTaxIn;
    var jpEffKrw = jpEffective * fx;
    var diff = kr - jpEffKrw;
    var breakeven = fx > 0 ? (eligible ? kr / fx : kr / (fx * (1 + tax))) : 0;
    var stampCls = 'stamp jp', title = '';
    if (judge) {
      if (Math.abs(diff) < 300) {
        stampCls = 'stamp jp';
        title = '가격 거의 동일 (±₩' + fmt(Math.abs(diff)) + ')';
      } else if (diff > 0) {
        stampCls = 'stamp';
        title = '일본 구매 유리 (+₩' + fmt(diff) + ')';
      } else {
        stampCls = 'stamp warn';
        title = '한국 구매 유리 (+₩' + fmt(Math.abs(diff)) + ')';
      }
    }
    return {
      priced: priced, judge: judge, bagInvalid: bagInvalid, mode: mode || 'before', isExample: !!(jpEx || krEx), jpEx: !!jpEx, krEx: !!krEx,
      jpPre: jpPre, kr: kr, bag: bag, tripUsd: tripUsd, tax: tax, open: open ? 1 : 0, fx: fx,
      jpTaxIn: jpTaxIn, refundYen: refundYen, eligible: eligible, refundEligible: eligible,
      jpEff: jpEffective, jpEffKrw: jpEffKrw, diff: judge ? diff : 0, breakeven: judge ? breakeven : 0,
      taxStatusLabel: eligible ? '리펀드 후 세전가' : '소비세 포함 · 환급 불가',
      title: title, stampClass: stampCls
    };
  }
  function verdictFor(mode) {
    var st = priceByMode[mode] || emptyPriceState();
    var f = priceExampleFlags(st);
    return calcVerdict(st.jp, st.kr, num('bagTotal'), num('tripUsd'), taxRate, willOpen, fxPerYen(), f.jp, f.kr, mode);
  }

  function calc() {
    // 표기 매칭 미확인 카테고리에서는 AFTER 모드를 유지하지 않는다 (버튼 비활성과 동일 규칙)
    if (reversalMode === 'after' && !jaOnlyUsable(getAnalysis(selectedCatKey))) {
      reversalMode = 'before';
      writePriceInputs('before');
    }
    var v = verdictFor(reversalMode);
    var bag = v.bag, tripUsd = v.tripUsd;
    var stamp = $('stampBox');
    var vt = $('verdictTitle');
    var vd = $('verdictDetail');
    var e = editionText();
    var cand = candidateName(reversalMode);
    updatePriceBadges();

    if (v.bagInvalid) {
      // v4.1: 모순 가드 — 합계가 상품 세전가보다 작으면 환급·유불리·GREEN을 보류하고 원클릭 보조 버튼만 표시
      stamp.className = 'stamp warn';
      vt.textContent = '같은 매장 합계 확인 필요';
      vd.innerHTML = esc(bagGuardMsg(v)) +
        '<br><button type="button" class="mini-btn bag-fix" id="bagFixBtn">합계를 ¥' + fmt(v.jpPre) + '로 맞추기</button>';
    } else if (v.priced) {
      stamp.className = v.stampClass;
      vt.textContent = v.title;
      vd.innerHTML =
        '일본 실부담 ₩' + fmt(v.jpEffKrw) + exBadge(v) + ' (' + v.taxStatusLabel + ')' +
        ' · <strong class="be">손익분기 ¥' + fmt(v.breakeven) + '</strong>' +
        '<br>선결제 ¥' + fmt(v.jpTaxIn) + ' · 환급 ¥' + fmt(v.refundYen) +
        (v.refundYen > 0 ? ' (₩' + fmt(v.refundYen * v.fx) + ')' : '');
    } else {
      // v4: 미입력 상태 — 손익분기·유불리·차액·GREEN/RED 배지를 숨기고 정직한 안내만
      stamp.className = 'stamp jp';
      vt.textContent = '가격 입력 대기';
      vd.innerHTML = esc(cand || '이 후보') + '의 일본·한국 가격을 입력해야 판정할 수 있어요';
    }
    // 스탬프 안 가격 고지 1줄
    var sn = $('stampNote');
    if (sn) sn.textContent = (v.bagInvalid
      ? '※ 같은 매장 합계를 상품 세전가 이상으로 맞추면 판정합니다'
      : (v.priced
        ? priceSourceNote(v)
        : '※ 가격을 입력하면 판정합니다')) +
      ' · ' + e.koShort + ' / ' + e.jaShort + ' 측정 주·버전 차이 · 표기 매칭 기준 참고 비교 · AI 추천 순위(판매량·품질 순위 아님)';

    var notes = [];
    var bad = false;
    if (willOpen) {
      bad = true;
      notes.push('여행 중 개봉·사용 시 소모품은 해당 영수증 전체 환급 취소 — 출국 전까지 미개봉 유지 필요');
    } else if (bag < 5000) {
      bad = true;
      notes.push('동일 매장·같은 날 세전 기준 ¥5,000 미달 — 세전 ¥' + fmt(5000 - bag) + ' 더 담아야 리펀드 대상');
    } else {
      notes.push('리펀드 조건 충족: 같은 매장·같은 날 세전 ¥' + fmt(bag) + ' (≥¥5,000) · 수하물 위탁 전 공항 단말기 여권 스캔(90일 내)');
    }
    if (tripUsd > 800) {
      bad = true;
      notes.push('한국 기본 면세 $800 초과 (+$' + fmt(tripUsd - 800) + ') · 자진신고 시 관세 30% 감면(20만 원 한도) / 미신고 적발 시 가산세 40%(2년 내 2회 이상 60%)');
      notes.push('별도 면세(1인): 술 2L·$400 / 담배 200개비 / 향수 100ml — 관세·부가세율은 품목별로 달라요');
    } else {
      notes.push('한국 기본 면세 여유 $' + fmt(800 - tripUsd) + ' (1인 $800 이내) · 별도 면세: 술 2L·$400 / 담배 200개비 / 향수 100ml');
    }

    var ruleBox = $('ruleBox');
    if (v.judge) {
      if (ruleBox) { ruleBox.hidden = false; ruleBox.className = bad ? 'rule-box' : 'rule-box ok'; }
      $('ruleTitle').textContent = bad ? 'RED FLAG · 환급/세관 주의' : 'GREEN · 리펀드·면세 통과';
      $('ruleDetail').innerHTML = notes.map(function (n) { return '<div class="note">' + esc(n) + '</div>'; }).join('');
    } else if (ruleBox) {
      ruleBox.hidden = true;
    }

    if ($('fxHero')) $('fxHero').textContent = Number($('fxRate').value).toLocaleString('ko-KR', { maximumFractionDigits: 2 }) + '원';
    if ($('presetName')) $('presetName').textContent = presetLabel;

    try {
      history.replaceState(null, '', buildShareUrl());
    } catch (e) { /* file:// or sandboxed context */ }
    v.notes = notes; v.bad = bad;
    if (!v.judge) v.title = vt.textContent;
    lastCalc = v;
    updateCondSummary(v);
    try { updateCrossOutputs(v); } catch (e) { /* keep static build output */ }
    return v;
  }

  function editionText() {
    var m = (INSIGHTS && INSIGHTS.meta) || {};
    var ko = m.ko || { edition: '2026-12-27', version: '7.3', cadence: '주간' };
    var ja = m.ja || { edition: '2026-11-29', version: '6.1', cadence: '월간' };
    return {
      ko: ko.edition + ' ' + ko.cadence + ' v' + ko.version,
      ja: ja.edition + ' ' + ja.cadence + ' v' + ja.version,
      koShort: 'ko ' + ko.edition + ' 주간 v' + ko.version,
      jaShort: 'ja ' + ja.edition + ' 월간 v' + ja.version
    };
  }

  /* ================= cross evidence / frame / reversal fact / alt / actions ================= */
  function getCat(key) {
    if (!CATALOG || !CATALOG.categories) return null;
    for (var i = 0; i < CATALOG.categories.length; i++) {
      if (CATALOG.categories[i].key === key) return CATALOG.categories[i];
    }
    return null;
  }
  function getAnalysis(key) {
    return (INSIGHTS && INSIGHTS.categories) ? (INSIGHTS.categories[key] || null) : null;
  }
  function brandLink(lang, slug) {
    if (!slug) return null;
    return 'https://www.genrank.com/' + (lang === 'ja' ? 'ja-jp' : 'ko-kr') + '/e/' + encodeURIComponent(slug);
  }
  // v4.1: 일본 쇼핑몰 검색어 — 한글 상품명을 그대로 넘기지 않는다.
  //   우선순위: ① JA 후보 상품명(AFTER) ② 영문 상품명(한글 없음) ③ 상품명 속 영문 브랜드 토큰 ④ 카테고리 日本語名
  //   없으면 링크 비활성('영문/일본어명 필요'). 한국 몰에는 한국어/영문 검색어를 유지한다.
  var HANGUL_RE = /[\uac00-\ud7a3]/;
  function latinBrandToken(name) {
    var n = String(name || '');
    var m = n.match(/^([A-Za-z][A-Za-z0-9&+.\-]*)(?=\s|$)/);
    if (m) {
      var t = m[1];
      if (t.length >= 3 || (t.length === 2 && t === t.toUpperCase())) return t;
    }
    m = n.match(/\(([A-Za-z][A-Za-z0-9&+.\- ]*)\)/);
    if (m && !HANGUL_RE.test(m[1]) && m[1].trim().length >= 2) return m[1].trim();
    return '';
  }
  function jpStoreQuery(cat, a, mode) {
    var m = mode || reversalMode;
    var ko1 = (a && a.ko1) || {}, jo = (a && a.jaOnly) || {}, ja1 = (a && a.ja1) || {};
    if (m === 'after') {
      var jaName = jo.name || ja1.name || '';
      if (jaName) return { q: jaName, src: 'JA 후보 상품명', kind: 'ja-product' };
      if (cat && cat.name_ja) return { q: cat.name_ja, src: '카테고리 日本語名', kind: 'category-ja' };
      return { q: '', src: '', kind: 'none' };
    }
    var koName = ko1.name || '';
    if (koName && !HANGUL_RE.test(koName)) return { q: koName, src: '한국 후보 영문 상품명', kind: 'ko-product-latin' };
    var tok = latinBrandToken(koName);
    if (tok) return { q: tok, src: '한국 후보 영문 브랜드', kind: 'ko-product-latin-token' };
    if (cat && cat.name_ja) return { q: cat.name_ja, src: '카테고리 日本語名 · 상품 일본어명 없음', kind: 'category-ja' };
    return { q: '', src: '', kind: 'none' };
  }
  function krStoreQuery(cat, a, mode) {
    var m = mode || reversalMode;
    var ko1 = (a && a.ko1) || {}, jo = (a && a.jaOnly) || {}, ja1 = (a && a.ja1) || {};
    if (m === 'after') {
      var jaName = jo.name || ja1.name || '';
      var tok = latinBrandToken(jaName);
      if (tok) return { q: tok, src: 'JA 후보 영문 브랜드', kind: 'ja-product-latin-token' };
      if (cat && cat.name_ko) return { q: cat.name_ko, src: '카테고리 한국어명', kind: 'category-ko' };
      return { q: '', src: '', kind: 'none' };
    }
    var koName = ko1.name || (cat && cat.name_ko) || '';
    if (koName) return { q: koName, src: '한국 후보 상품명', kind: 'ko-product' };
    return { q: '', src: '', kind: 'none' };
  }
  function encQuery(s) { return encodeURIComponent(s).replace(/%20/g, '+'); }
  function storeLinks(cat, a, mode) {
    var m = mode || reversalMode;
    var jq = jpStoreQuery(cat, a, m), kq = krStoreQuery(cat, a, m);
    var qJa = jq.q, qKo = kq.q;
    var jpOk = !!qJa, krOk = !!qKo;
    return {
      qJa: qJa, qKo: qKo, qJaSrc: jq.src, qKoSrc: kq.src, jpOk: jpOk, krOk: krOk,
      jp: jpOk ? [
        ['돈키호테', 'https://www.donki.com/search/?q=' + encQuery(qJa)],
        ['라쿠텐', 'https://search.rakuten.co.jp/search/mall/' + encodeURIComponent(qJa) + '/'],
        ['아마존JP', 'https://www.amazon.co.jp/s?k=' + encQuery(qJa)],
        ['Google 쇼핑', 'https://www.google.com/search?tbm=shop&q=' + encQuery(qJa)]
      ] : [['돈키호테', ''], ['라쿠텐', ''], ['아마존JP', ''], ['Google 쇼핑', '']],
      kr: krOk ? [
        ['네이버쇼핑', 'https://search.shopping.naver.com/search/all?query=' + encQuery(qKo)],
        ['쿠팡', 'https://www.coupang.com/np/search?q=' + encQuery(qKo)],
        ['올리브영', 'https://www.oliveyoung.co.kr/store/search/getSearchMain.do?query=' + encQuery(qKo)]
      ] : [['네이버쇼핑', ''], ['쿠팡', ''], ['올리브영', '']]
    };
  }
  // v4: 현재 모드의 단일 판정 객체(v)만으로 프레임 문장을 만든다. 미입력이면 가격 없이 데이터 사실만.
  function frameLabelFor(a, v) {
    var jo = a.jaOnly || {};
    var cand = (v && v.mode === 'after') ? ((jo.name) || ((a.ja1 || {}).name) || '') : ((a.ko1 || {}).name || '');
    var who = (v && v.mode === 'after' ? 'AFTER 후보 ' : 'BEFORE 후보 ') + cand;
    var joTxt = (jo.name && jo.verified)
      ? (' · JA TOP10 관측 · KO TOP10 미관측 후보: ' + jo.name + ' (JA ' + jo.rank + '위 · 한국 AI TOP10엔 없음)')
      : ((jo.name) ? (' · 일본 AI TOP10 단독 관측 후보: ' + jo.name + ' (표기 매칭 미확인)') : '');
    if (v && v.bagInvalid) {
      return { label: '합계 확인 필요', reason: bagGuardMsg(v) + ' — 합계를 맞추면 판정합니다' };
    }
    if (!v || !v.priced) {
      return { label: '가격 입력 후 판정', reason: who + '의 일본·한국 가격을 입력해야 판정할 수 있어요' + joTxt };
    }
    if (v.diff > 300) {
      return { label: '일본에서 사면 유리', reason: who + ' 가격 계산 일본 +₩' + fmt(v.diff) + ' 유리 · 손익분기 ¥' + fmt(v.breakeven) + ' 이하이면 일본 구매 유리' + joTxt };
    }
    if (v.diff < -300) {
      return { label: '한국에서 구매 권장', reason: who + ' 가격 계산 한국 +₩' + fmt(Math.abs(v.diff)) + ' 유리 · 손익분기 ¥' + fmt(v.breakeven) + ' 이하이면 일본 구매 유리' + joTxt };
    }
    return { label: '가격 거의 동일', reason: who + ' 가격 차이 ±₩' + fmt(Math.abs(v.diff)) + ' (±₩300 이내) · 손익분기 ¥' + fmt(v.breakeven) + joTxt };
  }
  function renderEvidence(cat, a) {
    var m = INSIGHTS.meta;
    $('evidenceLine').innerHTML = '<strong>실측 근거</strong> · 1위 불일치 <strong>' + INSIGHTS.r1.mismatch + '/' + INSIGHTS.r1.total + '(' + INSIGHTS.r1.mismatch_pct + '%)</strong>' +
      ' · TOP10 일치 <strong>' + a.match + '/10</strong>' +
      srcChip(catUrl(cat, 'ko'), 'GenRank KO ↗') + srcChip(catUrl(cat, 'ja'), 'GenRank JA ↗') +
      ' · ko ' + esc(m.ko.edition.slice(5)) + ' / ja ' + esc(m.ja.edition.slice(5)) +
      ' · <a href="#detailsInsights">실측 ↓</a>';
  }
  function renderFrame(a, v) {
    var f = frameLabelFor(a, v);
    var el = $('crossFrame');
    if (!el) return;
    el.setAttribute('data-label', f.label);
    el.innerHTML = '<span class="frame-badge">' + esc(f.label) + '</span> ' + esc(f.reason);
  }

  function hasBatchim(word) {
    if (!word) return false;
    var o = word.charCodeAt(word.length - 1);
    return o >= 0xAC00 && o <= 0xD7A3 && (o - 0xAC00) % 28 !== 0;
  }
  function productLabel(cat, ja1name) {
    if ((ja1name || '').indexOf('クッション') !== -1) return '쿠션';
    if ((cat.key || '').indexOf('nails') !== -1 || (cat.name_ja || '').indexOf('ネイル') !== -1) return '네일';
    if ((cat.key || '').indexOf('masks') !== -1) return '마스크팩';
    return cat.name_ko || '이 품목';
  }
  function jaRankInfo(cat, name) {
    var list = rankings(cat, 'ja');
    for (var i = 0; i < list.length; i++) if (list[i].name === name) return list[i];
    return { name: name };
  }
  // v4: 상단 '역수입 역전 팩트'는 순수 데이터 사실만 — 교차 상품 손익분기·조건부 이득 문구 금지
  function renderReversal(cat, a) {
    var mainEl = $('reversalMain');
    if (!mainEl) return;
    var sig = cat.signals || {};
    var krBrands = sig.ja_top3_kr_brands || [];
    var jpBrands = sig.ko_top3_jp_brands || [];
    var ja1 = a.ja1 || {}, ko1 = a.ko1 || {}, jo = a.jaOnly || {};
    var ja1name = ja1.name || '';
    var main = '';
    var i, h, brand, leader, link, brandHtml, info, label, particle, names;
    var compareTxt = '가격을 각각 넣어 비교하세요';

    for (i = 0; i < krBrands.length; i++) {
      h = krBrands[i]; brand = h.brand || ''; leader = h.leader || '';
      if (brand && (leader === ja1name || ja1name.toLowerCase().indexOf(brand.toLowerCase()) !== -1)) {
        info = jaRankInfo(cat, leader || ja1name);
        link = brandLink('ja', info.slug || ja1.slug);
        brandHtml = link ? '<a href="' + esc(link) + '" target="_blank" rel="noopener noreferrer">' + esc(brand) + '</a>' : esc(brand);
        label = productLabel(cat, ja1name);
        particle = hasBatchim(label) ? '이' : '가';
        main = '일본 AI 1위로 민 ' + esc(label) + particle + ' 한국 브랜드(' + brandHtml + ') — 한국 AI TOP10엔 없음 · ' + compareTxt;
        break;
      }
    }
    if (!main && krBrands.length) {
      h = krBrands[0]; brand = h.brand || '';
      info = jaRankInfo(cat, h.leader || '');
      link = brandLink('ja', info.slug);
      brandHtml = link ? '<a href="' + esc(link) + '" target="_blank" rel="noopener noreferrer">' + esc(brand) + '</a>' : esc(brand);
      main = '일본 AI TOP' + (info.rank || 3) + '에 한국 브랜드(' + brandHtml + ') · 일본 1위 ' + esc(ja1name) + ' — ' + compareTxt;
    }
    if (!main && jpBrands.length) {
      names = [];
      for (i = 0; i < jpBrands.length; i++) { if (jpBrands[i].brand && names.indexOf(jpBrands[i].brand) === -1) names.push(jpBrands[i].brand); }
      main = '한국 AI TOP3도 일본 브랜드(' + esc(names.join('·')) + ')를 민다 · 일본 1위 ' + esc(ja1name) + ' — ' + compareTxt;
    }
    if (!main && jo.name) {
      link = brandLink('ja', jo.slug);
      names = link ? '<a href="' + esc(link) + '" target="_blank" rel="noopener noreferrer">' + esc(jo.name) + '</a>' : esc(jo.name);
      main = '일본 AI TOP10 관측 후보 ' + names + ' (JA ' + jo.rank + '위) — 한국 AI TOP10엔 없음 · ' + compareTxt;
    }
    if (!main && a.r1Match && ko1.name) {
      main = '한·일 AI 1위는 모두 ' + esc(ko1.name) + ' — 1위는 같아도 ' + compareTxt;
    }
    if (!main) {
      main = '한국 1위 ' + esc(ko1.name) + ' vs 일본 1위 ' + esc(ja1name) + ' · TOP10 브랜드 일치 ' + (a.match || 0) + '/10 — ' + compareTxt;
    }
    mainEl.innerHTML = main;
  }

  /* ---------- v3.5: BEFORE ↔ AFTER 역전 스위치 + 첫 화면 증거 카드 ---------- */
  function jaOnlyUsable(a) {
    return !!(a && a.jaOnly && a.jaOnly.name && a.jaOnly.verified);
  }
  function matchJaOnlyBrand(q, a) {
    if (!jaOnlyUsable(a) || !q) return false;
    var low = String(q).toLowerCase();
    var keys = a.jaOnly.keys || [];
    for (var i = 0; i < keys.length; i++) {
      if (keys[i] && low.indexOf(String(keys[i]).toLowerCase()) !== -1) return true;
    }
    return false;
  }
  function priceHeadline(diff) {
    if (diff > 300) return '일본 구매 +₩' + fmt(diff);
    if (diff < -300) return '한국 구매 +₩' + fmt(Math.abs(diff));
    return '가격 거의 동일 (±₩' + fmt(Math.abs(diff)) + ')';
  }
  function renderReversalSwitch(cat, a, v) {
    var sw = $('reversalSwitch'); if (!sw) return;
    var btn = $('reversalBtn');
    var ko1 = a.ko1 || {}, ja1 = a.ja1 || {}, jo = a.jaOnly || {};
    var usable = jaOnlyUsable(a);
    if (!usable && reversalMode === 'after') reversalMode = 'before';
    sw.setAttribute('data-mode', reversalMode);
    var badge = $('rsBadge'), cand = $('rsCand'), rank = $('rsRank'), money = $('rsMoney'), saving = $('rsSaving');
    var panel = $('rsPanel');
    // v4.1: 활성 후보 요약(rs-money)을 후보 이름 바로 아래에 두고, 대체품 소개(rs-rank)는 구분선 라벨로 분리한다.
    if (panel && badge && rank && money && saving && badge.parentNode && badge.parentNode.parentNode === panel) {
      var headEl = badge.parentNode;
      panel.appendChild(headEl);
      if (reversalMode === 'before') { panel.appendChild(money); panel.appendChild(rank); }
      else { panel.appendChild(rank); panel.appendChild(money); }
      panel.appendChild(saving);
    }
    var kl = brandLink('ko', ko1.slug);
    var koName = kl ? '<a href="' + esc(kl) + '" target="_blank" rel="noopener noreferrer">' + esc(ko1.name) + '</a>' : esc(ko1.name);
    var jl = brandLink('ja', jo.slug || ja1.slug);
    var afterName = jo.name || ja1.name || '';
    var jaName = jl ? '<a href="' + esc(jl) + '" target="_blank" rel="noopener noreferrer">' + esc(afterName) + '</a>' : esc(afterName);
    var priceWord = (v.jpEx && v.krEx) ? '예시 가격' : ((v.jpEx || v.krEx) ? '예시 포함 가격' : '입력 가격');
    var koLine = '<strong>BEFORE 후보 ' + koName + ' 기준</strong>';
    var jaLine = '<strong>AFTER 후보 ' + jaName + ' 기준</strong>';
    var guardTxt = bagGuardMsg(v);
    var pendingTxt = '의 일본·한국 가격을 입력해야 판정할 수 있어요';
    var subLabel = '<span class="rs-sublabel">대체품 소개 · 별도 가격 입력</span> ';

    if (!usable) {
      if (badge) badge.textContent = 'BEFORE';
      if (cand) cand.innerHTML = '한국 AI 1위 ' + koName;
      if (money) {
        money.innerHTML = koLine + ' · ' + (v.judge
          ? priceTag(v, '¥', v.jpPre, 'jp') + ' → 일본 실부담 ₩' + fmt(v.jpEffKrw) + ' (' + esc(v.taxStatusLabel) + ') · 한국 구매가 ' + priceTag(v, '₩', v.kr, 'kr') + ' → ' + esc(v.title)
          : (v.bagInvalid ? esc(guardTxt) + ' — 합계를 맞추면 판정합니다' : esc(ko1.name || '한국 AI 1위 후보') + pendingTxt));
      }
      if (rank) rank.innerHTML = '이 카테고리는 일본 AI TOP10 단독 후보의 표기 매칭이 확인되지 않아 대체품 전환을 제공하지 않습니다 · JA 1위 ' + esc(ja1.name);
      if (saving) { saving.hidden = true; saving.textContent = ''; }
      if (btn) { btn.disabled = true; btn.setAttribute('aria-pressed', 'false'); btn.textContent = '일본 AI TOP10 단독 후보 매칭 없음'; }
      return;
    }
    if (btn) btn.disabled = false;
    if (reversalMode === 'before') {
      if (badge) badge.textContent = 'BEFORE';
      if (cand) cand.innerHTML = '한국 AI 1위 ' + koName;
      if (money) {
        money.innerHTML = koLine + ' · ' + (v.judge
          ? priceTag(v, '¥', v.jpPre, 'jp') + ' → 일본 실부담 ₩' + fmt(v.jpEffKrw) + ' (' + esc(v.taxStatusLabel) + ') vs 한국 구매가 ' + priceTag(v, '₩', v.kr, 'kr') + ' → ' + priceHeadline(v.diff) + ' · 손익분기 ¥' + fmt(v.breakeven)
          : (v.bagInvalid ? esc(guardTxt) + ' — 합계를 맞추면 판정합니다' : esc(ko1.name || '한국 AI 1위 후보') + pendingTxt));
      }
      if (rank) rank.innerHTML = subLabel + '일본 AI TOP10 관측 후보: ' + jaName + ' (JA ' + jo.rank + '위 · KO TOP10 미관측 · 한국 AI TOP10엔 없음)' + srcChip(catUrl(cat, 'ja'), 'GenRank JA ↗');
      if (saving) { saving.hidden = true; saving.textContent = ''; }
      if (btn) { btn.setAttribute('aria-pressed', 'false'); btn.textContent = '일본 AI TOP10 관측 후보로 바꾸기 ⇄'; }
    } else {
      if (badge) badge.textContent = 'AFTER';
      if (cand) cand.innerHTML = jaName;
      if (rank) rank.innerHTML = '순위 역전: KO 1위 ' + esc(brandShort(ko1.name)) + ' → JA ' + jo.rank + '위 ' + esc(brandShort(jo.name)) + ' · KO TOP10 미관측 · JA TOP10 관측 · 한국 AI TOP10엔 없음' + srcChip(catUrl(cat, 'ja'), 'GenRank JA ↗') + srcChip(catUrl(cat, 'ko'), 'GenRank KO ↗');
      if (v.judge) {
        var saveTxt = v.diff > 300 ? '' : (v.diff >= -300 ? ' · 절감 거의 없음 — 순위·브랜드 역전 근거 중심' : ' · 절감 없음 — 순위·브랜드 역전 근거 중심');
        if (money) money.innerHTML = jaLine + ' · ' + priceTag(v, '¥', v.jpPre, 'jp') + ' → 일본 실부담 ₩' + fmt(v.jpEffKrw) + ' (' + esc(v.taxStatusLabel) + ') · 한국 구매가 ' + priceTag(v, '₩', v.kr, 'kr') + ' 대비 차액 ' + (v.diff > 0 ? '+₩' + fmt(v.diff) : (v.diff < 0 ? '−₩' + fmt(Math.abs(v.diff)) : '₩0')) + saveTxt;
        if (saving) {
          if (v.diff > 300) {
            saving.hidden = false;
            saving.className = 'rs-saving plus';
            saving.innerHTML = '순절감 +₩' + fmt(v.diff) + ' (' + priceWord + ' 기준) — 이 대체품을 한국 대신 일본에서 사면 ₩' + fmt(v.diff) + ' 절약';
          } else {
            saving.hidden = true;
            saving.textContent = '';
          }
        }
      } else if (v.bagInvalid) {
        // v4.1: 합계 모순 — 환급·유불리·절감 배지 전부 보류
        if (money) money.innerHTML = jaLine + ' · ' + esc(guardTxt) + ' — 합계를 맞추면 판정합니다';
        if (saving) { saving.hidden = true; saving.textContent = ''; }
      } else {
        // v4: AFTER 가격 미입력 — 교차 상품 숫자·손익분기·차액·절감 배지 전부 숨김
        if (money) money.innerHTML = jaLine + ' · ' + esc(afterName) + pendingTxt;
        if (saving) { saving.hidden = true; saving.textContent = ''; }
      }
      if (btn) { btn.setAttribute('aria-pressed', 'true'); btn.textContent = '원래 후보(한국 AI 1위)로 되돌리기 ⇄'; }
    }
  }

  function brandShort(name) {
    var n = String(name || '').trim();
    if (!n) return '';
    if (n.length <= 14) return n;
    var first = n.split(/\s+/)[0] || n;
    return first.length > 14 ? first.slice(0, 14) + '…' : first + '…';
  }
  // v4: 첫 화면 증거 카드 — 순위·데이터 사실만 (교차 상품 손익분기 문구 금지)
  function renderHeroEvidence(cat, a) {
    var box = $('heroEvidenceCard'); if (!box) return;
    var ko1 = a.ko1 || {}, ja1 = a.ja1 || {}, jo = a.jaOnly || {};
    var jl = brandLink('ja', ja1.slug);
    var ja1Html = jl ? '<a title="' + esc(ja1.name) + '" href="' + esc(jl) + '" target="_blank" rel="noopener noreferrer">' + esc(brandShort(ja1.name)) + '</a>' : esc(brandShort(ja1.name));
    var kl = brandLink('ko', ko1.slug);
    var ko1Html = kl ? '<a title="' + esc(ko1.name) + '" href="' + esc(kl) + '" target="_blank" rel="noopener noreferrer">' + esc(brandShort(ko1.name)) + '</a>' : esc(brandShort(ko1.name));
    var txt = '<strong>' + esc(cat.name_ko) + '</strong> · KO 1위 ' + ko1Html + ' vs JA 1위 ' + ja1Html;
    if (jo.name && jo.verified && jo.name !== ja1.name) {
      txt += ' · JA ' + jo.rank + '위 ' + esc(brandShort(jo.name)) + ' · KO TOP10 미관측 · JA TOP10 관측';
    } else if (jo.name && jo.verified) {
      txt += ' · KO TOP10 미관측 · JA TOP10 관측';
    }
    if (a.match > 0) txt += ' · TOP10 일치 ' + a.match + '/10';
    txt += ' ' + srcChip(catUrl(cat, 'ja'), 'GenRank JA ↗') + srcChip(catUrl(cat, 'ko'), 'GenRank KO ↗');
    var el = $('heroEvidenceText'); if (el) el.innerHTML = txt;
    var link = $('heroEvidenceLink'); if (link) link.href = 'c/' + cat.key + '.html';
  }

  function renderStampActions(cat, a) {
    var lk = storeLinks(cat, a, reversalMode);
    [['saDonki', 0], ['saRakuten', 1]].forEach(function (x) {
      var el = $(x[0]); if (!el) return;
      if (lk.jpOk) { el.href = lk.jp[x[1]][1]; el.removeAttribute('aria-disabled'); el.textContent = lk.jp[x[1]][0] + ' ↗'; }
      else { el.removeAttribute('href'); el.setAttribute('aria-disabled', 'true'); el.textContent = '영문/일본어명 필요'; }
    });
    [['saNaver', 0], ['saCoupang', 1]].forEach(function (x) {
      var el = $(x[0]); if (!el) return;
      if (lk.krOk) { el.href = lk.kr[x[1]][1]; el.removeAttribute('aria-disabled'); el.textContent = lk.kr[x[1]][0] + ' ↗'; }
      else { el.removeAttribute('href'); el.setAttribute('aria-disabled', 'true'); el.textContent = '한국어명 필요'; }
    });
  }

  function renderCrossEvidence(cat, a, v) {
    var m = INSIGHTS.meta;
    var kl = brandLink('ko', a.ko1.slug), jl = brandLink('ja', a.ja1.slug);
    var koName = kl ? '<a href="' + esc(kl) + '" target="_blank" rel="noopener noreferrer">' + esc(a.ko1.name) + '</a>' : esc(a.ko1.name);
    var jaName = jl ? '<a href="' + esc(jl) + '" target="_blank" rel="noopener noreferrer">' + esc(a.ja1.name) + '</a>' : esc(a.ja1.name);
    var jo = a.jaOnly;
    var joTxt = jo ? ('JA TOP10 관측 · KO TOP10 미관측 후보: ' + esc(jo.name) + ' (JA ' + jo.rank + '위) — ' + (jo.verified ? '한국 AI TOP10엔 없음(표기 매칭 확인)' : '표기 매칭 미확인(단독 추천 단정 안 함)')) : '일본 AI TOP10에만 관측 후보 없음(표기 매칭 기준)';
    var links = ['<a href="c/' + esc(cat.key) + '.html">카테고리 시트 →</a>'];
    links.push('<a href="' + esc(catUrl(cat, 'ko')) + '" target="_blank" rel="noopener noreferrer">GenRank KO 원본 ↗</a>');
    links.push('<a href="' + esc(catUrl(cat, 'ja')) + '" target="_blank" rel="noopener noreferrer">GenRank JA 원본 ↗</a>');
    links.push('<a href="#detailsInsights">실측 발견 ↓</a>');
    $('crossEvidence').innerHTML =
      '<div class="frame-line" id="crossFrame" data-label=""></div>' +
      '<div class="cross-line"><strong>' + esc(cat.name_ko) + '</strong> · TOP10 브랜드 표기 일치 <strong>' + a.match + '/10</strong> · ' + (a.r1Match ? '1위 일치' : '1위 불일치') +
      srcChip(catUrl(cat, 'ko'), 'GenRank KO ↗') + srcChip(catUrl(cat, 'ja'), 'GenRank JA ↗') +
      ' · ko ' + esc(m.ko.edition) + ' 주간 v' + esc(m.ko.version) + ' / ja ' + esc(m.ja.edition) + ' 월간 v' + esc(m.ja.version) + '</div>' +
      '<div>한국 1위 ' + koName + ' (전주 대비 ' + esc(a.ko1.move) + ')' + srcChip(kl || catUrl(cat, 'ko'), 'GenRank KO ↗') + '</div>' +
      '<div>일본 1위 ' + jaName + srcChip(jl || catUrl(cat, 'ja'), 'GenRank JA ↗') + '</div>' +
      '<div class="cross-note">' + joTxt + '</div>' +
      '<div class="cross-links">' + links.join(' · ') + '</div>';
    renderFrame(a, v);
  }

  // v4: 대체품 비교 — 후보별로 자기 가격(BEFORE=한국 AI 1위 가격 / AFTER=일본 AI 관측 후보 가격)만 사용한다.
  // v4.1: 손익분기 요약은 활성 후보 카드 안에 'BEFORE/AFTER 후보 <이름> 기준' 문장으로 귀속하고,
  //       비활성 카드는 구분선 라벨(.alt-sep)로 소개임을 분리한다.
  function renderAlt(cat, a) {
    var ko1 = a.ko1, ja1 = a.ja1, jo = a.jaOnly || {};
    var kl = brandLink('ko', ko1.slug), jl = brandLink('ja', ja1.slug);
    var origHtml = kl ? '<a href="' + esc(kl) + '" target="_blank" rel="noopener noreferrer">' + esc(ko1.name) + '</a>' : esc(ko1.name);
    var subName = jo.name || ja1.name;
    var subHtml = jl ? '<a href="' + esc(jl) + '" target="_blank" rel="noopener noreferrer">' + esc(subName) + '</a>' : esc(subName);
    var joLabel = jo.verified ? 'JA TOP10 관측 · KO TOP10 미관측 (한국 AI TOP10엔 없음 · 표기 매칭 확인)' : '표기 매칭 미확인 참고 후보 (단독 추천 단정 안 함)';
    var vB = verdictFor('before');
    var vA = verdictFor('after');
    var cur = reversalMode === 'after' ? vA : vB;
    var curName = reversalMode === 'after' ? subName : ko1.name;
    var curLabel = reversalMode === 'after' ? 'AFTER 후보' : 'BEFORE 후보';
    function cmpHtml(v) { return v.diff > 0 ? '일본 +₩' + fmt(v.diff) : (v.diff < 0 ? '한국 +₩' + fmt(Math.abs(v.diff)) : '±₩0'); }
    function pendingTxt(v, name) { return v.bagInvalid ? esc(bagGuardMsg(v)) + ' — 합계를 맞추면 판정합니다' : esc(name) + '의 일본·한국 가격을 입력해야 판정할 수 있어요'; }
    var origBody, subBody;
    if (reversalMode === 'before') {
      origBody = vB.judge
        ? '<p class="alt-sub">KO 전주 대비: ' + esc(ko1.move) + ' · ' + priceTag(vB, '¥', vB.jpPre, 'jp') + ' / ' + priceTag(vB, '₩', vB.kr, 'kr') + ' 기준</p>' +
          '<div class="alt-receipt">일본 실부담 ₩' + fmt(vB.jpEffKrw) + exBadge(vB) + ' (' + esc(vB.taxStatusLabel) + ') → <strong>' + esc(vB.title) + '</strong></div>'
        : '<p class="alt-sub">KO 전주 대비: ' + esc(ko1.move) + ' · ' + pendingTxt(vB, ko1.name) + '</p>' +
          '<div class="alt-receipt">' + (vB.bagInvalid ? '같은 매장 합계 확인 필요' : '가격 입력 후 판정') + '</div>';
      subBody = vA.judge
        ? '<p class="alt-sub">' + priceTag(vA, '¥', vA.jpPre, 'jp') + ' / ' + priceTag(vA, '₩', vA.kr, 'kr') + ' 기준</p>' +
          '<div class="alt-receipt">일본 실부담 ₩' + fmt(vA.jpEffKrw) + exBadge(vA) + ' (' + esc(vA.taxStatusLabel) + ') · 한국가 ' + priceTag(vA, '₩', vA.kr, 'kr') + ' 대비 ' + cmpHtml(vA) + ' → <strong>' + esc(vA.title) + '</strong></div>'
        : '<p class="alt-sub">JA ' + (jo.rank || '') + '위 · JA TOP10 관측 · KO TOP10 미관측(한국 AI TOP10엔 없음) — ' + pendingTxt(vA, subName) + ' (AFTER로 전환해 입력)</p>' +
          '<div class="alt-receipt">' + (vA.bagInvalid ? '같은 매장 합계 확인 필요' : '가격 입력 후 판정') + '</div>';
    } else {
      origBody = '<p class="alt-sub">KO 전주 대비: ' + esc(ko1.move) + ' · 원래 후보(한국 AI 1위) — BEFORE로 돌아가면 이 후보의 가격 판정을 볼 수 있습니다</p>' +
        '<div class="alt-receipt">한국 AI TOP10 1위 · JA TOP10과 표기 일치 ' + (a.match || 0) + '/10</div>';
      subBody = vA.judge
        ? '<p class="alt-sub">' + priceTag(vA, '¥', vA.jpPre, 'jp') + ' / ' + priceTag(vA, '₩', vA.kr, 'kr') + ' 기준 · 리펀드 조건(같은 매장·같은 날 세전 ¥5,000 이상 · 미개봉) 충족 시 손익분기 일본 세전가 ¥' + fmt(vA.breakeven) + ' 이하이면 일본 구매 유리</p>' +
          '<div class="alt-receipt">현재 ' + priceTag(vA, '¥', vA.jpPre, 'jp') + ' → 일본 실부담 ₩' + fmt(vA.jpEffKrw) + exBadge(vA) + ' (' + esc(vA.taxStatusLabel) + ') · 한국가 ' + priceTag(vA, '₩', vA.kr, 'kr') + ' 대비 ' + cmpHtml(vA) + ' → <strong>' + esc(vA.title) + '</strong></div>'
        : '<p class="alt-sub">JA ' + (jo.rank || '') + '위 · JA TOP10 관측 · KO TOP10 미관측(한국 AI TOP10엔 없음) — ' + pendingTxt(vA, subName) + '</p>' +
          '<div class="alt-receipt">' + (vA.bagInvalid ? '같은 매장 합계 확인 필요' : '가격 입력 후 판정') + '</div>';
    }
    // v4.1: 손익분기 요약 — 활성 후보 이름을 문장 앞에 두고, 그 후보 카드 안에만 넣는다.
    var beHtml;
    if (cur.bagInvalid) {
      beHtml = '<p class="alt-breakeven" id="altBreakeven"><strong>' + esc(curLabel) + ' ' + esc(curName) + ' 기준</strong> · ' + esc(bagGuardMsg(cur)) + ' — 같은 매장 합계를 상품 세전가 이상으로 맞추면 손익분기·유불리를 판정합니다.</p>';
    } else if (cur.judge) {
      var beOk = cur.fx > 0 ? cur.kr / cur.fx : 0;
      var beBad = cur.fx > 0 ? cur.kr / (cur.fx * (1 + cur.tax)) : 0;
      beHtml = cur.eligible
        ? '<p class="alt-breakeven" id="altBreakeven"><strong>' + esc(curLabel) + ' ' + esc(curName) + ' 기준</strong> · 손익분기 일본 세전가 <strong>¥' + fmt(beOk) + '</strong> — 리펀드 조건(같은 매장·같은 날 세전 ¥5,000 이상 · 미개봉) 충족 시 이 가격 이하이면 일본 구매 유리. 환급 불가(합계 미달·개봉) 시 손익분기 ¥' + fmt(beBad) + '. 현재 입력 ¥' + fmt(cur.jpPre) + '는 ' + esc(cur.title) + '.</p>'
        : '<p class="alt-breakeven" id="altBreakeven"><strong>' + esc(curLabel) + ' ' + esc(curName) + ' 기준</strong> · 손익분기 일본 세전가 <strong>¥' + fmt(beBad) + '</strong> (환급 불가 조건 적용 — ' + esc(cur.taxStatusLabel) + ') — 현재 입력 ¥' + fmt(cur.jpPre) + '는 ' + esc(cur.title) + '. 리펀드 조건(같은 매장·같은 날 세전 ¥5,000 이상 · 미개봉)을 채우면 손익분기 ¥' + fmt(beOk) + '로 바뀝니다.</p>';
    } else {
      beHtml = '<p class="alt-breakeven" id="altBreakeven"><strong>' + esc(curLabel) + ' ' + esc(curName) + ' 기준</strong> · 일본 세전가와 한국 구매가를 입력하면 손익분기와 판정이 여기에 표시됩니다.</p>';
    }
    var fx100 = Math.round((cur.fx || 0) * 100 * 100) / 100;
    var e = editionText();
    var metaPrice = cur.judge
      ? '가격은 후보별로 입력한 값을 그 후보에만 적용하며 실제 매장가가 아닙니다. 손익분기 = 한국 구매가 ÷ 적용 환율(100 JPY = ₩' + fmtDec(fx100, 2) + '). '
      : '후보별 일본·한국 가격을 입력해야 판정할 수 있어요. ';
    var sepBefore = reversalMode === 'before' ? '<div class="alt-sep"><span>대체품 소개 · 가격은 AFTER에서 별도 입력</span></div>' : '';
    var sepAfter = reversalMode === 'after' ? '<div class="alt-sep"><span>원래 후보 소개 · 가격은 BEFORE에서 입력</span></div>' : '';
    var beforeCard =
      '<article class="alt-card" id="altOriginal">' + sepAfter +
      '<div class="alt-tag">원래 후보 · 한국 AI TOP10 | 1위' + srcChip(kl || catUrl(cat, 'ko'), 'GenRank KO ↗') + '</div>' +
      '<h3>' + origHtml + '</h3>' + origBody +
      (reversalMode === 'before' ? beHtml : '') + '</article>';
    var afterCard =
      '<article class="alt-card" id="altSubstitute">' + sepBefore +
      '<div class="alt-tag">대체 후보 · ' + esc(joLabel) + ' | JA ' + (jo.rank || '') + '위' + srcChip(jl || catUrl(cat, 'ja'), 'GenRank JA ↗') + '</div>' +
      '<h3>' + subHtml + '</h3>' + subBody +
      (reversalMode === 'after' ? beHtml : '') + '</article>';
    var body =
      '<div class="alt-grid">' + beforeCard + afterCard + '</div>' +
      '<p class="alt-meta" id="altMeta">' + metaPrice +
      '측정 주·버전 차이(' + esc(e.koShort) + ' / ' + esc(e.jaShort) + ')로 ' +
      '<strong>TOP10 관측 여부 참고 비교</strong>이며 순위 차 단정이 아닙니다. TOP10 밖이라도 추천하지 않거나 품질이 낮다는 뜻이 아닙니다. ' +
      '<a href="' + esc(catUrl(cat, 'ko')) + '" target="_blank" rel="noopener noreferrer">GenRank KO 카테고리 ↗</a> · ' +
      '<a href="' + esc(catUrl(cat, 'ja')) + '" target="_blank" rel="noopener noreferrer">GenRank JA 카테고리 ↗</a></p>';
    $('altBody').innerHTML = body;
  }

  function renderActions(cat, a) {
    var lk = storeLinks(cat, a, reversalMode);
    function links(arr, ok, need) {
      return arr.map(function (x) {
        if (ok && x[1]) return '<a class="na-link" href="' + esc(x[1]) + '" target="_blank" rel="noopener noreferrer">' + esc(x[0]) + ' ↗</a>';
        return '<span class="na-link" aria-disabled="true">' + esc(x[0]) + ' · ' + esc(need) + '</span>';
      }).join('');
    }
    var qJaHtml = lk.qJa
      ? '<strong>' + esc(lk.qJa) + '</strong> <span class="na-src">(' + esc(lk.qJaSrc) + ')</span>'
      : '<span class="na-src">영문/일본어명 필요 — 일본어·영문 상품명이 없어 일본 몰 검색을 비활성화했습니다</span>';
    var qKoHtml = lk.qKo
      ? '<strong>' + esc(lk.qKo) + '</strong> <span class="na-src">(' + esc(lk.qKoSrc) + ')</span>'
      : '<span class="na-src">한국어명 필요</span>';
    $('naBody').innerHTML =
      '<div class="na-query">일본 검색어: ' + qJaHtml + ' · 한국 검색어: ' + qKoHtml + '</div>' +
      '<div class="na-grid">' +
      '<div class="na-group"><div class="na-label">일본 구매처 검색 (새 창)</div><div class="na-links">' + links(lk.jp, lk.jpOk, '영문/일본어명 필요') + '</div></div>' +
      '<div class="na-group"><div class="na-label">한국 최저가 비교 (새 창)</div><div class="na-links">' + links(lk.kr, lk.krOk, '한국어명 필요') + '</div></div>' +
      '<div class="na-group"><div class="na-label">이 영수증 이어가기</div><div class="na-links">' +
      '<button type="button" class="na-link na-btn js-cart-add" id="cartAddBtn">내 장바구니에 담기 ($800 누적)</button>' +
      '<a class="na-link" href="#cartSection">장바구니·체크리스트</a>' +
      '</div></div></div>';
    updateCartButtons(lastCalc);
  }

  // v4: 미입력 상태면 캐리어 담기 버튼을 비활성화하고 '가격 입력 후 담기'로 안내
  // v4.1: 합계 모순(bagInvalid)도 담기를 보류하고, 모바일 좌측 버튼은 '담기 대기' 2줄로 정리한다.
  function updateCartButtons(v) {
    var ok = !!(v && v.judge);
    var bad = !!(v && v.bagInvalid);
    var offFull = bad ? '합계 확인 후 담기' : '가격 입력 후 담기';
    var sb = $('stampCartBtn');
    if (sb) { sb.disabled = !ok; sb.setAttribute('aria-disabled', ok ? 'false' : 'true'); sb.textContent = ok ? '캐리어에 담기' : offFull; }
    var cb = $('cartAddBtn');
    if (cb) { cb.disabled = !ok; cb.setAttribute('aria-disabled', ok ? 'false' : 'true'); cb.textContent = ok ? '내 장바구니에 담기 ($800 누적)' : offFull; }
    var rv = $('revisitCart');
    if (rv) {
      rv.disabled = !ok; rv.setAttribute('aria-disabled', ok ? 'false' : 'true');
      var f = rv.querySelector('.rv-full'), s = rv.querySelector('.rv-short');
      if (f) f.textContent = ok ? '내 캐리어에 담기' : offFull;
      if (s) s.textContent = ok ? '캐리어 담기' : (bad ? '합계 확인' : '담기 대기');
    }
  }

  function updateCrossOutputs(v) {
    var cat = getCat(selectedCatKey);
    var a = getAnalysis(selectedCatKey);
    if (!INSIGHTS || !cat || !a) return;
    renderEvidence(cat, a);
    renderFrame(a, v);
    renderReversal(cat, a);
    renderReversalSwitch(cat, a, v);
    renderHeroEvidence(cat, a);
    renderStampActions(cat, a);
    renderCrossEvidence(cat, a, v);
    renderAlt(cat, a);
    renderActions(cat, a);
    updateCartButtons(v);
    if ($('altHeadMeta')) $('altHeadMeta').textContent = '카테고리: ' + cat.name_ko + (cat.name_ja ? ' (' + cat.name_ja + ')' : '');
  }

  function receiptText() {
    var r = calc();
    var cat = getCat(selectedCatKey);
    var a = getAnalysis(selectedCatKey);
    var cand = currentCandidate(a, reversalMode);
    var lines = [];
    lines.push('=== 역전영수증 · 계산대 앞 10초 구매판정 ===');
    lines.push('품목: ' + (cat ? cat.name_ko + (cat.name_ja ? ' (' + cat.name_ja + ')' : '') : selectedCatKey));
    lines.push('후보: ' + (cand.name || '-') + ' (' + (reversalMode === 'after' ? 'AFTER · JA TOP10 관측 · KO TOP10 미관측' : 'BEFORE · 한국 AI 1위') + ')');
    lines.push('판정: ' + (r.bagInvalid
      ? '합계 확인 필요 — ' + bagGuardMsg(r)
      : (r.judge ? $('verdictTitle').textContent : '가격 입력 대기 — ' + (cand.name || '후보') + '의 일본·한국 가격을 입력해야 판정할 수 있어요')));
    if ($('reversalMain')) lines.push('역수입 역전 팩트: ' + $('reversalMain').textContent);
    if ($('reversalSwitch')) {
      var rsBits = [];
      ['rsCand', 'rsMoney', 'rsRank', 'rsSaving'].forEach(function (id) {
        var el = $(id);
        if (el && !el.hidden && el.textContent) rsBits.push(el.textContent.replace(/\s+/g, ' ').trim());
      });
      lines.push('비교 모드: ' + (reversalMode === 'after' ? 'AFTER · 일본 AI TOP10 관측 대체 후보' : 'BEFORE · 한국 AI 1위') + ' — ' + rsBits.join(' | '));
    }
    if (r.judge) {
      lines.push('입력: 일본 세전가 ¥' + fmt(r.jpPre) + ' · 한국 구매가 ₩' + fmt(r.kr) + ' · 같은 매장 합계 ¥' + fmt(r.bag) + ' · 총 입국 구매액 $' + fmt(r.tripUsd));
      lines.push('조건: 소비세 ' + Math.round(taxRate * 100) + '% · ' + (willOpen ? '여행 중 개봉·사용 예정' : '출국 전 미개봉 유지'));
      lines.push('환율: 100 JPY = ' + Number($('fxRate').value).toLocaleString('ko-KR', { maximumFractionDigits: 2 }) + '원 (ECB ' + fxDate + ' 기준 · 직접 조정값)');
      lines.push('일본 실부담 ₩' + fmt(r.jpEffKrw) + ' (' + r.taxStatusLabel + ')');
      lines.push('선결제 ¥' + fmt(r.jpTaxIn) + ' (₩' + fmt(r.jpTaxIn * r.fx) + ') · 예상 환급 ¥' + fmt(r.refundYen));
      lines.push('손익분기 일본 세전가 ¥' + fmt(r.breakeven) + (r.eligible ? ' (리펀드 조건 충족 기준)' : ' (환급 불가 조건 기준)'));
      lines.push($('ruleTitle').textContent + ':');
      r.notes.forEach(function (n) { lines.push('- ' + n); });
    } else if (r.bagInvalid) {
      lines.push('입력: 일본 세전가 ¥' + fmt(r.jpPre) + ' · 한국 구매가 ₩' + fmt(r.kr) + ' · 같은 매장 합계 ¥' + fmt(r.bag) + ' · 총 입국 구매액 $' + fmt(r.tripUsd));
      lines.push('조건: 소비세 ' + Math.round(taxRate * 100) + '% · ' + (willOpen ? '여행 중 개봉·사용 예정' : '출국 전 미개봉 유지'));
      lines.push('환율: 100 JPY = ' + Number($('fxRate').value).toLocaleString('ko-KR', { maximumFractionDigits: 2 }) + '원 (ECB ' + fxDate + ' 기준 · 직접 조정값)');
      lines.push('보류: ' + bagGuardMsg(r) + ' — 같은 매장 합계를 상품 세전가 이상으로 맞추면 환급·유불리를 판정합니다.');
    } else {
      lines.push('입력: 일본·한국 가격 미입력 — 가격을 입력해야 판정할 수 있어요');
      lines.push('조건: 소비세 ' + Math.round(taxRate * 100) + '% · ' + (willOpen ? '여행 중 개봉·사용 예정' : '출국 전 미개봉 유지'));
      lines.push('환율: 100 JPY = ' + Number($('fxRate').value).toLocaleString('ko-KR', { maximumFractionDigits: 2 }) + '원 (ECB ' + fxDate + ' 기준 · 직접 조정값)');
    }
    lines.push('데이터: GenRank.com API v2 응답 스냅샷 (' + editionText().koShort + ' / ' + editionText().jaShort + ') · JP 2026-11-01 리펀드제 · KR 관세청고시 제2026-16호');
    lines.push('※ ' + (r.judge ? priceSourceText(r) : '가격을 입력하면 판정합니다') + ' · AI 모델 추천 순위이며 판매량·품질 순위가 아닙니다 · 데이터 출처: GenRank.com');
    lines.push('※ 단순 추정치, 실제 매장가·환율·환급 수수료·세관 판정에 따라 달라집니다.');
    lines.push(buildShareUrl());
    return lines.join('\n');
  }

  // v4: 프리셋은 해당 프리셋 상품의 가격만 그 모드에 넣고 반대 모드 가격은 비운다.
  function applyPreset(i) {
    var p = PRESETS[i];
    if (!p) return;
    setHandoffNote(null);
    presetLabel = p.name;
    var mode = p.mode === 'after' ? 'after' : 'before';
    priceByMode = { before: emptyPriceState(), after: emptyPriceState() };
    priceByMode[mode] = { jp: p.jp, kr: p.kr, jpIsExample: true, krIsExample: true };
    reversalMode = mode;
    $('bagTotal').value = p.bag;
    $('tripUsd').value = p.usd;
    setTax(p.tax);
    setOpen(false);
    if (getCat(p.cat)) {
      selectedCatKey = p.cat;
      if ($('catSelect')) $('catSelect').value = p.cat;
      if ($('quickPick')) $('quickPick').value = getCat(p.cat).name_ko;
    }
    writePriceInputs(reversalMode);
    calc();
  }

  function initCalculator() {
    $('tax10').addEventListener('click', function () { setTax(0.10); calc(); });
    $('tax8').addEventListener('click', function () { setTax(0.08); calc(); });
    $('open0').addEventListener('click', function () { setOpen(false); calc(); });
    $('open1').addEventListener('click', function () { setOpen(true); calc(); });
    // v4: 가격 입력은 현재 모드(BEFORE/AFTER)의 독립 가격 상태에만 저장한다.
    ['jpPrice', 'krPrice'].forEach(function (id) {
      $(id).addEventListener('input', function () {
        var st = priceByMode[reversalMode] || (priceByMode[reversalMode] = emptyPriceState());
        st.jp = readInputVal('jpPrice');
        st.kr = readInputVal('krPrice');
        // v5.2: 사용자가 수정한 필드의 예시 상태만 해제한다(반대쪽 예시값·배지는 그대로).
        if (id === 'krPrice') st.krIsExample = false; else st.jpIsExample = false;
        presetLabel = '직접 입력';
        calc();
      });
    });
    ['bagTotal', 'tripUsd', 'fxRate'].forEach(function (id) {
      $(id).addEventListener('input', function () { calc(); });
    });
    $('fxReset').addEventListener('click', function () {
      $('fxRate').value = fxBase100;
      calc();
      toast('ECB 기준 환율로 되돌렸습니다');
    });
    var pb = document.querySelectorAll('.preset-btn');
    for (var i = 0; i < pb.length; i++) {
      pb[i].addEventListener('click', function (ev) {
        applyPreset(Number(ev.currentTarget.getAttribute('data-preset')));
      });
    }
    var rbtn = $('reversalBtn');
    if (rbtn) {
      rbtn.addEventListener('click', function () {
        if (rbtn.disabled) return;
        // v4: 모드별로 따로 기억한 가격을 입력칸에 되돌린 뒤 다시 계산 — AFTER 첫 전환은 빈칸으로 시작한다.
        reversalMode = reversalMode === 'after' ? 'before' : 'after';
        writePriceInputs(reversalMode);
        var v = calc();
        if ($('shareFold') && $('shareFold').open && $('receiptPreview')) $('receiptPreview').textContent = receiptText();
        toast(reversalMode === 'after'
          ? (v.priced ? '일본 AI TOP10 관측 대체 후보로 바꿨습니다 — 가격을 바꾸거나 다시 눌러 원래 후보로 복귀' : '일본 AI TOP10 관측 대체 후보로 바꿨습니다 — 일본·한국 가격을 입력하면 판정합니다')
          : '원래 후보(한국 AI 1위)로 되돌렸습니다');
      });
    }
    if ($('shareFold')) {
      $('shareFold').addEventListener('toggle', function () {
        if ($('shareFold').open && $('receiptPreview')) $('receiptPreview').textContent = receiptText();
      });
    }
    if ($('revisitShare')) {
      $('revisitShare').addEventListener('click', function () {
        var sf = $('shareFold');
        if (!sf) return;
        sf.open = true;
        if ($('receiptPreview')) $('receiptPreview').textContent = receiptText();
        if (sf.scrollIntoView) sf.scrollIntoView({ behavior: 'smooth', block: 'center' });
      });
    }
    $('copyVerdict').addEventListener('click', function () {
      var txt = receiptText();
      if ($('receiptPreview')) $('receiptPreview').textContent = txt;
      copyText(txt, '영수증 판정을 복사했습니다');
    });
    $('copyLink').addEventListener('click', function () {
      copyText(buildShareUrl(), '공유 링크를 복사했습니다');
    });
    // v4.1: 합계 모순 가드 원클릭 보조 — 같은 매장 합계를 상품 세전가로 맞춘다.
    document.addEventListener('click', function (ev) {
      var b = ev.target && ev.target.closest ? ev.target.closest('#bagFixBtn') : null;
      if (!b) return;
      var cv = lastCalc || calc();
      if (!cv || !(cv.jpPre > 0)) return;
      var fix = Math.round(cv.jpPre);
      if ($('bagTotal')) $('bagTotal').value = fix;
      if ($('moreCond')) $('moreCond').open = true;
      var nv = calc();
      toast('같은 매장 합계를 ¥' + fmt(fix) + '로 맞췄습니다' + (nv.judge ? ' — 판정을 다시 계산했습니다' : ''));
    });
  }

  function restoreFromUrl() {
    var sp = null;
    try { sp = new URLSearchParams(location.search); } catch (e) { sp = null; }
    initPriceState(); // 기본 예시(베이스 메이크업 ¥2,700 / ₩21,900)는 BEFORE 예시 가격으로만 초기화
    if (!sp) { writePriceInputs(reversalMode); return; }
    if (sp.has('cat')) { var ck = sp.get('cat'); if (getCat(ck)) { selectedCatKey = ck; if ($('catSelect')) $('catSelect').value = ck; } }
    if (sp.has('rev')) reversalMode = sp.get('rev') === 'after' ? 'after' : 'before';
    // v4: 기본 카테고리가 아닌 공유 URL 이면 기본 예시 가격은 그 카테고리 상품의 가격이 아니므로 비운다.
    if (selectedCatKey !== DEFAULT_CAT_KEY) {
      priceByMode = { before: emptyPriceState(), after: emptyPriceState() };
    }
    if (!sp.has('jp') && !sp.has('kr') && !sp.has('bag') && !sp.has('usd') && !sp.has('fx') && !sp.has('tax') && !sp.has('open')) {
      writePriceInputs(reversalMode);
      return;
    }
    if (sp.has('jp')) $('jpPrice').value = Number(sp.get('jp')) || '';
    if (sp.has('kr')) $('krPrice').value = Number(sp.get('kr')) || '';
    if (sp.has('bag')) $('bagTotal').value = Number(sp.get('bag')) || 0;
    if (sp.has('usd')) $('tripUsd').value = Number(sp.get('usd')) || 0;
    if (sp.has('tax')) setTax(sp.get('tax') === '8' ? 0.08 : 0.10);
    if (sp.has('open')) setOpen(sp.get('open') === '1');
    if (sp.has('fx')) {
      var v = Number(sp.get('fx'));
      if (isFinite(v) && v > 0) $('fxRate').value = v;
    }
    if (sp.has('jp') || sp.has('kr')) {
      priceByMode[reversalMode] = { jp: readInputVal('jpPrice'), kr: readInputVal('krPrice'), jpIsExample: false, krIsExample: false };
    }
    writePriceInputs(reversalMode);
    presetLabel = '공유 링크에서 복원 · 직접 입력';
  }

  /* ---------------- quick pick (품목·브랜드 검색) ---------------- */
  function buildQuickIndex() {
    if (!CATALOG) return [];
    if (QUICK_INDEX) return QUICK_INDEX;
    QUICK_INDEX = CATALOG.categories.map(function (c) {
      var parts = [c.name_ko, c.name_ja, c.name_en, c.key, c.group];
      rankings(c, 'ko').forEach(function (x) { parts.push(x.name, x.slug || ''); });
      rankings(c, 'ja').forEach(function (x) { parts.push(x.name, x.slug || ''); });
      return { key: c.key, name: c.name_ko, ja: c.name_ja || '', hay: parts.join(' ').toLowerCase() };
    });
    return QUICK_INDEX;
  }
  function quickMatches(q) {
    var toks = q.trim().toLowerCase().split(/\s+/).filter(Boolean);
    if (!toks.length) return [];
    return buildQuickIndex().filter(function (it) {
      return toks.every(function (t) { return it.hay.indexOf(t) !== -1; });
    }).slice(0, 8);
  }
  function renderQuickList(q) {
    var listEl = $('quickPickList');
    if (!listEl) return;
    var ms = quickMatches(q || '');
    if (!q || !q.trim() || !ms.length) { listEl.hidden = true; listEl.innerHTML = ''; return; }
    listEl.innerHTML = ms.map(function (it) {
      var a = getAnalysis(it.key);
      var sub = a ? ('JA 1위 ' + a.ja1.name + ' · KO 1위 ' + a.ko1.name) : '';
      return '<button type="button" class="qp-item" data-qp="' + esc(it.key) + '"><strong>' + esc(it.name) + '</strong><span>' + esc(it.ja) + ' · ' + esc(sub) + '</span></button>';
    }).join('');
    listEl.hidden = false;
  }
  function selectCategory(key) {
    var cat = getCat(key);
    if (!cat) return;
    var typed = $('quickPick') ? $('quickPick').value : '';
    selectedCatKey = key;
    var sel = $('catSelect');
    if (sel) {
      var has = false;
      for (var i = 0; i < sel.options.length; i++) if (sel.options[i].value === key) has = true;
      if (!has) { var o = document.createElement('option'); o.value = key; o.textContent = cat.name_ko; sel.appendChild(o); }
      sel.value = key;
    }
    // v4: 카테고리 전환 시마다 후보별 가격을 초기화한다 — 다른 상품의 가격을 끌고 오지 않는다.
    priceByMode = { before: emptyPriceState(), after: emptyPriceState() };
    // v5.1: 같은 매장 합계(bag)도 섞이지 않게 빈 값으로 초기화 — 이전 상품의 합계(예: ¥10,000)가 이월되지 않는다.
    if ($('bagTotal')) $('bagTotal').value = '';
    setHandoffNote(null);
    reversalMode = matchJaOnlyBrand(typed, getAnalysis(key)) ? 'after' : 'before';
    presetLabel = '선택: ' + cat.name_ko;
    if ($('quickPick')) $('quickPick').value = cat.name_ko;
    if ($('quickPickList')) { $('quickPickList').hidden = true; $('quickPickList').innerHTML = ''; }
    writePriceInputs(reversalMode);
    try { history.replaceState(null, '', buildShareUrl()); } catch (e) {}
    calc();
  }
  function initQuickPick() {
    var qp = $('quickPick'), ql = $('quickPickList');
    if (!qp || !ql) return;
    qp.addEventListener('input', function () { renderQuickList(qp.value); });
    qp.addEventListener('keydown', function (ev) {
      if (ev.key === 'Enter') {
        ev.preventDefault();
        var ms = quickMatches(qp.value || '');
        if (ms.length) selectCategory(ms[0].key);
      } else if (ev.key === 'Escape') {
        ql.hidden = true;
      }
    });
    ql.addEventListener('click', function (ev) {
      var b = ev.target.closest ? ev.target.closest('[data-qp]') : null;
      if (!b) return;
      selectCategory(b.getAttribute('data-qp'));
    });
    document.addEventListener('click', function (ev) {
      if (ev.target !== qp && !ql.contains(ev.target)) ql.hidden = true;
    });
  }
  function populateCatSelect() {
    var sel = $('catSelect');
    if (!sel || !CATALOG) return;
    sel.innerHTML = CATALOG.categories.map(function (c) {
      return '<option value="' + esc(c.key) + '">' + esc(c.name_ko) + (c.name_ja ? ' (' + esc(c.name_ja) + ')' : '') + '</option>';
    }).join('');
    if (getCat(selectedCatKey)) sel.value = selectedCatKey;
  }

  /* ---------------- catalog ---------------- */
  function langHasRankChange(lang) {
    if (langChangeCache[lang] != null) return langChangeCache[lang];
    var cats = (CATALOG && CATALOG.categories) || [];
    var hit = cats.some(function (c) {
      var r = ((c.top10 || {})[lang] || {}).rankings || [];
      return r.some(function (x) { return x.previous_rank != null && isFinite(x.previous_rank); });
    });
    langChangeCache[lang] = hit;
    return hit;
  }

  function signalCount(it) {
    var s = it.signals || {};
    return (s.common && s.common.length ? 1 : 0) + (s.ja_top3_kr_brands && s.ja_top3_kr_brands.length ? 1 : 0) + (s.ko_top3_jp_brands && s.ko_top3_jp_brands.length ? 1 : 0);
  }

  function searchHay(it) {
    if (it._hay) return it._hay;
    var parts = [it.name_ko, it.name_ja, it.name_en, it.key, it.group, it.rule || '', it.insight || ''];
    (it.ko.top3 || []).forEach(function (x) { parts.push(x.name, x.slug || ''); });
    (it.ja.top3 || []).forEach(function (x) { parts.push(x.name, x.slug || ''); });
    if (it.top10) {
      ['ko', 'ja'].forEach(function (l) {
        ((it.top10[l] || {}).rankings || []).forEach(function (x) { parts.push(x.name, x.slug || ''); });
      });
    }
    var s = it.signals || {};
    (s.common || []).forEach(function (t) { parts.push(t); });
    (s.ja_top3_kr_brands || []).concat(s.ko_top3_jp_brands || []).forEach(function (h) { parts.push(h.brand, h.leader); });
    it._hay = parts.join(' ').toLowerCase();
    return it._hay;
  }

  function matches(it) {
    if (state.group !== '전체' && it.group !== state.group) return false;
    if (state.onlySignal && signalCount(it) === 0) return false;
    if (state.onlyTax8 && Math.abs(it.tax_rate - 0.08) > 0.001) return false;
    if (state.onlyTop10 && !it.top10) return false;
    var q = state.q.trim().toLowerCase();
    if (!q) return true;
    var hay = searchHay(it);
    return q.split(/\s+/).every(function (t) { return hay.indexOf(t) !== -1; });
  }

  function uniq(arr) {
    var seen = {}, out = [];
    arr.forEach(function (x) { if (!seen[x]) { seen[x] = 1; out.push(x); } });
    return out;
  }

  function leaderLi(x, lang, showChange) {
    var base = lang === 'ja' ? 'https://www.genrank.com/ja-jp/e/' : 'https://www.genrank.com/ko-kr/e/';
    var nm = esc(x.name);
    var nmHtml = x.slug ? '<a href="' + base + encodeURIComponent(x.slug) + '" target="_blank" rel="noopener noreferrer">' + nm + '</a>' : nm;
    var chg = '';
    if (showChange && langHasRankChange(lang)) {
      if (x.previous_rank == null) chg = '<span class="chg">NEW</span>';
      else if (x.previous_rank > x.rank) chg = '<span class="chg up">▲' + (x.previous_rank - x.rank) + '</span>';
      else if (x.previous_rank < x.rank) chg = '<span class="chg down">▼' + (x.rank - x.previous_rank) + '</span>';
    }
    return '<li><span class="rk">' + (x.rank || '') + '</span><span class="nm">' + nmHtml + chg + '</span><span class="sc">' + (x.score != null ? Number(x.score).toFixed(1) : '') + '</span></li>';
  }

  function badgeHtml(it) {
    var out = [];
    var s = it.signals || {};
    if (it.featured) out.push('<span class="badge">대표 16</span>');
    if ((s.ja_top3_kr_brands || []).length) {
      out.push('<span class="badge rev">역전 · JA TOP3 한국 브랜드: ' + esc(uniq(s.ja_top3_kr_brands.map(function (h) { return h.brand; })).join(', ')) + '</span>');
    }
    if ((s.ko_top3_jp_brands || []).length) {
      out.push('<span class="badge rev">역전 · KO TOP3 일본 브랜드: ' + esc(uniq(s.ko_top3_jp_brands.map(function (h) { return h.brand; })).join(', ')) + '</span>');
    }
    if ((s.common || []).length) {
      out.push('<span class="badge">공통 · TOP3 토큰 겹침: ' + esc(s.common.map(function (t) { return String(t).toUpperCase(); }).join(' · ')) + '</span>');
    }
    if (it.top10) out.push('<span class="badge warn">TOP 10 상세</span>');
    return out.length ? '<div class="badges">' + out.join('') + '</div>' : '';
  }

  function cardHtml(it, idx) {
    var ed = CATALOG.meta.editions;
    var koEd = (ed.ko.week_start || '').slice(5).replace('-', '/');
    var jaEd = (ed.ja.week_start || '').slice(5).replace('-', '/');
    var isOpen = !!state.expanded[it.key];
    var html = '';
    html += '<article class="cat" data-idx="' + idx + '" data-key="' + esc(it.key) + '">';
    html += '<div class="cat-top"><div style="min-width:0">';
    html += '<div class="cat-meta">' + esc(it.group) + ' · 소비세 ' + Math.round(it.tax_rate * 100) + '% · KO ' + Number(it.ko.brands).toLocaleString('ko-KR') + ' / JA ' + Number(it.ja.brands).toLocaleString('ko-KR') + '</div>';
    html += '<h3>' + esc(it.name_ko) + '<span class="ja-name">' + esc(it.name_ja) + '</span><span class="en-name">' + esc(it.name_en) + '</span></h3>';
    html += '</div><div class="cat-links">';
    html += '<a class="cat-btn" href="c/' + esc(it.key) + '.html">카테고리 시트 →</a>';
    html += '<a class="cat-btn" href="' + esc(it.ko.url) + '" target="_blank" rel="noopener noreferrer">KO 원본 ↗</a>';
    html += '<a class="cat-btn" href="' + esc(it.ja.url) + '" target="_blank" rel="noopener noreferrer">JA 원본 ↗</a>';
    html += '</div></div>';
    html += badgeHtml(it);
    html += '<div class="cols">';
    html += '<div><div class="col-t">한국 AI TOP 3 <span>' + esc(koEd) + ' · v' + esc(ed.ko.methodology_version) + ' ' + esc(ed.ko.cadence) + '</span></div><ol class="rank">' + (it.ko.top3 || []).map(function (x) { return leaderLi(x, 'ko', false); }).join('') + '</ol></div>';
    html += '<div><div class="col-t">일본 AI TOP 3 <span>' + esc(jaEd) + ' · v' + esc(ed.ja.methodology_version) + ' ' + esc(ed.ja.cadence) + '</span></div><ol class="rank">' + (it.ja.top3 || []).map(function (x) { return leaderLi(x, 'ja', false); }).join('') + '</ol></div>';
    html += '</div>';
    if (it.top10) {
      html += '<button type="button" class="more-btn" data-more="' + esc(it.key) + '" aria-expanded="' + (isOpen ? 'true' : 'false') + '">' + (isOpen ? 'TOP 10 접기 ▲' : 'TOP 10 펼치기 (4–10위) ▼') + '</button>';
      if (isOpen) {
        html += '<div class="top10"><div class="top10-title">TOP 10 상세 · 4–10위 (GenRank rankings, limit 10)</div><div class="cols" style="border-top:none;padding-top:0">';
        ['ko', 'ja'].forEach(function (lang) {
          var r = ((it.top10[lang] || {}).rankings || []).filter(function (x) { return x.rank > 3; });
          var chgNote = langHasRankChange(lang) ? '변동 ▲▼ · NEW' : '월간 인덱스 · 전월 대비 미제공';
          html += '<div><div class="col-t">' + (lang === 'ko' ? '한국' : '일본') + ' 4–10위 <span>' + chgNote + '</span></div><ol class="rank">' + r.map(function (x) { return leaderLi(x, lang, true); }).join('') + '</ol></div>';
        });
        html += '</div></div>';
      }
    }
    html += '<div class="memo">';
    if (it.insight) html += '<div><strong>교차 메모</strong>' + esc(it.insight) + '</div>';
    html += '<div class="r"><strong>규정 주의</strong>' + esc(it.rule) + '</div>';
    html += '</div></article>';
    return html;
  }

  function filtered() {
    if (!CATALOG) return [];
    return CATALOG.categories.filter(matches);
  }

  function renderChips() {
    var cats = CATALOG.categories;
    var counts = {};
    cats.forEach(function (c) { counts[c.group] = (counts[c.group] || 0) + 1; });
    var groups = ['전체'].concat(CATALOG.groups || []);
    $('chips').innerHTML = groups.map(function (g) {
      var n = g === '전체' ? cats.length : (counts[g] || 0);
      return '<button type="button" class="chip' + (g === state.group ? ' active' : '') + '" role="tab" aria-selected="' + (g === state.group ? 'true' : 'false') + '" data-group="' + esc(g) + '">' + esc(g) + '<small>' + n + '</small></button>';
    }).join('');
  }

  function refreshReadyBanner() {
    var e = editionText();
    STATUS_UI.setState('ready', '157개 카테고리 로드 완료 · ' + e.koShort + ' / ' + e.jaShort);
  }

  function renderList() {
    var list = filtered();
    var shown = Math.min(state.shown, list.length);
    var html = '';
    for (var i = 0; i < shown; i++) html += cardHtml(list[i], i);
    if (list.length === 0) {
      $('catList').innerHTML = '';
      var msg = DEBUG_EMPTY ? '빈 결과 상태 미리보기 (?debug_state=empty)' : ('검색어 "' + (state.q || '') + '" · 필터 조건에 맞는 카테고리 0개');
      if ($('emptyDetail')) $('emptyDetail').textContent = msg;
      STATUS_UI.showEmpty(msg);
      $('listFoot').innerHTML = '';
      $('catalogMeta').textContent = '표시 0 / 0 · 전체 ' + CATALOG.categories.length + '개';
      return;
    }
    var wasEmpty = STATUS_UI.state() === 'empty';
    STATUS_UI.hideEmpty();
    if (wasEmpty) refreshReadyBanner();
    $('catList').innerHTML = html;
    var rest = list.length - shown;
    $('listFoot').innerHTML = rest > 0 ? '<button type="button" class="load-more" id="loadMore">더 보기 · 남은 ' + rest + '개</button>' : '<div class="legend" style="padding-top:8px;text-align:center">' + list.length + '개 카테고리 모두 표시 중</div>';
    $('catalogMeta').textContent = '표시 ' + shown + ' / ' + list.length + ' · 전체 ' + CATALOG.categories.length + '개';
    var lm = $('loadMore');
    if (lm) lm.addEventListener('click', function () { state.shown += 24; renderList(); });
  }

  function refreshToggles() {
    $('tgSignal').classList.toggle('active', state.onlySignal);
    $('tgSignal').setAttribute('aria-pressed', state.onlySignal ? 'true' : 'false');
    $('tgTax8').classList.toggle('active', state.onlyTax8);
    $('tgTax8').setAttribute('aria-pressed', state.onlyTax8 ? 'true' : 'false');
    $('tgTop10').classList.toggle('active', state.onlyTop10);
    $('tgTop10').setAttribute('aria-pressed', state.onlyTop10 ? 'true' : 'false');
  }

  function rerender() {
    state.shown = Math.min(Math.max(state.shown, 24), 24 + 24 * 100);
    renderChips();
    refreshToggles();
    renderList();
  }

  function resetAllFilters() {
    state.q = ''; state.group = '전체'; state.onlySignal = false; state.onlyTax8 = false; state.onlyTop10 = false; state.shown = 24;
    if ($('searchInput')) $('searchInput').value = '';
    if (CATALOG) rerender();
  }

  function initCatalog() {
    var cats = CATALOG.categories;
    var nSignal = cats.filter(function (c) { return signalCount(c) > 0; }).length;
    var nTax8 = cats.filter(function (c) { return Math.abs(c.tax_rate - 0.08) < 0.001; }).length;
    var nTop10 = cats.filter(function (c) { return !!c.top10; }).length;
    $('tgSignal').textContent = '공통·역전 신호 있는 것만 (' + nSignal + ')';
    $('tgTax8').textContent = '소비세 8%만 (' + nTax8 + ')';
    if (cats.length > 0 && nTop10 >= cats.length) {
      state.onlyTop10 = false;
      $('tgTop10').hidden = true;
      $('tgTop10').style.display = 'none';
      $('top10Note').textContent = '전체 ' + nTop10 + '개 TOP 10 포함';
    } else {
      $('top10Note').textContent = '';
      $('tgTop10').textContent = 'TOP 10 상세 있는 것만 (' + nTop10 + ')';
    }

    $('chips').addEventListener('click', function (ev) {
      var b = ev.target.closest ? ev.target.closest('.chip') : null;
      if (!b) return;
      state.group = b.getAttribute('data-group');
      state.shown = 24;
      rerender();
    });
    $('searchInput').addEventListener('input', function (ev) {
      state.q = ev.target.value || '';
      state.shown = 24;
      renderList();
    });
    $('tgSignal').addEventListener('click', function () { state.onlySignal = !state.onlySignal; state.shown = 24; refreshToggles(); renderList(); });
    $('tgTax8').addEventListener('click', function () { state.onlyTax8 = !state.onlyTax8; state.shown = 24; refreshToggles(); renderList(); });
    $('tgTop10').addEventListener('click', function () { state.onlyTop10 = !state.onlyTop10; state.shown = 24; refreshToggles(); renderList(); });
    $('resetFilters').addEventListener('click', resetAllFilters);

    $('catList').addEventListener('click', function (ev) {
      var b = ev.target.closest ? ev.target.closest('[data-more]') : null;
      if (!b) return;
      var key = b.getAttribute('data-more');
      if (state.expanded[key]) delete state.expanded[key]; else state.expanded[key] = true;
      renderList();
    });

    renderChips();
    refreshToggles();
    renderList();
  }

  /* ================= cart / checklist / ics ================= */
  function loadStore(key, fb) {
    try { var raw = localStorage.getItem(key); return raw ? JSON.parse(raw) : fb; } catch (e) { return fb; }
  }
  function saveStore(key, val) {
    try { localStorage.setItem(key, JSON.stringify(val)); } catch (e) { /* storage unavailable */ }
  }
  function cartTotalUsd() {
    var s = 0;
    for (var i = 0; i < cart.length; i++) s += (Number(cart[i].usdValue) || 0);
    return s;
  }
  function cartRecalc(it) {
    var eligible = !it.open && (Number(it.bag) || 0) >= 5000;
    var jpEffYen = eligible ? (Number(it.jp) || 0) : (Number(it.jp) || 0) * (1 + (Number(it.tax) || 0.10));
    it.jpEffKrw = jpEffYen * (Number(it.fx) || 8.2416);
    it.diff = (Number(it.kr) || 0) - it.jpEffKrw;
    it.usdValue = Math.round(it.jpEffKrw / USD_KRW * 100) / 100;
    it.verdict = it.diff > 300 ? ('일본 구매 유리 (+₩' + fmt(it.diff) + ')') : (Math.abs(it.diff) < 300 ? ('가격 거의 동일 (±₩' + fmt(Math.abs(it.diff)) + ')') : ('한국 구매 유리 (+₩' + fmt(Math.abs(it.diff)) + ')'));
    return it;
  }
  function cartBadgeHtml(it) {
    if (!INSIGHTS || !INSIGHTS.meta) return '';
    var a = getAnalysis(it.key);
    var notes = [];
    if (it.base) {
      if (it.base.ko && it.base.ko !== INSIGHTS.meta.ko.edition) notes.push('한국 인덱스 갱신 ' + it.base.ko + ' → ' + INSIGHTS.meta.ko.edition);
      if (it.base.ja && it.base.ja !== INSIGHTS.meta.ja.edition) notes.push('일본 인덱스 갱신 ' + it.base.ja + ' → ' + INSIGHTS.meta.ja.edition);
    }
    if (a && it.base) {
      if (it.base.ko1Name && it.base.ko1Name !== a.ko1.name) notes.push('KO 1위 변동: ' + it.base.ko1Name + ' → ' + a.ko1.name);
      var nowJo = a.jaOnly ? a.jaOnly.name : null;
      if ((it.base.jaOnlyName || null) !== nowJo) notes.push('JA 단독 후보 변동: ' + (it.base.jaOnlyName || '없음') + ' → ' + (nowJo || '없음'));
    }
    return notes.length ? '<div class="cart-badge">새 주 데이터 알림 · ' + esc(notes.join(' · ')) + '</div>' : '';
  }
  function renderCart() {
    var tot = cartTotalUsd();
    var pct = Math.min(100, (tot / 800) * 100);
    var over = tot > 800;
    var ct = $('cartTotal');
    if (ct) ct.textContent = '저장된 품목 ' + cart.length + '개 · 누적 $' + fmt(tot) + ' / $800 면세 한도 ' + (over ? '(초과 $' + fmt(tot - 800) + ')' : '(잔여 $' + fmt(800 - tot) + ')');
    var fill = $('cartBarFill');
    if (fill) { fill.style.width = pct.toFixed(1) + '%'; fill.className = 'cart-bar-fill' + (over ? ' over' : ''); }
    var hs = $('heroCartSummary');
    if (hs) hs.textContent = '$' + fmt(tot) + ' / $800';
    var rv = $('revisitCartTotal');
    if (rv) rv.textContent = '$' + fmt(tot) + ' / $800';
    var list = $('cartList');
    if (!list) return;
    if (!cart.length) {
      list.innerHTML = '<div class="cart-empty" id="cartEmpty">아직 담긴 품목이 없습니다 — 위 영수증에서 <strong>캐리어에 담기</strong>를 누르면 이곳에 저장됩니다. 품목마다 개봉/미개봉 체크, 개별 삭제, 새 주 데이터 갱신 시 순위 변동 배지가 표시됩니다.</div>';
      return;
    }
    var html = '';
    for (var i = 0; i < cart.length; i++) {
      var it = cart[i];
      var eligible = !it.open && (Number(it.bag) || 0) >= 5000;
      var taxLabel = eligible ? '리펀드 후 세전가' : '소비세 포함 · 환급 불가';
      var candName = it.candidate || (it.mode === 'after' ? it.jaOnlyName : it.ko1Name) || it.ko1Name || '';
      html += '<article class="cart-item" data-id="' + esc(it.id) + '">' +
        '<div class="cart-item-head"><strong>' + esc(it.name_ko) + '</strong><span>' + (it.open ? '개봉·사용 예정' : '미개봉 유지') + '</span></div>' +
        '<div class="cart-item-meta">저장 당시 기준일 ko ' + esc(it.base && it.base.ko) + ' / ja ' + esc(it.base && it.base.ja) + ' · 후보: ' + esc(candName) + ' (' + (it.mode === 'after' ? 'AFTER' : 'BEFORE') + ') · 원래 후보 ' + esc(it.ko1Name) + ' · 대체 후보 ' + esc(it.jaOnlyName || '-') +
        '<br>일본가 ¥' + fmt(it.jp) + ' / 한국가 ₩' + fmt(it.kr) + ' → 실부담 ₩' + fmt(it.jpEffKrw) + ' (' + taxLabel + ') · ' + esc(it.verdict) + ' · 환산 $' + fmtDec(it.usdValue, 1) +
        '<br>차액: ' + (it.diff > 0 ? '일본 +₩' + fmt(it.diff) : (it.diff < 0 ? '한국 +₩' + fmt(Math.abs(it.diff)) : '±₩0')) + ' · 담은 시각 ' + esc(String(it.savedAt || '').slice(0, 16).replace('T', ' ')) + '</div>' +
        cartBadgeHtml(it) +
        '<div class="cart-item-actions">' +
        '<label><input type="checkbox" data-cart-open="' + esc(it.id) + '"' + (it.open ? ' checked' : '') + '> 여행 중 개봉·사용</label>' +
        '<button type="button" class="mini-btn" data-cart-del="' + esc(it.id) + '">삭제</button>' +
        '</div></article>';
    }
    list.innerHTML = html;
  }
  function addToCart() {
    var cat = getCat(selectedCatKey);
    var a = getAnalysis(selectedCatKey);
    if (!cat || !CATALOG) { toast('카탈로그를 불러온 뒤 담을 수 있습니다'); return; }
    var v = lastCalc || calc();
    if (!v.judge) { toast(v.bagInvalid ? '같은 매장 합계를 확인한 뒤 캐리어에 담을 수 있어요' : '가격을 입력한 뒤 캐리어에 담을 수 있어요'); return; }
    var k = INSIGHTS && INSIGHTS.meta ? INSIGHTS.meta : null;
    var cand = currentCandidate(a, reversalMode);
    var item = {
      id: 'c' + Date.now() + Math.floor(Math.random() * 1000),
      key: selectedCatKey, name_ko: cat.name_ko, name_ja: cat.name_ja || '',
      mode: reversalMode, candidate: cand.name,
      ko1Name: a ? a.ko1.name : '', ja1Name: a ? a.ja1.name : '', jaOnlyName: a && a.jaOnly ? a.jaOnly.name : null,
      jp: v.jpPre, kr: v.kr, bag: v.bag, tax: v.tax, open: v.open, tripUsd: v.tripUsd, fx: v.fx,
      jpEffKrw: v.jpEffKrw, diff: v.diff, verdict: v.title || $('verdictTitle').textContent,
      usdValue: Math.round(v.jpEffKrw / USD_KRW * 100) / 100,
      savedAt: new Date().toISOString(),
      base: { ko: k ? k.ko.edition : '', ja: k ? k.ja.edition : '', ko1Name: a ? a.ko1.name : '', ja1Name: a ? a.ja1.name : '', jaOnlyName: a && a.jaOnly ? a.jaOnly.name : null }
    };
    cart.push(item);
    saveStore(CART_KEY, cart);
    renderCart();
    toast('캐리어에 저장 — 누적 $' + fmt(cartTotalUsd()) + ' / $800');
  }
  function initCartUI() {
    cart = loadStore(CART_KEY, []);
    if (!cart || Object.prototype.toString.call(cart) !== '[object Array]') cart = [];
    for (var i = 0; i < cart.length; i++) cartRecalc(cart[i]);
    renderCart();
    var cl = $('cartClearBtn');
    if (cl) cl.addEventListener('click', function () {
      if (!cart.length) { toast('비울 품목이 없습니다'); return; }
      cart = []; saveStore(CART_KEY, cart); renderCart(); toast('장바구니를 비웠습니다');
    });
    var list = $('cartList');
    if (list) {
      list.addEventListener('change', function (ev) {
        var t = ev.target; var id = t && t.getAttribute ? t.getAttribute('data-cart-open') : null;
        if (!id) return;
        for (var j = 0; j < cart.length; j++) if (cart[j].id === id) { cart[j].open = !!t.checked; cartRecalc(cart[j]); }
        saveStore(CART_KEY, cart); renderCart();
      });
      list.addEventListener('click', function (ev) {
        var t = ev.target.closest ? ev.target.closest('[data-cart-del]') : null;
        if (!t) return;
        var id = t.getAttribute('data-cart-del');
        cart = cart.filter(function (x) { return x.id !== id; });
        saveStore(CART_KEY, cart); renderCart(); toast('품목을 삭제했습니다');
      });
    }
    // 장바구니 담기 버튼: 영수증 안 버튼, 재방문 바, 다음 행동 바(동적) 모두 한 곳에서 처리
    document.addEventListener('click', function (ev) {
      var b = ev.target.closest ? ev.target.closest('.js-cart-add, #cartAddBtn, #revisitCart') : null;
      if (b) addToCart();
    });
    var wk = $('revisitWeek');
    if (wk) wk.addEventListener('click', function () {
      var box = $('weekChangeBox');
      if (!box) return;
      box.hidden = !box.hidden;
      if (!box.hidden) box.textContent = weekChangeText();
    });
  }
  function weekChangeText() {
    if (!INSIGHTS || !INSIGHTS.meta) return '카탈로그를 불러오면 확인할 수 있습니다.';
    var ko = INSIGHTS.meta.ko, ja = INSIGHTS.meta.ja;
    var cur = 'ko ' + ko.edition + ' 주간 v' + ko.version + ' / ja ' + ja.edition + ' 월간 v' + ja.version;
    var notes = [];
    cart.forEach(function (it) {
      var b = it.base || {};
      if (b.ko && b.ko !== ko.edition) notes.push(it.name_ko + ': 한국 인덱스 ' + b.ko + ' → ' + ko.edition);
      if (b.ja && b.ja !== ja.edition) notes.push(it.name_ko + ': 일본 인덱스 ' + b.ja + ' → ' + ja.edition);
    });
    var seen = loadStore(SEEN_KEY, null);
    if (seen && (seen.ko !== ko.edition || seen.ja !== ja.edition)) {
      notes.push('지난 확인(' + (seen.ko || '-') + ' / ' + (seen.ja || '-') + ') 이후 인덱스 갱신');
    }
    saveStore(SEEN_KEY, { ko: ko.edition, ja: ja.edition });
    if (notes.length) return '이번 주 변동: ' + notes.join(' · ');
    return '이번 주 변동 없음 — 현재 스냅샷 ' + cur + ' (저장 당시와 동일). 새 주 스냅샷이 나오면 여기와 장바구니 배지에 표시됩니다.';
  }
  function initChecklist() {
    var saved = loadStore(CHK_KEY, {});
    var boxes = document.querySelectorAll('#refundChecklist input[type="checkbox"]');
    if (!boxes.length) return;
    function paint() {
      var s = {};
      for (var i = 0; i < boxes.length; i++) s[boxes[i].getAttribute('data-chk')] = !!boxes[i].checked;
      saveStore(CHK_KEY, s);
      var n = 0;
      for (var j = 0; j < boxes.length; j++) if (boxes[j].checked) n++;
      if ($('checkProgress')) $('checkProgress').textContent = '체크리스트 ' + n + ' / ' + boxes.length + ' 확인 · localStorage 저장';
    }
    for (var i = 0; i < boxes.length; i++) {
      boxes[i].checked = !!saved[boxes[i].getAttribute('data-chk')];
      boxes[i].addEventListener('change', paint);
    }
    paint();
  }
  function pad2(n) { return (n < 10 ? '0' : '') + n; }
  function isoDate(d) { return d.getFullYear() + '-' + pad2(d.getMonth() + 1) + '-' + pad2(d.getDate()); }
  function icsDate(d) { return '' + d.getFullYear() + pad2(d.getMonth() + 1) + pad2(d.getDate()); }
  function icsStamp(d) { return d.getUTCFullYear() + pad2(d.getUTCMonth() + 1) + pad2(d.getUTCDate()) + 'T' + pad2(d.getUTCHours()) + pad2(d.getUTCMinutes()) + pad2(d.getUTCSeconds()) + 'Z'; }
  function nextMonday0900() {
    var d = new Date();
    var add = (8 - d.getDay()) % 7; if (add === 0) add = 7;
    d.setDate(d.getDate() + add);
    d.setHours(9, 0, 0, 0);
    return d;
  }
  function buildIcs(dateStr) {
    var parts = String(dateStr).split('-');
    var dep = parts[0] + parts[1] + parts[2];
    var nm = icsDate(nextMonday0900());
    var stamp = icsStamp(new Date());
    var desc1 = '출국 전 일본 소비세 리펀드·한국 세관 체크 / 여권(공항 단말기 스캔) · 영수증(같은 매장·같은 날 세전 ¥5,000 이상) · 미개봉 유지(개봉 시 해당 영수증 전체 환급 취소) · 면세 봉투·포장 유지 · 한국 기본 면세 $800 한도 확인 · 별도 면세: 술 2L·$400 / 담배 200개비 / 향수 100ml';
    var lines = [
      'BEGIN:VCALENDAR', 'VERSION:2.0', 'PRODID:-//Yeokjeon Receipt//v3 KO//', 'CALSCALE:GREGORIAN', 'METHOD:PUBLISH',
      'BEGIN:VEVENT', 'UID:yeokjeon-refund-' + dep + '@yeokjeon-receipt', 'DTSTAMP:' + stamp, 'DTSTART:' + dep + 'T080000', 'DTEND:' + dep + 'T083000',
      'SUMMARY:출국 전 리펀드·면세 체크 (여권·영수증·미개봉·$800)', 'DESCRIPTION:' + desc1,
      'BEGIN:VALARM', 'TRIGGER:-PT45M', 'ACTION:DISPLAY', 'DESCRIPTION:공항 리펀드 체크 — 여권·영수증·미개봉 확인', 'END:VALARM', 'END:VEVENT',
      'BEGIN:VEVENT', 'UID:yeokjeon-weekly-' + nm + '@yeokjeon-receipt', 'DTSTAMP:' + stamp, 'DTSTART:' + nm + 'T090000', 'DTEND:' + nm + 'T093000',
      'SUMMARY:역전영수증 AI 추천 순위 갱신 확인 (157개 카테고리)', 'DESCRIPTION:GenRank.com 한·일 AI 추천 TOP10 새 주 데이터 갱신 여부와 장바구니 순위 변동 배지를 확인하세요.',
      'BEGIN:VALARM', 'TRIGGER:-PT10M', 'ACTION:DISPLAY', 'DESCRIPTION:AI 추천 순위 갱신 확인', 'END:VALARM', 'END:VEVENT',
      'END:VCALENDAR'
    ];
    return lines.join('\r\n') + '\r\n';
  }
  function downloadIcs() {
    var el = $('icsDate');
    var dateStr = (el && el.value) ? el.value : isoDate(new Date(Date.now() + 7 * 86400000));
    var ics = buildIcs(dateStr);
    try {
      var blob = new Blob([ics], { type: 'text/calendar;charset=utf-8' });
      var url = URL.createObjectURL(blob);
      var a = document.createElement('a');
      a.href = url; a.download = 'yeokjeon-refund-' + dateStr + '.ics';
      document.body.appendChild(a); a.click(); document.body.removeChild(a);
      setTimeout(function () { try { URL.revokeObjectURL(url); } catch (e) {} }, 1500);
      toast('.ics 알림 파일을 저장했습니다 — 캘린더 앱에서 열어 일정을 추가하세요');
    } catch (e) {
      toast('.ics 파일 생성에 실패했습니다');
    }
  }
  function initIcsUI() {
    var el = $('icsDate');
    if (el) el.value = isoDate(new Date(Date.now() + 7 * 86400000));
    var b = $('icsBtn');
    if (b) b.addEventListener('click', downloadIcs);
  }

  /* ================= data state / category select ================= */
  function initCategorySelect() {
    var sel = $('catSelect');
    if (!sel) return;
    if (getCat(selectedCatKey)) sel.value = selectedCatKey;
    sel.addEventListener('change', function () {
      selectCategory(sel.value || DEFAULT_CAT_KEY);
    });
  }
  /* ================= v3.5: 1분 투어 (3단계 하이라이트) ================= */
  var TOUR_STEPS = [
    { sel: '#quickPick', text: '① 품목 선택 — 품목·브랜드명을 치거나 예시 칩을 누르면 같은 카테고리의 한·일 AI 추천을 바로 불러옵니다.' },
    { sel: '#stampBox', text: '② 판정 — 환급 반영 실부담 ₩·손익분기 ¥과 한·일 AI 순위 차이. [일본 AI TOP10 관측 후보로 바꾸기]로 BEFORE↔AFTER를 비교하며, 후보별 가격은 따로 입력합니다.' },
    { sel: '#revisitBar', text: '③ 행동 — 캐리어에 담기·출국 .ics 알림·이번 주 변동 체크·공유 카드. 투어는 우측 상단 1분 투어 버튼으로 다시 엽니다.' }
  ];
  var tourIdx = 0, tourOpen = false;
  function tourLayout() {
    if (!tourOpen) return;
    var st = TOUR_STEPS[tourIdx]; var t = document.querySelector(st.sel); if (!t) return;
    var r = t.getBoundingClientRect();
    var spot = $('tourSpot'), tip = $('tourTip');
    if (!spot || !tip) return;
    spot.hidden = false;
    var pad = 3;
    spot.style.top = Math.max(0, Math.round(r.top - pad)) + 'px';
    spot.style.left = Math.max(0, Math.round(r.left - pad)) + 'px';
    spot.style.width = Math.round(Math.min(window.innerWidth, r.width + pad * 2)) + 'px';
    spot.style.height = Math.round(r.height + pad * 2) + 'px';
    var tw = tip.offsetWidth || 340, th = tip.offsetHeight || 120;
    var below = r.bottom + 8;
    var top = (below + th + 8 < window.innerHeight) ? below : Math.max(6, r.top - th - 8);
    tip.style.top = Math.round(top) + 'px';
    tip.style.left = Math.round(Math.max(6, (window.innerWidth - tw) / 2)) + 'px';
  }
  function tourShow(i) {
    tourOpen = true; tourIdx = i;
    var st = TOUR_STEPS[i]; var t = document.querySelector(st.sel);
    if (t) {
      var r = t.getBoundingClientRect();
      if (r.top < 0 || r.bottom > window.innerHeight) {
        try { t.scrollIntoView({ block: 'center' }); } catch (e) { t.scrollIntoView(); }
      }
    }
    var tip = $('tourTip'), spot = $('tourSpot');
    if (tip) tip.hidden = false;
    if (spot) spot.hidden = false;
    if ($('tourCount')) $('tourCount').textContent = '1분 투어 ' + (i + 1) + ' / ' + TOUR_STEPS.length;
    if ($('tourText')) $('tourText').textContent = st.text;
    if ($('tourNext')) $('tourNext').textContent = (i === TOUR_STEPS.length - 1) ? '완료' : '다음 →';
    setTimeout(tourLayout, 60);
    tourLayout();
  }
  function tourEnd() {
    tourOpen = false;
    var tip = $('tourTip'), spot = $('tourSpot');
    if (tip) tip.hidden = true;
    if (spot) spot.hidden = true;
  }
  function initTour() {
    var btn = $('tourBtn');
    if (btn) btn.addEventListener('click', function () { tourShow(0); });
    if ($('tourNext')) $('tourNext').addEventListener('click', function () { if (tourIdx < TOUR_STEPS.length - 1) tourShow(tourIdx + 1); else tourEnd(); });
    if ($('tourSkip')) $('tourSkip').addEventListener('click', tourEnd);
    if ($('tourClose')) $('tourClose').addEventListener('click', tourEnd);
    document.addEventListener('keydown', function (ev) { if (tourOpen && (ev.key === 'Escape' || ev.key === 'Esc')) tourEnd(); });
    window.addEventListener('resize', function () { if (tourOpen) tourLayout(); });
    window.addEventListener('scroll', function () { if (tourOpen) tourLayout(); }, true);
  }

  var pendingCalc = null;
  function normCard(s) { return String(s == null ? '' : s).toLowerCase().replace(/\s+/g, ' ').trim(); }
  /* v5.1: 카드 → 계산기 인계. 선택한 카드의 브랜드·상품이 이 카테고리 계산기의
     BEFORE(한국 AI 1위) 또는 AFTER(일본 AI TOP10 단독 후보) 후보와 같은지 판정한다. */
  function matchCardToCandidate(detail, a) {
    if (!a) return { mode: null, exact: false };
    var ko1 = a.ko1 || {}, jo = a.jaOnly || {}, ja1 = a.ja1 || {};
    var name = normCard(detail && detail.name), brand = normCard(detail && detail.brand), bko = normCard(detail && detail.brandKo);
    var koName = normCard(ko1.name), joName = normCard(jo.name), jaName = normCard(ja1.name);
    if (name && koName && name === koName) return { mode: 'before', exact: true };
    if (name && joName && name === joName) return { mode: 'after', exact: true };
    if (name && jaName && name === jaName) return { mode: 'after', exact: true };
    if (joName && jaOnlyUsable(a)) {
      var keys = (jo.keys || []).map(function (k) { return String(k || '').toLowerCase(); });
      var qs = [brand, bko, name];
      for (var i = 0; i < qs.length; i++) {
        var q = qs[i]; if (!q) continue;
        for (var j = 0; j < keys.length; j++) if (keys[j] && q.indexOf(keys[j]) !== -1) return { mode: 'after', exact: false };
        if (q.length >= 2 && joName.indexOf(q) !== -1) return { mode: 'after', exact: false };
      }
    }
    if (koName) {
      var bs = [brand, bko];
      for (var b = 0; b < bs.length; b++) {
        var qq = bs[b];
        if (qq && qq.length >= 2 && (koName.indexOf(qq) !== -1 || qq.indexOf(koName) !== -1)) return { mode: 'before', exact: false };
      }
    }
    if (detail && detail.mode === 'after' && jaOnlyUsable(a)) return { mode: 'after', exact: !!detail.exact };
    if (detail && detail.mode === 'before') return { mode: 'before', exact: !!detail.exact };
    return { mode: null, exact: false };
  }
  function applyOpenCalc(detail) {
    if (typeof detail === 'string') detail = { key: detail };
    detail = detail || {};
    var key = detail.key;
    if (key && CATALOG && getCat(key)) {
      if ($('quickPick')) $('quickPick').value = '';
      selectCategory(key); // 후보 가격·같은 매장 합계 초기화
      pendingCalc = null;
      var cat = getCat(key), a = getAnalysis(key);
      if ((detail.name || detail.brand) && cat) {
        var m = matchCardToCandidate(detail, a);
        var selLabel = detail.name || detail.brand || detail.label || cat.name_ko;
        reversalMode = m.mode || 'before';
        writePriceInputs(reversalMode);
        presetLabel = '선택: ' + cat.name_ko + (detail.brand ? ' · ' + detail.brand : '');
        var candName = currentCandidate(a, reversalMode).name || '';
        if (m.mode === 'after') {
          setHandoffNote('선택한 항목: ' + selLabel + (m.exact ? '' : ' (브랜드 매칭)') + ' → AFTER 후보 「' + candName + '」 기준으로 전환 · 가격 직접 입력', 'match');
        } else if (m.mode === 'before') {
          setHandoffNote('선택한 항목: ' + selLabel + (m.exact ? '' : ' (브랜드 매칭 · 다른 SKU일 수 있음)') + ' → BEFORE 후보 「' + candName + '」 기준으로 전환 · 가격 직접 입력', 'match');
        } else {
          var altName = jaOnlyUsable(a) ? (' / ' + ((a.jaOnly || {}).name || '')) : '';
          setHandoffNote('선택한 항목: ' + selLabel + ' → 아래는 해당 카테고리 대표 비교(' + ((a && a.ko1 && a.ko1.name) || cat.name_ko) + altName + ', 다른 상품일 수 있음) · 가격 직접 입력', 'compare');
        }
        calc();
      }
    } else if (key) {
      pendingCalc = detail;
    }
  }
  try {
    window.addEventListener('yj:open-calc', function (ev) {
      var d = (ev && ev.detail) || {};
      if (d && (d.key || typeof d === 'string')) applyOpenCalc(d);
    });
  } catch (e0) {}

  function ensureCalculator() {
    if (calcInited) return;
    calcInited = true;
    initPriceState();
    initCalculator();
    initCategorySelect();
    initQuickPick();
    initCartUI();
    initChecklist();
    initIcsUI();
    initTour();
    if ($('quickPick') && getCat(selectedCatKey)) $('quickPick').value = getCat(selectedCatKey).name_ko;
    STATUS_UI.bind();
    STATUS_UI.onRetry(function () { location.reload(); });
    STATUS_UI.onReset(resetAllFilters);
  }

  function onFetchError(err) {
    var msg = (err && err.name === 'AbortError') ? '15초 타임아웃 — 응답이 없어 요청을 중단했습니다' : (err && err.message ? err.message : String(err));
    if (String(msg).toLowerCase().indexOf('abort') !== -1) msg = '15초 타임아웃 — 응답이 없어 요청을 중단했습니다';
    STATUS_UI.showError(msg + ' · 요청: ./data/catalog.json');
    ensureCalculator();
    calc();
  }

  function applyFxValues(fx, fallbackMsg) {
    var src = fx || (CATALOG && CATALOG.fx) || FX_BUILTIN;
    USD_KRW = Number(src.usd_to_krw) || 1334.75;
    fxBase100 = Math.round((Number(src.jpy_to_krw) || 8.2416) * 100 * 100) / 100;
    fxDate = src.date || '2026-12-24';
    if ($('fxRate')) $('fxRate').value = fxBase100;
    if ($('fxNote')) $('fxNote').textContent = (String(src.source || 'ECB').indexOf('ECB') !== -1 ? 'ECB' : String(src.source || '')) + ' · ' + fxDate;
    if ($('fxDateNote')) $('fxDateNote').textContent = fxDate;
    if ($('usdHero')) $('usdHero').textContent = fmtDec(USD_KRW, 1) + '원';
    if (fallbackMsg) STATUS_UI.setFxFallback(fallbackMsg); else STATUS_UI.clearFxFallback();
  }

  function boot() {
    STATUS_UI.setState('loading');
    var sp = null;
    try { sp = new URLSearchParams(location.search); } catch (e) { sp = null; }
    var dbg = (sp && sp.get) ? (sp.get('debug_state') || '') : '';
    DEBUG_EMPTY = dbg === 'empty';
    if (dbg === 'error') { ensureCalculator(); onFetchError(new Error('debug_state=error 미리보기')); return; }
    var ctrl = (typeof AbortController !== 'undefined') ? new AbortController() : null;
    var timer = ctrl ? setTimeout(function () { try { ctrl.abort(); } catch (e) {} }, STATUS_UI.TIMEOUT_MS) : null;
    var slow = setTimeout(function () { if (STATUS_UI.state() === 'loading') STATUS_UI.setState('loading-slow'); }, STATUS_UI.SLOW_MS);
    function getJson(url) {
      return fetch(url, { cache: 'no-cache', signal: ctrl ? ctrl.signal : undefined })
        .then(function (r) { if (!r.ok) throw new Error('HTTP ' + r.status + ' · ' + url); return r.json(); });
    }
    var fxReq = (dbg === 'fx_error')
      ? Promise.reject(new Error('debug_state=fx_error 미리보기'))
      : getJson('./data/fx.json');
    Promise.all([
      getJson('./data/catalog.json'),
      getJson('./data/insights.json').catch(function () { return null; }),
      fxReq.then(function (fx) { return { fx: fx }; }, function (e) { return { error: e }; })
    ])
      .then(function (arr) {
        if (timer) clearTimeout(timer);
        if (slow) clearTimeout(slow);
        var data = arr[0], ins = arr[1], fxRes = arr[2];
        if (!data || !data.categories) throw new Error('catalog.json 형식 오류');
        CATALOG = data;
        try { window.YJ_CATALOG = data; } catch (e0) {}
        INSIGHTS = (ins && ins.categories) ? ins : null;
        try { window.YJ_INSIGHTS = INSIGHTS; } catch (e0b) {}
        if (fxRes && fxRes.fx) {
          applyFxValues(fxRes.fx, null);
        } else {
          var srcTxt = (data.fx ? 'data/catalog.json 내장 환율' : '내장 기본값');
          applyFxValues(data.fx || FX_BUILTIN,
            '환율 파일(data/fx.json)을 불러오지 못해 ' + srcTxt + '(ECB ' + (data.fx && data.fx.date ? data.fx.date : '2026-12-24') + ', 100 JPY = ' + Math.round(((data.fx && data.fx.jpy_to_krw) || 8.2416) * 100 * 100) / 100 + '원)로 계산합니다.');
        }
        if ($('matchHero')) $('matchHero').textContent = data.meta.counts.shopping_categories + ' / ' + data.meta.counts.matched_categories;
        populateCatSelect();
        restoreFromUrl();
        ensureCalculator();
        initCatalog();
        calc();
        if (pendingCalc) applyOpenCalc(pendingCalc);
        var ed = data.meta.editions || {};
        STATUS_UI.setState('ready', '157개 카테고리 로드 완료 · ko ' + (ed.ko && ed.ko.week_start) + ' 주간 v' + (ed.ko && ed.ko.methodology_version) + ' / ja ' + (ed.ja && ed.ja.week_start) + ' 월간 v' + (ed.ja && ed.ja.methodology_version) + (INSIGHTS ? '' : ' · insights.json 없음 — 첫 HTML 값 유지'));
        if (DEBUG_EMPTY) {
          state.q = 'zzzz-no-match-debug';
          $('searchInput').value = state.q;
          renderList();
          if ($('detailsCatalog')) $('detailsCatalog').open = true;
        }
      })
      .catch(function (err) {
        if (timer) clearTimeout(timer);
        if (slow) clearTimeout(slow);
        ensureCalculator();
        onFetchError(err);
      });
  }

  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', boot);
  else boot();
})();

/* ============================================================================
 * v5 controller — 발견 / 변화·관심 / 계산기·환급 탭, 한국 브랜드 스포트라이트 필터,
 * localStorage 관심 목록(계정·서버 저장 없음), KO 4주 변동·타임라인.
 * - 모든 localStorage 접근은 try/catch: 저장소 차단·손상 JSON에도 화면은 계속 동작.
 * - 같은 회차 재방문(lastSeenKoWeek === 현재 KO 회차)이면 신규 배지 0.
 * - 4주 관측: null(미관측)을 11위/0점으로 치환하지 않음. 순위 차는 양쪽 회차 모두 있을 때만.
 * ========================================================================== */
(function () {
  'use strict';
  var WATCH_KEY = 'yj_watch_v5';
  var SEEN_KEY = 'yj_seen_ko_week_v5';
  var TABS = ['discover', 'changes', 'calc'];
  var SPOT_FILTERS = ['all', 'unobserved', 'top1'];
  var GENRANK = 'https://www.genrank.com';

  var KR = null, HIST = null;
  var MOVES = [];
  var WEEKS = [];
  var koWeek = null, koVer = null, koWeekCode = null;
  var BRAND_KO = {};
  var spotFilter = 'all';
  var chgFilter = 'all';
  var chgShown = 24;
  var storageOk = true;
  var watchCache = null;
  var lastSeenBefore = null;
  var tlKey = null;
  var exampleBest = null;

  function $(id) { return document.getElementById(id); }
  function esc(s) {
    return String(s == null ? '' : s).replace(/[&<>"']/g, function (c) {
      return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c];
    });
  }
  function lsGet(k) {
    try { return window.localStorage.getItem(k); } catch (e) { storageOk = false; return null; }
  }
  function lsSet(k, v) {
    try { window.localStorage.setItem(k, v); return true; } catch (e) { storageOk = false; return false; }
  }
  function readWatch() {
    var raw = lsGet(WATCH_KEY);
    var arr = [];
    if (raw) {
      try { arr = JSON.parse(raw); } catch (e) { arr = []; lsSet(WATCH_KEY, '[]'); }
    } else if (watchCache) {
      arr = watchCache.slice();
    }
    if (!Array.isArray(arr)) arr = [];
    arr = arr.filter(function (x) { return x && typeof x.id === 'string' && x.id && x.kind; });
    watchCache = arr.slice();
    return arr;
  }
  function writeWatch(list) {
    watchCache = list.slice();
    return lsSet(WATCH_KEY, JSON.stringify(list));
  }
  function findWatchIdx(list, id) {
    for (var i = 0; i < list.length; i++) if (list[i].id === id) return i;
    return -1;
  }

  /* ---------------- URL / tabs ---------------- */
  function queryParams() {
    try { return new URLSearchParams(location.search || ''); } catch (e) { return null; }
  }
  function tabFromUrl() {
    var h = String(location.hash || '').replace(/^#/, '');
    var p = queryParams();
    var qtab = p && p.get ? p.get('tab') : null;
    if (TABS.indexOf(h) !== -1) return h;
    if (h === 'receiptCard' || h === 'stampBox' || h === 'cartSection' || h === 'icsBox' || h === 'shareFold' || h === 'detailsResearch' || h === 'detailsData' || h === 'detailsInsights' || h === 'detailsCatalog' || h === 'detailsDirectory' || h === 'quickPick' || h === 'revisitBar') return 'calc';
    if (qtab && TABS.indexOf(qtab) !== -1) return qtab;
    return 'discover';
  }
  function spotFromUrl() {
    var p = queryParams();
    var s = p && p.get ? p.get('spot') : null;
    return SPOT_FILTERS.indexOf(s) === -1 ? 'all' : s;
  }
  function setUrl(opts) {
    opts = opts || {};
    try {
      var p = new URLSearchParams(location.search || '');
      if (opts.spot !== undefined) {
        if (opts.spot === 'all') p.delete('spot'); else p.set('spot', opts.spot);
      }
      var q = p.toString();
      var h = opts.hash !== undefined ? (opts.hash ? '#' + opts.hash : '') : (location.hash || '');
      var target = location.pathname + (q ? '?' + q : '') + h;
      if (opts.push) history.pushState({ yj: 1 }, '', target);
      else history.replaceState({ yj: 1 }, '', target);
    } catch (e) { /* history unavailable */ }
  }
  function showTab(name, opts) {
    opts = opts || {};
    if (TABS.indexOf(name) === -1) name = 'discover';
    for (var i = 0; i < TABS.length; i++) {
      var t = TABS[i], on = t === name;
      var btn = $('tab-' + t), panel = $('panel-' + t);
      if (btn) { btn.setAttribute('aria-selected', on ? 'true' : 'false'); btn.tabIndex = on ? 0 : -1; }
      if (panel) panel.hidden = !on;
    }
    if (opts.push || opts.replace) {
      setUrl({ hash: name === 'discover' ? '' : name, push: !!opts.push });
    }
    if (name === 'changes') renderChgList();
    if (opts.scroll) {
      try { window.scrollTo({ top: 0, behavior: 'auto' }); } catch (e2) { window.scrollTo(0, 0); }
    }
  }
  function syncFromUrl() {
    showTab(tabFromUrl());
    applySpotFilter(spotFromUrl(), { url: false });
  }

  /* ---------------- spotlight filters ---------------- */
  function applySpotFilter(name, opts) {
    opts = opts || {};
    if (SPOT_FILTERS.indexOf(name) === -1) name = 'all';
    spotFilter = name;
    var cards = document.querySelectorAll('#spotGrid .spot-card');
    var shown = 0;
    for (var i = 0; i < cards.length; i++) {
      var c = cards[i];
      var ok = name === 'all'
        || (name === 'unobserved' && c.getAttribute('data-unobserved') === '1')
        || (name === 'top1' && c.getAttribute('data-top1') === '1');
      c.hidden = !ok;
      if (ok) shown++;
    }
    var btns = document.querySelectorAll('[data-spot-filter]');
    for (var j = 0; j < btns.length; j++) {
      var on = btns[j].getAttribute('data-spot-filter') === name;
      btns[j].classList.toggle('is-active', on);
      btns[j].setAttribute('aria-pressed', on ? 'true' : 'false');
    }
    var cnt = $('spotCount'); if (cnt) cnt.textContent = shown + '행 표시';
    var empty = $('spotEmpty'); if (empty) empty.hidden = shown !== 0;
    if (opts.url !== false) setUrl({ spot: name });
  }

  /* ---------------- watchlist ---------------- */
  function brandKoOf(brand) { return BRAND_KO[brand] || ''; }
  function nameMatchesBrand(name, w) {
    var n = String(name || '').toLowerCase();
    var cands = [w.brand, w.brandKo || brandKoOf(w.brand)];
    for (var i = 0; i < cands.length; i++) {
      var t = String(cands[i] || '').toLowerCase().trim();
      if (t && n.indexOf(t) !== -1) return true;
    }
    return false;
  }
  function hasChange(w) {
    var i;
    if (w.kind === 'cat') {
      for (i = 0; i < MOVES.length; i++) if (MOVES[i].key === w.key) return true;
      return false;
    }
    if (w.kind === 'brand') {
      for (i = 0; i < MOVES.length; i++) if (MOVES[i].key === w.key && nameMatchesBrand(MOVES[i].name, w)) return true;
      return false;
    }
    if (w.kind === 'entity') {
      for (i = 0; i < MOVES.length; i++) if (MOVES[i].key === w.key && MOVES[i].name === w.name) return true;
      return false;
    }
    return false;
  }
  function watchMatchMove(wl, m) {
    for (var i = 0; i < wl.length; i++) {
      var w = wl[i];
      if (w.kind === 'cat' && w.key === m.key) return true;
      if (w.kind === 'brand' && w.key === m.key && nameMatchesBrand(m.name, w)) return true;
      if (w.kind === 'entity' && w.key === m.key && w.name === m.name) return true;
    }
    return false;
  }
  function refreshWatchUI() {
    var list = readWatch();
    var ids = {};
    for (var i = 0; i < list.length; i++) ids[list[i].id] = 1;
    var btns = document.querySelectorAll('.watch-btn');
    for (var b = 0; b < btns.length; b++) {
      var btn = btns[b];
      var id = btn.getAttribute('data-watch-id');
      if (!id) continue;
      var on = !!ids[id];
      btn.setAttribute('aria-pressed', on ? 'true' : 'false');
      var base = btn.getAttribute('data-label-base') || btn.textContent.replace(/^[★☆]\s*/, '');
      btn.setAttribute('data-label-base', base);
      btn.textContent = (on ? '★ ' : '☆ ') + base;
    }
    var catSet = {};
    var changeCount = 0;
    for (var k = 0; k < list.length; k++) {
      if (list[k].key) catSet[list[k].key] = 1;
      if (hasChange(list[k])) changeCount++;
    }
    var totalCats = (HIST && HIST.meta && HIST.meta.categories) || 157;
    var newBadge = (koWeek && lastSeenBefore === koWeek) ? 0 : changeCount;
    var ws = $('watchSummary');
    if (ws) {
      ws.textContent = '관심 항목 ' + list.length + '건 · 추적 카테고리 ' + Object.keys(catSet).length + ' / ' + totalCats + '개 카테고리 · '
        + '이번 회차 변동 ' + changeCount + '건 · 신규 배지 ' + newBadge + '건'
        + (storageOk ? '' : ' · 저장소 사용 불가로 이번 방문에만 유지');
    }
    var badge = $('tabWatchBadge');
    if (badge) {
      if (newBadge > 0) { badge.textContent = String(newBadge); badge.hidden = false; }
      else { badge.hidden = true; badge.textContent = '0'; }
    }
    window.YJ_V5_STATE = {
      watchCount: list.length, watchedCategories: Object.keys(catSet).length, totalCategories: totalCats,
      roundChanges: changeCount, newBadge: newBadge, lastSeenBefore: lastSeenBefore, koWeek: koWeek, storageOk: storageOk
    };
  }
  function toggleWatch(item) {
    var list = readWatch();
    var i = findWatchIdx(list, item.id);
    if (i >= 0) list.splice(i, 1); else list.push(item);
    writeWatch(list);
    refreshWatchUI();
    if (chgFilter === 'watch') renderChgList();
  }
  function watchItemFromBtn(btn) {
    var kind = btn.getAttribute('data-watch-kind');
    var id = btn.getAttribute('data-watch-id');
    var key = btn.getAttribute('data-watch-key');
    if (kind === 'brand') {
      var brand = btn.getAttribute('data-watch-brand');
      return { id: id, kind: 'brand', key: key, brand: brand, brandKo: brandKoOf(brand), label: btn.getAttribute('data-watch-label') || brand };
    }
    if (kind === 'cat') {
      return { id: id || ('cat|' + key), kind: 'cat', key: key, label: btn.getAttribute('data-watch-label') || key };
    }
    return { id: id, kind: 'entity', key: key, name: btn.getAttribute('data-watch-name'), label: btn.getAttribute('data-watch-label') || btn.getAttribute('data-watch-name') };
  }

  /* ---------------- KO 4-week movements ---------------- */
  function buildMovements(hist) {
    var out = [];
    var cats = (hist && hist.categories) || {};
    var weeks = (hist && hist.meta && hist.meta.weeks) || [];
    var nW = weeks.length;
    Object.keys(cats).forEach(function (k) {
      var c = cats[k];
      (c.e || []).forEach(function (e) {
        var r = e.r || [];
        if (nW < 2) return;
        var pr = r[nW - 2], nr = r[nW - 1];
        var obs = 0;
        for (var i = 0; i < r.length; i++) if (r[i] != null && r[i] <= 10) obs++;
        var type = null;
        if (nr != null && nr <= 10 && (pr == null || pr > 10)) type = 'new';
        else if (pr != null && pr <= 10 && (nr == null || nr > 10)) type = 'exit';
        else if (pr != null && nr != null && pr <= 10 && nr <= 10 && nr < pr) type = 'up';
        else if (pr != null && nr != null && pr <= 10 && nr <= 10 && nr > pr) type = 'down';
        if (!type) return;
        // 순위 차이는 양쪽 회차 모두 관측됐을 때만 계산한다 (미관측을 0·11위로 치환하지 않음)
        var delta = (pr != null && nr != null) ? (pr - nr) : null;
        out.push({
          key: k, category: c.name_ko || k, name: e.n, slug: e.s,
          r: r, sc: e.sc || [], prev: pr, now: nr, obs: obs, type: type, delta: delta
        });
      });
    });
    var typeOrder = { 'new': 0, 'exit': 1, 'up': 2, 'down': 3 };
    out.sort(function (a, b) {
      if (typeOrder[a.type] !== typeOrder[b.type]) return typeOrder[a.type] - typeOrder[b.type];
      if (a.type === 'new') return ((b.delta == null ? -1 : b.delta) - (a.delta == null ? -1 : a.delta)) || (a.now - b.now) || a.key.localeCompare(b.key) || String(a.name).localeCompare(String(b.name));
      if (a.type === 'exit') return (a.prev - b.prev) || a.key.localeCompare(b.key) || String(a.name).localeCompare(String(b.name));
      if (a.type === 'up') return (b.delta - a.delta) || (a.now - b.now) || a.key.localeCompare(b.key);
      return (a.delta - b.delta) || (a.now - b.now) || a.key.localeCompare(b.key);
    });
    return out;
  }
  function fmtRank(v) { return v == null ? '미관측' : (v <= 10 ? '#' + v : 'TOP10 밖 ' + v + '위'); }
  function entityUrl(slug) {
    return slug ? (GENRANK + '/ko-kr/e/' + encodeURIComponent(slug)) : null;
  }
  function weekUrl(code, key) { return GENRANK + '/ko-kr/w/' + code + '/c/' + key; }
  function moveRowHtml(m, watchedIds) {
    var typeLabel = { 'new': '신규 진입', 'exit': 'TOP10 이탈', 'up': '순위 상승', 'down': '순위 하락' }[m.type];
    var tagCls = { 'new': 'tag-new', 'exit': 'tag-exit', 'up': 'tag-up', 'down': 'tag-down' }[m.type];
    var d = m.delta;
    var deltaTxt = (d != null && d !== 0) ? (d > 0 ? ' <b class="delta up">▲' + d + '</b>' : ' <b class="delta down">▼' + (-d) + '</b>') : '';
    var moveTxt = fmtRank(m.prev) + ' → ' + fmtRank(m.now) + deltaTxt;
    var scoreTxt = (m.sc && m.sc[m.sc.length - 1] != null) ? ('점수 ' + Number(m.sc[m.sc.length - 1]).toFixed(1)) : '';
    var cells = WEEKS.map(function (w, i) {
      var v = m.r[i]; var cls = 'w-none', txt = '미관측';
      if (v != null && v <= 10) { cls = 'w-in'; txt = '#' + v; }
      else if (v != null) { cls = 'w-out'; txt = '밖 ' + v + '위'; }
      return '<span class="w-cell" title="' + esc(String(w.week_start) + ' v' + w.methodology_version) + '">' + esc(String(w.week_start).slice(5)) + ' <span class="' + cls + '">' + esc(txt) + '</span></span>';
    }).join('');
    var wid = 'ent|' + m.key + '|' + m.name;
    var watched = watchedIds && watchedIds[wid];
    var eu = entityUrl(m.slug);
    var links = [
      '<a class="deep-link" href="' + esc(weekUrl(koWeekCode, m.key)) + '" target="_blank" rel="noopener noreferrer">KO w/' + esc(koWeekCode) + ' 원본 ↗</a>'
    ];
    if (eu) links.push('<a class="deep-link" href="' + esc(eu) + '" target="_blank" rel="noopener noreferrer">GenRank 항목 페이지 ↗</a>');
    links.push('<a class="deep-link" href="c/' + esc(m.key) + '.html">카테고리 시트 →</a>');
    return '<article class="chg-row' + (watched ? ' is-watched' : '') + '" data-type="' + esc(m.type) + '" data-key="' + esc(m.key) + '">'
      + '<div class="cr-top"><span class="cr-tag ' + tagCls + '">' + esc(typeLabel) + '</span>'
      + '<span class="cr-cat">' + esc(m.category) + '</span>'
      + '<span class="cr-obs" title="4회 중 TOP10 안에 든 회차 수 (TOP10 밖 관측은 따로 셈)">4회 중 TOP10 ' + m.obs + '회</span></div>'
      + '<div class="cr-main"><strong class="cr-name">' + esc(m.name) + '</strong>'
      + '<span class="cr-move">' + moveTxt.replace(/<b/g, '<b').replace(/class="delta/g, 'class="delta') + '</span>'
      + '<span class="cr-score">' + esc(scoreTxt) + '</span></div>'
      + '<div class="cr-weeks">' + cells + '</div>'
      + '<div class="cr-actions">'
      + '<button type="button" class="watch-btn" data-watch-id="' + esc(wid) + '" data-watch-kind="entity" data-watch-key="' + esc(m.key) + '" data-watch-name="' + esc(m.name) + '" data-watch-label="' + esc(m.name) + '" aria-pressed="' + (watched ? 'true' : 'false') + '">' + (watched ? '★ ' : '☆ ') + '관심</button>'
      + '<a class="calc-link" href="#calc" data-calc-key="' + esc(m.key) + '" data-calc-label="' + esc(m.category) + '" data-calc-name="' + esc(m.name) + '">카테고리 비교 계산기 →</a>'
      + links.join('')
      + '</div></article>';
  }
  function filteredMoves() {
    if (chgFilter === 'new') return MOVES.filter(function (m) { return m.type === 'new'; });
    if (chgFilter === 'exit') return MOVES.filter(function (m) { return m.type === 'exit'; });
    if (chgFilter === 'move') return MOVES.filter(function (m) { return m.type === 'up' || m.type === 'down'; });
    if (chgFilter === 'watch') {
      var wl = readWatch();
      return MOVES.filter(function (m) { return watchMatchMove(wl, m); });
    }
    return MOVES;
  }
  function renderChgList() {
    var listEl = $('chgList'), cntEl = $('chgCount'), moreBtn = $('chgMore');
    if (!listEl) return;
    if (!HIST) { listEl.innerHTML = '<p class="block-note">변화 데이터를 불러오지 못했습니다. 발견 탭의 정적 예시는 계속 볼 수 있습니다.</p>'; return; }
    var list = filteredMoves();
    var wl = readWatch(); var ids = {};
    for (var i = 0; i < wl.length; i++) ids[wl[i].id] = 1;
    var shown = Math.min(chgShown, list.length);
    if (!list.length) {
      listEl.innerHTML = (chgFilter === 'watch')
        ? '<p class="block-note">아직 관심 항목이 없거나, 관심 항목 중 이번 회차 변동이 없습니다. 위 예시 변동을 보거나 발견 탭에서 한국 브랜드를 ☆ 관심으로 추가해 보세요.</p>'
        : '<p class="block-note">조건에 맞는 변동이 없습니다.</p>';
    } else {
      var html = [];
      for (var j = 0; j < shown; j++) html.push(moveRowHtml(list[j], ids));
      listEl.innerHTML = html.join('');
    }
    if (cntEl) cntEl.textContent = '표시 ' + shown + ' / ' + list.length + '건 · 전체 변동 ' + MOVES.length + '건 (신규 ' + MOVES.filter(function (m) { return m.type === 'new'; }).length + ' · 이탈 ' + MOVES.filter(function (m) { return m.type === 'exit'; }).length + ' · 순위변동 ' + MOVES.filter(function (m) { return m.type === 'up' || m.type === 'down'; }).length + ')';
    if (moreBtn) moreBtn.hidden = !(list.length > shown);
    refreshWatchUI();
  }
  function buildExampleHtml() {
    if (!exampleBest || !WEEKS.length) return '';
    var ex = exampleBest;
    var last = ex.r[ex.r.length - 1];
    var sc = ex.sc[ex.sc.length - 1];
    var prevTxt = ex.prev != null ? (ex.prev + '위') : '미관측';
    var deltaTxt = (ex.delta != null && ex.delta > 0) ? ' <b class="delta up">▲' + ex.delta + '</b>' : '';
    var w = WEEKS[WEEKS.length - 1];
    var list = readWatch();
    var label = list.length ? '이번 회차 예시 변동' : '첫 방문 예시 변동';
    return '<span class="ex-k">' + label + '</span> <strong>' + esc(ex.name) + '</strong> · ' + esc(ex.category)
      + ' — ' + esc(String(WEEKS[WEEKS.length - 2].week_start)) + ' v' + esc(WEEKS[WEEKS.length - 2].methodology_version) + ' ' + esc(prevTxt)
      + ' → ' + esc(String(w.week_start)) + ' v' + esc(w.methodology_version) + ' <strong>#' + esc(last) + '</strong>' + deltaTxt
      + ' · 점수 ' + esc(sc != null ? Number(sc).toFixed(1) : '') + ' · 4회 중 TOP10 ' + ex.obs + '회 '
      + '<a class="src-chip" href="' + esc(weekUrl(w.week_code, ex.key)) + '" target="_blank" rel="noopener noreferrer">KO w/' + esc(w.week_code) + ' 원본 ↗</a> '
      + '<a class="src-chip" href="c/' + esc(ex.key) + '.html">카테고리 시트 →</a>';
  }

  /* ---------------- 4-week timeline ---------------- */
  function sparkSvg(ranks) {
    var W = 108, H = 26, pad = 4, n = Math.max(1, ranks.length);
    var pts = [];
    for (var i = 0; i < ranks.length; i++) {
      var v = ranks[i];
      var x = n > 1 ? pad + (W - 2 * pad) * (i / (n - 1)) : W / 2;
      if (v == null) pts.push([x, null, 'none']);
      else if (v <= 10) pts.push([x, pad + (H - 2 * pad) * ((v - 1) / 9), 'in']);
      else pts.push([x, H - 4, 'out']);
    }
    var segs = [], cur = [];
    for (var p = 0; p < pts.length; p++) {
      if (pts[p][2] === 'in') cur.push(pts[p][0].toFixed(1) + ',' + pts[p][1].toFixed(1));
      else { if (cur.length >= 2) segs.push(cur); cur = []; }
    }
    if (cur.length >= 2) segs.push(cur);
    var s = [];
    for (var q = 0; q < segs.length; q++) s.push('<polyline points="' + segs[q].join(' ') + '" fill="none" stroke="#0E6944" stroke-width="1.6"/>');
    for (var r = 0; r < pts.length; r++) {
      var k = pts[r][2], cx = pts[r][0].toFixed(1);
      if (k === 'in') s.push('<circle cx="' + cx + '" cy="' + pts[r][1].toFixed(1) + '" r="2.4" fill="#0E6944"/>');
      else if (k === 'out') s.push('<circle cx="' + cx + '" cy="' + (H - 4) + '" r="2.1" fill="#FFFDF7" stroke="#B42329" stroke-width="1.2"/>');
      else s.push('<circle cx="' + cx + '" cy="' + (H - 4) + '" r="1.1" fill="#9A9384"/>');
    }
    var title = ranks.map(function (v) { return v == null ? '미관측' : (v > 10 ? 'TOP10 밖 ' + v + '위' : '#' + v); }).join(' · ');
    return '<svg class="spark" viewBox="0 0 ' + W + ' ' + H + '" width="' + W + '" height="' + H + '" role="img" aria-label="4회 순위: ' + esc(title) + '"><title>' + esc(title) + '</title>' + s.join('') + '</svg>';
  }
  function weekCellsJs(r, e) {
    var out = '';
    for (var i = 0; i < WEEKS.length; i++) {
      var v = r[i]; var cls = 'rk-none', txt = '미관측';
      if (v != null && v <= 10) { cls = 'rk-in'; txt = '#' + v; }
      else if (v != null) { cls = 'rk-out'; txt = '밖 ' + v + '위'; }
      var sc = (e.sc || [])[i];
      out += '<td class="' + cls + '"><span' + '>' + esc(txt) + '</span><small>' + esc(sc != null ? Number(sc).toFixed(1) : '') + '</small></td>';
    }
    return out;
  }
  function renderTimeline(key) {
    key = key || tlKey;
    var body = $('timelineBody');
    if (!body || !HIST) return;
    var cats = HIST.categories || {};
    var c = cats[key];
    if (!c) { body.innerHTML = '<p class="block-note">이 카테고리의 4주 히스토리가 없습니다.</p>'; return; }
    tlKey = key;
    var sel = $('chgCatSelect'); if (sel && sel.value !== key) sel.value = key;
    var wks = WEEKS.map(function (w) {
      return '<a class="wk-chip" href="' + esc(weekUrl(w.week_code, key)) + '" target="_blank" rel="noopener noreferrer">' + esc(String(w.week_start).slice(5)) + ' v' + esc(w.methodology_version) + ' · w/' + esc(w.week_code) + ' ↗</a>';
    }).join('');
    var rows = '';
    var list = (c.e || []).slice(0, 12);
    for (var i = 0; i < list.length; i++) {
      var e = list[i], r = e.r || [];
      var obs = 0; for (var j = 0; j < r.length; j++) if (r[j] != null && r[j] <= 10) obs++;
      var eu = entityUrl(e.s);
      var nm = eu ? '<a href="' + esc(eu) + '" target="_blank" rel="noopener noreferrer">' + esc(e.n) + '</a>' : esc(e.n);
      rows += '<tr><td class="tl-name">' + nm + '</td>' + weekCellsJs(r, e)
        + '<td class="tl-obs" title="4회 중 TOP10 안에 든 회차 수"><strong>4회 중 TOP10 ' + obs + '회</strong></td><td class="tl-spark">' + sparkSvg(r) + '</td></tr>';
    }
    var head = WEEKS.map(function (w) { return '<th>' + esc(String(w.week_start).slice(5)) + '<small>v' + esc(w.methodology_version) + '</small></th>'; }).join('');
    body.innerHTML = '<div class="tl-head"><strong>' + esc(c.name_ko || key) + '</strong> <span class="tl-links">' + wks + '</span></div>'
      + '<div class="tl-scroll"><table class="tl-table"><thead><tr><th>항목</th>' + head + '<th>관측</th><th>4주 흐름</th></tr></thead><tbody>' + rows + '</tbody></table></div>'
      + '<p class="tl-note">· <span class="rk-in">#N</span> = 해당 회차 TOP10 안 순위 · <span class="rk-out">밖 N위</span> = TOP10 밖 실제 순위 · <span class="rk-none">미관측</span> = 그 회차 데이터에 없음(순위 0·11위로 치환하지 않음) · 점수는 같은 카테고리 안에서만 비교. 도트가 없는 주는 그 회차에 관측되지 않았다는 뜻입니다.</p>';
    var catBtn = $('watchCatBtn');
    if (catBtn) {
      catBtn.setAttribute('data-watch-id', 'cat|' + key);
      catBtn.setAttribute('data-watch-key', key);
      catBtn.setAttribute('data-watch-label', c.name_ko || key);
      catBtn.setAttribute('data-label-base', '이 카테고리 관심');
    }
    var tlCalc = $('tlCalcLink'); if (tlCalc) tlCalc.setAttribute('data-calc-key', key);
    refreshWatchUI();
  }
  function populateTimelineSelect() {
    var sel = $('chgCatSelect');
    if (!sel || !HIST) return;
    var cats = HIST.categories || {};
    var keys = Object.keys(cats).sort(function (a, b) { return String(cats[a].name_ko || a).localeCompare(String(cats[b].name_ko || b), 'ko'); });
    var html = [];
    for (var i = 0; i < keys.length; i++) html.push('<option value="' + esc(keys[i]) + '">' + esc(cats[keys[i]].name_ko || keys[i]) + '</option>');
    sel.innerHTML = html.join('');
    tlKey = (exampleBest && exampleBest.key && cats[exampleBest.key]) ? exampleBest.key : keys[0];
    sel.value = tlKey;
  }

  /* ---------------- events ---------------- */
  function bindEvents() {
    var tabbar = $('tabbar');
    if (tabbar) {
      tabbar.addEventListener('click', function (ev) {
        var b = ev.target && ev.target.closest ? ev.target.closest('[data-tab]') : null;
        if (!b) return;
        showTab(b.getAttribute('data-tab'), { push: tabFromUrl() !== b.getAttribute('data-tab'), scroll: true });
      });
      tabbar.addEventListener('keydown', function (ev) {
        if (ev.key !== 'ArrowRight' && ev.key !== 'ArrowLeft') return;
        var cur = tabFromUrl();
        var idx = TABS.indexOf(cur);
        var next = TABS[(idx + (ev.key === 'ArrowRight' ? 1 : TABS.length - 1)) % TABS.length];
        showTab(next, { push: false });
        var btn = $('tab-' + next); if (btn) btn.focus();
      });
    }
    document.addEventListener('click', function (ev) {
      var t = ev.target;
      if (!t || !t.closest) return;
      var sf = t.closest('[data-spot-filter]');
      if (sf) { applySpotFilter(sf.getAttribute('data-spot-filter'), { url: true }); return; }
      if (t.closest('#spotReset')) { applySpotFilter('all', { url: true }); return; }
      var wb = t.closest('.watch-btn');
      if (wb) { toggleWatch(watchItemFromBtn(wb)); return; }
      var cf = t.closest('[data-chgf]');
      if (cf) {
        chgFilter = cf.getAttribute('data-chgf'); chgShown = 24;
        var all = document.querySelectorAll('[data-chgf]');
        for (var i = 0; i < all.length; i++) {
          var on = all[i] === cf;
          all[i].classList.toggle('is-active', on);
          all[i].setAttribute('aria-pressed', on ? 'true' : 'false');
        }
        renderChgList();
        return;
      }
      if (t.closest('#chgMore')) { chgShown += 24; renderChgList(); return; }
      if (t.closest('#goChanges')) { showTab('changes', { push: true, scroll: true }); return; }
      var cl = t.closest('[data-calc-key]');
      if (cl) {
        ev.preventDefault();
        var key = cl.getAttribute('data-calc-key');
        showTab('calc', { push: true, scroll: true });
        try {
          window.dispatchEvent(new CustomEvent('yj:open-calc', { detail: {
            key: key,
            label: cl.getAttribute('data-calc-label') || '',
            brand: cl.getAttribute('data-calc-brand') || '',
            brandKo: cl.getAttribute('data-calc-brand-ko') || '',
            name: cl.getAttribute('data-calc-name') || '',
            mode: cl.getAttribute('data-calc-mode') || '',
            exact: cl.getAttribute('data-calc-exact') === '1'
          } }));
        } catch (e1) {}
        setTimeout(function () {
          var rc = $('receiptCard');
          if (rc && rc.scrollIntoView) { try { rc.scrollIntoView({ behavior: 'smooth', block: 'start' }); } catch (e2) { rc.scrollIntoView(); } }
        }, 60);
        return;
      }
    });
    var sel = $('chgCatSelect');
    if (sel) sel.addEventListener('change', function () { renderTimeline(sel.value); });
    window.addEventListener('popstate', syncFromUrl);
    window.addEventListener('hashchange', function () {
      if (/^#(discover|changes|calc)$/.test(location.hash || '')) showTab(tabFromUrl());
    });
  }

  function initV5() {
    bindEvents();
    showTab(tabFromUrl());
    applySpotFilter(spotFromUrl(), { url: false });
    var get = function (url) {
      return fetch(url, { cache: 'no-cache' }).then(function (r) { return r.ok ? r.json() : null; }).catch(function () { return null; });
    };
    Promise.all([get('./data/kr_brands_ja.json'), get('./data/ko_history.json')]).then(function (arr) {
      KR = arr[0]; HIST = arr[1];
      if (KR && KR.rows) {
        for (var i = 0; i < KR.rows.length; i++) {
          if (KR.rows[i].brand && KR.rows[i].brand_ko) BRAND_KO[KR.rows[i].brand] = KR.rows[i].brand_ko;
        }
      }
      if (HIST && HIST.meta && HIST.meta.weeks) {
        WEEKS = HIST.meta.weeks || [];
        var sum = HIST.meta.summary || {};
        koWeek = sum.now_week || (WEEKS[WEEKS.length - 1] || {}).week_start || null;
        koVer = sum.now_version || (WEEKS[WEEKS.length - 1] || {}).methodology_version || null;
        koWeekCode = sum.now_week_code || (WEEKS[WEEKS.length - 1] || {}).week_code || null;
        MOVES = buildMovements(HIST);
        exampleBest = null;
        for (var m = 0; m < MOVES.length; m++) {
          var mv = MOVES[m];
          if (mv.type !== 'new' || mv.delta == null) continue;
          // v5.1: 4회 중 TOP10 관측 2회 이상인 변동만 예시로 쓴다(1회 급등은 'TOP10 1회'로 낡아 보임).
          if (mv.obs < 2) continue;
          if (!exampleBest || mv.delta > (exampleBest.delta == null ? -1 : exampleBest.delta)) exampleBest = mv;
        }
        lastSeenBefore = lsGet(SEEN_KEY);
        populateTimelineSelect();
        if (tlKey) renderTimeline(tlKey);
        var exEl = $('exampleChange');
        if (exEl && exampleBest) exEl.innerHTML = buildExampleHtml();
        renderChgList();
        refreshWatchUI();
        if (koWeek && lastSeenBefore !== koWeek) lsSet(SEEN_KEY, koWeek);
      } else {
        var exEl2 = $('exampleChange'); if (exEl2) exEl2.textContent = '변화 데이터를 불러오지 못했습니다. 발견 탭의 정적 예시는 계속 볼 수 있습니다.';
        var listEl = $('chgList'); if (listEl) listEl.innerHTML = '<p class="block-note">변화 데이터(ko_history.json)를 불러오지 못했습니다.</p>';
      }
    });
  }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', initV5);
  else initV5();
  try {
    window.YJ_V5 = {
      showTab: showTab, applySpotFilter: applySpotFilter, refreshWatchUI: refreshWatchUI,
      readWatch: readWatch, toggleWatch: toggleWatch, getMoves: function () { return MOVES; },
      getState: function () { return window.YJ_V5_STATE || null; }
    };
  } catch (e) {}
})();
