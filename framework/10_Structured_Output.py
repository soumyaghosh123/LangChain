"""
STRUCTURED OUTPUT FORMATS - one place for every agent's output
===============================================================
This file is not an agent. It defines WHAT an agent must hand back, as a typed
Python object instead of free text, so the next step can use it without parsing.

A typical agentic QA workflow is a chain of agents, each returning one format:

    Jira agent           Test-design agent        Playwright agent        Bug agent
  ┌──────────────┐     ┌──────────────────┐     ┌──────────────────┐   ┌────────────┐
  │ fetch story  │ ──▶ │ write test cases │ ──▶ │ run in browser   │──▶│ file a bug │
  └──────┬───────┘     └────────┬─────────┘     └────────┬─────────┘   └─────┬──────┘
     UserStory            TestCaseList            ExecutionResult         BugReport
  (or UserStoryList)

HOW TO USE THIS FILE  (bare minimum programming)
------------------------------------------------
  To USE an existing format in your agent  -> 1 line:
        response_format=ToolStrategy(TestCaseList)
     then read it back with:
        result["structured_response"]           # a TestCaseList object

  To ADD a new format  -> 2 steps, both marked  >>> CHANGE ME <<<
        STEP A: copy the template class at the bottom of the FORMATS section
                and rename it / change the fields
        STEP B: add one line for it to the FORMATS registry

  To BUILD an agent with prompts only, using these formats:
        see 13_Prompt_Only_Agent.py  (the engine is framework/agent_framework.py)

  To TRY a format without writing an agent:
        python framework/10_Structured_Output.py

  To IMPORT these formats from another file (the name starts with a digit,
  so a normal import statement cannot be used):
        import importlib
        formats = importlib.import_module("framework.10_Structured_Output")
        TestCaseList = formats.TestCaseList

RULES FOR WRITING A FORMAT
--------------------------
  - The model reads the class name, the field names and every Field(description=...).
    Those descriptions ARE the instructions. Write them like you would brief a tester.
  - Literal["A", "B"] forces the model to pick one of those values only.
  - list[...] for many items, a nested class for a group of fields.
  - Keep it small: every field is something the model must fill in, every time.
"""

import json
import os
import sys
from typing import Literal

from dotenv import load_dotenv
from pydantic import BaseModel, Field
from langchain.agents import create_agent
from langchain.agents.structured_output import ToolStrategy
from langchain_deepseek import ChatDeepSeek

load_dotenv()
sys.stdout.reconfigure(encoding="utf-8")   # avoid UnicodeEncodeError on Windows console


# ===========================================================================
# FORMATS - one class per agent output. Reuse these, or add your own below.
# ===========================================================================

# ---- 1. Jira agent: the user story it fetched ------------------------------

class UserStory(BaseModel):
    """A user story / requirement, e.g. fetched from a Jira issue."""
    key: str = Field(description="Issue key such as SHOP-101, or 'N/A' if unknown")
    summary: str = Field(description="One-line title of the story")
    description: str = Field(description="The 'As a ... I want ... so that ...' text")
    acceptance_criteria: list[str] = Field(description="Each acceptance criterion as one item")
    app_url: str = Field(description="URL of the application under test if the issue mentions "
                                     "one (full https:// address), otherwise ''")


class UserStoryList(BaseModel):
    """Several user stories, e.g. every issue a JQL search returned."""
    stories: list[UserStory]


# ---- 2. Test-design agent: the test cases it wrote --------------------------

class TestCase(BaseModel):
    id: str = Field(description="Short unique id such as TC01")
    title: str = Field(description="What the test checks, in one line")
    preconditions: list[str] = Field(description="What must be true before step 1")
    steps: list[str] = Field(description="Concrete actions a person or Playwright can perform, in order")
    test_data: dict[str, str] = Field(description="Inputs used, e.g. {'username': 'standard_user'}")
    expected_result: str = Field(description="What must be observed for the test to pass")
    priority: Literal["High", "Medium", "Low"]
    type: Literal["Positive", "Negative", "Boundary", "UI", "API"]
    tags: list[str]


class TestCaseList(BaseModel):
    """Test cases generated from a user story."""
    story_key: str = Field(description="Key of the story these cases cover")
    testcases: list[TestCase]


# ---- 3. Playwright agent: what happened when it ran a test -----------------

class StepResult(BaseModel):
    step: str = Field(description="The step, as written in the test case")
    status: Literal["PASS", "FAIL", "SKIPPED"]
    details: str = Field(description="What actually happened in the browser")


class ExecutionResult(BaseModel):
    """Result of running ONE test case in a real browser."""
    test_id: str
    title: str = Field(description="Title of the test case that was run")
    status: Literal["PASS", "FAIL"] = Field(
        description="PASS only if the expected result was actually seen on the page")
    expected_result: str
    actual_result: str = Field(description="What the page showed at the end")
    steps: list[StepResult]
    summary: str = Field(description="One or two sentences explaining the verdict")


# ---- 4. Bug agent: a defect report for a failed test -----------------------

class BugReport(BaseModel):
    """A defect ready to be raised in Jira."""
    title: str = Field(description="Short, specific summary of the defect")
    severity: Literal["Critical", "Major", "Minor", "Trivial"]
    steps_to_reproduce: list[str]
    expected_result: str
    actual_result: str
    environment: str = Field(description="Browser, URL and build, as far as known")
    linked_test_id: str = Field(description="Id of the test case that found it, or ''")


# ---- 5. TEMPLATE for a new format ------------------------  >>> CHANGE ME <<<
# STEP A: copy this class, rename it, and replace the fields with your own.

class MyNewFormat(BaseModel):
    """One sentence saying what this output is. The model reads this."""
    name: str = Field(description="Explain to the model what goes here")
    items: list[str] = Field(description="Use a list when there can be many")
    rating: Literal["Good", "Bad"] = Field(description="Use Literal to allow fixed values only")


# ===========================================================================
# FORMATS REGISTRY - name -> (format class, what the agent should do)
# ===========================================================================
# STEP B: add one line here for every new format.          >>> CHANGE ME <<<

FORMATS = {
    "user_story":       (UserStory,       "Extract the user story from the text you are given."),
    "user_stories":     (UserStoryList,   "Extract every user story you are given, one entry each."),
    "test_cases":       (TestCaseList,    "You are a senior QA engineer. Write detailed, executable "
                                          "test cases covering positive and negative paths."),
    "execution_result": (ExecutionResult, "You are a QA automation agent controlling a real browser "
                                          "with Playwright. Launch the browser first. Call "
                                          "snapshot_page before guessing selectors; prefer "
                                          "type_by_label and click_by_role. Verify the expected "
                                          "result from the page, never assume it. If something "
                                          "cannot be found after 3 attempts, mark that step FAIL. "
                                          "Close the browser, then report every step."),
    "bug_report":       (BugReport,       "Write a clear, reproducible bug report from the failure "
                                          "you are given."),
    "my_new_format":    (MyNewFormat,     "Describe what the agent should produce."),
}


# ===========================================================================
# GENERIC HELPERS - you should not need to change anything below
# ===========================================================================

def get_model():
    """The LLM. Swap provider here (see Agent_Template.py for Groq/Gemini/Ollama)."""
    return ChatDeepSeek(model=os.getenv("DEEPSEEK_MODEL", "deepseek-chat"), temperature=0)


def build_agent(format_name: str, tools=None, extra_prompt: str = ""):
    """An agent that always answers in the chosen format.

    tools: pass e.g. PLAYWRIGHT_TOOLS for a browser agent, or None for a writing-only agent.
    ToolStrategy works with every provider (DeepSeek has no native JSON-schema mode).
    """
    schema, role = FORMATS[format_name]
    return create_agent(
        model=get_model(),
        tools=tools or [],
        system_prompt=f"{role}\n{extra_prompt}".strip(),
        response_format=ToolStrategy(schema),
    )


def generate(format_name: str, user_input: str):
    """One call: text in -> typed object out (the format's class)."""
    agent = build_agent(format_name)
    result = agent.invoke({"messages": [{"role": "user", "content": user_input}]})
    return result["structured_response"]


def save_json(obj: BaseModel, path: str) -> str:
    """Save any format to a JSON file, e.g. to pass it to the next agent."""
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(obj.model_dump_json(indent=2))
    return path


def load_json(format_name: str, path: str):
    """Load a saved JSON file back into its format class."""
    schema, _ = FORMATS[format_name]
    with open(path, encoding="utf-8") as fh:
        return schema.model_validate(json.load(fh))


# ===========================================================================
# DEMO - a two-step chain: raw Jira text -> UserStory -> TestCaseList
# ===========================================================================

if __name__ == "__main__":
    # Raw text, as a Jira agent might fetch it.                >>> CHANGE ME <<<
    jira_text = """
    SHOP-101  Add items to cart
    As a logged-in user, I want to add items to my shopping cart so that I can
    purchase them later.
    AC: the cart badge shows the item count; items stay in the cart after refresh;
    the same item added twice increases quantity instead of adding a new row.
    """

    print("=== Step 1: text -> UserStory ===")
    story = generate("user_story", jira_text)
    print(story.model_dump_json(indent=2))

    print("\n=== Step 2: UserStory -> TestCaseList ===")
    cases = generate("test_cases",
                     f"Write 3 test cases for this story:\n{story.model_dump_json()}")
    for tc in cases.testcases:                  # typed objects: use tc.title, tc.steps, ...
        print(f"\n[{tc.id}] {tc.title}  ({tc.priority}, {tc.type})")
        for i, step in enumerate(tc.steps, 1):
            print(f"   {i}. {step}")
        print(f"   Expected: {tc.expected_result}")

    path = save_json(cases, "reports/testcases_SHOP-101.json")
    print(f"\nSaved {len(cases.testcases)} test cases to {path}")
    print("Next agent can load them with: load_json('test_cases', path)")
