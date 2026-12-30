# 📈 수급 종목 추출기 (GitHub 자동화 패키지)

매일 국내 주식 시장에서 **외국인·기관이 사들이기 시작한 종목**(초입 2~3거래일 · 지속 5거래일 연속)을 골라,
차트 조건(일목균형표 구름대 · 52주 거래대금 2,000억 · 주봉/월봉 상승)까지 붙여 정리해 주는
**개인용 종목 추출기**입니다.

- 🎯 **초입 수급 종목**: 수급 2~3거래일째 + 구름대를 막 돌파(상단 대비 +12% 이내) + 5일 수익률 +12% 이하 + 52주 고점 대비 -5% 이상 아래 → 앱 맨 위·텔레그램 첫 섹션
- 🔥 **최우선 종목**: 외국인·기관 5거래일 연속 동반 순매수 + 구름대 위
- 📊 **조건별 표 3종**(v3): 날짜별로 쌓이는 표 탭 — ① 5분봉 ‘매수’ 수식(100% 일치) · ② 일봉 A(피봇 R2)+B(기준선 26) 동시 돌파 · ③ 5분봉 A+B 동시 돌파 (각 종목의 구름대·52주 2,000억↑·외인/기관 5일 수급 포함)
- ⚡ **v4 초간단 화면**(2026-12-30): 큰 글씨 탭 5개 — `⚡ 장중 5~6.99%`(거래대금 500억↑) · `📈 5~10%`(거래대금 상위 20) · `🔥 상한가`(+29%↑) · `🎯 초입 수급` · `②③ A+B 돌파`. 카드는 종목명(코드)·현재가·등락률 / 거래대금·외인·기관 수급 두 줄, 상세(구름대·2천억 횟수 등)는 ‘자세히 보기’에 접어 둠. `latest.json`에 `intraday_5_7` · `close_5_10` · `limit_up` · `surgeMeta` 추가(기존 `stocks` · `conditionTables` 스키마는 그대로 유지).
- 📅 **v4.1 추가**(2026-12-30): 6번째 탭 **`📅 날짜별`** — 항목 필터(`전체` · `⚡ 장중 5~6.99%` · `📈 5~10%` · `🔥 상한가` · `🎯 초입 수급` · `② 일봉 A+B` · `③ 5분봉 A+B`)로 날짜별 기록을 최신 날짜 위부터 쌓아 보여 주고, 2일 이상 반복 포착된 종목에는 **`🔥 N일 포착` · `N일 연속`** 배지를 붙임 (v4 이전 날짜는 “v4 이전 자료”로 표시). **`자세히 보기`** 안에는 **`📰 최신 뉴스`** 한 줄(제목·언론사·시각·새 탭 링크, 없으면 “최근 뉴스 미집계”) — `extract.py`가 네이버 모바일 증권 종목 뉴스 API에서 주요 종목(급등·상한가·초입·조건표 ②③)마다 뉴스 1건을 찾아 `news: { title, url, date, source }`로 저장.

- **앱 화면(PWA)**: 아이폰 홈 화면에 추가해 앱처럼 여는 모바일 웹앱 (`docs/`)
- **자동 추출기(Python)**: 네이버 금융 공개 데이터를 표준 라이브러리만으로 읽어 계산 (`scripts/extract.py`)
- **자동 시간표(GitHub Actions)**: 평일 한국시간 15:45 / 19:30에 자동 실행 → 결과 저장 → 앱·텔레그램 갱신 (`.github/workflows/extract.yml`)
- **쉬운 설치 안내서**: [SETUP_GUIDE_GITHUB.md](SETUP_GUIDE_GITHUB.md) (비개발자용, 순서대로 따라 하기)

> 참고 자료이며 투자 추천이 아닙니다. 네이버 금융 공개 페이지/API 구조는 예고 없이 바뀔 수 있어,
> 그런 경우 스크립트가 오류를 내거나 일부 항목이 비어 보일 수 있습니다.

---

## 1. 무엇을 뽑아 주나요?

### 수급 등급 (최근 5거래일, 외국인·기관 순매수)

| 등급 | 뜻 |
|---|---|
| `BOTH_5D` | 외국인·기관 **모두** 5거래일 연속 순매수 (가장 강한 신호) |
| `F_5D` | 외국인 5거래일 연속 순매수 |
| `O_5D` | 기관 5거래일 연속 순매수 |
| `DUAL_FLOW_5D` | 최근 5거래일 중 **둘 다** 순매수인 날이 3일 이상 |
| `EARLY_FLOW` | 최근 **2~3거래일 연속** 외인·기관 동반 순매수(또는 합산 2~3일 연속 순매수) — 초입 후보 |

수급 등급이 하나라도 붙거나 초입 수급(`EARLY_FLOW`, 2~3거래일째)에 해당하는 종목만 결과에 담깁니다. (등급별로 모두 보여 주고 앱에서 필터로 골라 봅니다)

### 붙여 주는 차트 지표

1. **당일 등락률** — 전일 종가 대비. +15% 이상이면 `+15% 급등` 배지
2. **일목균형표 구름대** (9·26·52, shift 25) — `ABOVE`(구름대 위) / `IN`(안) / `BELOW`(아래), 오늘 상단을 뚫었으면 `breakout`
3. **52주(260거래일) 내 일 거래대금 2,000억원 이상 횟수** — 종가 × 거래량 기준, 2회 이상이면 통과(`ok2000`)
4. **주봉 상승 추세** — 5주선 > 20주선 그리고 현재가 > 20주선
5. **월봉 상승 추세** — 5월선 > 12월선 그리고 현재가 > 12월선

### 🔥 최우선 종목

`BOTH_5D`(외국인·기관 5거래일 연속 동반 순매수) **이면서** 종가가 구름대 위(`ABOVE`, 돌파 포함)인 종목.
텔레그램 알림과 앱의 `🔥 최우선` 필터가 이 기준입니다.

### 🎯 초입 수급 종목 (`EARLY_ENTRY`)

이미 5일 연속 올라 늦은 종목 대신, **수급이 막 붙기 시작한 자리**를 고릅니다. 아래 네 조건을 **모두** 만족해야 `early_entry: true`:

1. **수급 초입** — 최근 **2~3거래일 연속** 외인·기관 동반 순매수(`bothStreak` 2~3), 또는 외인·기관 **합산 순매수**가 최근 **2~3거래일 연속**(`sumStreak` 2~3, 순매수 전환 후 2~3일째). 4일 이상 이어진 종목은 제외
2. **자리** — 구름대 위(`ABOVE`, 돌파 포함)이고 **구름대 상단 대비 이격도 ≤ +12%** (`cloud_gap_pct`). 구름대 안/아래 제외
3. **과열 제외 (단기)** — 최근 **5거래일 누적 상승률 ≤ +12%** (`ret_5d_pct`, 5거래일 전 종가 대비)
4. **과열 제외 (고점)** — **52주 최고가(장중 고가) 대비 -5% 이상 아래** (`from_52w_high_pct`). 고점 꼭대기 바로 밑 제외

통과 종목에는 `early_entry`, `early_entry_reason`(예: `외인·기관 2일 연속 · 구름대 +2.0% · 5일 +7.0%`), `cloud_gap_pct`, `ret_5d_pct`, `from_52w_high_pct` 가 붙고, 앱 기본 정렬 맨 위·텔레그램 첫 섹션에 표시됩니다.

### 📊 조건별 표 3종 (v3 추가, 날짜별 자동 누적)

앱의 **`📊 조건별 표` 탭**에서 날짜별로 아래 3개 표를 한눈에 볼 수 있습니다. 종목 풀(아래 ‘종목 풀’ 참고) 전체를 같은 실행에서 함께 스캔하고, **ETF·ETN·스팩·우선주는 제외**합니다. 각 행에는 `code·name·market·close·changePct·cloud(위/안/아래/미형성)·turnover200bCount(52주 2,000억↑ 횟수)·foreignPosDays·foreignSum5d·organPosDays·organSum5d` 와 조건별 신호 값이 붙고, **★ 52주 2,000억↑ 기록 종목**은 표에서 강조됩니다.

1. **① `5m_buy` — 5분봉 ‘매수’ 수식 (100% 일치)**: 오분선 `A = (전일고가+전일저가+전일종가)/3 + 전일고가 - 전일저가`(피봇 R2), 상승률 `= (C/전일종가 - 1)×100`. 당일 첫 신호만: `V≥50,000`(5분봉 단일 거래량) & `C > O×1.01` & `C > 전일고가` & `RSI(14) ≥ 70` & `CrossUp(C, 오분선)` & `1 ≤ 상승률 ≤ 10`. → `signalTime·signalClose·rsi14·barVolume·r2`
2. **② `day_ab` — 일봉 A(피봇 R2) + B(기준선 26) 동시 돌파**: 일봉에서 `CROSSUP(C, A) AND CROSSUP(C, B)`, `B = (HIGHEST(H, 26) + LOWEST(L, 26)) / 2`. → `r2·kijun26`
3. **③ `5m_ab` — 5분봉 A + B 동시 돌파**: 당일 5분봉에서 `CROSSUP(C, A) AND CROSSUP(C, B)` (`B`는 26봉 기준선). → `signalTime·r2·kijun26`

결과는 `latest.json`·`history/{날짜}.json` 의 `conditionTables` 에 저장되고, 텔레그램에도 `📊 조건별 표 — ① N종목 / ② N종목 / ③ N종목` 과 `★ 2,000억↑` 종목명이 짧게 붙습니다.

### 종목 풀(스캔 대상)

네이버 증권 랭킹에서 시장별로 합칩니다(우선주·ETF·ETN·스팩 제외, 중복 제거).

- 거래대금 상위 100 (코스피/코스닥 각각)
- 시가총액 상위 50
- 상승률 상위 30
- 급등(up)·체결강도(quantTop) 상위 100 (조건별 표 스캔 범위 보강, v3 추가)

→ 보통 350종목 안팎을 1회 실행에 스캔합니다.

---

## 2. 폴더 구조

```
stock-extractor/
├── README.md                       이 파일
├── SETUP_GUIDE_GITHUB.md           비개발자용 설치 안내서
├── requirements.txt                추가 패키지 없음 (표준 라이브러리만)
├── .github/workflows/
│   └── extract.yml                 GitHub Actions 시간표 (평일 15:45·19:30 KST)
├── scripts/
│   └── extract.py                  수집·계산·저장·텔레그램 (한 파일)
└── docs/                           GitHub Pages 로 배포되는 앱 (빌드 없음)
    ├── index.html
    ├── styles.css                  딥네이비+골드, 다크/라이트 자동, 큰 글씨
    ├── app.js                      필터·날짜 선택·카드·📊 조건별 표 렌더링
    ├── manifest.json               PWA 설정
    ├── sw.js                       서비스워커 (데이터는 네트워크 우선)
    ├── icons/                      icon.svg · icon-512/192/180/32.png
    ├── .nojekyll
    └── data/
        ├── latest.json             가장 최근 결과
        ├── index.json              날짜 목록 (최근 30일)
        └── history/YYYY-MM-DD.json 날짜별 결과
```

---

## 3. 직접 실행해 보기 (컴퓨터)

파이썬 3.10 이상이면 됩니다. 추가 설치 없음.

```bash
python3 scripts/extract.py --data-dir docs/data
```

- 보통 2~3분 걸립니다. (종목 풀 약 350개 → 수급 통과 100여 개 → 차트 3종 + 5분봉 조건 스캔)
- 화면에 단계별 로그와 상위 종목이 출력됩니다.
- 결과는 `docs/data/latest.json`, `docs/data/history/{기준일}.json`, `docs/data/index.json` 에 저장됩니다.

앱 화면을 컴퓨터에서 미리 보려면:

```bash
cd docs && python3 -m http.server 8000
# 브라우저에서 http://localhost:8000
```

### 자주 쓰는 옵션

| 옵션 | 설명 |
|---|---|
| `--data-dir docs/data` | 결과 JSON 저장 폴더 |
| `--workers 6` | 동시에 요청하는 개수 (기본 6) |
| `--news-count 5` | 시황 헤드라인 개수 |
| `--limit-pool 30` | 테스트용: 종목 풀 앞 30개만 |
| `--no-telegram` | 텔레그램 전송 안 함 |
| `--telegram-dry-run` | 보내지 않고 메시지 내용만 출력 |
| `--history-keep 30` | 보관할 날짜 수 |

### 텔레그램 알림 (선택)

환경변수를 주면 추출 직후 요약을 보냅니다. 없으면 조용히 건너뜁니다.

```bash
TELEGRAM_BOT_TOKEN=123456:ABC... \
TELEGRAM_CHAT_ID=1234567890 \
PAGES_URL=https://내아이디.github.io/stock-extractor/ \
python3 scripts/extract.py --data-dir docs/data
```

메시지 내용: 기준일 · 코스피/코스닥 · 시황 헤드라인 1건 · 🎯 초입 수급 종목(근거 한 줄) · 🔥 최우선 종목(종가·등락률·배지) ·
📊 조건별 표 요약(① N종목 / ② N종목 / ③ N종목 + ★ 2,000억↑ 종목명) · 수급 통과 종목 수와 그 외 상위 몇 종목 · 앱 링크.

---

## 4. GitHub Actions 자동 실행

`.github/workflows/extract.yml`

- **시간표**: UTC `45 6 * * 1-5` (KST 15:45, 장 마감 직후) / UTC `30 10 * * 1-5` (KST 19:30, 저녁 확정), 월~금
- **수동 실행**: Actions 탭 → `종목 추출 자동 갱신` → `Run workflow`
- **권한**: `permissions: contents: write` — 결과 `docs/data` 변경분을 자동 커밋·푸시
- **금고(Secrets)**: `TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHAT_ID`, `PAGES_URL`(선택)
- **Pages**: Settings → Pages → Deploy from a branch → `main` / `/docs`

자세한 설정 순서는 [SETUP_GUIDE_GITHUB.md](SETUP_GUIDE_GITHUB.md)를 보세요.

---

## 5. 결과 JSON 구조 (`docs/data/latest.json`)

```jsonc
{
  "schema": 1,
  "generatedAt": "2026-12-28T09:08:06+09:00",   // 만들어진 시각
  "baseDate": "2026-12-28",                      // 주가 기준일 (마지막 거래일/장중)
  "flowDate": "2026-12-24",                      // 수급 데이터 기준일
  "market": {
    "KOSPI":  { "close": 5194.01, "change": -52.42, "changeRate": -1.0,  "status": "OPEN" },
    "KOSDAQ": { "close": 731.66,  "change": -5.57,  "changeRate": -0.76, "status": "OPEN" }
  },
  "news": [ { "title": "...", "press": "서울경제", "url": "https://n.news.naver.com/...", "datetime": "..." } ],
  "summary": { "scanned": 254, "flowPassed": 93, "earlyCount": 9, "topCount": 0, "counts": { "BOTH_5D": 1, "F_5D": 12, "O_5D": 40, "DUAL_FLOW_5D": 25, "EARLY_ENTRY": 9 } },
  "stocks": [
    {
      "code": "018880", "name": "한온시스템", "market": "KOSPI",
      "close": 3840, "change": -20, "changeRate": -0.52, "high15": false,
      "grade": "F_5D", "grades": ["F_5D", "DUAL_FLOW_5D"],
      "fDays": 5, "oDays": 4, "bothDays": 4,
      "earlyFlow": true, "bothStreak": 2, "sumStreak": 5,
      "early_entry": true, "early_entry_reason": "외인·기관 2일 연속 · 구름대 +10.1% · 5일 +5.3%",
      "cloud_gap_pct": 10.09, "ret_5d_pct": 5.35, "from_52w_high_pct": -35.35, "high52": 5940,
      "foreign5AmtEok": 97, "organ5AmtEok": 76,          // 5일 누적 순매수 대금(억원, 주식수×종가 근사)
      "flowDays": [ { "date": "2026-12-24", "fQty": 153941, "oQty": 94940, "fAmtEok": 6, "oAmtEok": 4 } ],
      "cloud": { "status": "ABOVE", "breakout": false, "top": 3488, "bottom": 3248 },
      "turnover": { "count2000": 16, "maxEok": 8780.0, "todayEok": 9.4, "ok2000": true },
      "weekly":  { "up": true, "ma5": 3684, "ma20": 3510 },
      "monthly": { "up": false, "ma5": 3509, "ma12": 3850 },
      "isTop": false, "badges": ["🎯 초입", "외인 5일↑", "기관 4/5일↑", "쌍끌이 4/5일", "외인·기관 2일 연속", "구름대 위", "2,000억↑ 16회", "주봉↑"],
      "naverUrl": "https://m.stock.naver.com/domestic/stock/018880/total"
    }
  ],
  "notes": ["..."]
}
```

`docs/data/index.json` 은 날짜별 목록(최신순, 최대 30일)입니다.

### 📊 조건별 표 데이터 (`conditionTables`)

```jsonc
"summary": { "scanned": 349, "flowPassed": 124, "earlyCount": 12, "topCount": 0,
             "condCounts": { "5m_buy": 12, "day_ab": 9, "5m_ab": 12 } },
"conditionTables": {
  "asOf": "2026-12-28T09:41:48+09:00", "date": "2026-12-28", "scanned": 349,
  "excluded": "ETF·ETN·스팩·우선주 제외",
  "tables": [
    {
      "id": "5m_buy", "badge": "①", "title": "5분봉 ‘매수’ 수식 (100% 일치)", "count": 12, "big200Count": 6,
      "rows": [
        {
          "code": "041460", "name": "한국전자인증", "market": "KOSDAQ",
          "close": 4875, "changePct": 0.52, "cloud": "위", "turnover200bCount": 0,
          "foreignPosDays": 4, "foreignSum5d": 33136, "organPosDays": 1, "organSum5d": -186704,
          "isBig200": false,
          "signalTime": "09:05", "signalClose": 5120, "rsi14": 87.6, "barVolume": 206393, "r2": 5037
        }
      ]
    },
    { "id": "day_ab", "rows": [ { "r2": 273167, "kijun26": 269500, "signalDate": "2026-12-28" } ] },
    { "id": "5m_ab", "rows": [ { "signalTime": "09:05", "r2": 10997, "kijun26": 10685 } ] }
  ]
}
```

- `cloud` 는 표시용 문자열 `위`/`안`/`아래`/`미형성` 입니다. (기존 `stocks[].cloud.status` 는 `ABOVE`/`IN`/`BELOW`)
- `foreignSum5d`·`organSum5d` 는 최근 5거래일 순매수 **주식수 합계**(+매수/−매도)이고, `foreignSum5dEok`·`organSum5dEok` 는 종가 환산 억원 근사치입니다.
- `5m_buy` 행은 `signalTime`(당일 첫 신호 봉), `signalClose`, `rsi14`, `barVolume`(신호 봉 거래량), `r2`(오분선), `retPct`(신호 당시 상승률)를 담습니다.
- v3 이전 날짜(`2026-12-24` 등)의 히스토리 파일에는 `conditionTables` 가 없고, 앱 표 탭에서 “아직 없음” 안내가 표시됩니다.

---

## 6. 조건을 바꾸고 싶을 때

`scripts/extract.py` 맨 위 상수만 고치면 됩니다.

| 상수 | 기본값 | 뜻 |
|---|---|---|
| `POOL_TRADE_VALUE` | 100 | 거래대금 상위 몇 개까지 스캔할지 |
| `POOL_MARKET_CAP` | 50 | 시가총액 상위 몇 개 |
| `POOL_GAINERS` | 30 | 상승률 상위 몇 개 |
| `TURNOVER_THRESHOLD` | `200_000_000_000` | 일 거래대금 기준 (2,000억원) |
| `TURNOVER_WINDOW` | 260 | 52주 거래일 수 |
| `FLOW_WINDOW` | 5 | 연속 순매수 일수 |
| `EARLY_FLOW_MIN_DAYS` / `EARLY_FLOW_MAX_DAYS` | 2 / 3 | 초입 수급 연속 일수 범위 |
| `EARLY_CLOUD_GAP_MAX_PCT` | +12.0 | 구름대 상단 대비 이격도 상한(%) |
| `EARLY_RET5_MAX_PCT` | +12.0 | 최근 5거래일 누적 상승률 상한(%) |
| `EARLY_FROM_HIGH_MAX_PCT` | -5.0 | 52주 최고가 대비 하한(%) |
| `COND_5M_BUY_MIN_VOLUME` | `50_000` | 조건① 5분봉 단일 거래량 하한(주) |
| `COND_5M_BUY_RSI_MIN` | 70.0 | 조건① 5분봉 RSI(14) 하한 |
| `COND_5M_BUY_RET_MIN_PCT` / `COND_5M_BUY_RET_MAX_PCT` | 1.0 / 10.0 | 조건① 상승률 범위(%) |
| `COND_MIDPERIOD` | 26 | 조건②③ 기준선 B 기간 |
| `COND_POOL_ACTIVE_SIZE` | 100 | 조건 스캔 보강용 급등·체결강도 상위 종목 수 |

- 최우선 기준을 바꾸려면 `main()` 안의 `is_top` 한 줄을 고치세요.
- 초입 수급 판정은 `main()` 안의 `early_entry` 계산과 위 `EARLY_*` 상수로 조절합니다.
- 구름대 계산은 `ichimoku_cloud(bars, shift=25)` 의 `shift` 기본값을 봅니다.

---

## 7. 데이터 출처와 한계

- 지수·수급·뉴스: `m.stock.naver.com` 공개 API
- 랭킹(거래대금·시가총액·상승률): `stock.naver.com` 공개 API / 급등·체결강도: `m.stock.naver.com/api/stocks/{up,quantTop}`
- 일봉·주봉·월봉: `fchart.stock.naver.com`
- 5분봉(조건별 표 ①②③·RSI): `api.stock.naver.com/chart/domestic/item/{code}/minute5` (당일 장중이면 지금까지의 봉 기준, 장 마감 후에는 그날 종가 기준)
- 5분봉 API의 `accumulatedTradingVolume` 필드는 실제로는 **그 5분봉의 거래량**으로 내려옵니다(봉별 합 = 그날 누적 거래량). 코드는 누적값으로 바뀌어 오는 경우까지 자동으로 차분해 처리합니다.
- 조건별 표는 실행 시점까지의 봉으로 계산합니다. **장중에 돌리면 아직 끝나지 않은 현재 5분봉**도 포함되므로, 같은 날 여러 번 돌리면 표 종목·신호 값이 조금씩 달라질 수 있습니다. (16:30·19:30 자동 실행은 장 마감 후 기준)
- **수급 금액**(억원)은 네이버가 주는 순매수 **주식수 × 그날 종가**로 계산한 근사치입니다.
- 장 마감 직후(16:30)에는 당일 수급이 아직 갱신되지 않아 전날 기준으로 계산될 수 있습니다.
  그때는 `flowDate`가 `baseDate`보다 이전으로 저장되고 앱 상단·메모에 표시됩니다.
- 상장 초기 종목은 구름대(최소 77거래일 필요)가 없어 `cloud`가 `null`일 수 있습니다.
- 이 저장소의 앱은 GitHub Pages 정적 파일이라 개인정보를 수집하지 않습니다. (텔레그램 토큰은 GitHub Secrets에만 있음)
