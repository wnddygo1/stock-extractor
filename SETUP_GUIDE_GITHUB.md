# 📈 수급 종목 추출기 — GitHub에 올려서 매일 자동으로 받아 보기 (초보자용 안내서)

이 안내서만 차근차근 따라 하시면 됩니다. 순서대로 하시고, 단계마다 **✅ 확인** 표시가 나오면 다음으로 넘어가세요.

---

## 먼저, 이 앱이 하는 일 (30초 설명)

- 평일 **오후 4시 30분**과 **저녁 7시 30분**(한국시간)이 되면, GitHub 안의 **자동 일꾼(Actions)**이 혼자 깨어나요.
- 네이버 금융에서 오늘의 시황 기사·코스피/코스닥 지수와 **거래대금·시가총액·상승률·급등·체결강도 상위 350여 종목**을 읽어요.
- 그중 **최근 5거래일 동안 외국인과 기관이 계속 사들인 종목**을 골라내고,
  - 일목균형표 **구름대**(위·돌파·안·아래)
  - 52주(260거래일) 안에 일 거래대금 **2,000억원 이상** 횟수
  - **주봉·월봉** 상승 추세
  - 당일 등락률(+15% 이상 표시)
  를 계산해요.
- 그러면서 **수급이 2~3거래일째 붙기 시작하고 구름대를 막 돌파한 초입 종목**(`🎯 초입 수급`)을 맨 먼저 보여 줘요.
- 같은 실행에서 **📊 조건별 표 3종**도 뽑아 날짜별로 쌓아 둬요 (ETF·ETN·스팩 제외).
  - ① **5분봉 ‘매수’ 수식**(100% 일치) — 오분선(피봇 R2) 첫 돌파 + 봉거래량 5만↑ + 양봉 1%↑ + 전일고가↑ + RSI(14) 70↑ + 상승률 1~10%
  - ② **일봉 A(피봇 R2) + B(기준선 26) 동시 돌파** (`CROSSUP(C, A) AND CROSSUP(C, B)`)
  - ③ **5분봉 A + B 동시 돌파** — 당일 5분봉에서 같은 수식
- 결과를 **앱 화면**(아이폰 홈 화면에 추가해서 사용)에 써 두고, **텔레그램**으로 "오늘의 초입 수급·최우선 종목"과 조건별 표 요약을 보내 줘요.
- 다음 날이 되면 어제 결과는 날짜 선택기로 다시 볼 수 있게 남아 있어요(최근 30일).

> 비유로 말하면
> - **저장소(Repository)** = 내 물건을 넣어 두는 **서류함**
> - **커밋(Commit)** = 서류함에 "지금 상태로 저장" 누르기
> - **Actions / Workflow** = 서류함에 붙어 있는 **자동 일꾼**과 **일하는 시간표**
> - **GitHub Pages** = 서류함 안의 `docs` 폴더를 인터넷 주소로 보여 주는 **진열 창**
> - **Secrets** = 비밀번호·토큰을 넣어 두는 **금고**

---

## 준비물

- [ ] 컴퓨터(윈도우 또는 맥) — **컴퓨터로 하는 걸 추천**해요. (폰만 있으면 파일 올리기가 아주 번거로워요)
- [ ] 이 안내서와 함께 받은 **`stock-extractor-github-20261228.zip`** 파일
- [ ] GitHub 무료 계정 (1단계에서 만듦)
- [ ] 아이폰에 설치된 **텔레그램** 앱
- [ ] 인터넷 연결
- 예상 시간: **25~40분**

---

## 0단계. 압축 풀기 (1분)

1. `stock-extractor-github-20261228.zip` 파일을 바탕화면 같은 쉬운 곳에 두고 **압축을 풀어요**.
2. `stock-extractor` 폴더가 생기고, 그 안에 이런 것들이 있어요.

```
stock-extractor/
├── README.md                     ← 앱 설명서
├── SETUP_GUIDE_GITHUB.md         ← 지금 읽고 있는 이 안내서
├── requirements.txt              ← 추가 설치 목록 (비어 있음)
├── scripts/
│   └── extract.py                ← 종목을 뽑아내는 핵심 일꾼
├── docs/                         ← 휴대폰에 보여 줄 앱 화면
│   ├── index.html, styles.css, app.js
│   ├── manifest.json, sw.js
│   ├── icons/                    ← 앱 아이콘
│   └── data/                     ← 지금까지 뽑아 둔 결과(미리 채워져 있음)
└── .github/
    └── workflows/
        └── daily_extract.yml     ← 자동 일꾼의 시간표
```

3. ⚠️ **`.github`처럼 점(.)으로 시작하는 폴더는 컴퓨터가 기본으로 숨겨요.**
   - **윈도우**: 파일 탐색기 → 위쪽 `보기` → `표시` → **숨긴 항목** 체크
   - **맥**: Finder에서 **Command + Shift + .** (마침표) 누르면 숨긴 파일이 보여요

---

## 1단계. GitHub 무료 가입 (5분)

1. 브라우저를 열고 `https://github.com` 에 들어가요.
2. 오른쪽 위 **Sign up** 버튼을 눌러요.
3. 차례대로 입력해요.
   - **Email**: 자주 쓰는 이메일
   - **Password**: 비밀번호(영문·숫자·기호 섞어서)
   - **Username**: 영문·숫자로 된 내 아이디(예: `mijeong-park70`) — 나중에 주소에 들어가요
   - 나라/지역 선택 → 이메일 수신 동의는 안 눌러도 돼요
4. **Continue** → 퍼즐 맞추기(로봇이 아님을 확인) → **Create account**
5. 이메일로 온 **8자리 숫자 코드**를 입력해요.
6. "Welcome to GitHub" 같은 화면이 나오면, 무료로 계속할 수 있는 버튼
   (**Continue for free** / **Skip personalization**)을 눌러요.

✅ **확인**: 오른쪽 위에 내 동그란 프로필 아이콘이 보이고, 로그인이 된 상태예요.

---

## 2단계. 새 저장소(서류함) 만들고 파일 올리기 (10분)

1. 오른쪽 위 **`+`** 버튼 → **New repository** 클릭.
2. 아래처럼 채워요.
   - **Repository name**: `stock-extractor`
   - **Description**: 비워 두셔도 돼요.
   - **Public** 선택 — ⚠️ 꼭 Public이어야 무료로 Pages(앱 주소)를 만들 수 있어요.
   - README·.gitignore·license 같은 체크박스는 **아무것도 체크하지 마세요.**
3. 맨 아래 **Create repository** 클릭.
4. 새로 나온 화면에서 "…**uploading an existing file**" 이라는 **파란 링크**를 찾아 클릭해요.
5. 압축을 푼 `stock-extractor` 폴더를 열고, 그 **안에 있는 모든 파일과 폴더**를 한꺼번에 선택해서
   (윈도우 `Ctrl + A`, 맥 `Command + A`) 업로드 화면의 점선 상자에 **끌어다 놓아요**.
   - ⚠️ `.github` 폴더가 보이는지 꼭 확인하세요. 안 보이면 0단계 3번(숨긴 항목 보기)을 먼저 해요.
   - `stock-extractor` 폴더 자체가 아니라 **그 안의 내용물**을 올리는 거예요.
     (업로드 목록 맨 위에 `README.md`, `SETUP_GUIDE_GITHUB.md`가 보여야 정상)
6. 목록이 길게 뜨고 업로드가 끝나면, 아래로 스크롤해서 **Commit changes** 버튼을 눌러요.
   (초록색 `Commit changes…` 버튼이 보이면 눌러서 확인, 다시 Commit)
7. 파일이 20개쯤 되어서 업로드에 몇십 초 걸릴 수 있어요. 창을 닫지 말고 기다려요.

✅ **확인**: 저장소 첫 화면에 `README.md`, `SETUP_GUIDE_GITHUB.md`, `docs`, `scripts`, `.github/workflows` 가 보이면 성공!
- 맨 위 탭에 **Actions** 가 보이면 자동 일꾼도 잘 올라간 거예요.

### 2-보 (안전장치). `.github/workflows/daily_extract.yml` 이 안 올라갔을 때만

`.github` 폴더가 숨겨져 있어서 빠졌다면, 아래 방법으로 **한 개 파일만** 직접 만들어요.

1. 저장소 화면 → **Add file** → **Create new file**
2. 파일 이름 칸에 아래를 **그대로** 입력:
   `.github/workflows/daily_extract.yml`
   (슬래시 `/`를 치면 자동으로 폴더가 나뉘어요)
3. 이 안내서 맨 아래 **부록 A**의 코드 전체를 복사해서 본문에 붙여넣어요.
4. 오른쪽 위 **Commit changes…** → **Commit changes**
5. **Actions** 탭 → 왼쪽에 **일일 종목 추출**이 보이면 성공!

---

## 3단계. 앱 주소 만들기(GitHub Pages) + 아이폰 홈 화면에 추가 (5분)

1. 저장소 위쪽 탭에서 **Settings** 클릭.
2. 왼쪽 메뉴에서 **Pages** 클릭.
3. **Build and deployment** 에서
   - **Source**: `Deploy from a branch` 선택
   - **Branch**: `main` (또는 `master`) 선택, 옆의 폴더는 **`/docs`** 선택 → **Save**
4. **1~3분 기다린 뒤** 페이지를 새로 고침(F5)해요.
   위쪽에 아래 같은 주소가 나오면 성공이에요.
   `Your site is live at https://{내 아이디}.github.io/stock-extractor/`
   → 옆의 **Visit site** 를 눌러 열어 봐요.
   (처음에는 1~2분 더 걸려서 404가 보일 수 있어요. 그럴 땐 1분 뒤 새로 고침)
5. **아이폰 Safari**로 그 주소를 열어요. (카카오톡이나 네이버 앱 안에서 열지 말고 꼭 **Safari**로!)
6. Safari 아래쪽 **공유 버튼**(네모에 화살표 ↑) → 목록을 내려 **홈 화면에 추가** → 오른쪽 위 **추가**
7. 홈 화면에 생긴 **종목추출기** 아이콘을 눌러 열어요.

✅ **확인**: 앱에 **기준일 2026.12.28 (월) 장중 · 수급 2026.12.24 기준**, 코스피/코스닥 지수, 종목 카드가 바로 보여요.
(미리 채워 둔 데이터가 들어 있어서 첫날부터 빈 화면이 아니에요)

---

## 4단계. 텔레그램 봇 만들고 금고(Secrets)에 넣기 (10분)

### 4-1. 봇 만들기 — BotFather

1. 텔레그램 앱 → 돋보기(검색) → **`@BotFather`** 검색 → 아래 **Start**.
2. 채팅창에 **`/newbot`** 이라고 입력해 보내요.
3. 봇 이름을 물어봐요 → 아무거나(한글 가능). 예: `미정 주식 알림`
4. 봇 사용자 이름(username)을 물어봐요 → **영문·숫자, 끝이 `bot`** 이어야 해요.
   예: `mijeong_stock_bot` (이미 쓰는 이름이면 `mijeong_stock_2026_bot` 처럼 뒤에 숫자를 붙여요)
5. 축하 메시지와 함께 **토큰(token)** 이 나와요. `7654321:AAH...` 처럼 긴 영문·숫자예요.
   - 이게 **봇의 비밀번호**예요. 화면 캡처를 남에게 보여 주지 마세요.
   - 길게 눌러 **복사**해 컴퓨터 메모장에 잠깐 붙여 둬요.

### 4-2. 봇과 대화 시작 (꼭 해야 해요!)

1. BotFather가 준 봇 주소(`t.me/내봇이름_bot`)를 누르거나, 텔레그램 검색에서 방금 만든 봇을 찾아요.
2. **Start** 버튼(또는 `/start` 입력) → 봇이 인사해요.
   - 봇은 **내가 먼저 말을 걸어야** 나에게 메시지를 보낼 수 있어요.

### 4-3. 내 텔레그램 숫자 아이디(Chat ID) 확인

1. 텔레그램 검색에서 **`@userinfobot`** (또는 `@getmyid_bot`) 클릭 → **Start**.
2. 바로 답장으로 오는 숫자가 내 Chat ID 예요. 예: `Id: 1234567890`
   - 이 숫자를 메모장에 복사해 둬요.

### 4-4. GitHub 금고(Secrets)에 넣기

1. 저장소 → **Settings** → 왼쪽 **Secrets and variables** → **Actions**
2. **New repository secret** 버튼 클릭
3. 첫 번째 비밀:
   - **Name**: `TELEGRAM_BOT_TOKEN`
   - **Secret**: 4-1에서 복사한 **토큰** 붙여넣기 → **Add secret**
4. 두 번째 비밀:
   - **Name**: `TELEGRAM_CHAT_ID`
   - **Secret**: 4-3에서 복사한 **숫자 아이디** 붙여넣기 → **Add secret**
5. (권장) 세 번째 비밀:
   - **Name**: `PAGES_URL`
   - **Secret**: 3단계에서 받은 내 앱 주소 `https://{내 아이디}.github.io/stock-extractor/` → **Add secret**
   - 이 주소가 있으면 텔레그램 메시지 맨 아래에 "👉 앱에서 전체 보기" 링크가 붙어요.

⚠️ **Name은 대문자·밑줄까지 정확히!** 띄어쓰기 없이 입력하세요.

✅ **확인**: Secrets 목록에 방금 만든 이름 2~3개가 보여요. (값은 비밀이라 다시 보이지 않는 게 정상)

### 4-5. 첫 실행 — 'Run workflow' 버튼

1. 저장소 위쪽 **Actions** 탭 클릭.
2. "Workflows aren't being run…" / **"I understand my workflows, go ahead and enable them"** 초록 버튼이 나오면 눌러요.
3. 왼쪽 목록에서 **일일 종목 추출** 클릭.
4. 오른쪽 위 **Run workflow** 드롭다운 → 초록색 **Run workflow** 버튼 클릭.
5. 1~2분 기다린 뒤 새로 고침(F5)해요. 실행 목록에 노란 점 → **초록 체크 ✓** 로 바뀌면 성공!
   (목록을 눌러 들어가면 `python scripts/extract.py` 로그를 볼 수 있어요)
6. 텔레그램에 **"📈 12월 28일 종목 추출 결과 …"** 메시지가 도착하면 끝!
7. 앱을 다시 열고 화면을 아래로 당겨 새로 고침(또는 Safari 새로 고침)하면 최신 결과로 바뀌어요.

---

## 5단계. 매일 자동으로 오는지 확인하기

- **시간표**: 평일(월~금) **16:30**, **19:30** 한국시간 — 하루 두 번이에요.
  - 1차(16:30): 장 마감 직후 수급 빠른 확인 / 2차(19:30): 정규장 확정치·마감 정리
- GitHub는 사람이 몰리는 시간에 **몇 분~몇십 분 늦게** 실행될 수 있어요. (정시 보장은 없어요)
- **주말·공휴일**은 휴장이라 직전 거래일 결과가 그대로 유지돼요.
- 확인 방법: **Actions** 탭 → **일일 종목 추출** → 날짜·시간 옆 표시
  - **초록 체크 ✓** = 성공 (데이터 자동 저장 + Pages 자동 갱신 + 텔레그램 발송)
  - **빨간 X** = 실패 → 눌러서 들어간 뒤 오른쪽 위 **Re-run jobs** → **Re-run failed jobs** 로 다시 실행
    (대부분 네이버가 잠깐 막힌 일시적 문제라, 다시 돌리면 됩니다)

---

## 자주 겪는 문제 (FAQ)

**Q. Actions 탭에 '일일 종목 추출'이 안 보여요.**
→ `.github/workflows/daily_extract.yml` 파일이 빠진 거예요. 위 **2-보**대로 파일을 직접 만들어 주세요.

**Q. Pages 주소를 열었는데 404가 나와요.**
→ Settings → Pages 에서 Branch `main`(또는 `master`) / 폴더 `/docs` 가 맞는지 확인하고, 1~3분 뒤 새로 고침해 보세요. 파일 올린 직후에는 활성화에 시간이 조금 걸려요.

**Q. 앱이 어제 날짜 그대로예요.**
→ 자동 실행은 커밋이 끝난 뒤 Pages에 배포되기까지 1분 정도 더 걸려요. Safari에서 새로 고침하거나 앱을 껐다 켜 보세요. 날짜 선택기에서 다른 날짜를 골랐다가 '최신'으로 돌아와도 됩니다.

**Q. 텔레그램 알림이 안 와요.**
→ 순서대로 확인: ① 봇과 `/start` 대화를 했는지 ② Secret 이름이 `TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHAT_ID` 로 정확한지 ③ Chat ID에 숫자만 넣었는지 ④ Actions 실행이 초록 체크인지(로그에 `[telegram] 전송 성공` 확인) ⑤ 텔레그램에서 봇을 차단/음소거하지 않았는지.

**Q. 토큰을 실수로 남에게 보여 줬어요.**
→ 텔레그램에서 `@BotFather` → `/revoke` 로 새 토큰을 받고, GitHub의 `TELEGRAM_BOT_TOKEN` Secret 값을 **Update** 하면 돼요.

**Q. 오늘 결과가 며칠 전 날짜로 보여요.**
→ 장 마감 직후에는 그날 수급이 아직 반영되지 않아 전날 확정치로 계산될 수 있어요. 그래서 저녁 7시 30분 실행이 있어요. 앱 상단에 "수급 ○○ 기준"이 따로 표시돼요.

**Q. 처음 올린 화면의 날짜가 오늘이 아니에요.**
→ 이 zip에는 만든 날의 데이터(2026.12.28 장중 · 수급 2026.12.24 기준)가 미리 들어 있어서 그래요. Actions가 한 번 돌면 그때 최신 데이터로 바뀌어요.

---

## 앱 화면 사용법 (미리 알아 두기)

- 맨 위: 기준일, **코스피/코스닥 지수**, **오늘의 시황** 헤드라인(2건 + '더 보기')
- 요약 알약: `스캔 349종목` · `수급 통과 124종목` · `🎯 초입 12종목` · `🔥 최우선 0종목` · `📊 표 ①12 · ②9 · ③12`
- **날짜** 선택 칸: 지난 결과 다시 보기(최근 30일) — 종목 카드·조건별 표 모두 같은 날짜를 따라 바뀌어요
- **보기 탭**: `종목 카드` | `📊 조건별 표`
  - `종목 카드` — 기존 카드 목록 (아래 필터 버튼과 함께 사용)
  - `📊 조건별 표` — 그 날짜에 쌓인 3개 표(① 5분봉 매수 · ② 일봉 A+B · ③ 5분봉 A+B)를 가로로 스크롤하며 봐요. 종목명 칸은 왼쪽에 고정되고, 각 행에 현재가·등락·구름대(위/안/아래)·52주 2,000억↑ 횟수·외인/기관 5일 수급·신호 시각/RSI/오분선·A·B 값을 보여 줘요. **★ 52주 2,000억↑ 기록 종목**은 강조 배경으로 표시돼요. (v3 이전 날짜는 ‘아직 없음’ 안내가 나와요)
- **필터 버튼** (`종목 카드` 탭):
  - `전체` — 수급 조건을 하나라도 통과한 모든 종목 (맨 위에 `🎯 초입` 종목이 먼저 나와요)
  - `🎯 초입 수급` — **수급 2~3거래일째** + **구름대 상단에서 +12% 이내**(막 돌파한 자리) + 최근 5일 상승률 +12% 이하 + 52주 고점 대비 -5% 이상 아래인 **초입 종목**
  - `🔥 최우선` — 외국인·기관 **5거래일 연속 동반 순매수** + **구름대 위**(돌파 포함)
  - `외인 5일↑` — 외국인이 5거래일 연속 순매수
  - `기관 5일↑` — 기관이 5거래일 연속 순매수
  - `구름대 위` — 종가가 일목균형표 구름대 위
  - `+15% 급등` — 전일 대비 +15% 이상
- **종목 카드**: 종가·등락률, 배지(예: `🎯 초입`, `외인·기관 2일 연속`, `구름대 돌파`, `2,000억↑ 12회`, `주봉↑`, `월봉↑`), 초입 근거 한 줄(예: `🎯 외인·기관 2일 연속 · 구름대 +2.0% · 5일 +7.0%`), 외국인·기관 5일 누적 금액, 당일 거래대금, 구름대 상단 대비 이격%, 5일 누적 수익률, 52주 고점 대비%, 구름대 상단~하단, 주봉·월봉 추세
- **최근 5거래일 수급 자세히 보기**: 날짜별 외국인·기관 순매수 주식수와 환산금액
- **네이버 증권에서 보기**: 그 종목의 네이버 증권 페이지로 이동
- 오른쪽 위 🌙/☀️ 버튼: 다크·라이트 화면 바꾸기 (처음에는 아이폰 설정을 따라가요)

---

## 멈추거나 지우고 싶을 때

- **잠시 멈추기**: Actions → 일일 종목 추출 → 오른쪽 위 `…` → **Disable workflow**
- **텔레그램 알림만 끄기**: Settings → Secrets → `TELEGRAM_BOT_TOKEN` 삭제(또는 값 Update)
- **Pages 끄기**: Settings → Pages → **Unpublish site**
- **전부 지우기**: Settings 맨 아래 Danger Zone → **Delete this repository** (되돌릴 수 없어요)

---

## 용어 미니 사전

| 낯선 말 | 쉬운 말 |
|---|---|
| 저장소 (Repository) | 내 파일을 넣어 두는 서류함 |
| 커밋 (Commit) | "지금 상태로 저장" 버튼 |
| Actions / Workflow | 정해진 시간에 일하는 자동 일꾼 / 그 일하는 시간표 |
| Secrets | 비밀번호·토큰을 넣어 두는 금고 |
| GitHub Pages | 저장소 안 `docs` 폴더를 인터넷 주소로 보여 주는 진열 창 |
| Run workflow | 자동 일꾼을 지금 한 번 당겨서 실행하는 버튼 |
| 홈 화면에 추가 (PWA) | 웹사이트를 앱처럼 아이콘으로 여는 기능 |

---

## 부록 A. `.github/workflows/daily_extract.yml` 전체 내용 (2-보용)

```yaml
# 매일 자동으로 국내 주식 수급·차트 종목을 추출하는 자동 일꾼
#
#   - 평일 한국시간 16:30 (1차, 장 마감 직후)  : UTC 07:30
#   - 평일 한국시간 19:30 (2차, 정규장 확정)    : UTC 10:30
#   - Actions 탭의 'Run workflow' 버튼으로 언제든 수동 실행 가능
#
# 실행 후 docs/data/ 가 바뀌면 자동으로 커밋·푸시되어 GitHub Pages 앱이 바로 갱신됩니다.
name: 일일 종목 추출

on:
  schedule:
    # UTC 기준. 한국시간(KST) = UTC + 9
    - cron: '30 7 * * 1-5'    # KST 16:30 (월~금)
    - cron: '30 10 * * 1-5'   # KST 19:30 (월~금)
  workflow_dispatch: {}        # GitHub 화면에서 손으로 실행하는 버튼

permissions:
  contents: write              # docs/data 변경분을 커밋·푸시하기 위해 필요

concurrency:
  group: daily-stock-extract
  cancel-in-progress: false

jobs:
  extract:
    runs-on: ubuntu-latest
    timeout-minutes: 20

    steps:
      - name: 1) 저장소 파일 내려받기
        uses: actions/checkout@v4

      - name: 2) 파이썬 설치
        uses: actions/setup-python@v5
        with:
          python-version: '3.12'

      - name: 3) 필요 패키지 설치 (표준 라이브러리만 사용하면 비어 있음)
        run: |
          python -m pip install --upgrade pip
          if [ -f requirements.txt ]; then pip install -r requirements.txt; fi

      - name: 4) 종목 추출 실행 + 텔레그램 알림
        env:
          TELEGRAM_BOT_TOKEN: ${{ secrets.TELEGRAM_BOT_TOKEN }}
          TELEGRAM_CHAT_ID: ${{ secrets.TELEGRAM_CHAT_ID }}
          PAGES_URL: ${{ secrets.PAGES_URL }}
        run: python scripts/extract.py --data-dir docs/data

      - name: 5) 바뀐 데이터를 저장소에 커밋·푸시 (GitHub Pages 자동 갱신)
        run: |
          git config --global user.name "github-actions[bot]"
          git config --global user.email "41898282+github-actions[bot]@users.noreply.github.com"
          git add docs/data
          if git diff --cached --quiet; then
            echo "변경된 데이터가 없습니다. 커밋을 건너뜁니다."
          else
            git commit -m "data: 종목 추출 결과 자동 갱신 ($(TZ=Asia/Seoul date +'%Y-%m-%d %H:%M KST'))"
            git push
          fi
```

---

## 부록 B. 한눈에 보는 전체 순서

1. zip 압축 풀기 (숨긴 항목 보기 켜기)
2. GitHub 가입
3. 새 저장소 `stock-extractor` (Public) 만들고 파일 전부 업로드 → Commit
4. Settings → Pages → `main` + `/docs` → Save → 주소 확인 → 아이폰 Safari로 열고 홈 화면에 추가
5. @BotFather로 봇 만들기 → 봇과 `/start` → @userinfobot으로 Chat ID 확인
6. Settings → Secrets and variables → Actions 에 `TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHAT_ID`(권장 `PAGES_URL`) 등록
7. Actions → 일일 종목 추출 → **Run workflow** → 초록 체크 ✓ → 텔레그램 알림 확인 🎉
