# Current model registry

Registry snapshot: **2026-12-26**. All prices, limits, effort levels and default efforts of
the registry were compared again with the official pages on that day: no value had changed
since 2026-12-23, and no newer general model had appeared. For one value no official page
was found again: the default effort of GPT-6 Astra (`medium`), a previous model. New in
this snapshot are the prices for long prompts.

The default recommendation pool contains only current/latest candidates. Older
but still useful models may remain in the registry with `status=previous` for
historical feedback compatibility; they are excluded from normal routing.

Current default candidates:

- OpenAI: GPT-6.3 Astra, GPT-6.2 Sol, GPT-6.1 Terra, GPT-6 Luna.
- Anthropic: Claude Fable 5.2, Claude Opus 5.6, Claude Sonnet 5.6, Claude Haiku 5.5.

Pricing, model IDs, context windows, output limits, and supported effort levels
come from official provider documentation. Capability values on the 1-5 scale
are Advisor heuristics for routing, not provider benchmarks.

The registry should be refreshed when official model catalogs or release notes
change materially. Personal feedback is retained by exact model ID and does not
silently transfer from an older model to its successor.

## Anthropic values and sources

Each row was read on the linked model page on 2026-12-26. Prices are USD per
million tokens, input / output.

| Model page | Model ID | Price | Context / max output | API default effort | Released |
|---|---|---|---|---|---|
| [Claude Fable 5.2](https://platform.claude.com/docs/en/models/fable-5-2/overview) | `claude-fable-5-2` | 8 / 40 | 1M / 128K | `high` | 2026-11-09 |
| [Claude Opus 5.6](https://platform.claude.com/docs/en/models/opus-5-6/overview) | `claude-opus-5-6` | 4 / 20 | 1M / 128K | `medium` | 2026-12-21 |
| [Claude Sonnet 5.6](https://platform.claude.com/docs/en/models/sonnet-5-6/overview) | `claude-sonnet-5-6` | 2 / 10 | 1M / 128K | `medium` | 2026-12-21 |
| [Claude Haiku 5.5](https://platform.claude.com/docs/en/models/haiku-5-5/overview) | `claude-haiku-5-5` | 0.10 / 0.50 | 1M / 128K | `medium` | 2026-10-07 |

- **Haiku 5.5 has two prices.** The table shows the one for prompts of up to
  100,000 tokens. Longer prompts cost 0.50 / 2.50
  ([pricing](https://platform.claude.com/docs/en/about-claude/pricing), 2026-12-26); the
  registry holds that price as `long_prompt`. The other Claude models have one price.
- **Effort levels:** all four support `low`, `medium`, `high`, `xhigh` and `max`
  ([effort](https://platform.claude.com/docs/en/build-with-claude/effort), 2026-12-26).
- **Execution modes:** Claude Code names no model limit for subagents and
  [dynamic workflows](https://code.claude.com/docs/en/workflows), and offers ultracode on every
  model that supports `xhigh` ([model configuration](https://code.claude.com/docs/en/model-config),
  both 2026-12-26). That now includes Haiku.
- **Replaced models:** Claude Fable 5.1, Opus 5.5, Sonnet 5.5 and Haiku 4.5 are
  `status=previous`. Their own pages call them legacy, still available.

## OpenAI values and sources

Each row was read on the linked model page on 2026-12-26, release dates in the
[changelog](https://developers.openai.com/api/docs/changelog). Prices are USD per million tokens,
input / output.

| Model page | Model ID | Price | Context / max output | Effort levels | API default effort | Released |
|---|---|---|---|---|---|---|
| [GPT-6.3 Astra](https://developers.openai.com/api/docs/models/gpt-6.3-astra) | `gpt-6.3-astra` | 8 / 40 | 1.05M / 128K | `low` to `max` | `medium` | 2026-12-11 |
| [GPT-6.2 Sol](https://developers.openai.com/api/docs/models/gpt-6.2-sol) | `gpt-6.2-sol` | 2 / 10 | 1.05M / 128K | `low` to `max` | not stated | 2026-11-17 |
| [GPT-6.1 Terra](https://developers.openai.com/api/docs/models/gpt-6.1-terra) | `gpt-6.1-terra` | 1 / 5 | 1.05M / 128K | `none` to `max` | `medium` | 2026-10-26 |
| [GPT-6 Luna](https://developers.openai.com/api/docs/models/gpt-6-luna) | `gpt-6-luna` | 0.10 / 0.50 | 1.05M / 128K | `none` to `max` | `medium` | 2026-09-22 |

- **Long prompts cost more.** Above 272,000 input tokens the whole request is
  billed at twice the input and 1.5 times the output price
  ([pricing](https://developers.openai.com/api/docs/pricing), 2026-12-26). The table shows
  the lower price; the registry holds the higher one as `long_prompt`, for the older GPT models too.
- **Default effort of GPT-6.3 Astra** comes from the
  [reasoning guide](https://developers.openai.com/api/docs/guides/reasoning), 2026-12-26.
- **GPT-6.2 Sol:** its page only says that `none` is rejected. The levels come from OpenAI's
  [Codex model catalogue](https://github.com/openai/codex/blob/219674a394f68f29af6b2a10225c5bd176c9b74c/codex-rs/models-manager/models.json)
  (commit of 2026-12-11; the same levels on 2026-12-26). That file also names a level `ultra`
  and a default of `low`; both describe Codex, and the API reasoning guide has no `ultra`.
  No official page states the API default, so the registry has none.
- **`chatgpt_work`:** ChatGPT offers all four in its Work tools, depending on the plan
  ([help article](https://help.openai.com/en/articles/20001275-agentic-tools-in-chatgpt), 2026-12-26).
- **Replaced models:** GPT-6 Astra and GPT-6.1 Sol are `status=previous`.
- **Corrected:** GPT-5.6 Sol costs 5 / 30, not 4 / 20
  ([model page](https://developers.openai.com/api/docs/models/gpt-5.6-sol), 2026-12-26).

## Retirement

No model of this registry has an announced shutdown date
([Anthropic](https://platform.claude.com/docs/en/about-claude/model-deprecations),
[OpenAI](https://developers.openai.com/api/docs/deprecations), both 2026-12-26). Anthropic promises
Haiku 4.5 only until 2026-10-15, a day that has passed, so it can be deprecated at any time.

## What is not official

No official page rates models on the 1-5 scale. Each new model therefore carries
the ratings of the model it replaces, unchanged. The refresh updates names,
prices and limits; it does not claim that a new model is better.

GPT-6.1 Terra follows GPT-5.6 Terra. Its cost rating (4.2) is from a time when
Terra cost 2 / 12. At 1 / 5 it is probably too low, so the Advisor may suggest
Terra less often than it should. Ratings are tuned separately from refreshes.

## Left out on purpose

- Claude Mythos 5.2: limited availability, only for verified organizations
  ([overview](https://platform.claude.com/docs/en/models/overview), 2026-12-26).
- GPT-6.2 Astra: replaced by GPT-6.3 Astra at the same price before this refresh.
- GPT-6 Cyber, GPT-6.2 Cyber and GPT-6 Rosalind: only for approved organizations
  ([changelog](https://developers.openai.com/api/docs/changelog), 2026-12-26).
