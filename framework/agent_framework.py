"""
AGENT FRAMEWORK - the engine. You normally never edit this file.
================================================================
An agent is described by PROMPTS only (see 13_Prompt_Only_Agent.py).
This file does everything else:

    your prompts ──▶ build agent ──▶ run (once, or once per item) ──▶ typed output
                      model            crash-safe, step-limited        │
                      tools            tool cleanup after each run     ├─▶ next agent
                      format                                           └─▶ reports/

The only two places you might add a line here are marked  >>> CHANGE ME <<< :
  - TOOLSETS : register a new tool file
  - get_model: add a new LLM provider
"""

import asyncio
import importlib
import json
import os
import sys
import time
from datetime import datetime

from dotenv import load_dotenv
from pydantic import BaseModel
from langchain.agents import create_agent
from langchain.agents.structured_output import ToolStrategy

load_dotenv()
sys.stdout.reconfigure(encoding="utf-8")   # avoid UnicodeEncodeError on Windows console

# All output formats live in framework/10_Structured_Output.py. Its name starts
# with a digit, so it is loaded with importlib instead of a normal import statement.
FORMATS = importlib.import_module(".10_Structured_Output", __package__).FORMATS


# ---------------------------------------------------------------------------
# TOOLSETS - which tool FILE gives an agent its abilities      >>> CHANGE ME <<<
# ---------------------------------------------------------------------------
# name in your agent  ->  (python file without .py, list variable inside it)
#
# A tool file must sit in the framework/tools/ folder. To make a new one,
# copy tools_template.py, rename it, write your @tool functions, then add one
# line here.  Optional: a tool file can define `async def cleanup()`; it is
# called after every run (playwright_tools.py uses it to close the browser).

TOOLSETS = {
    "none":       None,                                      # writing-only agent
    "playwright": ("playwright_tools", "PLAYWRIGHT_TOOLS"),  # real browser (playwright_tools.py)
    "jira":       ("jira_tools",       "TOOLS"),             # read Jira issues (jira_tools.py)
    "example":    ("tools_template",   "TOOLS"),             # starter file to copy
}


def load_toolset(name: str | None):
    """Return (tools list, cleanup function or None) for a TOOLSETS name."""
    entry = TOOLSETS[name or "none"]
    if entry is None:
        return [], None
    module = importlib.import_module(f".tools.{entry[0]}", __package__)   # framework/tools/
    return getattr(module, entry[1]), getattr(module, "cleanup", None)


# ---------------------------------------------------------------------------
# MODEL                                                        >>> CHANGE ME <<<
# ---------------------------------------------------------------------------
# Choose with LLM_PROVIDER in .env (default deepseek).

def get_model():
    provider = os.getenv("LLM_PROVIDER", "deepseek").lower()
    if provider == "deepseek":
        from langchain_deepseek import ChatDeepSeek
        return ChatDeepSeek(model=os.getenv("DEEPSEEK_MODEL", "deepseek-chat"), temperature=0)
    if provider == "groq":
        from langchain_groq import ChatGroq
        return ChatGroq(model=os.getenv("LLM_MODEL", "openai/gpt-oss-120b"), temperature=0)
    if provider == "gemini":
        from langchain_google_genai import ChatGoogleGenerativeAI
        return ChatGoogleGenerativeAI(model=os.getenv("GEMINI_MODEL", "gemini-flash-lite-latest"),
                                      temperature=0)
    raise ValueError(f"Unknown LLM_PROVIDER: {provider!r}")


# ---------------------------------------------------------------------------
# Engine - nothing to change below
# ---------------------------------------------------------------------------

def _as_text(value) -> str:
    """Turn the previous agent's output into text for the next prompt."""
    if value is None:
        return ""
    if isinstance(value, BaseModel):
        return value.model_dump_json(indent=2)
    if isinstance(value, list):
        return json.dumps([_dump(v) for v in value], indent=2)
    return str(value)


def _dump(value):
    return value.model_dump() if isinstance(value, BaseModel) else value


def _trace(messages, tool_names: set[str]) -> list[dict]:
    """Every tool call the agent made, paired with the tool's answer."""
    outputs = {m.tool_call_id: m.content for m in messages if m.type == "tool"}
    return [
        {"tool": c["name"], "args": c["args"], "output": str(outputs.get(c["id"], ""))}
        for m in messages
        for c in getattr(m, "tool_calls", []) or []
        if c["name"] in tool_names            # skip the output-format "tool"
    ]


async def _run_once(agent, prompt: str, tool_names: set[str], cleanup, max_steps: int) -> dict:
    """One agent run. Never raises: a crash comes back as an 'error' entry."""
    state, error, start = {"messages": []}, None, time.perf_counter()
    try:
        # astream hands back the state after every step, so the trace survives a crash
        async for state in agent.astream(
            {"messages": [{"role": "user", "content": prompt}]},
            config={"recursion_limit": max_steps}, stream_mode="values",
        ):
            pass
        if state.get("structured_response") is None:
            # The model answered in plain text instead of the format: remind it once.
            reminder = {"role": "user", "content": "Now return your final answer by calling "
                        "the output-format tool. Do not reply in plain text."}
            async for state in agent.astream(
                {"messages": state["messages"] + [reminder]},
                config={"recursion_limit": max_steps}, stream_mode="values",
            ):
                pass
        if state.get("structured_response") is None:
            error = "The agent finished without returning the output format."
    except Exception as exc:
        error = f"{type(exc).__name__}: {str(exc).splitlines()[0]}"
    finally:
        if cleanup:
            await cleanup()
    return {
        "output": state.get("structured_response"),
        "error": error,
        "trace": _trace(state["messages"], tool_names),
        "duration_s": round(time.perf_counter() - start, 1),
    }


def _status_line(run: dict) -> str:
    if run["error"]:
        return f"ERROR - {run['error']}"
    out = run["output"]
    status = getattr(out, "status", "DONE")
    summary = getattr(out, "summary", "")
    return f"{status} ({run['duration_s']}s, {len(run['trace'])} tool calls) {summary}".strip()


async def _run_step(step: dict, previous) -> list[dict]:
    schema, default_role = FORMATS[step["output"]]
    tools, cleanup = load_toolset(step.get("tools"))
    agent = create_agent(
        model=get_model(),
        tools=tools,
        system_prompt=(step.get("role") or default_role)
                      + f"\n\nWhen you are finished, give your final answer by calling the "
                        f"{schema.__name__} tool, never as plain text.",
        response_format=ToolStrategy(schema),
    )
    tool_names = {t.name for t in tools}
    max_steps = step.get("max_steps", 60)

    # One run, or one run per item of a list in the previous output
    field = step.get("for_each")
    items = getattr(previous, field) if field else [previous]

    prompts = []
    for i, item in enumerate(items, 1):
        prompt = step["task"].replace("{input}", _as_text(item))
        if step.get("tools") == "playwright":
            prompt += (f'\n\nBefore closing the browser, call take_screenshot with filename '
                       f'"{step["name"]}_{i}.png".')
        prompts.append(prompt)

    print(f"\n▶ {step['name']}  ({len(prompts)} run{'s' * (len(prompts) > 1)}, "
          f"format={step['output']}, tools={step.get('tools') or 'none'})")

    if step.get("parallel") and not tools:
        runs = await asyncio.gather(*[_run_once(agent, p, tool_names, cleanup, max_steps)
                                      for p in prompts])
    else:                                     # tools share state (one browser): one at a time
        runs = []
        for p in prompts:
            runs.append(await _run_once(agent, p, tool_names, cleanup, max_steps))
            print(f"   {len(runs)}. {_status_line(runs[-1])}")
        return runs
    for i, r in enumerate(runs, 1):
        print(f"   {i}. {_status_line(r)}")
    return runs


def _write_reports(name: str, results: list[tuple[dict, list[dict]]]) -> list[str]:
    os.makedirs("reports", exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    slug = "".join(c if c.isalnum() else "_" for c in name).strip("_")
    paths = []

    # JSON: every step, every run, full output
    data = {"workflow": name, "generated": stamp, "steps": [
        {"name": step["name"], "format": step["output"], "runs": [
            {**{k: v for k, v in r.items() if k != "output"}, "output": _dump(r["output"])}
            for r in runs]}
        for step, runs in results]}
    json_path = f"reports/{slug}_{stamp}.json"
    with open(json_path, "w", encoding="utf-8") as fh:
        json.dump(data, fh, indent=2)
    paths.append(json_path)

    # HTML: for browser test runs, the scenario-wise report from scenario_report.py
    from .scenario_report import write_reports
    for step, runs in results:
        if step["output"] != "execution_result":
            continue
        entries = []
        for i, r in enumerate(runs, 1):
            out = r["output"]
            entries.append({
                "id": out.test_id if out else f"RUN{i}",
                "name": out.title if out else step["name"],
                "status": "ERROR" if r["error"] else out.status,
                "expected": out.expected_result if out else "",
                "actual_result": out.actual_result if out else "The agent run crashed.",
                "summary": r["error"] or out.summary,
                "steps": [s.model_dump() for s in out.steps] if out else [],
                "trace": r["trace"],
                "duration_s": r["duration_s"],
                "screenshot": f"screenshots/{step['name']}_{i}.png",
            })
        html_path, _ = write_reports(entries, title=f"{name} - {step['name']}")
        paths.append(html_path)
    return paths


async def _run_all(name: str, steps: list[dict]):
    previous, results = None, []
    for step in steps:
        runs = await _run_step(step, previous)
        results.append((step, runs))
        outputs = [r["output"] for r in runs if r["output"] is not None]
        if not outputs:
            print(f"\n✖ '{step['name']}' produced no output, so the workflow stops here.")
            break
        previous = outputs[0] if len(runs) == 1 else outputs
    return previous, _write_reports(name, results)


def run(agent_or_workflow, name: str = "agent"):
    """Run one agent (a dict) or a workflow (a list of dicts, each feeding the next).

    Returns the last step's output: one typed object, or a list for for_each steps.
    """
    steps = [agent_or_workflow] if isinstance(agent_or_workflow, dict) else agent_or_workflow
    for s in steps:                            # fail fast on typos, before any LLM call
        if s["output"] not in FORMATS:
            raise KeyError(f"{s['name']}: output {s['output']!r} is not in FORMATS "
                           f"({', '.join(FORMATS)}). Add it in framework/10_Structured_Output.py.")
        if (s.get("tools") or "none") not in TOOLSETS:
            raise KeyError(f"{s['name']}: tools {s['tools']!r} is not in TOOLSETS "
                           f"({', '.join(TOOLSETS)}). Add it in framework/agent_framework.py.")
    last, paths = asyncio.run(_run_all(name, steps))
    print("\nReports:")
    for p in paths:
        print(f"   {os.path.abspath(p)}")
    return last
