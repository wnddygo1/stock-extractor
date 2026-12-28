/* 수급 종목 추출기 — 순수 JavaScript (빌드 없음)
   데이터: ./data/latest.json, ./data/index.json, ./data/history/{날짜}.json */
(function () {
  'use strict';

  var $ = function (id) { return document.getElementById(id); };
  var numFmt = new Intl.NumberFormat('ko-KR');

  var state = {
    index: null,      // data/index.json
    payload: null,    // 현재 보고 있는 날짜의 결과 JSON
    filter: 'all',
    view: 'cards',    // 'cards' = 종목 카드 | 'tables' = 📊 조건별 표
    requestSeq: 0
  };

  // 필터 칩 정의
  var FILTERS = [
    { id: 'all', label: '전체', test: function () { return true; } },
    { id: 'early', label: '🎯 초입 수급', test: function (s) { return !!s.early_entry; } },
    { id: 'top', label: '🔥 최우선', test: function (s) { return !!s.isTop; } },
    { id: 'f5', label: '외인 5일↑', test: function (s) { return has(s.grades, 'F_5D'); } },
    { id: 'o5', label: '기관 5일↑', test: function (s) { return has(s.grades, 'O_5D'); } },
    { id: 'cloud', label: '구름대 위', test: function (s) { return !!(s.cloud && s.cloud.status === 'ABOVE'); } },
    { id: 'high15', label: '+15% 급등', test: function (s) { return !!s.high15; } }
  ];

  var WEEKDAYS = ['일', '월', '화', '수', '목', '금', '토'];

  function has(arr, v) { return Array.isArray(arr) && arr.indexOf(v) !== -1; }
  function fmtInt(n) { return numFmt.format(Math.round(Number(n) || 0)); }
  function fmtSignedInt(n) {
    var v = Math.round(Number(n) || 0);
    return (v > 0 ? '+' : '') + numFmt.format(v);
  }
  function fmtSignedEok(n) {
    var v = Math.round(Number(n) || 0);
    return (v > 0 ? '+' : '') + numFmt.format(v) + '억';
  }
  function fmtSignedPct(n, digits) {
    if (n === null || n === undefined) return '–';
    var v = Number(n);
    if (!isFinite(v)) return '–';
    return (v > 0 ? '+' : '') + v.toFixed(digits === undefined ? 1 : digits) + '%';
  }
  function fmtEokSmart(n) {
    var v = Number(n) || 0;
    if (Math.abs(v) >= 100) return fmtInt(v) + '억';
    return (Math.round(v * 10) / 10).toLocaleString('ko-KR') + '억';
  }
  function pad2(n) { return (n < 10 ? '0' : '') + n; }

  function parseDateParts(dateStr) {
    // 'YYYY-MM-DD' → {y, m, d, wd}
    var p = String(dateStr || '').split('-');
    if (p.length !== 3) return null;
    var dt = new Date(Number(p[0]), Number(p[1]) - 1, Number(p[2]));
    return { y: p[0], m: p[1], d: p[2], wd: WEEKDAYS[dt.getDay()] };
  }
  function fmtDateDot(dateStr, withWeekday) {
    var p = parseDateParts(dateStr);
    if (!p) return dateStr || '';
    return p.y + '.' + p.m + '.' + p.d + (withWeekday ? ' (' + p.wd + ')' : '');
  }
  function fmtDateTime(iso) {
    if (!iso) return '';
    var m = String(iso).match(/^(\d{4})-(\d{2})-(\d{2})T(\d{2}):(\d{2})/);
    if (!m) return iso;
    return m[1] + '.' + m[2] + '.' + m[3] + ' ' + m[4] + ':' + m[5];
  }
  function fmtNewsTime(iso) {
    if (!iso) return '';
    var m = String(iso).match(/^\d{4}-(\d{2})-(\d{2})T(\d{2}):(\d{2})/);
    if (!m) return '';
    return Number(m[1]) + '.' + Number(m[2]) + ' ' + m[3] + ':' + m[4];
  }
  function mdShort(dateStr) {
    var p = String(dateStr || '').split('-');
    return p.length === 3 ? Number(p[1]) + '.' + Number(p[2]) : dateStr;
  }

  function el(tag, cls, text) {
    var node = document.createElement(tag);
    if (cls) node.className = cls;
    if (text !== undefined && text !== null) node.textContent = text;
    return node;
  }

  function fetchJSON(url) {
    return fetch(url, { cache: 'no-store' }).then(function (res) {
      if (!res.ok) throw new Error('HTTP ' + res.status + ' ' + url);
      return res.json();
    });
  }

  // ---------- 배너 ----------
  function showBanner(msg, type, retryFn) {
    var b = $('banner');
    b.className = 'banner ' + (type === 'error' ? 'error' : 'info');
    b.textContent = msg;
    if (typeof retryFn === 'function') {
      var btn = el('button', 'banner-btn', '다시 불러오기');
      btn.type = 'button';
      btn.addEventListener('click', retryFn);
      b.appendChild(document.createTextNode(' '));
      b.appendChild(btn);
    }
    b.hidden = false;
  }
  function hideBanner() {
    var b = $('banner');
    b.hidden = true;
    b.textContent = '';
  }

  // ---------- 테마 ----------
  function currentTheme() {
    return document.documentElement.getAttribute('data-theme') === 'light' ? 'light' : 'dark';
  }
  function paintThemeButton() {
    var btn = $('themeBtn');
    var dark = currentTheme() === 'dark';
    btn.textContent = dark ? '☀️' : '🌙';
    btn.setAttribute('aria-label', dark ? '라이트 화면으로 바꾸기' : '다크 화면으로 바꾸기');
  }
  function initTheme() {
    paintThemeButton();
    $('themeBtn').addEventListener('click', function () {
      var next = currentTheme() === 'dark' ? 'light' : 'dark';
      document.documentElement.setAttribute('data-theme', next);
      try { localStorage.setItem('stock-theme', next); } catch (e) { /* 무시 */ }
      paintThemeButton();
    });
    // 저장된 선택이 없으면 아이폰·PC 설정 변경을 따라간다
    try {
      var mq = window.matchMedia('(prefers-color-scheme: light)');
      var onChange = function (ev) {
        if (localStorage.getItem('stock-theme')) return;
        document.documentElement.setAttribute('data-theme', ev.matches ? 'light' : 'dark');
        paintThemeButton();
      };
      if (mq.addEventListener) mq.addEventListener('change', onChange);
    } catch (e) { /* 무시 */ }
  }

  // ---------- 헤더·시장·뉴스 ----------
  function renderHeader(payload) {
    var p = parseDateParts(payload.baseDate);
    var statusText = '정규장 마감';
    var mk = payload.market && payload.market.KOSPI;
    if (mk && mk.status === 'OPEN') statusText = '장중';
    var label = '기준일 ' + fmtDateDot(payload.baseDate, true) + ' ' + statusText;
    if (payload.flowDate && payload.flowDate !== payload.baseDate) {
      label += ' · 수급 ' + fmtDateDot(payload.flowDate, false) + ' 기준';
    }
    $('baseDateLabel').textContent = label;
  }

  function renderMarket(payload) {
    var grid = $('marketGrid');
    grid.innerHTML = '';
    var market = payload.market || {};
    var keys = ['KOSPI', 'KOSDAQ'].filter(function (k) { return market[k]; });
    if (!keys.length) { grid.hidden = true; return; }
    keys.forEach(function (k) {
      var m = market[k];
      var card = el('div', 'market-card');
      card.appendChild(el('div', 'm-name', m.name || k));
      card.appendChild(el('div', 'm-val', Number(m.close).toLocaleString('ko-KR', { minimumFractionDigits: 2, maximumFractionDigits: 2 })));
      var rate = Number(m.changeRate) || 0;
      var cls = rate > 0 ? 'up' : (rate < 0 ? 'down' : 'flat');
      var arrow = rate > 0 ? '▲' : (rate < 0 ? '▼' : '–');
      var chg = (Number(m.change) > 0 ? '+' : '') + Number(m.change).toLocaleString('ko-KR', { minimumFractionDigits: 2, maximumFractionDigits: 2 });
      card.appendChild(el('div', 'm-chg ' + cls, arrow + ' ' + chg + ' (' + (rate > 0 ? '+' : '') + rate.toFixed(2) + '%)'));
      grid.appendChild(card);
    });
    grid.hidden = false;
  }

  function newsItem(n) {
    var li = el('li');
    var a = el('a');
    a.href = n.url || '#';
    a.target = '_blank';
    a.rel = 'noopener noreferrer';
    a.appendChild(el('span', 'news-title', n.title || ''));
    var meta = el('span', 'news-meta');
    if (n.press) meta.appendChild(el('span', 'press', n.press));
    var when = fmtNewsTime(n.datetime);
    if (when) meta.appendChild(document.createTextNode((n.press ? ' · ' : '') + when));
    a.appendChild(meta);
    li.appendChild(a);
    return li;
  }

  function renderNews(payload) {
    var panel = $('newsPanel');
    var list = $('newsList');
    var more = $('newsMore');
    list.innerHTML = '';
    more.innerHTML = '';
    var news = payload.news || [];
    if (!news.length) { panel.hidden = true; return; }
    // 맨 위에는 최신 헤드라인 2건만 보여 주고, 나머지는 '더 보기'에 접어 둔다
    news.slice(0, 2).forEach(function (n) { list.appendChild(newsItem(n)); });
    if (news.length > 2) {
      var det = el('details', 'news-more-box');
      det.appendChild(el('summary', null, '시황 헤드라인 더 보기 (' + (news.length - 2) + '건)'));
      var ul = el('ul', 'news-list');
      news.slice(2).forEach(function (n) { ul.appendChild(newsItem(n)); });
      det.appendChild(ul);
      more.appendChild(det);
    }
    panel.hidden = false;
  }

  // ---------- 요약·참고 ----------
  function renderSummary(payload) {
    var bar = $('summaryBar');
    bar.innerHTML = '';
    var s = payload.summary || {};
    var stocksArr = payload.stocks || [];
    var earlyFallback = stocksArr.filter(function (x) { return !!x.early_entry; }).length;
    var pills = [
      { text: '스캔 ' + fmtInt(s.scanned || 0) + '종목' },
      { text: '수급 통과 ' + fmtInt(s.flowPassed || stocksArr.length) + '종목' },
      { text: '🎯 초입 ' + fmtInt(s.earlyCount !== undefined ? s.earlyCount : earlyFallback) + '종목', cls: 'early' },
      { text: '🔥 최우선 ' + fmtInt(s.topCount || 0) + '종목', cls: 'hot' }
    ];
    var cc = s.condCounts;
    if (cc) {
      pills.push({
        text: '📊 표 ①' + fmtInt(cc['5m_buy'] || 0) + ' · ②' + fmtInt(cc['day_ab'] || 0) + ' · ③' + fmtInt(cc['5m_ab'] || 0),
        cls: 'cond'
      });
    }
    pills.forEach(function (p) { bar.appendChild(el('span', 'pill' + (p.cls ? ' ' + p.cls : ''), p.text)); });

    var notesBox = $('notes');
    notesBox.innerHTML = '';
    var shown = 0;
    (payload.notes || []).forEach(function (n) {
      if (String(n).indexOf('투자 추천이 아닙니다') !== -1) return; // 하단 고지와 중복
      notesBox.appendChild(el('div', 'note-line', 'ℹ️ ' + n));
      shown++;
    });
    notesBox.hidden = shown === 0;
  }

  // ---------- 날짜 선택 ----------
  function fillDateSelect(list, selectedDate) {
    var sel = $('dateSelect');
    sel.innerHTML = '';
    if (!list.length) {
      var opt0 = el('option', null, fmtDateDot(selectedDate, true));
      opt0.value = selectedDate || '';
      sel.appendChild(opt0);
      return;
    }
    list.forEach(function (entry, i) {
      var opt = el('option', null, fmtDateDot(entry.date, true) + (i === 0 ? ' · 최신' : ''));
      opt.value = entry.date;
      if (entry.date === selectedDate) opt.selected = true;
      sel.appendChild(opt);
    });
  }
  function renderDateHint(payload) {
    var s = payload.summary || {};
    var hint = '수급 ' + fmtInt(s.flowPassed || 0) + ' · 초입 ' + fmtInt(s.earlyCount || 0) + ' · 최우선 ' + fmtInt(s.topCount || 0);
    var cc = s.condCounts;
    if (cc) {
      hint += ' · 표 ①' + fmtInt(cc['5m_buy'] || 0) + ' ②' + fmtInt(cc['day_ab'] || 0) + ' ③' + fmtInt(cc['5m_ab'] || 0);
    }
    $('dateHint').textContent = hint;
  }

  // ---------- 필터 칩 ----------
  function renderChips() {
    var box = $('chips');
    box.innerHTML = '';
    var stocks = (state.payload && state.payload.stocks) || [];
    FILTERS.forEach(function (f) {
      var count = stocks.filter(f.test).length;
      var btn = el('button', 'chip');
      btn.type = 'button';
      btn.setAttribute('aria-pressed', state.filter === f.id ? 'true' : 'false');
      btn.dataset.filter = f.id;
      btn.appendChild(el('span', null, f.label));
      btn.appendChild(el('span', 'count', String(count)));
      btn.addEventListener('click', function () {
        if (state.filter === f.id) return;
        state.filter = f.id;
        renderChips();
        renderStocks();
      });
      box.appendChild(btn);
    });
  }

  // ---------- 종목 카드 ----------
  function badgeClass(text) {
    var t = String(text || '');
    if (t.indexOf('🎯 초입') !== -1) return 'b-early';
    if (t.indexOf('일 연속') !== -1 || t.indexOf('연속↑') !== -1) return 'b-gold';
    if (t.indexOf('합산') !== -1) return 'b-violet';
    if (t.indexOf('쌍끌이') !== -1) return 'b-violet';
    if (t.indexOf('5일↑') !== -1) return 'b-gold';
    if (t.indexOf('구름대 돌파') !== -1 || t.indexOf('구름대 위') !== -1) return 'b-green';
    if (t.indexOf('구름대 안') !== -1) return 'b-neutral';
    if (t.indexOf('구름대 아래') !== -1) return 'b-red';
    if (t.indexOf('2,000억') !== -1) return 'b-gold';
    if (t.indexOf('주봉↑') !== -1 || t.indexOf('월봉↑') !== -1) return 'b-teal';
    if (t.indexOf('+15%') !== -1) return 'b-hot';
    return 'b-neutral';
  }

  function statBox(label, value, valueCls, small, title) {
    var box = el('div', 'stat');
    box.appendChild(el('span', 'k', label));
    var v = el('span', 'v' + (valueCls ? ' ' + valueCls : '') + (small ? ' small' : ''), value);
    if (title) v.title = title;
    box.appendChild(v);
    return box;
  }

  function buildCard(s) {
    var card = el('article', 'card' + (s.isTop ? ' is-top' : '') + (s.early_entry ? ' is-early' : ''));
    card.dataset.code = s.code;

    var head = el('div', 'card-head');
    var nameWrap = el('div', 'name-wrap');
    nameWrap.appendChild(el('h3', 'name', s.name));
    var metaBits = [s.code, s.market];
    if (s.flowDate) metaBits.push('수급 ' + mdShort(s.flowDate) + ' 기준');
    nameWrap.appendChild(el('span', 'meta', metaBits.filter(Boolean).join(' · ')));
    head.appendChild(nameWrap);
    if (s.early_entry || s.isTop) {
      var headBadges = el('div', 'head-badges');
      if (s.early_entry) headBadges.appendChild(el('span', 'early-badge', '🎯 초입'));
      if (s.isTop) headBadges.appendChild(el('span', 'top-badge', '🔥 최우선'));
      head.appendChild(headBadges);
    }
    card.appendChild(head);

    // 가격·등락률
    var priceRow = el('div', 'price-row');
    priceRow.appendChild(el('span', 'price', fmtInt(s.close) + '원'));
    var rate = Number(s.changeRate) || 0;
    var rcls = rate > 0 ? 'up' : (rate < 0 ? 'down' : 'flat');
    var arrow = rate > 0 ? '▲' : (rate < 0 ? '▼' : '–');
    priceRow.appendChild(el('span', 'rate ' + rcls, arrow + ' ' + Math.abs(rate).toFixed(2) + '%'));
    card.appendChild(priceRow);

    // 배지
    var badges = el('div', 'badges');
    (s.badges || []).forEach(function (b) {
      badges.appendChild(el('span', 'badge ' + badgeClass(b), b));
    });
    card.appendChild(badges);

    // 초입 수급 근거 한 줄
    if (s.early_entry && s.early_entry_reason) {
      card.appendChild(el('div', 'early-reason', '🎯 ' + s.early_entry_reason));
    }

    // 상세 지표
    var details = el('div', 'details');
    var f5 = Number(s.foreign5AmtEok) || 0;
    var o5 = Number(s.organ5AmtEok) || 0;
    details.appendChild(statBox('외국인 5일 누적', fmtSignedEok(f5), f5 > 0 ? 'up' : (f5 < 0 ? 'down' : '')));
    details.appendChild(statBox('기관 5일 누적', fmtSignedEok(o5), o5 > 0 ? 'up' : (o5 < 0 ? 'down' : '')));

    var turn = s.turnover || null;
    details.appendChild(statBox('당일 거래대금', turn ? fmtEokSmart(turn.todayEok) : '–'));

    var cnt = turn ? Number(turn.count2000) || 0 : 0;
    var ok2000 = !!(turn && turn.ok2000);
    details.appendChild(statBox('52주 2,000억↑', cnt + '회', ok2000 ? 'good' : 'bad',
      false, turn ? '52주 최대 ' + fmtEokSmart(turn.maxEok) : ''));

    // 구름대 상단 대비 이격도 · 5일 누적 수익률 · 52주 고점 대비
    var gapPct = (s.cloud_gap_pct === null || s.cloud_gap_pct === undefined) ? null : Number(s.cloud_gap_pct);
    details.appendChild(statBox('구름대 상단 대비', fmtSignedPct(gapPct, 1),
      gapPct !== null && gapPct >= 0 && gapPct <= 12 ? 'good' : '',
      false, '현재가가 일목 구름대 상단보다 위에 있는 정도(%). +12% 이내가 초입 자리 조건'));

    var ret5 = (s.ret_5d_pct === null || s.ret_5d_pct === undefined) ? null : Number(s.ret_5d_pct);
    details.appendChild(statBox('5일 누적 수익률', fmtSignedPct(ret5, 1),
      ret5 !== null && ret5 > 0 ? 'up' : (ret5 !== null && ret5 < 0 ? 'down' : ''),
      false, '5거래일 전 종가 대비 등락률(%). +12% 이하가 초입 과열 제외 조건'));

    var from52 = (s.from_52w_high_pct === null || s.from_52w_high_pct === undefined) ? null : Number(s.from_52w_high_pct);
    details.appendChild(statBox('52주 고점 대비', fmtSignedPct(from52, 1), '',
      false, '52주 최고가(장중 고가) 대비 현재가 위치(%). -5% 이상 아래면 초입 과열 제외 조건 통과'));

    var cloud = s.cloud || null;
    if (cloud) {
      details.appendChild(statBox('구름대 상단~하단', fmtInt(cloud.top) + ' ~ ' + fmtInt(cloud.bottom) + '원', '', true));
    } else {
      details.appendChild(statBox('구름대', '형성 전', 'bad', true, '상장 초기라 구름대가 아직 없습니다'));
    }

    var wUp = !!(s.weekly && s.weekly.up);
    var mUp = !!(s.monthly && s.monthly.up);
    details.appendChild(statBox('주봉·월봉 추세',
      '주봉 ' + (wUp ? '↑' : '–') + ' · 월봉 ' + (mUp ? '↑' : '–'),
      wUp && mUp ? 'good' : (wUp || mUp ? '' : 'bad'), true,
      '주봉: 5주선>20주선 & 종가>20주선 / 월봉: 5월선>12월선 & 종가>12월선'));
    card.appendChild(details);

    // 최근 5거래일 수급 표 (접어 둠)
    if (Array.isArray(s.flowDays) && s.flowDays.length) {
      var det = el('details', 'flow-details');
      det.appendChild(el('summary', null, '최근 5거래일 수급 자세히 보기'));
      var table = el('table', 'flow-table');
      var thead = el('thead');
      var trh = el('tr');
      ['날짜', '외국인(주)', '기관(주)', '환산금액'].forEach(function (h) { trh.appendChild(el('th', null, h)); });
      thead.appendChild(trh);
      table.appendChild(thead);
      var tbody = el('tbody');
      s.flowDays.forEach(function (d) {
        var tr = el('tr');
        tr.appendChild(el('td', null, mdShort(d.date)));
        tr.appendChild(el('td', 'num ' + (d.fQty > 0 ? 'td-up' : (d.fQty < 0 ? 'td-down' : '')), fmtSignedInt(d.fQty)));
        tr.appendChild(el('td', 'num ' + (d.oQty > 0 ? 'td-up' : (d.oQty < 0 ? 'td-down' : '')), fmtSignedInt(d.oQty)));
        tr.appendChild(el('td', 'num', fmtSignedEok(d.fAmtEok) + ' / ' + fmtSignedEok(d.oAmtEok)));
        tbody.appendChild(tr);
      });
      table.appendChild(tbody);
      det.appendChild(table);
      det.appendChild(el('p', 'flow-note', '환산금액은 외국인 / 기관 순서이고, 순매수 주식수 × 그날 종가로 계산한 근사치입니다.'));
      card.appendChild(det);
    }

    // 네이버 증권 링크
    var link = el('a', 'naver-link', '네이버 증권에서 보기 ›');
    link.href = s.naverUrl || ('https://m.stock.naver.com/domestic/stock/' + s.code + '/total');
    link.target = '_blank';
    link.rel = 'noopener noreferrer';
    card.appendChild(link);

    return card;
  }

  function renderStocks() {
    var list = $('stockList');
    var empty = $('emptyState');
    list.innerHTML = '';
    var stocks = (state.payload && state.payload.stocks) || [];
    var f = FILTERS.filter(function (x) { return x.id === state.filter; })[0] || FILTERS[0];
    var rows = stocks.filter(f.test);
    if (!rows.length) {
      empty.hidden = false;
      $('emptyText').textContent = state.filter === 'top'
        ? '오늘은 최우선 종목이 없어요.'
        : (state.filter === 'early' ? '오늘은 초입 수급 종목이 없어요.' : '조건에 맞는 종목이 없어요.');
      return;
    }
    empty.hidden = true;
    var frag = document.createDocumentFragment();
    rows.forEach(function (s) { frag.appendChild(buildCard(s)); });
    list.appendChild(frag);
  }

  // ---------- 📊 조건별 표 ----------
  var COND_TITLES = {
    '5m_buy': { badge: '①', title: '5분봉 ‘매수’ 수식 (100% 일치)' },
    'day_ab': { badge: '②', title: '일봉 A(피봇 R2) + B(기준선 26) 동시 돌파' },
    '5m_ab': { badge: '③', title: '5분봉 A(피봇 R2) + B(기준선 26) 동시 돌파' }
  };
  var COND_COLS = {
    '5m_buy': ['name', 'price', 'cloud', 'big200', 'foreign', 'organ', 'signalTime', 'signalClose', 'rsi14', 'barVolume', 'r2'],
    'day_ab': ['name', 'price', 'cloud', 'big200', 'foreign', 'organ', 'r2', 'kijun26'],
    '5m_ab': ['name', 'price', 'cloud', 'big200', 'foreign', 'organ', 'signalTime', 'r2', 'kijun26']
  };
  var COND_HEAD = {
    name: '종목명', price: '현재가 · 등락', cloud: '구름대', big200: '52주 2,000억↑',
    foreign: '외인 5일', organ: '기관 5일', signalTime: '신호 시각', signalClose: '신호가',
    rsi14: 'RSI(14)', barVolume: '봉 거래량', r2: '오분선(R2)', kijun26: '기준선(B, 26)'
  };
  var COND_LABELS = {
    '5m_buy': { r2: '오분선(R2)' },
    'day_ab': { r2: 'A (피봇 R2)', kijun26: 'B (기준선 26)' },
    '5m_ab': { r2: 'A (피봇 R2)', kijun26: 'B (기준선 26)' }
  };

  function fmtShares(n) {
    var v = Number(n) || 0;
    var abs = Math.abs(v);
    var sign = v > 0 ? '+' : (v < 0 ? '-' : '');
    if (abs >= 100000000) return sign + (abs / 100000000).toFixed(1) + '억주';
    if (abs >= 10000) return sign + (abs / 10000).toFixed(1) + '만주';
    return sign + numFmt.format(Math.round(abs)) + '주';
  }
  function fmtVolShort(n) {
    var v = Number(n) || 0;
    if (v >= 100000000) return (v / 100000000).toFixed(1) + '억';
    if (v >= 10000) return (v / 10000).toFixed(1) + '만';
    return numFmt.format(Math.round(v));
  }

  function condCell(row, key) {
    var td = el('td');
    if (key === 'name') {
      td.className = 'td-name';
      var a = el('a', 'cond-link');
      a.href = row.naverUrl || ('https://m.stock.naver.com/domestic/stock/' + row.code + '/total');
      a.target = '_blank';
      a.rel = 'noopener noreferrer';
      var nm = el('span', 'cond-name');
      if (Number(row.turnover200bCount) > 0) nm.appendChild(el('span', 'cond-star', '★ '));
      nm.appendChild(document.createTextNode(row.name || ''));
      a.appendChild(nm);
      a.appendChild(el('span', 'cond-code', (row.code || '') + (row.market ? ' · ' + row.market : '')));
      td.appendChild(a);
      return td;
    }
    if (key === 'price') {
      td.appendChild(el('span', 'cond-price', fmtInt(row.close) + '원'));
      var rate = Number(row.changePct) || 0;
      var rcls = rate > 0 ? 'up' : (rate < 0 ? 'down' : 'flat');
      var arrow = rate > 0 ? '▲' : (rate < 0 ? '▼' : '–');
      td.appendChild(el('span', 'cond-rate ' + rcls, arrow + ' ' + Math.abs(rate).toFixed(2) + '%'));
      return td;
    }
    if (key === 'cloud') {
      var cmap = { '위': 'c-up', '안': 'c-in', '아래': 'c-down' };
      var cv = row.cloud || '미형성';
      td.appendChild(el('span', 'cond-cloud ' + (cmap[cv] || 'c-none'), cv));
      return td;
    }
    if (key === 'big200') {
      var cnt = Number(row.turnover200bCount) || 0;
      td.appendChild(el('span', 'cond-big200' + (cnt > 0 ? ' is-star' : ''), cnt > 0 ? '★ ' + cnt + '회' : '0회'));
      return td;
    }
    if (key === 'foreign' || key === 'organ') {
      var days = key === 'foreign' ? row.foreignPosDays : row.organPosDays;
      var sum = Number(key === 'foreign' ? row.foreignSum5d : row.organSum5d) || 0;
      var eok = key === 'foreign' ? row.foreignSum5dEok : row.organSum5dEok;
      td.className = 'cond-flow';
      td.appendChild(document.createTextNode(fmtInt(days || 0) + '/5일'));
      var extra = fmtShares(sum);
      if (eok !== undefined && eok !== null) extra += ' · ' + fmtSignedInt(eok) + '억';
      td.appendChild(el('small', sum > 0 ? 'up' : (sum < 0 ? 'down' : ''), extra));
      return td;
    }
    if (key === 'signalTime') {
      td.className = 'cond-sig';
      td.appendChild(el('span', 't', row.signalTime || row.signalDate || '–'));
      if (Number(row.signalCount) > 1) td.appendChild(document.createTextNode(' ×' + row.signalCount));
      return td;
    }
    if (key === 'signalClose' || key === 'r2' || key === 'kijun26') {
      var val = row[key];
      td.textContent = (val === null || val === undefined) ? '–' : fmtInt(val) + '원';
      return td;
    }
    if (key === 'rsi14') {
      td.textContent = (row.rsi14 === null || row.rsi14 === undefined) ? '–' : Number(row.rsi14).toFixed(1);
      return td;
    }
    if (key === 'barVolume') {
      td.textContent = fmtVolShort(row.barVolume) + '주';
      return td;
    }
    td.textContent = (row[key] === undefined || row[key] === null) ? '–' : String(row[key]);
    return td;
  }

  function buildCondSection(t) {
    var sec = el('section', 'cond-section');
    sec.dataset.table = t.id;
    var meta = COND_TITLES[t.id] || { badge: t.badge || '•', title: t.title || t.id };
    var head = el('div', 'cond-head');
    head.appendChild(el('span', 'cond-badge', t.badge || meta.badge));
    head.appendChild(el('h3', null, t.title || meta.title));
    var cnt = el('span', 'cond-count');
    cnt.appendChild(document.createTextNode('총 ' + fmtInt(t.count || 0) + '종목'));
    if (Number(t.big200Count) > 0) {
      cnt.appendChild(document.createTextNode(' · '));
      cnt.appendChild(el('span', 'star-n', '★ ' + fmtInt(t.big200Count)));
    }
    head.appendChild(cnt);
    sec.appendChild(head);
    if (t.subtitle) sec.appendChild(el('p', 'cond-sub', t.subtitle));

    var rows = Array.isArray(t.rows) ? t.rows : [];
    if (!rows.length) {
      var empty = el('p', 'cond-empty');
      empty.appendChild(el('span', 'cond-empty-emoji', '🔍'));
      empty.appendChild(document.createTextNode('이 날짜에는 이 조건에 맞는 종목이 없어요.'));
      sec.appendChild(empty);
      return sec;
    }
    var scroll = el('div', 'table-scroll');
    var cols = COND_COLS[t.id] || COND_COLS['day_ab'];
    var labels = COND_LABELS[t.id] || {};
    var table = el('table', 'cond-table');
    var thead = el('thead');
    var trh = el('tr');
    cols.forEach(function (k) { trh.appendChild(el('th', null, labels[k] || COND_HEAD[k] || k)); });
    thead.appendChild(trh);
    table.appendChild(thead);
    var tbody = el('tbody');
    rows.forEach(function (r) {
      var tr = el('tr', Number(r.turnover200bCount) > 0 ? 'is-big200' : '');
      cols.forEach(function (k) { tr.appendChild(condCell(r, k)); });
      tbody.appendChild(tr);
    });
    table.appendChild(tbody);
    scroll.appendChild(table);
    sec.appendChild(scroll);
    return sec;
  }

  function renderCondTables() {
    var box = $('condTables');
    box.innerHTML = '';
    var payload = state.payload;
    if (!payload) return;
    var ct = payload.conditionTables;
    if (!ct || !Array.isArray(ct.tables) || !ct.tables.length) {
      var sec = el('section', 'cond-section');
      var p = el('p', 'cond-empty');
      p.appendChild(el('span', 'cond-empty-emoji', '📊'));
      p.appendChild(document.createTextNode('이 날짜에는 조건별 표가 아직 없어요.'));
      p.appendChild(el('br'));
      p.appendChild(document.createTextNode('조건별 표는 2026.12.28(v3)부터 날짜별로 쌓입니다.'));
      sec.appendChild(p);
      box.appendChild(sec);
      return;
    }
    var frag = document.createDocumentFragment();
    ct.tables.forEach(function (t) { frag.appendChild(buildCondSection(t)); });
    box.appendChild(frag);
    box.appendChild(el('p', 'cond-foot',
      '★ = 52주(260거래일) 안에 일 거래대금 2,000억원↑ 기록 종목 · 수급은 최근 5거래일 기준(양수 일수/5일 · 합계 주식수·억원) · ETF·ETN·스팩·우선주 제외 · 참고 자료이며 투자 추천이 아닙니다.'));
  }

  // ---------- 보기 전환 (종목 카드 | 📊 조건별 표) ----------
  function applyView() {
    var tables = state.view === 'tables';
    var tabs = document.querySelectorAll('.view-tab');
    for (var i = 0; i < tabs.length; i++) {
      tabs[i].setAttribute('aria-selected', tabs[i].dataset.view === state.view ? 'true' : 'false');
    }
    $('chips').hidden = tables;
    $('stockList').hidden = tables;
    $('condTables').hidden = !tables;
    if (tables) $('emptyState').hidden = true;
  }
  function setView(view) {
    state.view = view === 'tables' ? 'tables' : 'cards';
    applyView();
    if (state.view === 'cards') renderStocks();
  }
  function initViewTabs() {
    var tabs = document.querySelectorAll('.view-tab');
    for (var i = 0; i < tabs.length; i++) {
      tabs[i].addEventListener('click', function (ev) {
        setView(ev.currentTarget.dataset.view);
      });
    }
  }

  function renderFooter(payload) {
    var c = payload.criteria || {};
    if (c.flowWindow) {
      $('criteriaText').textContent =
        '기준: 최근 ' + c.flowWindow + '거래일 외국인·기관 순매수 · 일목균형표(9·26·52, ' +
        ((c.ichimoku && c.ichimoku.shift) || 25) + '봉 전 구름대) · 52주(260거래일) 내 일 거래대금 2,000억 이상 2회 · 주봉(5>20)·월봉(5>12) 상승' +
        ' · 🎯 초입 수급 = 수급 2~3일째 + 구름대 상단 +12% 이내 + 5일 +12% 이하 + 52주 고점 대비 -5% 이상 아래' +
        ' · 📊 조건별 표 = ① 5분봉 매수(V≥5만·RSI≥70·오분선 R2 첫 돌파) ② 일봉 A(R2)+B(26) 동시 돌파 ③ 5분봉 A+B 동시 돌파 (ETF·ETN·스팩 제외)';
    }
    $('updatedText').textContent = '자동 갱신: ' + fmtDateTime(payload.generatedAt) + ' (한국시간) · 데이터 출처: 네이버 금융';
  }

  function renderAll() {
    var payload = state.payload;
    if (!payload) return;
    renderHeader(payload);
    renderMarket(payload);
    renderNews(payload);
    renderSummary(payload);
    renderDateHint(payload);
    renderChips();
    renderStocks();
    renderCondTables();
    applyView();
    renderFooter(payload);
  }

  // ---------- 날짜 변경 ----------
  function onDateChange(ev) {
    var date = ev.target.value;
    if (!date) return;
    if (state.payload && date === state.payload.baseDate) return;
    loadHistory(date);
  }
  function loadHistory(date) {
    var seq = ++state.requestSeq;
    var list = $('stockList');
    var tableBox = $('condTables');
    list.classList.add('is-loading');
    tableBox.classList.add('is-loading');
    hideBanner();
    fetchJSON('data/history/' + encodeURIComponent(date) + '.json')
      .then(function (payload) {
        if (seq !== state.requestSeq) return;
        state.payload = payload;
        renderAll();
      })
      .catch(function (err) {
        if (seq !== state.requestSeq) return;
        console.warn('history load failed', err);
        showBanner(fmtDateDot(date, false) + ' 데이터를 불러오지 못했어요. 잠시 후 다시 선택해 주세요.', 'error');
      })
      .then(function () {
        if (seq === state.requestSeq) {
          list.classList.remove('is-loading');
          tableBox.classList.remove('is-loading');
        }
      });
  }

  // ---------- 시작 ----------
  function loadInitial() {
    var loading = $('loading');
    loading.hidden = false;
    hideBanner();
    var indexPromise = fetchJSON('data/index.json').catch(function (err) {
      console.warn('index.json load failed', err);
      return null;
    });
    Promise.all([indexPromise, fetchJSON('data/latest.json')])
      .then(function (results) {
        var idx = results[0];
        var payload = results[1];
        state.index = idx;
        state.payload = payload;
        var dates = (idx && Array.isArray(idx.dates)) ? idx.dates.slice() : [];
        if (!dates.some(function (d) { return d.date === payload.baseDate; })) {
          dates.unshift({
            date: payload.baseDate,
            count: (payload.stocks || []).length,
            topCount: (payload.summary || {}).topCount || 0
          });
        }
        fillDateSelect(dates, payload.baseDate);
        renderAll();
      })
      .catch(function (err) {
        console.warn('initial load failed', err);
        showBanner('데이터를 불러오지 못했어요. 인터넷 연결을 확인한 뒤 다시 시도해 주세요.', 'error', loadInitial);
        $('emptyState').hidden = false;
        $('emptyText').textContent = '데이터를 불러오지 못했어요.';
        $('emptySub').textContent = '위의 [다시 불러오기] 버튼을 눌러 주세요.';
      })
      .then(function () {
        loading.hidden = true;
      });
  }

  function registerServiceWorker() {
    if (!('serviceWorker' in navigator)) return;
    if (location.protocol !== 'https:' && location.hostname !== 'localhost' && location.hostname !== '127.0.0.1') return;
    window.addEventListener('load', function () {
      navigator.serviceWorker.register('./sw.js').catch(function (err) {
        console.warn('service worker register failed', err);
      });
    });
  }

  function init() {
    initTheme();
    $('dateSelect').addEventListener('change', onDateChange);
    initViewTabs();
    loadInitial();
    registerServiceWorker();
  }

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', init);
  } else {
    init();
  }
})();
