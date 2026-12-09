# Protected Vercel pilot

This branch is a separate, temporary preview of the real recommendation engine. It is not a production SaaS or a change to the local security model.

- Keep `git.deploymentEnabled: false`; deploy this exact branch manually as Preview only.
- Keep Vercel Authentication enabled. Do not grant public access, promote, or alias to production. The adapter denies non-preview environments, other branches and hosts outside the generated Vercel URLs.
- Enter fictional tasks only. The task is sent to the server, unlike local mode. No provider calls, no feedback writes, no personal evidence, no paid AI API key required. No intentional task logging or storage in application code; infrastructure retention is not independently audited.
- The existing UI, assets and `Advisor.decide_task` are reused; feedback is hidden and its route is disabled. The local CLI and loopback server are unchanged.
- Offline gate: `python -m pytest tests/test_vercel_preview.py` plus existing tests and lint. On the exact preview verify `/`, `/api/meta`, `/api/health`, same-origin POST `/api/decide`, origin rejection, and browser rendering at 320/390/768/1440 pixels. Confirm protection without credentials. Do not claim unrun checks passed.
- No GitHub Actions additions or automatic merge. Production hosting would require separately reviewed authentication, storage design, privacy controls and full QA. See `INFRASTRUCTURE_MAINTENANCE.md`.
