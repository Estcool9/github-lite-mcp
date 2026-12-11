# github-lite-mcp

Token-frugal GitHub tools for AI assistants (Claude, ChatGPT, Open WebUI…), served over MCP Streamable HTTP.

The official GitHub MCP server returns full PR bodies and every bot comment. On repositories whose CI bots post install logs (e.g. community-scripts), one `get_comments` call can cost ~40,000 tokens. These three tools return the same useful information in a few hundred:

| Tool | Returns |
|---|---|
| `list_prs(query, limit)` | One line per PR: repo, number, title, state, draft, labels, updated |
| `pr_status(owner, repo, number)` | State, draft, mergeable, check-run tally, failing checks, reviews, **latest bot result table only**, last 5 human comments (truncated) |
| `pr_comments(owner, repo, number, include_bots, last)` | Human comments truncated; bots skipped (or reduced to their table) |

Read-only by design: use the official server for writes.

## Run

```bash
python3 -m venv venv && venv/bin/pip install -r requirements.txt
GITHUB_TOKEN=github_pat_xxx MCP_HOST=0.0.0.0 MCP_PORT=8790 venv/bin/python server.py
# endpoint: http://HOST:8790/mcp
```

Use a fine-grained token with read-only access (Pull requests, Issues, Checks, Metadata). Put it behind your MCP gateway (MCPHub, Cloudflare Access); the endpoint itself has no auth.

## License

MIT
