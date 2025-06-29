# Autonomous Research Agent

> 한국어 문서 → [README.ko.md](README.ko.md)

![Python](https://img.shields.io/badge/Python-3.8+-3776AB?logo=python&logoColor=white)
![Claude API](https://img.shields.io/badge/Anthropic-Claude_API-D97757?logo=anthropic&logoColor=white)
![Tavily](https://img.shields.io/badge/Tavily-Search_API-6E56CF)
![License](https://img.shields.io/badge/License-MIT-green.svg)

An autonomous research agent that takes a topic, plans its own web searches, summarizes what it finds, and writes a structured report — driven by a self-directed, multi-step agent loop.

**Built in March 2025 as a personal project.** It was written directly on top of Claude's tool-use (function-calling) API, with **no agent framework** (no LangChain, no LlamaIndex, etc.) — just Python, the Anthropic SDK, and a hand-written control loop. The goal was to understand how an agent loop actually works underneath the frameworks, by building one from scratch.

---

## What it does

Give it a topic like `"NVIDIA Q1 2025 earnings"` and it will, on its own:

1. Decide what to search for and run several web searches (via the Tavily API).
2. Summarize the collected findings into key points.
3. Generate a structured, multi-section report and save it to disk.

The model — not hard-coded procedure — decides how many searches to run, what queries to use, and when it has enough information to write the report.

---

## How it works

The core is a plain `while` loop that keeps calling the Claude API and reacting to the model's `stop_reason`. The model is given a set of tool specifications (as JSON Schema) and chooses which tool to call at each step; the loop executes the requested tool and feeds the result back. This is a hand-rolled version of the "reason → act → observe" (ReAct-style) cycle.

```
1. User provides a research topic.
2. The topic + tool specs are sent to the Claude API.
3. Claude responds:
      stop_reason == "tool_use"  -> it wants to call a tool
      stop_reason == "end_turn"  -> it has finished, return the answer
4. If tool_use:
      - append Claude's tool call to the conversation
      - run the tool via execute_tool() (the tool router)
      - append the tool result back into the conversation
      - go to step 2
5. Repeat until end_turn, or until MAX_STEPS is reached (loop guard).
```

Everything the loop knows about the world is passed explicitly in the `messages` list, which grows on each turn — this is what gives the agent memory across steps.

### Architecture

```mermaid
flowchart TD
    A["👤 User: research topic"] --> B["ResearchAgent.run()<br/>(agent loop)"]
    B -->|"messages + TOOLS"| C["Claude API<br/>decides next action"]
    C -->|"stop_reason = tool_use"| D["execute_tool()<br/>(tool router)"]
    C -->|"stop_reason = end_turn"| E["📄 Final report<br/>+ saved to reports/*.txt"]
    D --> T["search_web · Tavily API (mock fallback)<br/>summarize_findings · condense results<br/>generate_report · write report"]
    T -->|"tool results appended to messages"| B
```

### The three tools

| Tool | What it does | Backed by |
| --- | --- | --- |
| `search_web` | Runs a keyword web search | Tavily Search API (falls back to mock data if no key) |
| `summarize_findings` | Condenses collected results into key points | In-process logic |
| `generate_report` | Builds the final multi-section report and saves it | Writes `reports/*.txt` |

### Design notes

- **No framework, on purpose.** The agent loop, the tool schemas, the tool router, and the message-state management are all written by hand. It's a deliberately small, readable implementation of what agent frameworks abstract away.
- **Signal-driven control flow.** The loop branches purely on Claude's `stop_reason`, with a `MAX_STEPS` guard to prevent runaway loops.
- **Mock fallback.** If `TAVILY_API_KEY` is not set, `search_web` returns mock results so the full agent loop can be demoed and tested with only an Anthropic key.
- **No hard-coded secrets.** All API keys are read from environment variables / a local `.env` file, which is git-ignored.

---

## Setup & Usage

### 1. Install

```bash
git clone https://github.com/suhwan52/research-agent-project.git
cd research-agent-project
pip install -r requirements.txt
```

### 2. Configure API keys

Copy the template and fill in your own keys:

```bash
cp .env.example .env
```

```dotenv
ANTHROPIC_API_KEY=sk-ant-...   # required  (https://console.anthropic.com/)
TAVILY_API_KEY=tvly-...        # optional  (https://app.tavily.com/) — omit to use mock search
```

`.env` is git-ignored, so your keys are never committed.

### 3. Run

```bash
# Interactive — you'll be prompted for a topic
python ai_research_agent.py

# Or pass the topic as an argument
python ai_research_agent.py "State of the domestic AI startup market"
```

The generated report is written to `reports/report_YYYYMMDD_HHMMSS.txt`.

---

## Example run

Running `python ai_research_agent.py "NVIDIA Q1 2025 earnings"` produces a trace like this (the agent chooses the queries and the number of steps itself):

```text
[Step 1] calling Claude...
  tool call: search_web   -> [research] NVIDIA Q1 2025 data center revenue
[Step 2] calling Claude...
  tool call: search_web   -> [news] NVIDIA Q1 2025 AI chip market share
[Step 3] calling Claude...
  tool call: summarize_findings   (6 items)
[Step 4] calling Claude...
  tool call: generate_report
[Step 5] calling Claude...
  research complete.
```

And a section of the saved report:

```text
============================================================
 NVIDIA Q1 2025 Earnings — Analysis Report
============================================================

[1] Market Overview
------------------------------------------------------------
- Global AI-chip market projected to grow >50% year over year
- NVIDIA holds 80%+ share of the data-center GPU market
- Demand surge driven by generative AI and LLM training

[3] Competitive Landscape
------------------------------------------------------------
- NVIDIA: 80%+ share of AI training/inference
- AMD: pursuing share with the MI300X series
- Intel: entering with Gaudi 3, limited impact so far
```

> This is illustrative output; the queries and report content vary with every run depending on the input topic.

---

## Tech stack

- Python 3.8+
- [Anthropic Claude API](https://docs.claude.com/) — tool use / function calling
- [Tavily Search API](https://tavily.com/) — real-time web search
- `requests`, `python-dotenv`

---

## Project structure

```
research-agent-project/
├── ai_research_agent.py   # the whole agent: class, tools, and loop
├── requirements.txt       # dependencies
├── .env.example           # environment-variable template
├── .gitignore
├── LICENSE                # MIT
└── README.md
```

---

## License

MIT — see [LICENSE](LICENSE).
