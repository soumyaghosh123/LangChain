import asyncio
import os
import sys
import time

from dotenv import load_dotenv
from langchain.agents import create_agent
from langchain.agents.structured_output import ToolStrategy
from langchain_deepseek import ChatDeepSeek

from framework.tools import playwright_tools
from framework.tools.playwright_tools import PLAYWRIGHT_TOOLS, close_browser
from framework.scenario_report import ScenarioReport, extract_trace, write_reports

load_dotenv()
sys.stdout.reconfigure(encoding="utf-8")   # avoid UnicodeEncodeError on Windows console

# ChatDeepSeek reads DEEPSEEK_API_KEY from .env automatically
llm = ChatDeepSeek(
    model=os.getenv("DEEPSEEK_MODEL", "deepseek-chat"),
    temperature=0,
)

SYSTEM_PROMPT = """
You are an automation testing agent that controls a real browser
using Playwright.

Rules:
1. Always start by launching the browser before performing any action.
2. Perform the actions in the order they are requested.
3. If you do not know the selectors, call snapshot_page first. Prefer
   type_by_label and click_by_role over CSS selectors.
4. Verify the expected result with an assertion or by reading the page.
   Never mark a scenario PASS without evidence from the browser.
5. If you cannot find something after 3 different attempts, stop searching:
   mark that step FAIL and explain what you looked for.
6. Take a screenshot (using the exact filename you are given) before closing the browser.
7. Close the browser, then return your verdict for every step.
"""

BASE_URL = "https://app.thetestingacademy.com/playwright/ttacart/"

# One entry per scenario. Add more by copying a block.
SCENARIOS = [
    {
        "id": "TC01",
        "name": "Login with valid credentials",
        "steps": [
            "Launch the browser",
            f"Navigate to {BASE_URL}",
            'Enter the username "standard_user"',
            'Enter the password "tta_secret"',
            "Click the login button",
            "Verify the Products page is shown",
            "Close the browser",
        ],
        "expected": "User is logged in and the Products page is displayed.",
    },
    {
        "id": "TC02",
        "name": "Login with wrong password",
        "steps": [
            "Launch the browser",
            f"Navigate to {BASE_URL}",
            'Enter the username "standard_user"',
            'Enter the password "wrong_password"',
            "Click the login button",
            "Verify an error message is shown and the user stays on the login page",
            "Close the browser",
        ],
        "expected": "Login is rejected with an error message; the Products page is not shown.",
    },
    {
        "id": "TC03",
        "name": "Login with empty username and password",
        "steps": [
            "Launch the browser",
            f"Navigate to {BASE_URL}",
            "Leave the username and password empty and click the login button",
            "Verify the username and password fields have the 'required' attribute "
            "(the browser blocks the submit with its own tooltip, which is not in the page)",
            "Verify the user stays on the login page and the Products page is not shown",
            "Close the browser",
        ],
        "expected": "The form is not submitted (HTML 'required' validation); the user stays on the login page.",
    },
]


def build_task(scenario: dict) -> str:
    steps = "\n".join(f"{i}. {s}" for i, s in enumerate(scenario["steps"], 1))
    return (
        f"Scenario {scenario['id']}: {scenario['name']}\n"
        f"Steps:\n{steps}\n\n"
        f"Expected result: {scenario['expected']}\n"
        f'Before closing the browser, call take_screenshot with filename "{scenario["id"]}.png".'
    )


async def run_scenario(agent, scenario: dict) -> dict:
    """Run one scenario and return a report entry, even if the agent crashes."""
    screenshot = f"screenshots/{scenario['id']}.png"
    if os.path.exists(screenshot):
        os.remove(screenshot)                      # never show an old run's picture

    entry = {**scenario, "screenshot": screenshot, "trace": [], "steps": []}
    state = {"messages": []}
    start = time.perf_counter()
    try:
        # Playwright's async API needs the async agent: every tool call runs on the same
        # event loop. astream (instead of ainvoke) hands back the state after every step,
        # so if the run crashes we still know which browser actions happened.
        async for state in agent.astream(
            {"messages": [{"role": "user", "content": build_task(scenario)}]},
            config={"recursion_limit": 60},        # room for snapshots and retries
            stream_mode="values",
        ):
            pass
        verdict: ScenarioReport = state["structured_response"]
        entry.update(
            status=verdict.status,
            actual_result=verdict.actual_result,
            summary=verdict.summary,
            steps=[s.model_dump() for s in verdict.steps],
        )
    except Exception as exc:
        entry.update(status="ERROR", actual_result="The agent run crashed.",
                     summary=f"{type(exc).__name__}: {str(exc).splitlines()[0]}")
    finally:
        entry["trace"] = extract_trace(state["messages"])
        if playwright_tools._browser:              # agent forgot or crashed: clean up
            await close_browser.ainvoke({})
    entry["duration_s"] = time.perf_counter() - start
    return entry


async def main():
    agent = create_agent(
        model=llm,
        tools=PLAYWRIGHT_TOOLS,
        system_prompt=SYSTEM_PROMPT,
        response_format=ToolStrategy(ScenarioReport),   # the verdict comes back as a typed object
    )

    # Sequential on purpose: playwright_tools keeps ONE shared browser,
    # so two scenarios at the same time would fight over it.
    results = []
    for scenario in SCENARIOS:
        print(f"\n▶ {scenario['id']} {scenario['name']} ...")
        entry = await run_scenario(agent, scenario)
        results.append(entry)
        print(f"  {entry['status']} ({entry['duration_s']:.1f}s, "
              f"{len(entry['trace'])} browser actions) - {entry['summary']}")

    html_path, json_path = write_reports(results, title="TTACart Login - AI Agent Test Report")
    passed = sum(r["status"] == "PASS" for r in results)
    print(f"\n===== {passed}/{len(results)} scenarios passed =====")
    print(f"HTML report: {os.path.abspath(html_path)}")
    print(f"JSON report: {os.path.abspath(json_path)}")


asyncio.run(main())
