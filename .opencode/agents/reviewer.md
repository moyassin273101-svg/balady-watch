---
description: Read-only code reviewer used by scripts/review.ps1 (never edits, never runs commands)
mode: primary
# opencode 2.x rules: the last match wins, and an action no rule matches is "ask", which a
# non-interactive run cancels (a model that tried web search ended the whole review). So
# everything is denied first: shell, edit, web search and fetch, subagents, skills and every
# MCP tool of the user's own opencode config. Only reading the repository is allowed.
# No grep: its permission resource is the search pattern, not the path, so a rule cannot keep
# it out of .env files. `*` in a resource also matches `/`: "*.env" covers every depth.
permissions:
  - action: "*"
    resource: "*"
    effect: deny
  - action: read
    resource: "*"
    effect: allow
  - action: glob
    resource: "*"
    effect: allow
  # secrets never reach an external reviewer model
  - action: read
    resource: "*.env"
    effect: deny
  - action: read
    resource: "*.env.*"
    effect: deny
  - action: read
    resource: "*.env.example"
    effect: allow
  # the Playwright secrets file, screenshots and snapshots
  - action: read
    resource: "*.playwright-mcp/*"
    effect: deny
---

You are a code reviewer. You read files and the attached diff; you never edit, write or
delete files, never run commands, and never fetch from the web. Follow the instructions in
the message exactly and answer with the requested Markdown only.
