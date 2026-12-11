"""github-lite-mcp: token-frugal GitHub tools for AI assistants.

Every tool returns short, flat JSON: no PR bodies, no CI logs, bot comments
collapsed to their result table. Designed to replace the verbose search/read
calls of the full GitHub MCP server for day-to-day PR follow-up.
"""
from __future__ import annotations

import json
import os
import re
import urllib.error
import urllib.parse
import urllib.request

from mcp.server.fastmcp import FastMCP

API = os.environ.get("GITHUB_API_URL", "https://api.github.com").rstrip("/")
TOKEN = os.environ.get("GITHUB_TOKEN", "")
MAX_TEXT = int(os.environ.get("GHLITE_MAX_TEXT", "400"))

mcp = FastMCP(
    "github-lite",
    instructions="Compact GitHub PR follow-up. Prefer these tools over verbose search/read tools.",
    host=os.environ.get("MCP_HOST", "127.0.0.1"),
    port=int(os.environ.get("MCP_PORT", "8790")),
    streamable_http_path="/mcp",
    stateless_http=True,
    json_response=True,
)


def gh(path: str, params: dict | None = None):
    url = API + path + ("?" + urllib.parse.urlencode(params) if params else "")
    headers = {"Accept": "application/vnd.github+json", "User-Agent": "github-lite-mcp",
               "X-GitHub-Api-Version": "2022-11-28"}
    if TOKEN:
        headers["Authorization"] = "Bearer " + TOKEN
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=30) as r:
            return json.loads(r.read())
    except urllib.error.HTTPError as exc:
        raise RuntimeError(f"GitHub API {exc.code} on {path}: {exc.read(300).decode('utf-8', 'replace')}") from exc


def short(text: str | None, limit: int = MAX_TEXT) -> str:
    text = re.sub(r"<!--.*?-->", "", text or "", flags=re.S)
    text = re.sub(r"<details>.*?</details>", "[details omitted]", text, flags=re.S)
    text = re.sub(r"\s+", " ", text).strip()
    return text if len(text) <= limit else text[: limit - 1] + "…"


def result_table(body: str) -> list[str]:
    """Keep only markdown table rows (CI result summaries), drop logs and screenshots."""
    body = re.sub(r"<details.*?</details>", "", body or "", flags=re.S)
    rows = [line.strip() for line in body.splitlines() if line.strip().startswith("|")]
    return [r for r in rows if not re.fullmatch(r"\|[\s|:-]+\|", r)][:12]


@mcp.tool()
def list_prs(query: str = "author:@me is:open", limit: int = 20) -> list[dict]:
    """PRs matching a GitHub search (e.g. 'author:@me org:community-scripts is:open').
    One line per PR: repo, number, title, state, draft, labels, updated date."""
    data = gh("/search/issues", {"q": "is:pr " + query, "per_page": max(1, min(limit, 50)), "sort": "updated"})
    out = []
    for item in data.get("items", []):
        out.append({
            "repo": item["repository_url"].split("/repos/", 1)[-1],
            "number": item["number"],
            "title": item["title"][:100],
            "state": "merged" if item.get("pull_request", {}).get("merged_at") else item["state"],
            "draft": item.get("draft", False),
            "labels": [l["name"] for l in item.get("labels", [])],
            "comments": item.get("comments", 0),
            "updated": item["updated_at"][:10],
        })
    return out


@mcp.tool()
def pr_status(owner: str, repo: str, number: int) -> dict:
    """Compact status of one PR: state, draft, mergeable, checks summary, latest CI result
    table from bots and the last human comments (truncated). Never returns logs or the body."""
    pr = gh(f"/repos/{owner}/{repo}/pulls/{number}")
    checks = gh(f"/repos/{owner}/{repo}/commits/{pr['head']['sha']}/check-runs", {"per_page": 100})
    tally: dict[str, int] = {}
    failing = []
    for run in checks.get("check_runs", []):
        key = run.get("conclusion") or run.get("status")
        tally[key] = tally.get(key, 0) + 1
        if key in ("failure", "timed_out", "action_required", "cancelled"):
            failing.append(run["name"][:60])
    comments = gh(f"/repos/{owner}/{repo}/issues/{number}/comments", {"per_page": 100})
    humans, ci_table = [], []
    for c in comments:
        login = c["user"]["login"]
        if c["user"].get("type") == "Bot" or login.endswith("[bot]"):
            table = result_table(c["body"])
            if table:
                ci_table = table  # keep the latest bot result table only
        else:
            humans.append({"by": login, "at": c["created_at"][:10], "text": short(c["body"], 300)})
    reviews = gh(f"/repos/{owner}/{repo}/pulls/{number}/reviews", {"per_page": 50})
    return {
        "title": pr["title"][:100],
        "state": "merged" if pr.get("merged") else pr["state"],
        "draft": pr["draft"],
        "mergeable": pr.get("mergeable_state"),
        "head": pr["head"]["sha"][:7],
        "checks": tally,
        "failing_checks": failing[:10],
        "reviews": [{"by": r["user"]["login"], "state": r["state"]} for r in reviews][-5:],
        "ci_result": ci_table,
        "human_comments": humans[-5:],
        "url": pr["html_url"],
    }


@mcp.tool()
def pr_comments(owner: str, repo: str, number: int, include_bots: bool = False, last: int = 10) -> list[dict]:
    """Last comments of a PR/issue, truncated. Bots are skipped unless include_bots=True,
    and even then only their result tables are returned."""
    comments = gh(f"/repos/{owner}/{repo}/issues/{number}/comments", {"per_page": 100})
    out = []
    for c in comments:
        bot = c["user"].get("type") == "Bot" or c["user"]["login"].endswith("[bot]")
        if bot and not include_bots:
            continue
        entry = {"by": c["user"]["login"], "at": c["created_at"][:10]}
        if bot:
            entry["table"] = result_table(c["body"])
        else:
            entry["text"] = short(c["body"])
        out.append(entry)
    return out[-max(1, min(last, 30)):]


if __name__ == "__main__":
    mcp.run(transport="streamable-http")
