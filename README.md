# LangChain AI Agents for QA

Step-by-step LangChain examples, from a first LLM call up to a **prompt-only agent framework**. The framework fetches user stories from Jira, writes test cases, runs them in a real browser with Playwright, and produces an HTML report.

With the framework you build an agent, or a chain of agents, by writing **prompts only**. No LangChain code, no loops, no report code. [`13_Prompt_Only_Agent.py`](13_Prompt_Only_Agent.py) is the template: copy it, change the prompts, run it. The [`framework/`](framework/) folder does everything else: it calls the AI model, runs the tools, handles crashes, passes results from one agent to the next, and writes reports.

```
  13_Prompt_Only_Agent.py  (you write this)          framework/  (written once, reused)
 ┌────────────────────────────────┐              ┌──────────────────────────────────┐
 │ AGENT_1 = {name, output,       │              │ picks the AI model                │
 │            tools, role, task}  │   run(...)   │ loads the tools                   │
 │ AGENT_2 = {...}                │ ───────────▶ │ forces the output format          │
 │ WORKFLOW = [AGENT_1, AGENT_2]  │              │ runs each agent, crash-safe       │
 └────────────────────────────────┘              │ hands results to the next agent   │
                                                 │ writes reports/ + screenshots/    │
                                                 └──────────────────────────────────┘
```

## Contents

1. [Folder layout](#1-folder-layout)
2. [One-time setup](#2-one-time-setup)
3. [Quick start](#3-quick-start-run-the-template)
4. [An agent is one dict](#4-an-agent-is-one-dict)
5. [The agents in the template](#5-the-agents-in-the-template)
6. [Recipes](#6-recipes)
7. [Output formats](#7-output-formats-output)
8. [Tool sets](#8-tool-sets-tools)
9. [Credentials stay secret](#9-credentials-stay-secret)
10. [Reports](#10-reports)
11. [Troubleshooting](#11-troubleshooting)
12. [Lesson files](#12-lesson-files)

---

## 1. Folder layout

```
LangChain/                         ← run everything from this folder
├── README.md                      ← this file
├── 13_Prompt_Only_Agent.py        ← the template: copy it for every new agent
├── 01_…py … 14_…py                ← lesson files (see section 12)
├── install.sh                     ← one-time setup script
├── .env.example                   ← copy to .env and fill in
├── .env                           ← your API keys, app URL/login, Jira (never committed)
├── framework/
│   ├── agent_framework.py         ← the engine
│   ├── 10_Structured_Output.py    ← output formats (what an agent returns)
│   ├── scenario_report.py         ← the HTML test report
│   ├── jenkins/
│   │   └── Jenkins_Setup_LangChain_Pipeline.pdf  ← run any agent from Jenkins (setup guide + pipeline script)
│   └── tools/
│       ├── playwright_tools.py    ← "tools": "playwright"  (real browser)
│       ├── jira_tools.py          ← "tools": "jira"        (read Jira issues)
│       └── tools_template.py      ← copy it to make a new tool file
├── reports/                       ← created when you run: HTML + JSON (never committed)
└── screenshots/                   ← created when you run (never committed)
```

**Rule:** save your agent files directly in `LangChain/`, next to `framework/`. A file inside a subfolder can't find `framework/`.

---

## 2. One-time setup

**Option A: the setup script** (Git Bash, uses [uv](https://docs.astral.sh/uv/))

```bash
bash install.sh                 # creates .venv, installs packages and Chromium
cp .env.example .env            # then fill in your keys
```

**Option B: by hand** (PowerShell)

```powershell
cd C:\AI_Course_Details\Agents\LangChain
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install langchain langgraph langchain-deepseek python-dotenv requests pydantic playwright
playwright install chromium
copy .env.example .env
```

If PowerShell refuses to activate the venv, run this once, then activate again:
```powershell
Set-ExecutionPolicy -Scope CurrentUser RemoteSigned
```

Then fill in `.env`. You only need the lines for what your agents use:

| Setting | Needed for | Example |
|---|---|---|
| `DEEPSEEK_API_KEY` | Always (the AI model) | `sk-...` |
| `DEEPSEEK_MODEL` | Optional | `deepseek-chat` |
| `LLM_PROVIDER` | Optional: `deepseek` (default), `groq` or `gemini` | `deepseek` |
| `APP_URL` | Browser agents, when the story has no URL | `https://myapp.example.com/login` |
| `APP_USERNAME`, `APP_PASSWORD` | Browser agents that log in | your **test** account |
| `JIRA_BASE_URL`, `JIRA_EMAIL`, `JIRA_API_TOKEN` | Jira agents | `https://your-site.atlassian.net` |
| `JIRA_ISSUE_KEY` | Jira: one story | `PROJ-123` |
| `JIRA_JQL` | Jira: several stories (used first when set) | `project = PROJ AND issuetype = Story` |

---

## 3. Quick start: run the template

```powershell
.venv\Scripts\Activate.ps1          # once per terminal
python 13_Prompt_Only_Agent.py
```

Or open the file in VS Code and press ▶. First select the `.venv` interpreter: `Ctrl+Shift+P` → **Python: Select Interpreter**.

By default the template runs: a sample story → test cases → each test case in a real browser → an HTML report in `reports/`.

The smallest possible agent:

```python
from framework import run

run({
    "name":   "design",
    "output": "test_cases",
    "tools":  "none",
    "role":   "You are a senior QA engineer.",
    "task":   "Write 3 test cases for: As a user, I want to log in...",
})
```

---

## 4. An agent is one dict

```python
MY_AGENT = {
    "name":   "checkout",            # label for reports and screenshot file names
    "output": "execution_result",    # WHAT it returns   → a name from FORMATS
    "tools":  "playwright",          # WHAT it can do    → a name from TOOLSETS
    "role":   "",                    # WHO it is + rules → "" uses the format's default
    "task":   "Buy the first product and verify the order completes.",   # WHAT to do now
}
```

| Key | Required | Meaning |
|---|---|---|
| `name` | Yes | Short label. Used in the report title and in screenshot names (`<name>_1.png`), so avoid spaces |
| `output` | Yes | The format the agent must return (see section 7) |
| `tools` | Yes | Its abilities: `none`, `playwright`, `jira`, or your own (see section 8) |
| `role` | Yes | System prompt: who the agent is and the rules it always follows. `""` = the format's default role |
| `task` | Yes | User prompt: what to do this time. `{input}` is replaced by the previous agent's output |
| `for_each` | No | Run once **per item** of a list in the previous output, e.g. `"testcases"` or `"stories"` |
| `parallel` | No | `True` = run those items at the same time. Only for agents without tools |
| `max_steps` | No | Step budget per run (default `60`). Each tool call uses 2 steps. Use `150` for long browser tests |

---

## 5. The agents in the template

| Agent | Output | Tools | What it does |
|---|---|---|---|
| `JIRA_STORY_AGENT` | `user_stories` | `jira` | Reads stories from Jira (`JIRA_ISSUE_KEY` or `JIRA_JQL`) |
| `STORY_AGENT` | `user_story` | `none` | Extracts a story from text pasted in the file (a demo, no Jira needed) |
| `TEST_DESIGN_AGENT` | `test_cases` | `none` | Writes test cases from a story |
| `RUNNER_AGENT` | `execution_result` | `playwright` | Runs each test case in a real browser (`for_each: "testcases"`) |

Choose which agents run, and in what order, with `WORKFLOW` near the bottom of the file:

```python
# Demo: sample story text in the file
WORKFLOW = [STORY_AGENT, TEST_DESIGN_AGENT, RUNNER_AGENT]

# Real: stories from Jira
WORKFLOW = [JIRA_STORY_AGENT, {**TEST_DESIGN_AGENT, "for_each": "stories"}, RUNNER_AGENT]

# A single agent
WORKFLOW = [JIRA_STORY_AGENT]
```

Each agent's output becomes the next agent's `{input}`:

```
JIRA_STORY_AGENT ──▶ UserStoryList ──▶ TEST_DESIGN_AGENT ──▶ TestCaseList ──▶ RUNNER_AGENT ──▶ report
                     [KAN-7, KAN-8]    (once per story)      [TC01, TC02…]    (once per test case)
```

---

## 6. Recipes

**A new agent for your own app**
1. Copy `13_Prompt_Only_Agent.py` → `15_My_Agent.py`, in the same folder.
2. Set `APP_URL`, `APP_USERNAME` and `APP_PASSWORD` in `.env` for that app.
3. Edit the prompts marked `>>> CHANGE ME <<<`, and pick a `WORKFLOW`.
4. Give it a meaningful name on the last line: `run(WORKFLOW, name="MyApp Login")`.
5. Run it: `python 15_My_Agent.py`.

**Test one Jira story:** set `JIRA_ISSUE_KEY=PROJ-123` in `.env` and use the Jira `WORKFLOW` line.

**Test every story in a sprint:** set `JIRA_JQL=sprint in openSprints() AND project = PROJ` in `.env`. At most `JIRA_MAX_ISSUES` stories are read, 5 by default.

**Only generate test cases, don't run them:** `WORKFLOW = [JIRA_STORY_AGENT, {**TEST_DESIGN_AGENT, "for_each": "stories"}]`.

**Fewer or more test cases:** say so in `TEST_DESIGN_AGENT`'s task, e.g. "Write exactly 5 test cases". Each browser test takes about 20–50 seconds.

**Try the output formats without an agent:** `python framework/10_Structured_Output.py`.

---

## 7. Output formats (`"output"`)

Defined in `framework/10_Structured_Output.py`. The agent must return exactly this shape, so the next agent and the reports can rely on it.

| Name | Returns | Typical agent |
|---|---|---|
| `user_story` | One story: key, summary, description, acceptance criteria, app URL | Story from text |
| `user_stories` | A list of stories | Story from Jira |
| `test_cases` | A list of test cases: id, title, steps, test data, expected result, priority, type | Test design |
| `execution_result` | Per test: PASS/FAIL, per-step results, actual result, summary | Browser runner |
| `bug_report` | Title, severity, steps to reproduce, expected/actual | Defect writer |

**Add your own format:**
1. In `10_Structured_Output.py`, copy the `MyNewFormat` class, rename it and change its fields. Each `Field(description=...)` is an instruction the AI reads.
2. Add one line to `FORMATS`: `"my_format": (MyFormat, "default role for this format"),`
3. Use it in an agent: `"output": "my_format"`.

Don't describe a different JSON layout inside your prompt. The format above is enforced, so a conflicting layout in the prompt is ignored and only confuses the model.

---

## 8. Tool sets (`"tools"`)

Registered in `TOOLSETS` in `framework/agent_framework.py`. The tool files live in `framework/tools/`.

| Name | File | Gives the agent |
|---|---|---|
| `none` | – | No tools: it only reads and writes |
| `playwright` | `tools/playwright_tools.py` | A real Chromium browser: open, click, type, assert, screenshot, console errors… |
| `jira` | `tools/jira_tools.py` | Read-only Jira: `get_jira_issue`, `search_jira_issues` (JQL), `get_issue_comments` |

**Add your own tool file** (for example an API tester):
1. Copy `framework/tools/tools_template.py` → `framework/tools/api_tools.py`.
2. Write your functions with `@tool` above them, and put them in the `TOOLS` list.
3. Add one line to `TOOLSETS`: `"api": ("api_tools", "TOOLS"),`
4. Use it in an agent: `"tools": "api"`.

Rules for tools: the docstring is what the AI reads, so say *when* to use the tool. Return an error message instead of raising an exception. Keep replies short.

---

## 9. Credentials stay secret

- `.env` is git-ignored: never commit real keys.
- Prompts and test cases contain only the placeholders **`${APP_USERNAME}`** and **`${APP_PASSWORD}`**, never real values.
- The browser tools swap in the real values from `.env` only at the moment they type.
- Every browser tool reply is masked before the AI sees it, including page snapshots that show what's typed in a password box. So the AI model, the JSON report and the HTML report never contain the real password.
- Only `APP_*` variables can be typed this way, so an agent can't type out your API keys.
- Use a **test account**, and make sure the login in `.env` belongs to the app the URL points to.

---

## 10. Reports

After every run, the console prints where the reports are:

| File | Contents |
|---|---|
| `reports/<workflow name>_<time>.json` | Every agent, every run, its full output and every tool call |
| `reports/report_<time>.html` | For browser runs: pass/fail summary, per-step results, tool calls, embedded screenshots |
| `screenshots/<agent name>_<n>.png` | The final screen of each browser run |

The HTML heading is `<workflow name> - <agent name>`. Set the workflow name with `run(WORKFLOW, name="...")` and the agent name with its `"name"` key.

`reports/` and `screenshots/` are git-ignored because they can contain Jira or application data.

---

## 11. Troubleshooting

| Message | Cause | Fix |
|---|---|---|
| `GraphRecursionError: Recursion limit of 60 reached` | A long test needed more steps than allowed | Add `"max_steps": 150` to that agent |
| `No module named 'framework'` | The agent file isn't in `LangChain/` | Move it next to `framework/` |
| `No module named 'langchain'` | The venv isn't active | `.venv\Scripts\Activate.ps1`, or select the `.venv` interpreter in VS Code |
| `Error: APP_USERNAME is not set in .env` | Login placeholders have no value | Fill in `APP_USERNAME` / `APP_PASSWORD` |
| `No Jira story given` | A Jira workflow without a key | Set `JIRA_ISSUE_KEY` or `JIRA_JQL` |
| `Jira rejected the login (401)` | Wrong Jira email or token | Check `JIRA_EMAIL` / `JIRA_API_TOKEN` |
| `output 'x' is not in FORMATS` / `tools 'x' is not in TOOLSETS` | A typo in an agent dict | Use one of the names the message lists |
| `The agent finished without returning the output format` | The model replied in plain text | Simplify the prompt; remove any "return only JSON" wording |
| `429 Rate limit` | The AI provider's per-minute limit | Wait, use fewer test cases, or switch `LLM_PROVIDER` |
| A test FAILs, but the app works | The test case or the expected result is wrong | Open the HTML report: check the tool calls and screenshot, then adjust the prompt |

---

## 12. Lesson files

The numbered files build up the ideas behind the framework, one step at a time. Each one runs on its own.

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
