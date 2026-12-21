# 매일 아침 5:30 카카오톡 브리핑

컴퓨터가 꺼져 있어도 **GitHub Actions(무료 클라우드)**가 매일 아침 **05:30 (KST)**에 실행되어:
1. 양산 날씨(기온·강수확률·미세먼지)
2. 주식시장 시황(코스피·코스닥·S&P500·나스닥·다우·반도체·원/달러·비트코인)
3. AI 뉴스(국내·글로벌)
4. 글로벌 핫토픽(Google Trends 한국·미국 + Hacker News 인기글 — X 유료 API 무료 대안)
5. 주요 뉴스(한국·세계)

를 모아 **모바일용 웹 리포트(GitHub Pages)**로 만들고, **카카오톡 '나와의 채팅'**으로 **핵심 요약(200자 이내) + [전체 브리핑 보기] 버튼**을 보냅니다.

---

## 설정 순서 (한 번만 하면 됩니다)

### 1단계: GitHub 저장소 만들기 & 파일 올리기
1. [GitHub](https://github.com)에 로그인하고 **New repository**를 만듭니다.
   - 이름 예: `morning-kakao-briefing`
   - **Public**으로 설정해야 무료 GitHub Pages를 쓸 수 있습니다. (시크릿 키는 공개되지 않으니 안전합니다!)
2. 이 폴더의 파일들을 저장소에 올립니다. (웹 화면에서 **Add file → Upload files**로 드래그 앤 드롭해도 됩니다. 단, `.github/workflows/morning-briefing.yml` 경로가 그대로 유지되어야 합니다!)
3. 저장소 **Settings → Pages**에서:
   - Source: `Deploy from a branch`
   - Branch: `main` / `/docs` 선택 후 **Save**
   - 생성되는 주소(`https://<내아이디>.github.io/morning-kakao-briefing/`)를 메모해 둡니다.

---

### 2단계: 카카오 개발자 센터(Kakao Developers) 앱 설정
1. [Kakao Developers](https://developers.kakao.com/) 로그인 → **내 애플리케이션 → 애플리케이션 추가하기**.
2. **앱 설정 → 앱 키**에서 **REST API 키**를 복사해 둡니다.
3. **앱 설정 → 플랫폼 → Web 플랫폼 등록**에서 **1단계의 기본 도메인**을 등록합니다.
   - 예: `https://<내아이디>.github.io` (뒤에 저장소 이름 빼고 도메인만!)
   - 이걸 등록해야 카카오톡의 **[전체 브리핑 보기]** 버튼이 GitHub Pages로 연결됩니다.
4. **제품 설정 → 카카오 로그인**:
   - 활성화 설정: **ON**
   - Redirect URI 등록: `https://localhost:3000`
5. **제품 설정 → 카카오 로그인 → 동의항목**:
   - **카카오톡 메시지 전송 (`talk_message`)**을 **선택 동의**(또는 필수 동의)로 활성화합니다.
6. *(선택)* **제품 설정 → 카카오 로그인 → 보안**에서 Client Secret을 켜뒀다면 그 값도 메모합니다. (꺼져 있으면 생략)

---

### 3단계: 최초 `KAKAO_REFRESH_TOKEN` 발급 (1회)
- **Python이 있는 경우**: 터미널에서 아래를 실행해 안내대로 브라우저 로그인 후 발급받습니다.
  ```bash
  python scripts/get_kakao_token.py
  ```
- **Python이 없는 경우** (브라우저 + 무료 환경):
  1. 아래 주소에서 `{REST_API_KEY}`를 바꿔 브라우저에 접속해 로그인/동의합니다:
     ```
     https://kauth.kakao.com/oauth/authorize?client_id={REST_API_KEY}&redirect_uri=https://localhost:3000&response_type=code&scope=talk_message
     ```
  2. 연결할 수 없는 페이지가 뜨더라도 **주소창의 `code=` 뒤에 있는 긴 문자열**을 복사합니다.
  3. Git Bash/PowerShell 등에서 아래 요청으로 `refresh_token`을 받습니다:
     ```powershell
     Invoke-RestMethod -Method Post -Uri "https://kauth.kakao.com/oauth/token" -Body @{
       grant_type="authorization_code"
       client_id="여기에_REST_API_KEY"
       redirect_uri="https://localhost:3000"
       code="여기에_복사한_CODE"
     }
     ```
     응답의 `refresh_token` 값을 복사해 둡니다!

---

### 4단계: GitHub Secrets 등록
저장소 **Settings → Secrets and variables → Actions → New repository secret**에서 아래 항목을 추가합니다:

| Secret 이름 | 필수 | 값 |
|---|---|---|
| `KAKAO_REST_API_KEY` | 필수 | 카카오 REST API 키 |
| `KAKAO_REFRESH_TOKEN` | 필수 | 3단계에서 발급받은 `refresh_token` |
| `KAKAO_CLIENT_SECRET` | 선택 | 카카오 보안 설정(Client Secret) 켰을 때만 |
| `GH_PAT` | 권장 | 카카오 토큰 만료 1개월 전 **자동 갱신 저장**용 GitHub Fine-grained Personal Access Token (이 저장소의 `Secrets: Read and write` 권한) |

> `GH_PAT`을 등록해 두면 카카오 리프레시 토큰이 갱신될 때 자동으로 GitHub Secret이 교체되어 반자동/무중단으로 계속 동작합니다!

---

### 5단계: 테스트 실행
1. GitHub 저장소 상단 **Actions** 탭 → 왼쪽 **Morning Kakao Briefing** → **Run workflow** 클릭.
2. 성공하면 약 1분 내로 **카카오톡('나와의 채팅')**에 브리핑 메시지가 도착합니다!
3. 이후부터는 PC가 꺼져 있어도 **매일 아침 5:30(한국시간)** 무렵 자동 실행됩니다. *(GitHub Actions 무료 스케줄 특성상 서버가 바쁠 때 몇 분 정도 지연될 수 있습니다.)*

---

## 참고 / 커스터마이징
- **날씨 지역 변경**: `.github/workflows/morning-briefing.yml`의 `WEATHER_LOCATION_NAME`, `WEATHER_LAT`, `WEATHER_LON` 수정 (기본값: 양산시청 `35.3386, 129.0386`).
- **발송 시간 변경**: `.github/workflows/morning-briefing.yml`의 `cron: '30 20 * * *'` (UTC 기준 → KST에서 9시간을 빼면 됩니다. 예: 오전 6시 = `'0 21 * * *'`).
- **지난 브리핑 보관**: `docs/archive/YYYY-MM-DD.html`에 자동 저장되며, 최근 14일치가 리포트 하단에 표시됩니다.
