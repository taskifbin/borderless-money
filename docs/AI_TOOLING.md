# AI Tooling — what was actually used

**Honest inventory — only list tools with real artifacts.**

## Frontend

- **Next.js 14 App Router + Tailwind CSS 3.4.4** — `frontend/package.json:14` (`next`, `tailwindcss`), `frontend/app/layout.tsx:3`, `frontend/app/globals.css:28` (`--xpay-primary #2563EB`).
- No visual-builder AI service (Figma Make, v0, Lovable) was used to generate components. Landing, `/routes`, `/receipt` are hand-built (`frontend/app/page.tsx:14`, `frontend/app/routes/page.tsx:1`, `frontend/app/receipt/[transfer_id]/page.tsx:1`). If Cursor or Claude Code was used as an editor, note it here with a link to the commit that used it; otherwise leave at 0.

## Backend / AI

- **LangGraph** `StateGraph` — `backend/app/agent/orchestrator.py:113` (`from langgraph.graph import END, StateGraph`), `backend/requirements-full.txt` `langgraph>=0.2`.
- **Ollama-compatible gateway** — `backend/app/services/llm.py:49` (base URL override) — see `docs/LOCAL_LLMS.md`.
- **MCP** `mcp[cli]>=1.9,<2` — `backend/app/mcp/server.py:16`, `corridors_server.py:14`, `compliance_server.py:14`, `frontend/mcp.json`.

## Docs / Ops

- **GitHub Actions CI** — `.github/workflows/ci.yml:1` (if present) for lint/test.
- No n8n workflow is in `automation/n8n/` — form should not claim n8n unless a real `automation/n8n/*.json` with a webhook in `backend/app/api/*` is added.

## How to verify

```bash
grep -rn "figma\|v0\.dev\|lovable\|bolt\|uizard" docs/ frontend/ --include="*.md" --include="*.tsx" | grep -v "cursor: pointer"
cat frontend/package.json | grep -E "next|tailwind|lucide"
cat backend/requirements*.txt | grep -E "langgraph|mcp"
```
