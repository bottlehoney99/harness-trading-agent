# Harness API/파이프라인 연동 가이드

이 프로젝트에서 Harness는 매매 판단 엔진이 아니라 운영 레이어입니다.

역할 분리는 다음과 같습니다.

- Python trading agent: 데이터 수집, 로컬 LLM 분석, 주문 후보 생성, 리스크 검사
- 한국투자증권 API: 모의투자/실전투자 주문 전송
- Harness: 스케줄, 수동 승인, 로그, 시크릿, 알림, 감사 추적

## 권장 구조

```text
Harness Scheduled Trigger
  -> Harness Delegate
  -> scripts/run_harness_cycle.ps1
  -> python -m trade_agent harness-run
  -> JSON result artifact
  -> Harness Manual Approval
  -> approved paper-order execution
  -> daily/weekly/monthly briefing
```

## 사전 준비

1. Harness 계정을 만든다.
2. Harness Delegate를 로컬 PC, 사설망 서버, 또는 VPS에 설치한다.
3. Delegate가 실행되는 머신에 Python 3.10 이상과 Ollama를 설치한다.
4. 이 저장소를 Delegate가 접근 가능한 위치에 둔다.
5. Harness Secret 또는 환경변수로 API 키를 등록한다.

필요한 환경변수:

```powershell
KIS_ENV=demo
KIS_APP_KEY=...
KIS_APP_SECRET=...
KIS_ACCOUNT_NO=...
KIS_ACCOUNT_PRODUCT_CODE=01
NAVER_CLIENT_ID=...
NAVER_CLIENT_SECRET=...
DART_API_KEY=...
KRX_API_KEY=...
```

주문 전송 관련 환경변수는 처음에는 넣지 마십시오.

```powershell
KIS_ENABLE_API_ORDERS=YES_I_UNDERSTAND
KIS_ENABLE_REAL_ORDERS=YES_I_UNDERSTAND
```

위 값은 모의투자 주문 전송을 실제 API에 연결한 뒤, 별도 승인 절차를 만든 다음에만 사용합니다.

## Harness 파이프라인 단계

### 1. Analyze 단계

Delegate에서 분석만 실행합니다. 이 단계는 모의 계좌 체결도 하지 않습니다.

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File scripts/run_harness_cycle.ps1 `
  -BriefingPeriod all `
  -UseLocalLlm
```

결과 JSON은 기본적으로 `artifacts/harness_cycle_YYYYMMDD_HHMMSS.json`에 저장됩니다.

### 2. Manual Approval 단계

Harness Manual Approval stage를 추가합니다.

승인자가 확인해야 할 항목:

- `strategy_reports`: 매수/매도/보류 판단
- `execution_reports`: 수동 승인 필요 여부
- `risk_limits`: 총 투자금 100만원 제한과 주문 한도
- `briefings`: 일일/주간/월별 요약과 다음 계획

### 3. Approved Paper Execution 단계

승인 후 모의 계좌 체결까지 실행합니다.

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File scripts/run_harness_cycle.ps1 `
  -BriefingPeriod all `
  -UseLocalLlm `
  -ApprovePaperOrders
```

현재 단계에서는 로컬 `PaperBroker` 체결입니다. 한국투자증권 모의투자 주문 API 전송은 별도 실행 어댑터 연결 후 활성화해야 합니다.

## 하루 3회 스케줄

권장 실행 시간은 KST 기준입니다.

- 09:20: 장 초반 급변동 이후
- 11:20: 오전 추세 확인
- 14:50: 장 마감 전 리스크 점검

Harness Scheduled Trigger는 Cron 기반입니다. Harness 문서상 UTC 기준 실행과 timezone 설정 조건을 확인해야 합니다. KST를 UTC로 바꾸면 다음과 같습니다.

- 09:20 KST -> 00:20 UTC
- 11:20 KST -> 02:20 UTC
- 14:50 KST -> 05:50 UTC

## Harness API로 외부에서 트리거

Harness Custom Trigger를 만들면 Webhook URL로 파이프라인을 시작할 수 있습니다.

```powershell
$env:HARNESS_CUSTOM_TRIGGER_URL="https://app.harness.io/pipeline/api/webhook/custom/..."
powershell -File scripts/trigger_harness_webhook.ps1 -BriefingPeriod all -UseLocalLlm
```

이 방식은 외부 스케줄러나 로컬 작업 스케줄러에서 Harness 파이프라인을 시작할 때 사용합니다.

## 보안 원칙

- Harness API key는 서비스 계정 토큰을 우선 사용합니다.
- API key/token은 저장소에 넣지 않습니다.
- 실전투자 주문 권한은 별도 Harness 프로젝트/파이프라인으로 분리합니다.
- 실전투자 전에는 최소 1개월 이상 모의투자 결과를 검토합니다.
- 로컬 LLM이 주문 API 키를 직접 보거나 호출하지 못하게 합니다.

## 공식 문서

- Harness API keys: https://developer.harness.io/docs/platform/automation/api/add-and-manage-api-keys/
- Harness Scheduled Triggers: https://developer.harness.io/docs/platform/triggers/schedule-pipelines-using-cron-triggers/
- Harness Manual Approval: https://developer.harness.io/docs/platform/approvals/adding-harness-approval-stages
- Harness Delegate: https://developer.harness.io/docs/platform/delegates/delegate-concepts/delegate-overview/
- Harness Custom Triggers: https://developer.harness.io/docs/platform/triggers/trigger-deployments-using-custom-triggers
