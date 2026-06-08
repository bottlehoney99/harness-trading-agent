# 국내주식 로컬 LLM 트레이딩 에이전트

Local LLM과 여러 분석 에이전트를 활용해 국내주식을 분석하고, 리스크 가드와 수동 승인을 거친 뒤 모의투자 또는 한국투자증권 API 주문으로 연결하는 실험용 AI 트레이딩 에이전트입니다.

기본 실행은 **paper trading / dry-run / manual approval**입니다. `--approve-paper-orders`를 붙이지 않으면 모의 계좌에서도 체결하지 않습니다.

## 현재 요구사항

- 시장: 국내주식
- 후보군: 코스피200, 코스닥150
- 브로커/API: 한국투자증권 Open API
- 뉴스/공시/시장 데이터: 네이버 검색 API, DART 공시, KRX 데이터
- 매매 시간: 하루 3회 내외, 변동성이 큰 시간대 우선
- 총 투자금 한도: 1,000,000원 이하
- 실행 방식: 처음엔 모의투자 + 수동 승인
- LLM: 로컬 LLM, 기본 Ollama API 호환
- 브리핑: 일일, 주간, 월별 트레이드 결과와 다음 계획 보고

## 프로젝트 구조

- `trade_agent/harness.py`: 뉴스, 주가분석, 전략종합, 실행, 피드백 에이전트 오케스트레이션
- `trade_agent/kis.py`: 한국투자증권 국내주식 REST API 클라이언트
- `trade_agent/news.py`: 네이버 뉴스 검색 API, DART 공시 수집 및 뉴스 점수화
- `trade_agent/krx.py`: KRX Open API 호출 클라이언트
- `trade_agent/universe.py`: 코스피200/코스닥150 후보군 로더
- `trade_agent/reporting.py`: 일일/주간/월별 결과와 다음 계획 브리핑 에이전트
- `trade_agent/schedule.py`: 변동성 중심 매매 시간대 제안
- `data/sample_kr_prices.csv`: 국내주식 하네스 실행용 샘플 가격 데이터
- `data/sample_news.json`: 뉴스 분석 샘플 데이터
- `data/universe_kr_sample.csv`: 코스피200/코스닥150 후보군 샘플
- `docs/requirements.md`: 확정 요구사항과 운영 안전장치

## 빠른 실행

수동 승인 대기 모드:

```powershell
python -m trade_agent harness-run --data data/sample_kr_prices.csv --news data/sample_news.json
```

모의 체결까지 승인:

```powershell
python -m trade_agent harness-run --approve-paper-orders
```

로컬 LLM 사용:

```powershell
ollama pull llama3.1:8b
python -m trade_agent harness-run --use-local-llm --model llama3.1:8b
```

Harness Delegate/파이프라인에서 실행:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File scripts/run_harness_cycle.ps1 -BriefingPeriod all -UseLocalLlm
```

## 24시간 상주 실행

백그라운드 에이전트 시작:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File scripts/start_24h_agent.ps1
```

## 다른 PC에서 전체 프로그램 실행

실행할 PC에서 저장소를 내려받습니다.

```powershell
git clone https://github.com/bottlehoney99/harness-trading-agent.git
cd harness-trading-agent
```

대상 PC에 Python 3.10 이상과 Ollama를 설치한 뒤 준비 스크립트를 실행합니다.

```powershell
powershell -NoProfile -ExecutionPolicy Bypass `
  -File scripts/setup_target_pc.ps1 `
  -Model llama3.1:8b `
  -InstallStartupTask
```

즉시 한 번 분석한 뒤 24시간 상주:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass `
  -File scripts/start_24h_agent.ps1 `
  -Model llama3.1:8b `
  -RunNow
```

Ollama 없이 규칙 기반으로 먼저 실행:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File scripts/start_24h_agent.ps1 -WithoutLocalLlm -RunNow
```

상태 확인:

```powershell
powershell -File scripts/status_24h_agent.ps1
```

안전하게 중지:

```powershell
powershell -File scripts/stop_24h_agent.ps1
```

Windows 로그인 시 자동 시작 등록:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File scripts/install_24h_startup_task.ps1
```

상주 프로세스는 계속 실행되지만 주문은 자동 승인하지 않습니다. 평일 `09:20`, `11:20`, `14:50`에 분석하고, 장 마감 후 일일·주간·월간 브리핑을 생성합니다.

기본 Ollama API 주소는 `http://localhost:11434/api/chat`입니다.

## 외부 API 설정

한국투자증권:

```powershell
$env:KIS_ENV="demo"
$env:KIS_APP_KEY="발급받은_앱키"
$env:KIS_APP_SECRET="발급받은_앱시크릿"
$env:KIS_ACCOUNT_NO="계좌번호_앞8자리"
$env:KIS_ACCOUNT_PRODUCT_CODE="01"
```

네이버/DART/KRX:

```powershell
$env:NAVER_CLIENT_ID="네이버_클라이언트_ID"
$env:NAVER_CLIENT_SECRET="네이버_클라이언트_SECRET"
$env:DART_API_KEY="DART_인증키"
$env:KRX_API_KEY="KRX_인증키"
python -m trade_agent harness-run --live-news
```

한국투자증권 API 주문 전송은 기본 차단입니다. 모의투자 API 주문이라도 아래 값이 있어야 전송됩니다.

```powershell
$env:KIS_ENABLE_API_ORDERS="YES_I_UNDERSTAND"
```

실전투자 주문은 추가로 아래 값이 필요합니다.

```powershell
$env:KIS_ENV="real"
$env:KIS_ENABLE_REAL_ORDERS="YES_I_UNDERSTAND"
```

## 테스트

```powershell
python -m unittest discover -s tests
```

## 참고 자료

- 한국투자증권 Open API 샘플: https://github.com/koreainvestment/open-trading-api
- 네이버 뉴스 검색 API: https://developers.naver.com/docs/serviceapi/search/news/news.md
- OpenDART 개발가이드: https://opendart.fss.or.kr/guide/main.do?apiGrpCd=DS001
- KRX Open API: https://openapi.krx.co.kr/contents/OPP/DATA/OPPDATA002.jsp
- Ollama API: https://docs.ollama.com/api
- Harness 연동 가이드: docs/harness_integration.md
