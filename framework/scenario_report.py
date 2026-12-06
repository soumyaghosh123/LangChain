"""Scenario-wise test report for the Playwright AI agent.

Two sources go into each scenario's entry:
  - the agent's own verdict  (ScenarioReport, returned as structured output)
  - the actual tool calls    (read from the agent's message trace)
The trace is the evidence: it shows what the browser really did, so you can
check the agent's PASS/FAIL against it.

write_reports() saves a self-contained HTML file (screenshots embedded) and a
JSON copy into the reports/ folder.
"""

import base64
import html
import json
import os
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field


# --------------------------------------------------------------------------
# What the agent must return for each scenario (structured output)
# --------------------------------------------------------------------------

class StepResult(BaseModel):
    step: str = Field(description="The test step, as written in the scenario")
    status: Literal["PASS", "FAIL", "SKIPPED"]
    details: str = Field(description="What actually happened in the browser for this step")


class ScenarioReport(BaseModel):
    status: Literal["PASS", "FAIL"] = Field(
        description="PASS only if the expected result was actually observed on the page")
    actual_result: str = Field(description="What the page showed at the end of the scenario")
    steps: list[StepResult]
    summary: str = Field(description="One or two sentences explaining the verdict")


# --------------------------------------------------------------------------
# Turning the agent's messages into a list of tool calls
# --------------------------------------------------------------------------

def extract_trace(messages) -> list[dict]:
    """Pair every Playwright tool call with the browser's answer.

    The structured-output tool (ScenarioReport) is left out: it is the
    verdict, not a browser action.
    """
    outputs = {m.tool_call_id: m.content for m in messages if m.type == "tool"}
    trace = []
    for msg in messages:
        for call in getattr(msg, "tool_calls", []) or []:
            if call["name"] == ScenarioReport.__name__:
                continue
            trace.append({
                "tool": call["name"],
                "args": call["args"],
                "output": str(outputs.get(call["id"], "")),
            })
    return trace


# --------------------------------------------------------------------------
# Report files
# --------------------------------------------------------------------------

CSS = """
body{font-family:Segoe UI,Arial,sans-serif;margin:0;background:#f5f6f8;color:#1f2328}
header{background:#1f2328;color:#fff;padding:20px 32px}
header h1{margin:0 0 4px;font-size:22px} header p{margin:0;color:#c9d1d9;font-size:13px}
main{padding:24px 32px;max-width:1100px}
.tiles{display:flex;gap:12px;margin-bottom:24px}
.tile{background:#fff;border-radius:8px;padding:14px 20px;min-width:110px;box-shadow:0 1px 2px #0002}
.tile b{display:block;font-size:26px} .tile span{font-size:12px;color:#57606a;text-transform:uppercase}
table{border-collapse:collapse;width:100%;background:#fff;font-size:14px}
th,td{text-align:left;padding:8px 10px;border-bottom:1px solid #e5e7eb;vertical-align:top}
th{background:#f0f2f4;font-weight:600}
.badge{display:inline-block;padding:2px 10px;border-radius:12px;font-size:12px;font-weight:700;color:#fff}
.PASS{background:#1a7f37} .FAIL{background:#cf222e} .ERROR{background:#9a6700} .SKIPPED{background:#6e7781}
.card{background:#fff;border-radius:8px;padding:18px 22px;margin:20px 0;box-shadow:0 1px 2px #0002}
.card h2{margin:0 0 10px;font-size:18px}
.meta{font-size:14px;margin:4px 0} .meta b{display:inline-block;width:120px;color:#57606a}
details{margin-top:12px} summary{cursor:pointer;font-weight:600}
code{font-size:12px;background:#f0f2f4;padding:1px 4px;border-radius:4px;word-break:break-all}
img{max-width:100%;border:1px solid #d0d7de;border-radius:6px;margin-top:8px}
"""


def _e(text) -> str:
    return html.escape(str(text))


def _badge(status: str) -> str:
    return f'<span class="badge {status}">{status}</span>'


def _embed_image(path: str | None) -> str:
    if not path or not os.path.exists(path):
        return "<p><i>No screenshot captured.</i></p>"
    data = base64.b64encode(open(path, "rb").read()).decode()
    return f'<img alt="{_e(path)}" src="data:image/png;base64,{data}">'


def _scenario_card(r: dict) -> str:
    steps = "".join(
        f"<tr><td>{i}</td><td>{_e(s['step'])}</td><td>{_badge(s['status'])}</td>"
        f"<td>{_e(s['details'])}</td></tr>"
        for i, s in enumerate(r["steps"], 1)
    ) or '<tr><td colspan="4"><i>No steps reported.</i></td></tr>'

    trace = "".join(
        f"<tr><td>{i}</td><td><code>{_e(t['tool'])}</code></td>"
        f"<td><code>{_e(json.dumps(t['args']))}</code></td><td>{_e(t['output'][:400])}</td></tr>"
        for i, t in enumerate(r["trace"], 1)
    )

    return f"""
<section class="card" id="{_e(r['id'])}">
  <h2>{_e(r['id'])} &middot; {_e(r['name'])} {_badge(r['status'])}</h2>
  <p class="meta"><b>Expected</b>{_e(r['expected'])}</p>
  <p class="meta"><b>Actual</b>{_e(r['actual_result'])}</p>
  <p class="meta"><b>Summary</b>{_e(r['summary'])}</p>
  <p class="meta"><b>Duration</b>{r['duration_s']:.1f}s &nbsp; ({len(r['trace'])} browser actions)</p>
  <h3>Steps</h3>
  <table><tr><th>#</th><th>Step</th><th>Status</th><th>Details</th></tr>{steps}</table>
  <details><summary>Browser actions (tool calls)</summary>
    <table><tr><th>#</th><th>Tool</th><th>Arguments</th><th>Browser answer</th></tr>{trace}</table>
  </details>
  <details open><summary>Final screenshot</summary>{_embed_image(r.get('screenshot'))}</details>
</section>"""


def write_reports(results: list[dict], title: str, out_dir: str = "reports") -> tuple[str, str]:
    """Write reports/<timestamp>.html and .json. Returns both paths."""
    os.makedirs(out_dir, exist_ok=True)
    stamp = datetime.now()
    base = os.path.join(out_dir, f"report_{stamp:%Y%m%d_%H%M%S}")

    counts = {s: sum(r["status"] == s for r in results) for s in ("PASS", "FAIL", "ERROR")}
    total_time = sum(r["duration_s"] for r in results)

    summary_rows = "".join(
        f'<tr><td><a href="#{_e(r["id"])}">{_e(r["id"])}</a></td><td>{_e(r["name"])}</td>'
        f'<td>{_badge(r["status"])}</td><td>{r["duration_s"]:.1f}s</td><td>{_e(r["summary"])}</td></tr>'
        for r in results
    )

    page = f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><title>{_e(title)}</title><style>{CSS}</style></head>
<body>
<header><h1>{_e(title)}</h1><p>Generated {stamp:%Y-%m-%d %H:%M:%S}</p></header>
<main>
  <div class="tiles">
    <div class="tile"><b>{len(results)}</b><span>Scenarios</span></div>
    <div class="tile"><b style="color:#1a7f37">{counts['PASS']}</b><span>Passed</span></div>
    <div class="tile"><b style="color:#cf222e">{counts['FAIL']}</b><span>Failed</span></div>
    <div class="tile"><b style="color:#9a6700">{counts['ERROR']}</b><span>Errors</span></div>
    <div class="tile"><b>{total_time:.0f}s</b><span>Total time</span></div>
  </div>
  <table><tr><th>ID</th><th>Scenario</th><th>Status</th><th>Time</th><th>Summary</th></tr>{summary_rows}</table>
  {''.join(_scenario_card(r) for r in results)}
</main></body></html>"""

    with open(base + ".html", "w", encoding="utf-8") as fh:
        fh.write(page)
    with open(base + ".json", "w", encoding="utf-8") as fh:
        json.dump({"title": title, "generated": stamp.isoformat(), "results": results}, fh, indent=2)
    return base + ".html", base + ".json"
