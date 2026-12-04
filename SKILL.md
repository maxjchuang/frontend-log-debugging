---
name: frontend-log-debugging
description: Use when diagnosing frontend UI bugs that only reproduce in a browser, especially missing buttons, wrong conditional rendering, unexpected state, failed feature gates, or network-dependent paths that need temporary client-side instrumentation and log collection.
---

# Frontend Log Debugging

## Overview

Use a local HTTP log sink plus temporary frontend instrumentation to collect browser-side facts from the user's real reproduction path. Keep instrumentation narrow, analyze collected JSONL logs, then remove or gate debug code before finishing.

## Workflow

1. Start the local log service:

   ```bash
   python3 "${CODEX_HOME:-$HOME/.codex}/skills/frontend-log-debugging/scripts/frontend_log_server.py" --port 8765
   ```

   Note the printed `log_dir`, `POST /log` endpoint, and optional `GET /debug-client.js` snippet URL.

2. Inject a logging tool into the frontend. Prefer a tiny temporary helper near the component under investigation:

   ```ts
   const debugSkillLog = (event: string, payload?: unknown) => {
     void fetch('http://127.0.0.1:8765/log', {
       method: 'POST',
       mode: 'cors',
       headers: { 'content-type': 'application/json' },
       body: JSON.stringify({
         event,
         payload,
         href: window.location.href,
         time: new Date().toISOString(),
       }),
     }).catch(() => undefined);
   };
   ```

   If editing code is not yet useful, ask the user to run the browser console snippet from `http://127.0.0.1:8765/debug-client.js`; it installs `window.__frontendDebugLog(event, payload)`.

3. Add logs only on the critical path for the issue:
   - gate values and feature flags
   - props/state used by render conditions
   - selected item IDs and source/category fields
   - branch decisions such as “menu hidden because …”
   - request payloads and normalized response fields, without secrets or full cookies

4. Ask the user to reproduce once in the target browser/environment. Keep the server running. Tell the user what exact action to perform and what visual state to stop at.

5. Analyze the JSONL files under the printed `/tmp/frontend-log-debugging-*` directory:

   ```bash
   ls -lt /tmp/frontend-log-debugging-*/browser.log.jsonl | head
   tail -n 80 /tmp/frontend-log-debugging-*/browser.log.jsonl
   ```

   Correlate events in order, identify the first wrong assumption, then explain cause and fix.

6. If logs are inconclusive, add one more layer of focused instrumentation and repeat from step 4. Do not guess from missing evidence.

## Rules

- Do not log credentials, cookies, access tokens, raw file contents, or large API responses.
- Do not keep debug logging in production paths unless it is explicitly behind an existing debug flag.
- Prefer structured event names: `skill-card.render`, `skill-card.menu`, `skill-download.visible`.
- Keep each payload small and directly tied to a branch decision.
- Stop when the logs explain the cause; then remove temporary instrumentation or convert it into a proper test.
