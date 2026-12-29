# Decision feedback loop

The short way is two commands: `ai-model-advisor decide --task "..."`, then
`ai-model-advisor done success` (or `partial`, `failure`).

`decide` keeps the offered configurations and the kind of task, without the task text, in
`~/.ai-model-advisor/last-decision.json`. `done` writes the outcome to `feedback.jsonl` in
the same folder and removes that file, so one advice takes one result. The next `decide`
reads the outcomes by default. `ai-model-advisor outcomes` shows and deletes them;
deleting the folder by hand has the same effect. `AI_MODEL_ADVISOR_HOME` moves the folder.
With `--feedback FILE`, give the same file to `decide` and `done`.

The long way keeps the whole decision as an audit record:

1. run `ai-model-advisor decide --json --output decision.json`;
2. execute the Primary configuration;
3. record the actual result with `ai-model-advisor record-decision`;
4. reuse the same feedback JSONL on later decisions.

## Why record from the saved decision

Copying model IDs, reasoning effort, and execution mode by hand is error-prone.
The saved decision is the audit record of what the Advisor actually recommended.

`record-decision` therefore reads the Primary configuration directly from the
decision JSON and writes a normal `UsageRecord` to the selected feedback store.

## What still requires explicit input

The user or execution system must supply the observed result:

- success / partial / failure;
- retries;
- latency;
- cost;
- token counts;
- stable task ID when paired comparison is desired.

The command never fabricates these values.

## Evidence thresholds remain unchanged

Recording a result does not mean the next decision automatically changes.
Existing sample thresholds, task-category isolation, and paired efficiency
requirements still apply: 3 outcomes of one configuration, or 6 of one model, in the same
kind of task. A task in which no kind was recognised (the rules know only English words) is
stored as `unrecognised`; such outcomes count for no advice, and such a task uses none.
`decide --kind` names the kind instead. Records without any category, which `done` and the
web page no longer write, still serve as a fallback for a category that has too few of its
own. The first line of the personal evidence says how many stored outcomes the
advice rests on, counted over all compared configurations and not only the primary one.
