/* 주식 종목 추출기 v4 — 순수 JavaScript (빌드 없음)
   데이터: ./data/latest.json, ./data/index.json, ./data/history/{날짜}.json
   화면: 큰 글씨 탭 5개 (⚡ 장중 5~6.99% · 📈 5~10% · 🔥 상한가 · 🎯 초입 수급 · ②③ A+B 돌파) */
(function () {
  'use strict';

  var $ = function (id) { return document.getElementById(id); };
  var numFmt = new Intl.NumberFormat('ko-KR');

  var state = {
    index: null,     // data/index.json
    payload: null,   // 현재 보고 있는 날짜의 결과 JSON
    tab: null,       // 선택된 탭 id
    requestSeq: 0
  };

  var TABS = [
    { id: 'intraday', label: '⚡ 장중 5~6.99%', hint: '등락률 +5.0~+6.99% 이고 거래대금 500억 이상 · ETF·ETN·스팩·우선주 제외' },
    { id: 'close', label: '📈 5~10%', hint: '등락률 +5~10% · 거래대금 큰 순 20종목' },
    { id: 'limit', label: '🔥 상한가', hint: '등락률 +29% 이상' },
    { id: 'early', label: '🎯 초입 수급', hint: '외인·기관 2~3일째 + 구름대 위(상단 +12% 이내) + 5일 +12% 이하 + 52주 고점 대비 -5% 이하' },
    { id: 'ab', label: '②③ A+B 돌파', hint: '② 일봉 A(피봇 R2)+B(기준선 26) 동시 돌파 · ③ 5분봉 A+B 동시 돌파' }
  ];

  var WEEKDAYS = ['일', '월', '화', '수', '목', '금', '토'];

  // ---------- 공통 포맷 ----------
  function fmtInt(n) { return numFmt.format(Math.round(Number(n) || 0)); }
  function fmtPrice(n) {
    if (n === null || n === undefined) return '–';
    return fmtInt(n) + '원';
  }
  function fmtPct(v) {
    var n = Number(v);
    if (v === null || v === undefined || !isFinite(n)) return '–';
    return (n > 0 ? '+' : '') + n.toFixed(2) + '%';
  }
  function fmtSignedPct(v, digits) {
    var n = Number(v);
    if (v === null || v === undefined || !isFinite(n)) return '–';
    return (n > 0 ? '+' : '') + n.toFixed(digits === undefined ? 1 : digits) + '%';
  }
  function fmtSignedEok(n) {
    if (n === null || n === undefined) return '–';
    var v = Math.round(Number(n) || 0);
    return (v > 0 ? '+' : (v < 0 ? '-' : '')) + numFmt.format(Math.abs(v)) + '억';
  }
  function fmtEokSmart(n) {
    if (n === null || n === undefined) return '–';
    var v = Number(n) || 0;
    if (Math.abs(v) >= 100) return fmtInt(v) + '억';
    return (Math.round(v * 10) / 10).toLocaleString('ko-KR') + '억';
  }
  function signCls(v) { v = Number(v) || 0; return v > 0 ? 'up' : (v < 0 ? 'down' : ''); }
  function pad2(n) { return (n < 10 ? '0' : '') + n; }

  function parseDateParts(dateStr) {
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
    return p.length === 3 ? Number(p[1]) + '.' + Number(p[2]) : (dateStr || '');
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
  function showBanner(msg, retryFn) {
    var b = $('banner');
    b.className = 'banner';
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
    btn.setAttribute('aria-label', dark ? '밝게 바꾸기' : '어둡게 바꾸기');
  }
  function initTheme() {
    paintThemeButton();
    $('themeBtn').addEventListener('click', function () {
      var next = currentTheme() === 'dark' ? 'light' : 'dark';
      document.documentElement.setAttribute('data-theme', next);
      try { localStorage.setItem('stock-theme', next); } catch (e) { /* 무시 */ }
      paintThemeButton();
    });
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

  // ---------- 데이터 → 카드 모델 ----------
  function cloudObj(status) {
    var map = { '위': 'ABOVE', '안': 'IN', '아래': 'BELOW' };
    var st = map[status] || null;
    return st ? { status: st } : null;
  }
  function cloudText(status) {
    if (status === 'ABOVE') return '구름대 위';
    if (status === 'IN') return '구름대 안';
    if (status === 'BELOW') return '구름대 아래';
    return '미형성';
  }

  function surgeModel(it) {
    return {
      code: it.code, name: it.name, market: it.market,
      price: it.close, rate: it.changeRate,
      tvEok: it.tradingValueEok,
      f1: it.foreign1AmtEok, o1: it.organ1AmtEok,
      f5: it.foreign5AmtEok, o5: it.organ5AmtEok,
      fDays: it.fDays, oDays: it.oDays, flowDate: it.flowDate,
      cloud: it.cloud || null, gap: it.cloudGapPct,
      ret5: it.ret5dPct, from52: it.from52wHighPct,
      count2000: it.turnover2000Count, maxEok: it.turnoverMaxEok,
      early: !!it.earlyEntry, reason: '', extra: [],
      naverUrl: it.naverUrl
    };
  }

  function stockModel(s) {
    var t = s.turnover || {};
    var wUp = !!(s.weekly && s.weekly.up);
    var mUp = !!(s.monthly && s.monthly.up);
    return {
      code: s.code, name: s.name, market: s.market,
      price: s.close, rate: s.changeRate,
      tvEok: t.todayEok,
      f1: s.foreign1AmtEok, o1: s.organ1AmtEok,
      f5: s.foreign5AmtEok, o5: s.organ5AmtEok,
      fDays: s.fDays, oDays: s.oDays, flowDate: s.flowDate,
      cloud: s.cloud || null, gap: s.cloud_gap_pct,
      ret5: s.ret_5d_pct, from52: s.from_52w_high_pct,
      count2000: t.count2000, maxEok: t.maxEok,
      early: true, reason: s.early_entry_reason || '',
      trendText: '주봉 ' + (wUp ? '↑' : '–') + ' · 월봉 ' + (mUp ? '↑' : '–'),
      extra: [],
      naverUrl: s.naverUrl
    };
  }

  function condModel(r, kind) {
    var extra = kind === 'day_ab'
      ? [['일봉 A (피봇 R2)', r.r2 !== null && r.r2 !== undefined ? fmtPrice(r.r2) : '–', ''],
         ['일봉 B (기준선 26)', r.kijun26 !== null && r.kijun26 !== undefined ? fmtPrice(r.kijun26) : '–', '']]
      : [['5분봉 신호 시각', (r.signalTime || r.signalDate || '–') + (Number(r.signalCount) > 1 ? ' ×' + r.signalCount : ''), ''],
         ['5분봉 A (피봇 R2)', r.r2 !== null && r.r2 !== undefined ? fmtPrice(r.r2) : '–', ''],
         ['5분봉 B (기준선 26)', r.kijun26 !== null && r.kijun26 !== undefined ? fmtPrice(r.kijun26) : '–', '']];
    return {
      code: r.code, name: r.name, market: r.market,
      price: r.close, rate: r.changePct,
      tvEok: (r.todayTurnoverEok === undefined) ? null : r.todayTurnoverEok,
      f1: null, o1: null,
      f5: r.foreignSum5dEok, o5: r.organSum5dEok,
      fDays: r.foreignPosDays, oDays: r.organPosDays, flowDate: null,
      cloud: cloudObj(r.cloud), gap: null, ret5: null, from52: null,
      count2000: r.turnover200bCount, maxEok: null,
      early: false, reason: '', extra: extra,
      naverUrl: r.naverUrl
    };
  }

  function condTable(payload, id) {
    var ct = payload && payload.conditionTables;
    if (!ct || !Array.isArray(ct.tables)) return null;
    for (var i = 0; i < ct.tables.length; i++) {
      if (ct.tables[i].id === id) return ct.tables[i];
    }
    return null;
  }

  var SURGE_KEYS = { intraday: 'intraday_5_7', close: 'close_5_10', limit: 'limit_up' };

  function tabCount(payload, id) {
    if (!payload) return null;
    if (id === 'early') {
      return (payload.stocks || []).filter(function (s) { return !!s.early_entry; }).length;
    }
    if (id === 'ab') {
      var d = condTable(payload, 'day_ab');
      var m = condTable(payload, '5m_ab');
      if (!d && !m) return null;
      return (d && Array.isArray(d.rows) ? d.rows.length : 0) + (m && Array.isArray(m.rows) ? m.rows.length : 0);
    }
    var arr = payload[SURGE_KEYS[id]];
    return Array.isArray(arr) ? arr.length : null;
  }

  function tabGroups(payload, id) {
    if (id === 'early') {
      var items = (payload.stocks || []).filter(function (s) { return !!s.early_entry; }).map(stockModel);
      return { missing: false, groups: [{ title: '', items: items }] };
    }
    if (id === 'ab') {
      var day = condTable(payload, 'day_ab');
      var m5 = condTable(payload, '5m_ab');
      if (!day && !m5) return { missing: true, groups: [] };
      return {
        missing: false,
        groups: [
          { title: '② 일봉 A + B 동시 돌파', items: (day && Array.isArray(day.rows) ? day.rows : []).map(function (r) { return condModel(r, 'day_ab'); }) },
          { title: '③ 5분봉 A + B 동시 돌파', items: (m5 && Array.isArray(m5.rows) ? m5.rows : []).map(function (r) { return condModel(r, '5m_ab'); }) }
        ]
      };
    }
    var arr = payload[SURGE_KEYS[id]];
    if (!Array.isArray(arr)) return { missing: true, groups: [] };
    return { missing: false, groups: [{ title: '', items: arr.map(surgeModel) }] };
  }

  // ---------- 카드 그리기 ----------
  function flowBits(m) {
    if (m.f1 !== null && m.f1 !== undefined) {
      return [
        { text: '외인 ' + fmtSignedEok(m.f1), cls: signCls(m.f1) },
        { text: '기관 ' + fmtSignedEok(m.o1), cls: signCls(m.o1) }
      ];
    }
    if (m.f5 !== null && m.f5 !== undefined && m.fDays !== null && m.fDays !== undefined) {
      return [
        { text: '외인 ' + m.fDays + '/5일 ' + fmtSignedEok(m.f5), cls: signCls(m.f5) },
        { text: '기관 ' + m.oDays + '/5일 ' + fmtSignedEok(m.o5), cls: signCls(m.o5) }
      ];
    }
    return [{ text: '수급 정보 없음', cls: '' }];
  }

  function detailRows(m) {
    var rows = [];
    if (m.f1 !== null && m.f1 !== undefined) {
      rows.push(['외인 오늘', fmtSignedEok(m.f1), signCls(m.f1)]);
      rows.push(['기관 오늘', fmtSignedEok(m.o1), signCls(m.o1)]);
    }
    if (m.f5 !== null && m.f5 !== undefined) {
      var fLabel = '외인 5일 누적' + (m.fDays !== null && m.fDays !== undefined ? ' (' + m.fDays + '/5일)' : '');
      var oLabel = '기관 5일 누적' + (m.oDays !== null && m.oDays !== undefined ? ' (' + m.oDays + '/5일)' : '');
      rows.push([fLabel, fmtSignedEok(m.f5), signCls(m.f5)]);
      rows.push([oLabel, fmtSignedEok(m.o5), signCls(m.o5)]);
    }
    if (m.flowDate) rows.push(['수급 기준일', mdShort(m.flowDate), '']);
    if (m.cloud) {
      rows.push(['구름대', cloudText(m.cloud.status), m.cloud.status === 'ABOVE' ? 'good' : '']);
      if (m.cloud.top) rows.push(['구름대 상단', fmtInt(m.cloud.top) + '원', '']);
      if (m.gap !== null && m.gap !== undefined) rows.push(['구름대 상단 대비', fmtSignedPct(m.gap, 1), '']);
    } else {
      rows.push(['구름대', '미형성(상장 초기)', '']);
    }
    if (m.ret5 !== null && m.ret5 !== undefined) rows.push(['5일 누적 수익률', fmtSignedPct(m.ret5, 1), signCls(m.ret5)]);
    if (m.from52 !== null && m.from52 !== undefined) rows.push(['52주 고점 대비', fmtSignedPct(m.from52, 1), '']);
    if (m.count2000 !== null && m.count2000 !== undefined) {
      rows.push(['52주 2,000억↑', m.count2000 + '회', m.count2000 >= 2 ? 'good' : '']);
      if (m.maxEok) rows.push(['하루 최대 거래대금', fmtEokSmart(m.maxEok), '']);
    }
    if (m.trendText) rows.push(['주봉·월봉 추세', m.trendText, '']);
    (m.extra || []).forEach(function (x) { rows.push(x); });
    return rows;
  }

  function buildCard(m) {
    var card = el('article', 'card' + (m.early ? ' is-early' : ''));
    card.dataset.code = m.code;

    var l1 = el('div', 'l1');
    var who = el('div', 'who');
    who.appendChild(el('span', 'nm', m.name || ''));
    who.appendChild(el('span', 'cd', m.code || ''));
    l1.appendChild(who);

    var px = el('div', 'px');
    px.appendChild(el('span', 'pr', fmtPrice(m.price)));
    var rate = Number(m.rate) || 0;
    px.appendChild(el('span', 'rt ' + (rate > 0 ? 'up' : (rate < 0 ? 'down' : 'flat')), fmtPct(m.rate)));
    l1.appendChild(px);
    card.appendChild(l1);

    var l2 = el('div', 'l2');
    if (m.early) l2.appendChild(el('span', 'tag', '🎯 초입'));
    if (m.tvEok !== null && m.tvEok !== undefined) l2.appendChild(el('span', null, '거래대금 ' + fmtEokSmart(m.tvEok)));
    var fl = el('span', 'fl');
    flowBits(m).forEach(function (b, i) {
      if (i) fl.appendChild(document.createTextNode(' · '));
      fl.appendChild(el('span', b.cls || null, b.text));
    });
    l2.appendChild(fl);
    card.appendChild(l2);

    var det = el('details', 'more');
    det.appendChild(el('summary', null, '자세히 보기'));
    if (m.reason) det.appendChild(el('p', 'reason', '🎯 ' + m.reason));
    var dl = el('dl', 'kv');
    detailRows(m).forEach(function (r) {
      dl.appendChild(el('dt', null, r[0]));
      dl.appendChild(el('dd', r[2] || null, r[1]));
    });
    det.appendChild(dl);
    var a = el('a', 'naver-link', '네이버 증권에서 보기 ›');
    a.href = m.naverUrl || ('https://m.stock.naver.com/domestic/stock/' + m.code + '/total');
    a.target = '_blank';
    a.rel = 'noopener noreferrer';
    det.appendChild(a);
    card.appendChild(det);

    return card;
  }

  // ---------- 탭 ----------
  function renderTabs() {
    var box = $('tabs');
    box.innerHTML = '';
    var payload = state.payload;
    TABS.forEach(function (t) {
      var btn = el('button', 'tab');
      btn.type = 'button';
      btn.setAttribute('role', 'tab');
      btn.dataset.tab = t.id;
      btn.setAttribute('aria-selected', state.tab === t.id ? 'true' : 'false');
      btn.appendChild(el('span', 'tab-label', t.label));
      var c = tabCount(payload, t.id);
      btn.appendChild(el('span', 'tab-count', c === null ? '–' : String(c)));
      btn.addEventListener('click', function () {
        if (state.tab === t.id) return;
        state.tab = t.id;
        renderTabs();
        renderTab();
      });
      box.appendChild(btn);
    });
  }

  function renderTab() {
    var payload = state.payload;
    var list = $('list');
    var empty = $('empty');
    list.innerHTML = '';
    var def = TABS.filter(function (t) { return t.id === state.tab; })[0] || TABS[0];
    $('tabHint').textContent = def.hint;

    var res = tabGroups(payload, state.tab);
    if (res.missing) {
      empty.hidden = false;
      $('emptyText').textContent = '이 날짜에는 이 항목이 없어요.';
      $('emptySub').textContent = 'v4(장중 +5~6.99% · +5~10% · 상한가) 자료는 2026.12.30부터 쌓여요. 다른 탭을 눌러 보세요.';
      return;
    }
    var total = 0;
    res.groups.forEach(function (g) { total += g.items.length; });
    if (!total) {
      empty.hidden = false;
      $('emptyText').textContent = emptyTextFor(state.tab);
      $('emptySub').textContent = '다른 탭을 눌러 보거나, 위의 갱신 시각을 확인해 주세요.';
      return;
    }
    empty.hidden = true;
    var frag = document.createDocumentFragment();
    res.groups.forEach(function (g) {
      if (g.title) {
        var h = el('h2', 'group-title');
        h.appendChild(document.createTextNode(g.title));
        h.appendChild(el('small', null, g.items.length + '종목'));
        frag.appendChild(h);
      }
      if (!g.items.length) {
        var none = el('p', 'hint', '이 날짜에는 이 조건에 맞는 종목이 없어요.');
        frag.appendChild(none);
        return;
      }
      g.items.forEach(function (m) { frag.appendChild(buildCard(m)); });
    });
    list.appendChild(frag);
  }

  function emptyTextFor(tabId) {
    if (tabId === 'intraday') return '지금은 장중 +5~6.99%(거래대금 500억↑) 종목이 없어요.';
    if (tabId === 'close') return '+5~10% 종목이 없어요.';
    if (tabId === 'limit') return '상한가 종목이 없어요.';
    if (tabId === 'early') return '오늘은 초입 수급 종목이 없어요.';
    return '조건에 맞는 종목이 없어요.';
  }

  // ---------- 상단 상태 ----------
  function renderStatus(payload) {
    $('asOfTime').textContent = fmtDateTime(payload.generatedAt) + ' (한국시간)';
    var ms = (payload.surgeMeta && payload.surgeMeta.marketStatus) ||
      (((payload.market || {}).KOSPI || {}).status) || '';
    $('asOfState').textContent = ms === 'OPEN' ? '장중 스냅샷' : '장마감 기준';

    var idx = $('indexRow');
    idx.innerHTML = '';
    var mk = payload.market || {};
    ['KOSPI', 'KOSDAQ'].forEach(function (k) {
      var m = mk[k];
      if (!m) return;
      if (idx.childNodes.length) idx.appendChild(document.createTextNode('  ·  '));
      idx.appendChild(el('span', null, (m.name || k) + ' ' +
        Number(m.close).toLocaleString('ko-KR', { minimumFractionDigits: 2, maximumFractionDigits: 2 }) + ' '));
      var rate = Number(m.changeRate) || 0;
      var cls = rate > 0 ? 'up' : (rate < 0 ? 'down' : '');
      idx.appendChild(el('span', cls, (rate > 0 ? '▲' : (rate < 0 ? '▼' : '')) +
        Math.abs(rate).toFixed(2) + '%'));
    });
    idx.hidden = idx.childNodes.length === 0;
  }

  // ---------- 날짜·시황·기준 (접어 둔 영역) ----------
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

  function renderExtra(payload) {
    // 뉴스
    var newsBox = $('newsBox');
    newsBox.innerHTML = '';
    var news = payload.news || [];
    if (news.length) {
      newsBox.appendChild(el('h3', null, '오늘의 시황 헤드라인'));
      var ul = el('ul');
      news.forEach(function (n) {
        var li = el('li');
        var a = el('a', null, n.title || '');
        a.href = n.url || '#';
        a.target = '_blank';
        a.rel = 'noopener noreferrer';
        li.appendChild(a);
        var when = fmtNewsTime(n.datetime);
        if (n.press || when) li.appendChild(document.createTextNode(' (' + [n.press, when].filter(Boolean).join(' · ') + ')'));
        ul.appendChild(li);
      });
      newsBox.appendChild(ul);
    }

    // 기준
    var crit = $('criteriaBox');
    crit.innerHTML = '';
    crit.appendChild(el('h3', null, '조건 요약'));
    var lines = [
      '⚡ 장중 5~6.99% = 등락률 +5.0~+6.99% & 거래대금 500억↑',
      '📈 5~10% = 등락률 +5.0~+10.0% · 거래대금 큰 순 상위 20',
      '🔥 상한가 = 등락률 +29.0% 이상',
      '🎯 초입 수급 = 외인·기관 2~3일째 + 구름대 위(상단 +12% 이내) + 5일 +12% 이하 + 52주 고점 대비 -5% 이하',
      '②③ A+B 돌파 = 일봉(②)·5분봉(③) A(피봇 R2)+B(기준선 26) 동시 돌파',
      'ETF·ETN·스팩·우선주 제외 · 출처: 네이버 금융'
    ];
    var ul2 = el('ul');
    lines.forEach(function (t) { ul2.appendChild(el('li', null, t)); });
    crit.appendChild(ul2);

    // 참고
    var notesBox = $('notesBox');
    notesBox.innerHTML = '';
    var notes = (payload.notes || []).filter(function (n) {
      return String(n).indexOf('투자 추천이 아닙니다') === -1;
    });
    if (notes.length) {
      notesBox.appendChild(el('h3', null, '참고'));
      notes.forEach(function (n) { notesBox.appendChild(el('p', 'note-line', 'ℹ️ ' + n)); });
    }

    $('updatedText').textContent = '자동 갱신: ' + fmtDateTime(payload.generatedAt) + ' (한국시간) · 데이터 출처: 네이버 금융';
  }

  // ---------- 전체 그리기 ----------
  function pickDefaultTab(payload) {
    for (var i = 0; i < TABS.length; i++) {
      var c = tabCount(payload, TABS[i].id);
      if (c && c > 0) return TABS[i].id;
    }
    return 'intraday';
  }

  function renderAll() {
    var payload = state.payload;
    if (!payload) return;
    renderStatus(payload);
    renderTabs();
    renderTab();
    renderExtra(payload);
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
    hideBanner();
    fetchJSON('data/history/' + encodeURIComponent(date) + '.json')
      .then(function (payload) {
        if (seq !== state.requestSeq) return;
        state.payload = payload;
        if (tabCount(payload, state.tab) === null) state.tab = pickDefaultTab(payload);
        renderAll();
      })
      .catch(function (err) {
        if (seq !== state.requestSeq) return;
        console.warn('history load failed', err);
        showBanner(fmtDateDot(date, false) + ' 데이터를 불러오지 못했어요. 잠시 후 다시 선택해 주세요.');
      });
  }

  // ---------- 시작 ----------
  function loadInitial() {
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
          dates.unshift({ date: payload.baseDate });
        }
        fillDateSelect(dates, payload.baseDate);
        state.tab = pickDefaultTab(payload);
        renderAll();
      })
      .catch(function (err) {
        console.warn('initial load failed', err);
        showBanner('데이터를 불러오지 못했어요. 인터넷 연결을 확인한 뒤 다시 시도해 주세요.', loadInitial);
        $('empty').hidden = false;
        $('emptyText').textContent = '데이터를 불러오지 못했어요.';
        $('emptySub').textContent = '위의 [다시 불러오기] 버튼을 눌러 주세요.';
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
    loadInitial();
    registerServiceWorker();
  }

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', init);
  } else {
    init();
  }
})();
