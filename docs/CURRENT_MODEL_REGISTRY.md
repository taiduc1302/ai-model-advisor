# Current model registry

Registry snapshot: **2026-12-23**

The default recommendation pool contains only current/latest candidates. Older
but still useful models may remain in the registry with `status=previous` for
historical feedback compatibility; they are excluded from normal routing.

Current default candidates:

- OpenAI: GPT-6 Astra, GPT-6.1 Sol, GPT-6 Luna.
- Anthropic: Claude Fable 5.2, Claude Opus 5.6, Claude Sonnet 5.6, Claude Haiku 5.5.

Pricing, model IDs, context windows, output limits, and supported effort levels
come from official provider documentation. Capability values on the 1-5 scale
are Advisor heuristics for routing, not provider benchmarks.

The registry should be refreshed when official model catalogs or release notes
change materially. Personal feedback is retained by exact model ID and does not
silently transfer from an older model to its successor.

## Anthropic values and sources

Each row was read on the linked model page on 2026-12-23. Prices are USD per
million tokens, input / output.

| Model page | Model ID | Price | Context / max output | API default effort | Released |
|---|---|---|---|---|---|
| [Claude Fable 5.2](https://platform.claude.com/docs/en/models/fable-5-2/overview) | `claude-fable-5-2` | 8 / 40 | 1M / 128K | `high` | 2026-11-09 |
| [Claude Opus 5.6](https://platform.claude.com/docs/en/models/opus-5-6/overview) | `claude-opus-5-6` | 4 / 20 | 1M / 128K | `medium` | 2026-12-21 |
| [Claude Sonnet 5.6](https://platform.claude.com/docs/en/models/sonnet-5-6/overview) | `claude-sonnet-5-6` | 2 / 10 | 1M / 128K | `medium` | 2026-12-21 |
| [Claude Haiku 5.5](https://platform.claude.com/docs/en/models/haiku-5-5/overview) | `claude-haiku-5-5` | 0.10 / 0.50 | 1M / 128K | `medium` | 2026-10-07 |

- **Haiku 5.5 has two prices.** The registry holds the one for prompts of up to
  100,000 tokens. Longer prompts cost 0.50 / 2.50.
- **Effort levels:** all four support `low`, `medium`, `high`, `xhigh` and `max`
  ([effort](https://platform.claude.com/docs/en/build-with-claude/effort), 2026-12-23).
- **Execution modes:** Claude Code names no model limit for subagents and
  [dynamic workflows](https://code.claude.com/docs/en/workflows), and offers ultracode on every
  model that supports `xhigh` ([model configuration](https://code.claude.com/docs/en/model-config),
  both 2026-12-23). That now includes Haiku.
- **Replaced models:** Claude Fable 5.1, Opus 5.5, Sonnet 5.5 and Haiku 4.5 are
  `status=previous`. Their own pages call them legacy, still available.

## What is not official

No official page rates models on the 1-5 scale. Each new model therefore carries
the ratings of the model it replaces, unchanged. The refresh updates names,
prices and limits; it does not claim that a new model is better.

## Left out on purpose

- Claude Mythos 5.2: limited availability, only for verified organizations
  ([overview](https://platform.claude.com/docs/en/models/overview), 2026-12-23).
