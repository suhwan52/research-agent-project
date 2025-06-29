# 자율 리서치 에이전트 (Autonomous Research Agent)

> English → [README.md](README.md)

![Python](https://img.shields.io/badge/Python-3.8+-3776AB?logo=python&logoColor=white)
![Claude API](https://img.shields.io/badge/Anthropic-Claude_API-D97757?logo=anthropic&logoColor=white)
![Tavily](https://img.shields.io/badge/Tavily-Search_API-6E56CF)
![License](https://img.shields.io/badge/License-MIT-green.svg)

주제를 입력하면 스스로 웹 검색을 계획하고, 수집한 내용을 요약한 뒤, 구조화된 리포트를 작성하는 자율 리서치 에이전트입니다. 전 과정이 자기주도적인 멀티스텝 에이전트 루프로 돌아갑니다.

**2025년 3월 개인 프로젝트로 제작.** 에이전트 프레임워크(LangChain, LlamaIndex 등)를 전혀 쓰지 않고, Claude의 tool-use(function-calling) API 위에 직접 만들었습니다 — Python, Anthropic SDK, 그리고 손으로 짠 제어 루프가 전부입니다. 프레임워크가 감춰버리는 에이전트 루프의 실제 동작 원리를 밑바닥부터 만들어보며 이해하는 것이 목표였습니다.

---

## 무엇을 하는가

`"엔비디아 2025년 1분기 실적"` 같은 주제를 주면, 에이전트가 스스로:

1. 무엇을 검색할지 판단하고 웹 검색을 여러 번 수행합니다 (Tavily API).
2. 수집한 정보를 핵심 요점으로 요약합니다.
3. 여러 섹션으로 구성된 구조화된 리포트를 생성하고 파일로 저장합니다.

검색 횟수, 검색 쿼리, 그리고 리포트를 쓰기에 충분한 정보가 모였는지의 판단 — 이 모든 것을 하드코딩된 절차가 아니라 **모델이 직접** 결정합니다.

---

## 동작 원리

핵심은 Claude API를 반복 호출하며 모델의 `stop_reason`에 반응하는 평범한 `while` 루프입니다. 모델에게 도구 명세(JSON Schema)를 전달하면, 모델이 각 스텝에서 어떤 도구를 호출할지 선택하고, 루프는 요청된 도구를 실행해 결과를 다시 대화에 넣어줍니다. "사고 → 행동 → 관찰"(ReAct 스타일) 사이클을 손으로 구현한 버전입니다.

```
1. 사용자가 리서치 주제를 입력.
2. 주제 + 도구 명세를 Claude API에 전송.
3. Claude 응답:
      stop_reason == "tool_use"  -> 도구를 호출하고 싶음
      stop_reason == "end_turn"  -> 작업 완료, 최종 답변 반환
4. tool_use인 경우:
      - Claude의 도구 호출을 대화 기록에 추가
      - execute_tool()(도구 라우터)로 도구 실행
      - 도구 실행 결과를 다시 대화에 추가
      - 2번으로 돌아감
5. end_turn이 나오거나 MAX_STEPS(루프 가드)에 도달할 때까지 반복.
```

루프가 세상에 대해 아는 모든 정보는 매 턴마다 커지는 `messages` 리스트에 명시적으로 담깁니다 — 이것이 에이전트에게 스텝 간 기억을 부여합니다.

### 아키텍처

```mermaid
flowchart TD
    A["👤 사용자: 리서치 주제"] --> B["ResearchAgent.run()<br/>(에이전트 루프)"]
    B -->|"messages + TOOLS"| C["Claude API<br/>다음 행동 선택"]
    C -->|"stop_reason = tool_use"| D["execute_tool()<br/>(도구 라우터)"]
    C -->|"stop_reason = end_turn"| E["📄 최종 리포트 반환<br/>+ reports/*.txt 저장"]
    D --> T["search_web · Tavily API (없으면 목업)<br/>summarize_findings · 핵심 요약<br/>generate_report · 리포트 생성"]
    T -->|"도구 결과를 messages에 추가"| B
```

### 세 가지 도구

| 도구 | 하는 일 | 연결 대상 |
| --- | --- | --- |
| `search_web` | 키워드로 웹 검색 | Tavily Search API (키 없으면 목업 데이터로 폴백) |
| `summarize_findings` | 수집 결과를 핵심 요점으로 압축 | 내부 처리 |
| `generate_report` | 최종 멀티섹션 리포트 생성 및 저장 | `reports/*.txt` 기록 |

### 설계 노트

- **의도적으로 프레임워크 없이.** 에이전트 루프, 도구 스키마, 도구 라우터, 메시지 상태 관리 전부를 직접 작성했습니다. 에이전트 프레임워크가 추상화해 감추는 것들을 일부러 작고 읽기 쉽게 구현했습니다.
- **신호 기반 제어 흐름.** 루프는 오직 Claude의 `stop_reason`으로 분기하며, `MAX_STEPS` 가드로 무한 루프를 방지합니다.
- **목업 폴백.** `TAVILY_API_KEY`가 없으면 `search_web`이 목업 결과를 반환해, Anthropic 키만으로도 전체 에이전트 루프를 시연·테스트할 수 있습니다.
- **하드코딩된 비밀정보 없음.** 모든 API 키는 환경변수 / 로컬 `.env` 파일에서 읽으며, `.env`는 git에서 제외됩니다.

---

## 설치 및 사용법

### 1. 설치

```bash
git clone https://github.com/suhwan52/research-agent-project.git
cd research-agent-project
pip install -r requirements.txt
```

### 2. API 키 설정

템플릿을 복사해 본인의 키를 채워넣으세요:

```bash
cp .env.example .env
```

```dotenv
ANTHROPIC_API_KEY=sk-ant-...   # 필수  (https://console.anthropic.com/)
TAVILY_API_KEY=tvly-...        # 선택  (https://app.tavily.com/) — 생략 시 목업 검색 사용
```

`.env`는 git에서 제외되므로 키가 커밋되지 않습니다.

### 3. 실행

```bash
# 대화형 — 주제를 직접 입력
python ai_research_agent.py

# 또는 주제를 인자로 전달
python ai_research_agent.py "국내 AI 스타트업 시장 현황"
```

생성된 리포트는 `reports/report_YYYYMMDD_HHMMSS.txt`에 저장됩니다.

---

## 실행 예시

`python ai_research_agent.py "엔비디아 2025년 1분기 실적"` 실행 시 아래와 같은 트레이스가 나옵니다 (검색 쿼리와 스텝 수는 에이전트가 스스로 결정합니다):

```text
[Step 1] calling Claude...
  tool call: search_web   -> [research] 엔비디아 2025 1분기 데이터센터 매출
[Step 2] calling Claude...
  tool call: search_web   -> [news] 엔비디아 2025 1분기 AI 칩 시장 점유율
[Step 3] calling Claude...
  tool call: summarize_findings   (6 items)
[Step 4] calling Claude...
  tool call: generate_report
[Step 5] calling Claude...
  research complete.
```

저장된 리포트의 일부:

```text
============================================================
 엔비디아 2025년 1분기 실적 — 분석 리포트
============================================================

[1] 시장 현황
------------------------------------------------------------
- 글로벌 AI 칩 시장 전년 대비 50% 이상 성장 전망
- 데이터센터 GPU 시장에서 엔비디아 점유율 80% 이상
- 생성형 AI와 LLM 훈련 수요 급증

[3] 경쟁 현황
------------------------------------------------------------
- 엔비디아: AI 훈련/추론 시장 80% 이상 점유
- AMD: MI300X 시리즈로 점유율 확보 시도
- 인텔: Gaudi 3로 진입, 현재까지 영향은 제한적
```

> 위는 예시 출력입니다. 검색 쿼리와 리포트 내용은 입력 주제에 따라 매 실행마다 달라집니다.

---

## 사용 기술

- Python 3.8+
- [Anthropic Claude API](https://docs.claude.com/) — tool use / function calling
- [Tavily Search API](https://tavily.com/) — 실시간 웹 검색
- `requests`, `python-dotenv`

---

## 프로젝트 구조

```
research-agent-project/
├── ai_research_agent.py   # 에이전트 전체: 클래스, 도구, 루프
├── requirements.txt       # 의존성
├── .env.example           # 환경변수 템플릿
├── .gitignore
├── LICENSE                # MIT
└── README.md
```

---

## 라이선스

MIT — [LICENSE](LICENSE) 참고.
