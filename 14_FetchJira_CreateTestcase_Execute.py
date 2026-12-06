"""
PROMPT-ONLY AGENT TEMPLATE - build an agent by writing prompts, not code
=========================================================================
Copy this file, rename it, and change only the text marked  >>> CHANGE ME <<<.

FOLDER LAYOUT (copy the whole framework/ folder next to your agent file)
------------------------------------------------------------------------
  your_agent.py                  <- this file: prompts only
  .env                           API key, e.g. DEEPSEEK_API_KEY=...  (LLM_PROVIDER optional)
  framework/                     never edited by agent authors, except where marked
    agent_framework.py           the engine: model, running, crash handling, reports
    10_Structured_Output.py      the output formats (UserStory, TestCaseList, ...)
    scenario_report.py           the HTML test report
    tools/                       one file per set of abilities
      playwright_tools.py        "tools": "playwright"  (pip install playwright
                                                         + playwright install chromium)
      jira_tools.py              "tools": "jira"        (.env: JIRA_BASE_URL, JIRA_EMAIL,
                                                         JIRA_API_TOKEN)
      tools_template.py          copy it to make your own tool file, then register it in
                                 framework/agent_framework.py -> TOOLSETS (one line)
  reports/, screenshots/         created automatically when you run

  Run your agent from the folder that contains framework/:   python your_agent.py

AN AGENT = ONE DICT WITH 5 KEYS (+ 2 optional)
-----------------------------------------------
  "name"      a short label, used in reports and screenshot names
  "output"    which format it must return - a name from FORMATS in framework/10_Structured_Output.py:
                user_story | user_stories | test_cases | execution_result | bug_report | (your own)
  "tools"     which abilities it has - a name from TOOLSETS in framework/agent_framework.py:
                none | playwright | jira | (your own)
  "role"      system prompt: WHO the agent is and the RULES it follows.
              Leave it "" to use the format's default role.
  "task"      user prompt: WHAT to do this time. {input} is replaced by the
              previous agent's output (in a workflow).
  optional:
  "for_each"  run once per item of a list in the previous output, e.g. "testcases"
  "parallel"  True = run those items at the same time (only for agents without tools)

ONE AGENT  vs  A WORKFLOW
-------------------------
  run(AGENT)                 one agent, one result
  run([AGENT_1, AGENT_2])    a chain: each agent's output becomes the next one's {input}

       STORY_AGENT            TEST_DESIGN_AGENT           RUNNER_AGENT (for_each)
    raw text ─▶ UserStory ─▶ TestCaseList [TC01,TC02] ─▶ ExecutionResult per test case
                                                         └─▶ reports/*.html + *.json
"""

import os

from framework import run

# Application under test - nothing is hard-coded here, it all comes from .env:
#   APP_URL       used only when the Jira story does not mention a URL itself
#   APP_USERNAME  \  never written into a prompt: the test cases contain the
#   APP_PASSWORD  /  placeholders ${APP_USERNAME} / ${APP_PASSWORD}, and the browser
#                    tool fills in the real values when it types (the AI never sees them)
# Make sure the credentials in .env belong to the app the URL points to.
APP_URL = os.getenv("APP_URL", "")

# Which Jira stories to read - nothing hard-coded, it comes from .env:
#   JIRA_ISSUE_KEY=PROJ-123                                  one story
#   JIRA_JQL=project = PROJ AND issuetype = Story            several stories (wins if both are set)
JIRA_QUERY =  os.getenv("JIRA_ISSUE_KEY", "KAN-3")
JIRA_MAX_ISSUES = 5                     # cap for JQL searches, keeps runs short and cheap


# ---- Agent 0: fetch user stories straight from Jira -------------  >>> CHANGE ME <<<
# Reads Jira itself with jira_tools.py (an issue key or a JQL query, see JIRA_QUERY).
# Always returns a list of stories, so the next agent can use  "for_each": "stories".
# Workflow example:  run([JIRA_STORY_AGENT, {**TEST_DESIGN_AGENT, "for_each": "stories"}, ...])

JIRA_STORY_AGENT = {
    "name": "jira_stories",
    "output": "user_stories",
    "tools": "jira",
    "role": "You are a business analyst. Read Jira issues with your tools and extract "
            "the user stories. Turn the requirements into short, testable acceptance "
            "criteria. Never invent requirements that are not in the issue.",
    "task": f"""
Jira query: {JIRA_QUERY}

- If the query is a single issue key (like PROJ-123), call get_jira_issue for it.
- Otherwise it is JQL: call search_jira_issues with it (max_results={JIRA_MAX_ISSUES}),
  then call get_jira_issue for every key it returns.
Return one user story per issue, each with at most 8 acceptance criteria.
""",
}


# ---- Agent 1: turn raw requirement text into a UserStory --------  >>> CHANGE ME <<<
# (Later: give it "tools": "jira" to fetch the issue itself instead of pasting text.)

STORY_AGENT = {
    "name": "story",
    "output": "user_story",
    "tools": "none",
    "role": "",                          # "" = default role for this format
    "task": """
Extract the user story from this Jira issue:

TTA-7  Login to TTACart
App: https://app.thetestingacademy.com/playwright/ttacart/
As a registered shopper, I want to log in with my username and password
so that I can browse products and buy them.
AC: valid credentials open the Products page; a wrong password shows an
error and keeps the user on the login page.
""",
}


# ---- Agent 2: write test cases for the story --------------------  >>> CHANGE ME <<<


TEST_DESIGN_AGENT = {
    "name": "design",
    "output": "test_cases",
    "tools": "none",
    "role": (
        "You are a Senior Test Architect and QA Automation Architect. "
        "Design comprehensive, non-duplicate, browser-automation-ready "
        "test cases from user stories and acceptance criteria. "
        "Every test case must be executable exactly as written."
    ),
    "task": f"""
Analyze the following user story and generate extensive test cases.

USER STORY:
{{input}}

APPLICATION URL:
Use the story's app_url if provided and non-empty.
Otherwise use: {APP_URL or "(no URL configured)"}

CREDENTIAL RULES:
- Valid username must be written exactly as ${{APP_USERNAME}}
- Valid password must be written exactly as ${{APP_PASSWORD}}
- Never expose or invent real credentials.
- For an invalid password, use exactly: wrong_password_123
- Do not invent usernames, passwords, test accounts, or other data.

TEST DESIGN OBJECTIVES:

Generate all relevant test cases covering the story's
acceptance criteria and explicitly stated business rules.

Aim for 15-30 test cases for a typical story.
Generate fewer when the story has limited scope.
Generate more when the story has complex functionality.

Include applicable coverage from these categories:

1. Positive / happy path scenarios
2. Negative scenarios
3. Field-level validation
4. Mandatory field validation
5. Boundary value analysis
6. Equivalence partitioning
7. Invalid input handling
8. Authentication and authorization
9. Session and navigation behavior
10. Error messages and failure handling
11. Duplicate submission prevention
12. Data persistence and state validation
13. Business rule validation
14. UI behavior and usability
15. Regression scenarios
16. Accessibility checks, only when supported by the story
17. Security-related functional checks, only when supported by the story
18. Edge cases and alternate flows

Do not force irrelevant categories into the test suite.

COVERAGE RULES:

- Every acceptance criterion must be covered by at least one test.
- Important acceptance criteria should have positive and negative coverage.
- Create separate test cases for distinct validation rules.
- Identify boundary conditions where valid limits are specified.
- Include realistic test data only when supported by the story.
- Do not create duplicate scenarios with different wording.
- Do not invent application functionality, UI elements, API behavior,
  validation rules, error messages, or business requirements.
- If a validation rule is not specified, do not assume its behavior.
- Use the acceptance criteria as the source of expected results.

EXECUTION RULES:

- Each test case must be independently executable.
- Every test case must start with opening the application URL.
- Each test case must contain clear preconditions when necessary.
- Use numbered steps.
- Each step must contain one clear browser action.
- Each step must include its expected result.
- Use explicit actions such as:
  Open URL, Click, Enter text, Select, Verify, Wait, Navigate.
- Do not use vague instructions such as:
  "Check everything", "Verify the page", or "Perform validation".
- Use a maximum of 10 steps per test case.
- Keep test cases suitable for browser automation.
- Do not combine unrelated scenarios in one test case.

REAL-TIME REPORTING VALIDATION:

Include multiple validation checkpoints in every test case
for execution reporting.

Each checkpoint must identify:
- checkpoint_name
- step_number
- validation_description
- expected_result

Examples:
- Application URL loaded
- Login form displayed
- Input field accepted the value
- Validation message displayed
- Successful navigation completed
- Final application state verified

These are reporting checkpoints, not actual execution results.
Do not claim that a checkpoint passed before execution.

OUTPUT REQUIREMENTS:

Return only valid JSON.

Use this structure:

{{
  "test_cases": [
    {{
      "test_case_id": "TC_001",
      "title": "Descriptive test case title",
      "test_type": "Positive",
      "category": "Functional",
      "priority": "High",
      "acceptance_criteria": "Relevant acceptance criterion",
      "preconditions": [],
      "test_data": {{}},
      "steps": [
        {{
          "step_number": 1,
          "action": "Open the application URL",
          "expected_result": "Application is loaded successfully"
        }}
      ],
      "expected_result": "Final expected application behavior",
      "validation_checkpoints": [
        {{
          "checkpoint_name": "Application loaded",
          "step_number": 1,
          "validation_description": "Verify the application is accessible",
          "expected_result": "Application is loaded successfully"
        }}
      ],
      "tags": ["functional", "positive"]
    }}
  ]
}}

Ensure:
- Test case IDs are unique and sequential.
- All test cases follow the same JSON schema.
- Expected results are specific and observable.
- The final output contains no Markdown or explanatory text.
"""
}



# ---- Agent 3: run every test case in a real browser -------------  >>> CHANGE ME <<<

RUNNER_AGENT = {
    "name": "run",
    "output": "execution_result",
    "tools": "playwright",
    "for_each": "testcases",             # one browser run per test case from Agent 2
    # Step budget for ONE test case. Each browser action uses 2 steps (the AI decides,
    # the tool runs), so 150 allows ~75 actions - enough for a 10-step end-to-end test.
    # Raise it if long tests still stop with "GraphRecursionError".
    "max_steps": 150,
    "role": "",                          # default browser-testing rules from FORMATS
    "task": """
Execute this test case in the browser and report the result:
{input}

Type ${APP_USERNAME} and ${APP_PASSWORD} exactly as written (placeholders);
the typing tools replace them with the real values.

Work efficiently: call snapshot_page once per new page (not before every click),
and do not repeat a check that already passed.
""",
}


# ---- Which agents to run, in order ------------------------------  >>> CHANGE ME <<<
# Sample story text in this file:
WORKFLOW = [JIRA_STORY_AGENT, TEST_DESIGN_AGENT, RUNNER_AGENT]
# Story from Jira (JIRA_ISSUE_KEY / JIRA_JQL in .env) - use this line instead:
# WORKFLOW = [JIRA_STORY_AGENT, {**TEST_DESIGN_AGENT, "for_each": "stories"}, RUNNER_AGENT]
# One agent on its own also works, e.g.:  WORKFLOW = [JIRA_STORY_AGENT]


if __name__ == "__main__":
    if JIRA_STORY_AGENT in WORKFLOW and not JIRA_QUERY:
        raise SystemExit("No Jira story given: set JIRA_ISSUE_KEY (one story) or "
                         "JIRA_JQL (several stories) in .env")
    run(WORKFLOW, name="Automated E2E Workflow Run")
