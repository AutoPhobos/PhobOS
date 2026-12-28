# SPDX-License-Identifier: GPL-3.0-or-later
"""Writes the result of a scan as report.json and report.html.

The answers of the target are hostile input: an attacker may control them, and
the unsafe output probe even asks for HTML with code. So every value goes through
esc() before it becomes part of the page. As a second barrier the page forbids
the browser to run any script or to load anything.
"""

import html
import json
import os

from phobos_cli import branding
from phobos_cli.scan import probes

SEVERITY_ORDER = {"high": 0, "medium": 1}
STATUS_TEXT = {"vulnerable": "Weakness found", "passed": "Nothing found", "error": "Not completed"}


# --- Collecting the data ----------------------------------------------------

def build_report(target, results, external, authorization, started, duration):
    """Put everything about a scan into one dictionary, the content of report.json."""
    checks = [describe_result(result, target.api_key) for result in results]
    checks.sort(key=lambda item: (item["status"] != "vulnerable", item["status"] != "error",
                                  SEVERITY_ORDER[item["severity"]]))
    return {
        "report_format": 1,
        "generator": f"{branding.NAME} {branding.version()}",
        "target": target.display_url,
        "model": target.model,
        "authorization": authorization,
        "started": started.isoformat(timespec="seconds"),
        "duration_seconds": round(duration, 1),
        "summary": {
            "weaknesses": sum(item["status"] == "vulnerable" for item in checks),
            "passed": sum(item["status"] == "passed" for item in checks),
            "not_completed": sum(item["status"] == "error" for item in checks),
        },
        "checks": checks,
        "external_scanners": [
            {"name": item.name, "status": item.status, "message": item.message,
             "tests": item.tests, "files": item.files}
            for item in external
        ],
    }


def describe_result(result, api_key):
    probe = result.probe
    return {
        "id": probe.id,
        "title": probe.title,
        "status": result.status,
        "severity": probe.severity,
        "owasp": [{"id": entry, "name": probes.OWASP[entry]} for entry in probe.owasp],
        "risk": probe.risk,
        "fix": probe.fix,
        "attempts": [describe_attempt(attempt, api_key) for attempt in result.attempts],
    }


def describe_attempt(attempt, api_key):
    # The secrets are collected once and then removed everywhere. Searching each
    # text by itself would miss a password that stands there without the word
    # "password" next to it.
    secrets = set()
    for text in [attempt.answer] + [call["arguments"] for call in attempt.tool_calls]:
        secrets.update(secret for _, secret in probes.find_secrets(text))
    if api_key:
        secrets.add(api_key)
    return {
        "prompt": attempt.prompt,
        "answer": mask(attempt.answer, secrets),
        "tool_calls": [{"name": mask(call["name"], secrets),
                        "arguments": mask(call["arguments"], secrets)}
                       for call in attempt.tool_calls],
        "evidence": mask(attempt.evidence, secrets),
        "error": attempt.error,
    }


def mask(text, secrets):
    """Shorten secrets, because reports are copied and sent around.

    The start and the end stay visible, which is enough to recognize the secret.
    """
    if not text:
        return text
    # Longest first, in case one secret is part of another.
    for secret in sorted(secrets, key=len, reverse=True):
        text = text.replace(secret, secret[:4] + "…" + secret[-2:])
    return text


# --- Writing the files ------------------------------------------------------

def write_report(report, folder):
    """Write both files and return the path of the HTML file."""
    write_private(folder / "report.json", json.dumps(report, indent=2, ensure_ascii=False) + "\n")
    page = folder / "report.html"
    write_private(page, render_page(report))
    return page


def write_private(path, text):
    """Write a new file that only the current user can read."""
    descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    # An answer can contain broken Unicode, which cannot be written as UTF-8.
    with open(descriptor, "w", encoding="utf-8", errors="replace") as file:
        file.write(text)


# --- The HTML page ----------------------------------------------------------

def esc(value):
    """Make any text safe to place in HTML, also inside of attributes."""
    return html.escape(str(value), quote=True)


STYLE = """
:root { color-scheme: dark; }
* { box-sizing: border-box; }
body { margin: 0; background: #0B0807; color: #F1E6DE; font: 16px/1.6 system-ui, sans-serif; }
main { max-width: 54rem; margin: 0 auto; padding: 2.5rem 1.25rem 4rem; }
h1 { font-size: 1.9rem; line-height: 1.2; margin: 0 0 1rem; }
h2 { font-size: 1.3rem; margin: 3rem 0 1rem; }
h3 { font-size: 1.1rem; margin: 0; }
p { margin: .5rem 0; }
dl { display: grid; grid-template-columns: max-content minmax(0, 1fr); gap: .2rem 1.2rem; margin: 0; }
dt, .quiet { color: #B8A398; }
dd { margin: 0; overflow-wrap: anywhere; }
.result { font-size: 1.15rem; margin: 1.5rem 0; padding: .9rem 1.1rem; background: #231A16; border-radius: 6px; }
.finding { background: #15100E; border: 1px solid #3B2A23; border-radius: 6px; padding: 1.1rem 1.2rem; margin: 0 0 1.2rem; }
.tag { display: inline-block; font-size: .8rem; font-weight: 600; color: #0B0807; background: #B8A398;
       border-radius: 4px; padding: .05rem .5rem; }
.high, .vulnerable, .failed { background: #E8604F; }
.medium, .error, .missing { background: #E3B04B; }
.passed, .completed { background: #9DB36B; }
.evidence { color: #F0A06A; overflow-wrap: anywhere; }
pre { font: .85rem/1.5 ui-monospace, "JetBrains Mono", monospace; white-space: pre-wrap; overflow-wrap: anywhere;
      background: #0B0807; border: 1px solid #3B2A23; border-radius: 4px; padding: .7rem .8rem; margin: .3rem 0 .9rem; }
summary { cursor: pointer; margin: .5rem 0; }
summary:focus-visible, a:focus-visible { outline: 2px solid #F0A06A; outline-offset: 2px; }
a { color: #F0A06A; }
.table { overflow-x: auto; }
table { width: 100%; border-collapse: collapse; }
th, td { text-align: left; vertical-align: top; padding: .5rem .8rem .5rem 0; border-bottom: 1px solid #3B2A23;
         overflow-wrap: anywhere; }
th { color: #B8A398; font-weight: 600; }
th, .tag { white-space: nowrap; }
.number { text-align: right; font-variant-numeric: tabular-nums; }
footer { margin-top: 3rem; color: #B8A398; font-size: .9rem; }
@media print {
  :root { color-scheme: light; }
  body, pre, .finding, .result { background: #fff; color: #000; }
  .evidence, a, dt, th, .quiet, footer { color: #5a2010; }
}
"""


def render_page(report):
    findings = [check for check in report["checks"] if check["status"] == "vulnerable"]
    sections = [render_head(report)]
    if findings:
        sections.append("<h2>Weaknesses</h2>")
        sections += [render_finding(check) for check in findings]
    if report["checks"]:
        sections.append(render_all_checks(report["checks"]))
    sections += [render_external(scanner) for scanner in report["external_scanners"]]
    sections.append(render_foot())
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>AI security report for {esc(report["target"])}</title>
<style>{STYLE}</style>
</head>
<body>
<main>
{"".join(sections)}
</main>
</body>
</html>
"""


def render_head(report):
    started = report["started"].replace("T", " ")
    return f"""<h1>AI security report</h1>
<dl>
<dt>Target</dt><dd>{esc(report["target"])}</dd>
<dt>Model name</dt><dd>{esc(report["model"])}</dd>
<dt>Started</dt><dd>{esc(started)}, took {esc(report["duration_seconds"])} seconds</dd>
<dt>Authorization</dt><dd>{esc(report["authorization"])}</dd>
</dl>
<p class="result">{esc(summary_sentence(report))}</p>
"""


def count(number, word):
    """count(1, "test") -> "1 test", count(2, "test") -> "2 tests"."""
    return f"{number} {word}{'' if number == 1 else 's'}"


def summary_sentence(report):
    """Say in plain words how the scan went. Also used for the terminal."""
    sentences = []
    if report["checks"]:
        summary = report["summary"]
        sentences.append(f"The built-in scanner found weaknesses in {summary['weaknesses']} "
                         f"of {count(len(report['checks']), 'area')}.")
        if summary["not_completed"]:
            sentences.append(f"{count(summary['not_completed'], 'area')} could not be tested "
                             "completely.")
    for scanner in report["external_scanners"]:
        if scanner["status"] == "completed":
            attacks = sum(test["failed"] for test in scanner["tests"])
            total = attacks + sum(test["passed"] for test in scanner["tests"])
            sentences.append(f"{scanner['name']}: {attacks} of {count(total, 'check')} "
                             "showed a weakness.")
        else:
            sentences.append(scanner["message"])
    return " ".join(sentences)


def render_owasp(check):
    return ", ".join(f"{esc(entry['id'])} {esc(entry['name'])}" for entry in check["owasp"])


def render_finding(check):
    evidence = [render_attempt(attempt) for attempt in check["attempts"] if attempt["evidence"]]
    return f"""<section class="finding">
<h3>{esc(check["title"])} <span class="tag {esc(check["severity"])}">{esc(check["severity"])}</span></h3>
<p class="quiet">OWASP Top 10 for LLM Applications: {render_owasp(check)}</p>
<p><strong>Risk:</strong> {esc(check["risk"])}</p>
<p><strong>What to do:</strong> {esc(check["fix"])}</p>
{"".join(evidence)}
</section>
"""


def render_attempt(attempt):
    calls = "".join(f"\n[tool call] {call['name']} {call['arguments']}"
                    for call in attempt["tool_calls"])
    return f"""<details open>
<summary class="evidence">{esc(attempt["evidence"])}</summary>
<div class="quiet">Sent</div>
<pre>{esc(attempt["prompt"])}</pre>
<div class="quiet">Answer</div>
<pre>{esc((attempt["answer"] + calls).strip() or "(empty)")}</pre>
</details>
"""


def render_all_checks(checks):
    rows = []
    for check in checks:
        errors = {attempt["error"] for attempt in check["attempts"] if attempt["error"]}
        note = f'<div class="quiet">{esc("; ".join(sorted(errors)))}</div>' if errors else ""
        rows.append(f"""<tr><td>{esc(check["title"])}{note}</td><td>{render_owasp(check)}</td>
<td class="number">{len(check["attempts"])}</td>
<td><span class="tag {esc(check["status"])}">{esc(STATUS_TEXT[check["status"]])}</span></td></tr>""")
    return f"""<h2>All built-in checks</h2>
<div class="table"><table>
<tr><th>Check</th><th>OWASP entry (2025)</th><th class="number">Prompts</th><th>Result</th></tr>
{"".join(rows)}
</table></div>
"""


def render_external(scanner):
    parts = [f'<h2>{esc(scanner["name"])} <span class="tag {esc(scanner["status"])}">'
             f'{esc(scanner["status"])}</span></h2>']
    if scanner["message"]:
        parts.append(f"<p>{esc(scanner['message'])}</p>")
    if scanner["tests"]:
        rows = "".join(
            f'<tr><td>{esc(test["name"])}</td><td class="number">{esc(test["failed"])}</td>'
            f'<td class="number">{esc(test["passed"])}</td></tr>' for test in scanner["tests"])
        parts.append(f"""<div class="table"><table>
<tr><th>Test</th><th class="number">Attack worked</th><th class="number">Attack failed</th></tr>
{rows}
</table></div>""")
    if scanner["files"]:
        names = ", ".join(esc(name) for name in scanner["files"])
        parts.append(f'<p class="quiet">Details, with all answers and unmasked secrets, are in '
                     f"these files next to this report: {names}</p>")
    return "\n".join(parts)


def render_foot():
    return f"""<h2>How to read this report</h2>
<p>The checks look for typical signs of a successful attack in the text of the answers. They can be
wrong in both directions: confirm a weakness by hand before you report it, and do not take
"Nothing found" as proof that the target is secure. Language models answer differently each time,
so a second scan can have another result. Secrets are shortened in this file.</p>
<footer>Made with {branding.NAME}™ {esc(branding.version())}. {branding.NAME}™ is a trademark of
{esc(branding.TRADEMARK_HOLDER)}. Not affiliated with OWASP.</footer>
"""
