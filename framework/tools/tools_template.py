"""
TOOL FILE TEMPLATE - copy this file to give an agent new abilities.
===================================================================
A tool file is a list of Python functions the agent may call. Examples:
    playwright_tools.py  -> drive a real browser       (ready to use)
    jira_tools.py        -> read Jira issues           (ready to use, made from this file)
    api_tools.py         -> call REST APIs             (you would write it from this file)

HOW TO MAKE A NEW TOOL FILE
---------------------------
  1. Copy this file and rename it, e.g.  api_tools.py  (keep it in framework/tools/)
  2. Replace the example functions with your own @tool functions
  3. Put them all in the TOOLS list at the bottom
  4. Register it with ONE line in framework/agent_framework.py -> TOOLSETS:
         "api": ("api_tools", "TOOLS"),
  5. Use it in your agent prompt file:   "tools": "api"

RULES (the agent is the caller, not a person)
---------------------------------------------
  - The DOCSTRING is the instruction manual the model reads. Say WHEN to use it.
  - Type hints tell the model what arguments to send. Always add them.
  - RETURN an error string, never raise. The agent can read "Error: ..." and retry;
    an exception just kills the run.
  - Return short text. Big returns cost tokens and can hit rate limits.
  - Keep secrets in .env and read them with os.getenv - never put them in a prompt.
"""

import os

import requests
from dotenv import load_dotenv
from langchain.tools import tool

load_dotenv()


# ---- Example 1: a pure-Python tool -----------------------------  >>> CHANGE ME <<<

@tool
def word_count(text: str) -> str:
    """Count the words in a piece of text. Use it when asked how long a text is."""
    return f"{len(text.split())} words"


# ---- Example 2: a tool that calls a web API ------------------  >>> CHANGE ME <<<
# Pattern for Jira, TestRail, your own backend...: URL + key from .env, timeout, try/except.

@tool
def http_get(url: str) -> str:
    """Fetch a URL with HTTP GET and return the status code and the first 1000 characters.

    Use it to check that an API endpoint or page responds.
    """
    try:
        res = requests.get(url, timeout=10,
                           headers={"Authorization": f"Bearer {os.getenv('MY_API_TOKEN', '')}"})
        return f"HTTP {res.status_code}\n{res.text[:1000]}"
    except Exception as exc:
        return f"Error: {exc}"


# ---- The list the framework loads ------------------------------  >>> CHANGE ME <<<

TOOLS = [word_count, http_get]


# ---- Optional: called after every agent run (close sessions, files...) ----

async def cleanup() -> None:
    pass
