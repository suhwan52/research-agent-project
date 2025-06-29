"""
웹 검색 기반 AI 리서치 에이전트 (Web Search-based AI Research Agent)
===================================================================

키워드나 질문을 입력하면 웹 검색을 통해 정보를 수집하고
구조화된 리포트를 자동으로 생성해주는 AI 에이전트입니다.

Anthropic Claude API의 Tool Use(Function Calling) 패턴을 활용하여,
에이전트가 스스로 도구(검색·요약·리포트 생성)를 선택·호출하며
정보 수집부터 최종 리포트 작성까지의 파이프라인을 자동으로 수행합니다.

동작 흐름 (에이전트 루프):
  1. 사용자가 분석 주제 입력
  2. Claude에게 메시지 전송 (도구 목록 포함)
  3. Claude가 "어떤 도구를 쓸지" 판단 후 tool_use 반환
  4. execute_tool()이 해당 도구 실행 → 결과 반환
  5. 결과를 다시 Claude에게 전달
  6. 2~5 반복 (최대 MAX_STEPS회)
  7. Claude가 end_turn 반환 시 최종 답변 출력

사용 기술:
  - Python 3.8+
  - Anthropic Claude API (Tool Use / Function Calling)
  - Tavily Search API (실시간 웹 검색)

실행 전 환경변수 설정 (.env 파일 권장):
  ANTHROPIC_API_KEY="sk-ant-..."
  TAVILY_API_KEY="tvly-..."   # 없으면 목업(mock) 검색으로 자동 동작

실행:
  python ai_research_agent.py
  python ai_research_agent.py "국내 AI 스타트업 시장 현황"   # 주제를 인자로 전달
"""

import os
import sys
import json
from datetime import datetime

import anthropic
import requests

# .env 파일이 있으면 자동 로드 (python-dotenv). 없어도 동작.
try:
    from dotenv import load_dotenv

    load_dotenv()
except ImportError:
    pass


# ---------------------------------------------------------------------------
# 설정 (Configuration) - 환경변수에서 읽어옴. 코드에 키를 하드코딩하지 않는다.
# ---------------------------------------------------------------------------
MODEL = os.environ.get("CLAUDE_MODEL", "claude-sonnet-4-20250514")
MAX_STEPS = 10          # 무한 루프 방지: 에이전트 루프 최대 반복 횟수
MAX_TOKENS = 4096       # 응답당 최대 토큰
SEARCH_MAX_RESULTS = 5  # 웹 검색 결과 최대 개수

# API 키가 없거나 잘못됐을 때 traceback 대신 보여줄 친절한 안내 메시지
API_KEY_HELP = (
    "ANTHROPIC_API_KEY is not set. "
    "Please put your real key in the .env file. "
    "(https://console.anthropic.com)"
)


class MissingAPIKeyError(Exception):
    """API 키 미설정/플레이스홀더/인증 실패 시 발생. main()에서 안내 메시지로 처리."""


# ---------------------------------------------------------------------------
# 도구(Tool) 정의 - 에이전트가 사용할 기능들의 명세
#   Claude에게 "이런 도구들을 쓸 수 있어"라고 알려주는 명세서.
#   Claude는 이걸 보고 스스로 어떤 도구를 언제 호출할지 판단한다.
# ---------------------------------------------------------------------------
TOOLS = [
    {
        "name": "search_web",
        "description": (
            "인터넷에서 특정 키워드로 정보를 검색합니다. "
            "최신 뉴스, 트렌드, 통계 자료 등을 찾을 때 사용합니다."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "query": {
                    "type": "string",
                    "description": "검색할 키워드 또는 질문",
                },
                "category": {
                    "type": "string",
                    "enum": ["news", "research", "statistics", "general"],
                    "description": "검색 카테고리",
                },
            },
            "required": ["query"],
        },
    },
    {
        "name": "summarize_findings",
        "description": "수집된 정보들을 요약하고 핵심 인사이트를 추출합니다.",
        "input_schema": {
            "type": "object",
            "properties": {
                "topic": {
                    "type": "string",
                    "description": "요약할 주제",
                },
                "findings": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "요약할 정보 목록",
                },
            },
            "required": ["topic", "findings"],
        },
    },
    {
        "name": "generate_report",
        "description": "수집 및 분석된 정보를 바탕으로 최종 리포트를 생성합니다.",
        "input_schema": {
            "type": "object",
            "properties": {
                "title": {
                    "type": "string",
                    "description": "리포트 제목",
                },
                "sections": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "properties": {
                            "heading": {"type": "string"},
                            "content": {"type": "string"},
                        },
                    },
                    "description": "리포트 섹션 목록",
                },
            },
            "required": ["title", "sections"],
        },
    },
]


# ---------------------------------------------------------------------------
# 도구 실행 함수들 (실제 로직)
# ---------------------------------------------------------------------------
def search_web(query: str, category: str = "general") -> dict:
    """
    웹 검색 함수.

    TAVILY_API_KEY 환경변수가 있으면 Tavily API로 실제 검색을 수행하고,
    없으면 데모용 목업(mock) 데이터를 반환한다.
    """
    print(f"  🔎 검색 중: [{category}] {query}")

    tavily_key = os.environ.get("TAVILY_API_KEY")

    # 키가 없으면 목업 데이터로 대체 (API 키 없이도 흐름을 테스트할 수 있게)
    if not tavily_key:
        print("  ⚠️  TAVILY_API_KEY 미설정 → 목업 검색 결과 사용")
        return {
            "query": query,
            "category": category,
            "results": [
                f"[검색결과 1] '{query}'에 관한 최신 동향: "
                f"관련 시장이 연평균 25% 성장 중이며, 주요 기업들이 투자를 확대하고 있습니다.",
                f"[검색결과 2] '{query}' 전문가 분석: "
                f"핵심 기술의 발전으로 향후 몇 년간 빠르게 대중화될 것으로 전망됩니다.",
                f"[검색결과 3] '{query}' 사례 연구: "
                f"국내외 스타트업들이 이 분야에서 혁신적인 솔루션을 개발하고 있습니다.",
            ],
            "timestamp": datetime.now().isoformat(),
            "source": "mock",
        }

    # 실제 Tavily API 호출
    try:
        response = requests.post(
            "https://api.tavily.com/search",
            json={
                "api_key": tavily_key,
                "query": query,
                "max_results": SEARCH_MAX_RESULTS,
                "search_depth": "basic",
            },
            timeout=30,
        )
        response.raise_for_status()
        data = response.json()

        results = []
        for item in data.get("results", []):
            title = item.get("title", "")
            content = item.get("content", "")
            url = item.get("url", "")
            results.append(f"[{title}] {content} (출처: {url})")

        return {
            "query": query,
            "category": category,
            "results": results,
            "timestamp": datetime.now().isoformat(),
            "source": "tavily",
        }
    except requests.RequestException as exc:
        # 검색 실패 시에도 에이전트가 계속 진행할 수 있도록 에러를 결과에 담아 반환
        return {
            "query": query,
            "category": category,
            "results": [],
            "error": f"웹 검색 실패: {exc}",
            "timestamp": datetime.now().isoformat(),
            "source": "error",
        }


def summarize_findings(topic: str, findings: list) -> dict:
    """수집된 정보를 요약한다."""
    print(f"  📝 정보 요약 중: {topic} ({len(findings)}개 항목)")

    return {
        "topic": topic,
        "item_count": len(findings),
        "key_points": findings[:3] if len(findings) >= 3 else findings,
        "summary": (
            f"'{topic}'에 대한 {len(findings)}개의 정보를 분석한 결과, "
            f"해당 분야는 빠르게 성장하고 있으며 다양한 기회가 존재합니다."
        ),
    }


def generate_report(title: str, sections: list) -> dict:
    """최종 리포트를 생성하고 .txt 파일로 저장한다."""
    print(f"  📊 리포트 생성 중: {title}")

    report_lines = [
        f"\n{'=' * 60}",
        f"📄 {title}",
        f"생성일시: {datetime.now().strftime('%Y년 %m월 %d일 %H:%M')}",
        f"{'=' * 60}\n",
    ]

    for i, section in enumerate(sections, 1):
        report_lines.append(f"[{i}] {section.get('heading', '섹션')}")
        report_lines.append("-" * 40)
        report_lines.append(section.get("content", ""))
        report_lines.append("")

    report_text = "\n".join(report_lines)

    # 파일로 저장 (reports/ 폴더에 타임스탬프 파일명으로)
    os.makedirs("reports", exist_ok=True)
    filename = os.path.join(
        "reports", f"report_{datetime.now().strftime('%Y%m%d_%H%M%S')}.txt"
    )
    with open(filename, "w", encoding="utf-8") as f:
        f.write(report_text)

    return {
        "status": "success",
        "report": report_text,
        "saved_as": filename,
    }


# ---------------------------------------------------------------------------
# 도구 실행 라우터
#   Claude가 "이 도구를 써줘"라고 요청하면, 어떤 함수를 실행할지 연결해주는 중간 관리자.
# ---------------------------------------------------------------------------
def execute_tool(tool_name: str, tool_input: dict) -> str:
    """에이전트가 요청한 도구를 실행하고 결과를 문자열로 반환한다."""
    if tool_name == "search_web":
        result = search_web(**tool_input)
    elif tool_name == "summarize_findings":
        result = summarize_findings(**tool_input)
    elif tool_name == "generate_report":
        result = generate_report(**tool_input)
    else:
        result = {"error": f"알 수 없는 도구: {tool_name}"}

    return json.dumps(result, ensure_ascii=False, indent=2)


# ---------------------------------------------------------------------------
# 메인 에이전트 클래스
# ---------------------------------------------------------------------------
class ResearchAgent:
    """
    AI 리서치 에이전트.

    Anthropic의 Tool Use 기능을 활용하여
    자율적으로 정보를 수집하고 리포트를 생성한다.
    """

    SYSTEM_PROMPT = """당신은 전문 리서처 AI 에이전트입니다.

사용자가 요청한 주제에 대해 다음 단계로 체계적으로 분석하세요:
1. search_web 도구로 관련 정보를 2~3회 검색
2. summarize_findings 도구로 수집된 정보 요약
3. generate_report 도구로 최종 리포트 생성

항상 한국어로 응답하고, 체계적이고 전문적인 분석을 제공하세요."""

    def __init__(self):
        api_key = os.environ.get("ANTHROPIC_API_KEY", "")
        # 키가 없거나 .env.example의 플레이스홀더(sk-ant-xxxx...)를 그대로 둔 경우
        if not api_key or "xxxx" in api_key.lower():
            raise MissingAPIKeyError(API_KEY_HELP)

        self.client = anthropic.Anthropic(api_key=api_key)
        self.model = MODEL
        self.messages = []  # 대화 내용을 순서대로 저장하는 리스트

    def run(self, user_query: str) -> str:
        """
        에이전트 실행 메인 루프.

        에이전트가 스스로 판단하여 필요한 도구를 순서대로 호출하고,
        최종 답변을 생성할 때까지 반복한다.
        """
        print(f"\n🤖 AI 리서치 에이전트 시작")
        print(f"📌 분석 주제: {user_query}")
        print("-" * 50)

        # 첫 번째 메시지 추가
        self.messages.append({"role": "user", "content": user_query})

        step = 1
        while True:
            print(f"\n[Step {step}] Claude에게 요청 중...")

            try:
                response = self.client.messages.create(
                    model=self.model,
                    max_tokens=MAX_TOKENS,
                    system=self.SYSTEM_PROMPT,
                    tools=TOOLS,
                    messages=self.messages,
                )
            except anthropic.AuthenticationError:
                # 401: 키는 있지만 유효하지 않은 경우 → traceback 없이 안내
                raise MissingAPIKeyError(API_KEY_HELP)

            # 1) Claude가 최종 답변을 완성한 경우 → 루프 종료
            if response.stop_reason == "end_turn":
                final_answer = ""
                for block in response.content:
                    if hasattr(block, "text"):
                        final_answer = block.text

                print(f"\n{'=' * 50}")
                print("✅ 리서치 완료!")
                print(f"{'=' * 50}")
                print(final_answer)
                return final_answer

            # 2) Claude가 도구 사용을 요청한 경우 → 도구 실행 후 결과 전달
            elif response.stop_reason == "tool_use":
                # assistant의 응답(도구 호출 포함)을 대화 기록에 추가
                self.messages.append(
                    {"role": "assistant", "content": response.content}
                )

                # 모든 도구 호출 처리
                tool_results = []
                for block in response.content:
                    if block.type == "tool_use":
                        print(f"\n🔧 도구 호출: {block.name}")
                        result = execute_tool(block.name, block.input)
                        tool_results.append(
                            {
                                "type": "tool_result",
                                "tool_use_id": block.id,
                                "content": result,
                            }
                        )

                # 도구 실행 결과를 user 메시지로 추가 → 다시 루프
                self.messages.append({"role": "user", "content": tool_results})
                step += 1

                # 무한 루프 방지 (최대 MAX_STEPS 스텝)
                if step > MAX_STEPS:
                    print("⚠️  최대 스텝 수 초과")
                    break

            # 3) 예상치 못한 종료 사유
            else:
                print(f"예상치 못한 stop_reason: {response.stop_reason}")
                break

        return "에이전트 실행 완료"


# ---------------------------------------------------------------------------
# 실행 진입점
# ---------------------------------------------------------------------------
def main():
    print("=" * 60)
    print(" 🚀 AI 리서치 에이전트")
    print("    Anthropic Claude API + Tool Use 기반")
    print("=" * 60)

    # 에이전트 초기화 (키가 없거나 플레이스홀더면 안내 후 종료)
    try:
        agent = ResearchAgent()
    except MissingAPIKeyError as exc:
        print(f"\n❌ {exc}")
        sys.exit(1)

    # 분석할 주제 입력 (명령줄 인자 우선, 없으면 대화형 입력)
    if len(sys.argv) > 1:
        topic = " ".join(sys.argv[1:]).strip()
    else:
        print("\n분석할 주제를 입력하세요.")
        print("예시: '국내 AI 스타트업 시장 현황', '헬스케어 AI 트렌드'")
        topic = input("\n📌 분석 주제: ").strip()

    if not topic:
        topic = "국내 AI 에이전트 시장 현황과 창업 기회"
        print(f"기본 주제로 실행합니다: {topic}")

    # 에이전트에게 전달할 상세 지시문
    query = f"""다음 주제에 대해 심층 리서치를 수행하고 전문적인 분석 리포트를 작성해주세요:

주제: {topic}

다음 내용을 포함해주세요:
1. 시장 현황 및 규모
2. 주요 트렌드와 기술 동향
3. 주요 플레이어 및 경쟁 현황
4. 기회 및 위험 요인
5. 향후 전망 및 결론"""

    # 실행 중 인증 오류(401)가 나면 traceback 대신 안내 후 종료
    try:
        agent.run(query)
    except MissingAPIKeyError as exc:
        print(f"\n❌ {exc}")
        sys.exit(1)


if __name__ == "__main__":
    main()
