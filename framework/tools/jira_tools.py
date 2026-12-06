"""
JIRA TOOLS - let an agent read user stories from Jira Cloud (read-only).
=========================================================================
Made from tools_template.py. Registered in agent_framework.py -> TOOLSETS as "jira",
so an agent uses it with:   "tools": "jira"

SETUP (.env)
------------
    JIRA_BASE_URL=https://your-site.atlassian.net
    JIRA_EMAIL=you@example.com
    JIRA_API_TOKEN=...        create one at https://id.atlassian.com/manage-profile/security/api-tokens
    JIRA_ISSUE_KEY=PROJ-123   optional: the default issue for your agent prompt

TOOLS
-----
    get_jira_issue(issue_key)      one story: summary, description, acceptance criteria, ...
    search_jira_issues(jql)        find several issues, e.g. all stories in a sprint
    get_issue_comments(issue_key)  the discussion, which often clarifies the story

Every tool returns text and never raises, so the agent can read an error and react.
"""

import os

import requests
from dotenv import load_dotenv
from langchain.tools import tool

load_dotenv()

TIMEOUT = 15


def _jira_get(path: str, params: dict | None = None):
    """GET a Jira REST endpoint. Returns (json, None) or (None, error text)."""
    base = os.getenv("JIRA_BASE_URL", "").rstrip("/")
    email, token = os.getenv("JIRA_EMAIL"), os.getenv("JIRA_API_TOKEN")
    if not (base and email and token):
        return None, "Error: set JIRA_BASE_URL, JIRA_EMAIL and JIRA_API_TOKEN in .env"
    try:
        res = requests.get(f"{base}/rest/api/3/{path}", params=params, auth=(email, token),
                           headers={"Accept": "application/json"}, timeout=TIMEOUT)
    except requests.RequestException as exc:
        return None, f"Error: could not reach Jira: {exc}"
    if res.status_code == 401:
        return None, "Error: Jira rejected the login (401). Check JIRA_EMAIL and JIRA_API_TOKEN."
    if res.status_code == 404:
        return None, "Error: not found (404). Check the issue key, or you lack permission to see it."
    if not res.ok:
        return None, f"Error: Jira returned HTTP {res.status_code}: {res.text[:300]}"
    return res.json(), None


def _adf_to_text(node) -> str:
    """Jira Cloud stores rich text as ADF (a JSON tree). Flatten it to plain text."""
    if node is None:
        return ""
    if isinstance(node, str):
        return node
    if isinstance(node, list):
        return "".join(_adf_to_text(n) for n in node)
    kind = node.get("type")
    if kind == "text":
        return node.get("text", "")
    if kind == "hardBreak":
        return "\n"
    if kind in ("mention", "emoji"):
        return node.get("attrs", {}).get("text", "")
    if kind in ("inlineCard", "blockCard", "embedCard"):   # pasted links
        return node.get("attrs", {}).get("url", "")
    inner = _adf_to_text(node.get("content", []))
    if kind == "listItem":
        return f"- {inner.strip()}\n"
    if kind in ("paragraph", "heading", "codeBlock", "blockquote"):
        return f"{inner.strip()}\n"
    return inner


def _field_text(value) -> str:
    """Custom fields can be ADF, plain text, an option, or a list of those."""
    if value is None:
        return ""
    if isinstance(value, dict) and value.get("type") == "doc":
        return _adf_to_text(value).strip()
    if isinstance(value, dict):
        return str(value.get("value") or value.get("name") or "")
    if isinstance(value, list):
        return ", ".join(filter(None, (_field_text(v) for v in value)))
    return str(value).strip()


@tool
def get_jira_issue(issue_key: str) -> str:
    """Fetch ONE Jira issue (user story, bug, task) by its key, e.g. "SHOP-101".

    Returns the summary, type, status, priority, labels, description and
    acceptance criteria as plain text. Use this whenever you are given an issue
    key and need the requirement details.
    """
    key = issue_key.strip().upper()
    data, err = _jira_get(f"issue/{key}", params={"expand": "names"})
    if err:
        return err

    f, names = data["fields"], data.get("names", {})
    lines = [
        f"Key: {data['key']}",
        f"Summary: {f.get('summary', '')}",
        f"Type: {(f.get('issuetype') or {}).get('name', '')}",
        f"Status: {(f.get('status') or {}).get('name', '')}",
        f"Priority: {(f.get('priority') or {}).get('name', '')}",
        f"Labels: {', '.join(f.get('labels') or []) or '-'}",
        f"Assignee: {(f.get('assignee') or {}).get('displayName', 'Unassigned')}",
        "",
        "Description:",
        _adf_to_text(f.get("description")).strip() or "(empty)",
    ]

    # Acceptance criteria is usually a custom field; find it by its display name.
    for field_id, label in names.items():
        if "acceptance" in label.lower() and f.get(field_id):
            lines += ["", f"{label}:", _field_text(f[field_id])]

    # Parent epic / sub-tasks give useful context, if present.
    if f.get("parent"):
        p = f["parent"]
        lines += ["", f"Parent: {p['key']} {p['fields'].get('summary', '')}"]
    if f.get("subtasks"):
        lines += ["", "Sub-tasks:"] + [f"- {s['key']} {s['fields'].get('summary', '')}"
                                       for s in f["subtasks"]]

    return "\n".join(lines)[:6000]


@tool
def search_jira_issues(jql: str, max_results: int = 10) -> str:
    """Search Jira with JQL and list matching issues (key, type, status, summary).

    Examples:
      project = SHOP AND issuetype = Story AND status = "To Do"
      sprint in openSprints() AND project = SHOP
      labels = checkout ORDER BY created DESC
    Then call get_jira_issue on the keys you need the details for.
    """
    data, err = _jira_get("search/jql", params={
        "jql": jql, "maxResults": max(1, min(max_results, 50)),
        "fields": "summary,status,issuetype",
    })
    if err:
        return err
    issues = data.get("issues", [])
    if not issues:
        return f"No issues match: {jql}"
    return "\n".join(
        f"{i['key']} [{i['fields']['issuetype']['name']}, {i['fields']['status']['name']}] "
        f"{i['fields']['summary']}"
        for i in issues
    )


@tool
def get_issue_comments(issue_key: str, max_comments: int = 10) -> str:
    """Get the latest comments on a Jira issue. Use it when the description is
    unclear: clarifications and agreed decisions are often in the comments."""
    data, err = _jira_get(f"issue/{issue_key.strip().upper()}/comment",
                          params={"maxResults": max_comments, "orderBy": "-created"})
    if err:
        return err
    comments = data.get("comments", [])
    if not comments:
        return "No comments."
    return "\n\n".join(
        f"{c['author']['displayName']} ({c['created'][:10]}):\n{_adf_to_text(c['body']).strip()}"
        for c in comments
    )[:4000]


# The list agent_framework.py loads for  "tools": "jira"
TOOLS = [get_jira_issue, search_jira_issues, get_issue_comments]
