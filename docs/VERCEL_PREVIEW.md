# Protected Vercel workspace

This branch contains a preview-only web adapter and four functional workspace views. The local CLI, local server, registry and ranking engine remain unchanged.

## What is implemented
- Advisor: rules mode and optional AI workload classification. The latter validates a strict profile before using the same existing ranking engine. No model executes the user's task.
- My results: explicit, browser-origin-local storage of selected configurations and observed outcomes. No task text, no server-side feedback writes, no influence on cloud recommendations. Export/clear supported; a new deployment hostname has separate browser storage.
- Model compare: the actual active registry snapshot, provider filters, context, supported efforts and illustrative list-price calculation. Not a live model catalog or benchmark.
- Experiment lab: five synthetic scenarios, four optimization priorities, actual deterministic engine results. No paid inference.
- Protected cloud runtime: exact preview environment, branch and generated Vercel hosts only, same-origin JSON POST, bounded input, CSP, no-store, sanitized errors.

## AI activation (disabled by default)
The provider/model identifier `openai/gpt-5-mini` was verified in the Vercel Gateway catalog. The classifier sends task text to Gateway using the deployment's OIDC token, requests a bounded JSON profile, and never accepts model-selection instructions. No key is sent to the browser. Rules mode remains English-first. AI errors are explicit and do not silently fall back.

Do not enable until the owner approves spending and confirms an active project-scope monthly budget, credit/billing eligibility, and no unintended auto top-up. The Gateway budget is a soft cap, not an exact hard cap. Then set `ADVISOR_AI_ENABLED=1` for this preview branch only, with deployment protection enabled; redeploy; verify with one fictional task and inspect usage. Until then the AI option stays disabled. No budget, payment method, top-up or provider credentials are configured by this change.

## QA and release gate
- `GET /api/health` invokes bounded synthetic WSGI checks of the running preview, including real rules POST handler, catalog, experiments, validated synthetic profile ranking, consent, disabled AI, origin rejection and denied server-side feedback. No Gateway calls. This is not full browser or transport-level POST QA.
- `python -m pytest tests/test_vercel_preview.py` adds offline adapter/semantic coverage including a mocked Gateway reply. Run full regression and lint separately.
- Browser checks: 320/390/768/1440 px, keyboard, forced colors, reduced motion, successful/error/empty states, browser-local save/reload/export and real same-origin POST. Do not claim unrun checks passed.
- Keep `git.deploymentEnabled: false`; deploy this exact branch manually as Preview only. No production promotion or main merge before acceptance. Do not remove deployment protection.
- No personal or client data. Infrastructure retention has not been independently audited. A production release requires separately reviewed authentication, abuse controls, privacy and storage design.
