# LangChain AI Agents for QA

Step-by-step LangChain examples, from a first LLM call up to a **prompt-only agent framework**. The framework fetches user stories from Jira, writes test cases, runs them in a real browser with Playwright, and produces an HTML report.

## Start here

**To build your own agent**, copy [`13_Prompt_Only_Agent.py`](13_Prompt_Only_Agent.py) and change only the prompts.
The full guide is in **[framework/README.md](framework/README.md)**.

```python
from framework import run

run({
    "name":   "design",
    "output": "test_cases",    # what it returns
    "tools":  "none",          # what it can do: none | playwright | jira
    "role":   "You are a senior QA engineer.",
    "task":   "Write 3 test cases for: As a user, I want to log in...",
})
```

## Setup

```bash
bash install.sh                 # creates .venv, installs packages and Chromium
cp .env.example .env            # then fill in your API keys
```

On Windows PowerShell, activate the environment, then run any file from this folder:

```powershell
.venv\Scripts\Activate.ps1
python 13_Prompt_Only_Agent.py
```

At least one LLM key is required in `.env`, for example `DEEPSEEK_API_KEY`. Jira and app-login settings are only needed for the agents that use them. See [`.env.example`](.env.example).

## What's in this repo

| File | Topic |
|---|---|
| `01_hello_LC.py` | First LLM call with LangChain (Groq) |
| `02_DeepSeek_LC.py` | Using DeepSeek |
| `03_Ollama_LC.py` | Running a local model with Ollama |
| `06_Agent_parallel_VS_Sequential.py` | Running agent calls in parallel vs one after another |
| `07_LLM_LC_tool.py`, `08_Multiple_Tool_LC.py` | Agents with tools and memory |
| `09_Multiple_tool.py` | Web search and web page tools |
| `11_Playwright_AIAgent_Orch_Lvl_1.py` | Browser agent: login scenarios with a scenario-wise HTML report |
| `12_Full_E2E_Playwright_LangChainAIAGENT.py` | Browser agent: full end-to-end purchase flow |
| **`13_Prompt_Only_Agent.py`** | **The template: agents written as prompts only** |
| `14_FetchJira_CreateTestcase_Execute.py` | Jira story → test cases → browser execution |
| `Agent_Template.py` | Earlier single-file template (replaced by 13) |
| [`framework/`](framework/) | The reusable engine, output formats, report, and tools (Playwright, Jira) |

## Security

- `.env` is git-ignored: never commit real keys.
- Login credentials are typed through `${APP_USERNAME}` / `${APP_PASSWORD}` placeholders and masked in every tool reply and report, so the AI model never sees them.
- `reports/` and `screenshots/` are git-ignored because they can contain Jira or application data.
