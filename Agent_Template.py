"""
LangChain Agent Template
========================
A starting point for building a new AI agent in Python. Copy this file,
rename it, and change the parts marked  >>> CHANGE ME <<<.

It brings together everything from examples 01-10:
  1. Choosing an LLM provider  (DeepSeek, Groq, Gemini, Ollama)
  2. Tools                     (@tool functions the agent can call)
  3. Memory                    (InMemorySaver + thread_id)
  4. Structured output         (Pydantic model -> typed Python object)
  5. Running questions         (one at a time, or in parallel with asyncio)

Setup
-----
  pip install langchain langgraph langchain-deepseek langchain-groq \
              langchain-google-genai langchain-ollama python-dotenv requests

  .env file (only the provider you use needs a key):
      LLM_PROVIDER=deepseek          # deepseek | groq | gemini | ollama
      DEEPSEEK_API_KEY=...   DEEPSEEK_MODEL=deepseek-chat
      GROQ_API_KEY=...       LLM_MODEL=openai/gpt-oss-120b
      GOOGLE_API_KEY=...     GEMINI_MODEL=gemini-flash-lite-latest

Run
---
  python 11_Agent_Template.py
"""

import asyncio
import os
import re
import sys
import time
from typing import Literal

import requests
from dotenv import load_dotenv
from pydantic import BaseModel
from langchain.agents import create_agent
from langchain.agents.structured_output import ToolStrategy
from langchain.tools import tool
from langgraph.checkpoint.memory import InMemorySaver

load_dotenv()                               # read API keys from .env
sys.stdout.reconfigure(encoding="utf-8")    # avoid UnicodeEncodeError on Windows console


# ---------------------------------------------------------------------------
# STEP 1: Pick the LLM
# ---------------------------------------------------------------------------
# Set LLM_PROVIDER in .env to switch providers without touching the code.
# Each import sits inside its branch, so you only need the package you use.

def get_model(temperature: float = 0):
    provider = os.getenv("LLM_PROVIDER", "deepseek").lower()

    if provider == "deepseek":
        from langchain_deepseek import ChatDeepSeek
        return ChatDeepSeek(model=os.getenv("DEEPSEEK_MODEL", "deepseek-chat"),
                            temperature=temperature)

    if provider == "groq":
        from langchain_groq import ChatGroq
        return ChatGroq(model=os.getenv("LLM_MODEL", "openai/gpt-oss-120b"),
                        temperature=temperature)

    if provider == "gemini":
        from langchain_google_genai import ChatGoogleGenerativeAI
        return ChatGoogleGenerativeAI(model=os.getenv("GEMINI_MODEL", "gemini-flash-lite-latest"),
                                      temperature=temperature)

    if provider == "ollama":                # local model, no API key needed
        from langchain_ollama import ChatOllama
        return ChatOllama(model=os.getenv("OLLAMA_MODEL", "gemma3:270m"),
                          temperature=temperature)

    raise ValueError(f"Unknown LLM_PROVIDER: {provider!r}")


# ---------------------------------------------------------------------------
# STEP 2: Define tools                                     >>> CHANGE ME <<<
# ---------------------------------------------------------------------------
# A tool is a normal Python function with @tool on top.
# The agent decides when to call it, based on:
#   - the function NAME
#   - the DOCSTRING      (write it clearly: it is the model's only manual)
#   - the TYPE HINTS     (they tell the model which arguments to send)
# Return a short string or number. Big returns cost tokens and can hit rate limits.

HEADERS = {"User-Agent": "Mozilla/5.0"}


@tool
def add(a: int, b: int) -> int:
    """Add two numbers and return the sum."""
    return a + b


@tool
def multiply(a: int, b: int) -> int:
    """Multiply two numbers and return the product."""
    return a * b


@tool
def web_content_tool(url: str) -> str:
    """Fetch a web page from a URL and return its plain text (first 1500 characters)."""
    try:
        res = requests.get(url, headers=HEADERS, timeout=10)
        text = re.sub(r"<[^>]*>", " ", res.text)   # strip HTML tags
        text = re.sub(r"\s+", " ", text)            # collapse whitespace
        return text[:1500]
    except Exception as e:
        return f"Error fetching web content: {e}"


TOOLS = [add, multiply, web_content_tool]


# ---------------------------------------------------------------------------
# STEP 3: (Optional) Structured output                     >>> CHANGE ME <<<
# ---------------------------------------------------------------------------
# Want a Python object back instead of free text? Describe it with Pydantic.
# The agent fills in every field, and you read result["structured_response"].

class TestCase(BaseModel):
    title: str
    steps: list[str]
    expected_result: str
    priority: Literal["High", "Medium", "Low"]


class TestCaseList(BaseModel):
    testcases: list[TestCase]


# ---------------------------------------------------------------------------
# STEP 4: Build the agent
# ---------------------------------------------------------------------------

SYSTEM_PROMPT = (                                           # >>> CHANGE ME <<<
    "You are a helpful QA automation assistant. "
    "Use a tool whenever one fits the task. Keep answers short and clear."
)


def build_agent(tools=None, response_format=None, memory: bool = True,
                system_prompt: str = SYSTEM_PROMPT):
    """
    tools           : list of @tool functions, or None for a plain chat agent
    response_format : a Pydantic class for structured output, or None for text
    memory          : True = remember earlier messages in the same thread_id
    """
    return create_agent(
        model=get_model(),
        tools=tools or [],
        system_prompt=system_prompt,
        checkpointer=InMemorySaver() if memory else None,
        # ToolStrategy works with every provider (DeepSeek has no native JSON-schema mode)
        response_format=ToolStrategy(response_format) if response_format else None,
    )


# ---------------------------------------------------------------------------
# STEP 5: Ask the agent
# ---------------------------------------------------------------------------

def ask(agent, question: str, thread_id: str = "default"):
    """Send one question. Returns the full result dict.

    thread_id is the conversation ID that memory uses:
      - same thread_id      -> the agent remembers earlier questions
      - different thread_id -> a fresh conversation
    The agent needs it whenever it was built with memory=True.
    """
    return agent.invoke(
        {"messages": [{"role": "user", "content": question}]},
        config={"configurable": {"thread_id": thread_id}},
    )


def answer_text(result) -> str:
    """Get the final text reply from a result."""
    return result["messages"][-1].content


def tools_used(result) -> list[str]:
    """List the tools the agent called for the LATEST question.

    With memory on, result["messages"] holds the whole conversation, so only
    look at the messages after the last user (human) message.
    """
    messages = result["messages"]
    last_user = max(i for i, m in enumerate(messages) if m.type == "human")
    return [call["name"]
            for msg in messages[last_user:]
            for call in getattr(msg, "tool_calls", []) or []]


async def ask_parallel(agent, questions: list[str]):
    """Send several independent questions at the same time (no shared memory)."""
    return await asyncio.gather(*[
        agent.ainvoke(
            {"messages": [{"role": "user", "content": q}]},
            config={"configurable": {"thread_id": f"parallel-{i}"}},
        )
        for i, q in enumerate(questions)
    ])


# ---------------------------------------------------------------------------
# DEMOS: each one shows a single pattern. Delete the ones you don't need.
# ---------------------------------------------------------------------------

def demo_tools_and_memory():
    print("\n=== Demo 1: tools + memory ===")
    agent = build_agent(tools=TOOLS)
    for q in ["My name is Alex. What is 12 * 7?",
              "Add 10 to that result. Also, what is my name?"]:
        result = ask(agent, q, thread_id="demo-1")      # same thread -> remembers
        print(f"\nQ: {q}\nTools: {tools_used(result)}\nA: {answer_text(result)}")


def demo_structured_output():
    print("\n=== Demo 2: structured output ===")
    agent = build_agent(response_format=TestCaseList, memory=False)
    result = agent.invoke({"messages": [{"role": "user", "content":
        "Generate 2 test cases for: As a user, I want to log in with email and password."}]})
    for tc in result["structured_response"].testcases:   # typed Python objects
        print(f"\n[{tc.priority}] {tc.title}")
        for step in tc.steps:
            print(f"   - {step}")
        print(f"   Expected: {tc.expected_result}")


def demo_sequential_vs_parallel():
    """
    SEQUENTIAL: a normal for-loop. Each question waits for the previous answer.
        Use it when questions DEPEND on each other (follow-ups, shared memory),
        or when your API has tight rate limits.
    PARALLEL: asyncio.gather sends all questions at once.
        Use it when questions are INDEPENDENT. Total time is about the slowest
        single call, not the sum of all calls.
    """
    print("\n=== Demo 3: sequential vs parallel ===")
    agent = build_agent(system_prompt="Explain each concept in 2 short sentences.")
    questions = ["What is smoke testing?", "What is sanity testing?",
                 "What is regression testing?"]

    # --- Sequential: one after another ---
    start = time.perf_counter()
    for i, q in enumerate(questions):
        result = ask(agent, q, thread_id=f"seq-{i}")
        print(f"\n[seq] Q: {q}\nA: {answer_text(result)}")
    print(f"\nSequential: {time.perf_counter() - start:.1f}s")

    # --- Parallel: all at the same time ---
    start = time.perf_counter()
    results = asyncio.run(ask_parallel(agent, questions))
    for q, r in zip(questions, results):              # same order as questions
        print(f"\n[par] Q: {q}\nA: {answer_text(r)}")
    print(f"\nParallel:   {time.perf_counter() - start:.1f}s")


if __name__ == "__main__":
    demo_tools_and_memory()
    demo_structured_output()
    demo_sequential_vs_parallel()
