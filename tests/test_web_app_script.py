"""Run web/app.js itself in Node with a minimal page; no browser and no packages."""
import json
import shutil
import subprocess
from importlib.resources import files

import pytest

pytestmark = pytest.mark.skipif(shutil.which("node") is None, reason="Node.js is not installed")

PAGE = r"""
const elements = {}, requests = [];
function element(id) {
  return elements[id] ??= {
    textContent: "", hidden: false, disabled: false, value: "", children: [], on: {},
    addEventListener(type, handler) { this.on[type] = handler; },
    appendChild(child) { this.children.push(child); },
    replaceChildren() { this.children = []; },
    reset() {}, focus() {}, scrollIntoView() {},
  };
}
let unnamed = 0;
globalThis.document = {
  getElementById: element,
  createElement: () => element("created-" + unnamed++),
  querySelector: () => ({value: "balanced"}),
};
globalThis.window = {matchMedia: () => ({matches: false})};
globalThis.fetch = (url, options) => new Promise(resolve => requests.push({
  url, body: options && JSON.parse(options.body),
  reply: (ok, data) => resolve({ok, json: async () => data}),
}));
const settle = () => new Promise(resolve => setTimeout(resolve, 0));
async function ask() {
  element("task").value = "Fix the tests";
  element("submit").on.click();
  await settle();
  return requests.at(-1);
}
async function recommend(id, reasons = []) {
  const asked = await ask();
  await answer(asked, id, reasons);
}
async function answer(asked, id, reasons = []) {
  const primary = {label: "Model", provider: "openai", model_id: "m", effort: "low",
                   execution_mode: "single", score: 1, confidence: 0.5, reasons};
  asked.reply(true, {
    decision: {primary, registry_as_of: "2026-01-01"}, decision_id: id,
    feedback_options: ["primary"],
  });
  await settle();
}
async function sendFeedback() {
  element("feedback-outcome").value = "success";
  element("feedback-form").on.submit({preventDefault() {}});
  await settle();
  return requests.at(-1);
}
const button = element("feedback-submit"), status = element("feedback-status");
"""


def run_page(scenario):
    script = files("ai_model_advisor").joinpath("web", "app.js").read_text(encoding="utf-8")
    source = f"{PAGE}\n(async () => {{\n{script}\n{scenario}\n}})();"
    done = subprocess.run(
        ["node", "-"], input=source, capture_output=True, text=True, encoding="utf-8", timeout=20,
    )
    assert done.returncode == 0, done.stderr
    return json.loads(done.stdout)


@pytest.mark.parametrize("saved", ["true", "false"])
def test_late_feedback_reply_leaves_the_next_recommendation_usable(saved):
    result = run_page(f"""
await recommend("first");
const late = await sendFeedback();
await recommend("second");
late.reply({saved}, {{error: "Disk is full."}});
await settle();
const label = button.textContent, message = status.textContent;
const next = await sendFeedback();
console.log(JSON.stringify({{label, message, url: next.url, id: next.body.decision_id}}));
""")
    assert result["url"] == "/api/feedback"
    assert result["id"] == "second"
    assert result["label"] == "Save result locally"
    # A result that was not saved must not disappear without a word.
    assert ("previous recommendation was not saved" in result["message"]) is (saved == "false")


def test_feedback_for_the_shown_recommendation_still_works():
    result = run_page("""
await recommend("first");
(await sendFeedback()).reply(false, {error: "Disk is full."});
await settle();
const failed = [status.textContent, button.disabled];
(await sendFeedback()).reply(true, {saved: true});
await settle();
const count = requests.length;
await sendFeedback();
console.log(JSON.stringify({failed, label: button.textContent, again: requests.length - count}));
""")
    assert result == {"failed": ["Disk is full.", False], "label": "✓ Result saved", "again": 0}


def test_reasons_are_separate_sentences():
    result = run_page("""
await recommend("first", ["High reasoning demand matches this tier", "History improves the score."]);
console.log(JSON.stringify(element("primary-reason").textContent));
""")
    assert result == "High reasoning demand matches this tier. History improves the score."


LOST = "The result for the previous recommendation was not saved: Disk is full."


@pytest.mark.parametrize("decided", [True, False])
@pytest.mark.parametrize("reply_first", [True, False])
def test_failed_save_is_reported_whenever_its_reply_arrives(decided, reply_first):
    """The message went into hidden results, or the next recommendation cleared it."""
    save = 'late.reply(false, {error: "Disk is full."}); await settle();'
    decide = 'await answer(asked, "second");' if decided else (
        'asked.reply(false, {error: "Try again."}); await settle();'
    )
    shown = run_page(f"""
await recommend("first");
const late = await sendFeedback();
const asked = await ask();
{save + decide if reply_first else decide + save}
const formError = element("form-error");
console.log(JSON.stringify({{
  results: element("results").hidden ? "" : status.textContent,
  form: formError.hidden ? "" : formError.textContent,
  usable: !button.disabled,
}}));
""")
    if decided:
        assert shown == {"results": LOST, "form": "", "usable": True}
    else:
        assert "Try again." in shown["form"] or not reply_first
        assert "Disk is full." in shown["form"] + shown["results"]


def test_failed_save_is_reported_while_the_next_result_is_being_saved():
    result = run_page("""
await recommend("first");
const late = await sendFeedback();
await recommend("second");
const next = await sendFeedback();
late.reply(false, {error: "Disk is full."});
await settle();
next.reply(true, {saved: true});
await settle();
const both = status.textContent;
await recommend("third");
console.log(JSON.stringify({both, third: status.textContent}));
""")
    assert LOST in result["both"] and "Saved locally." in result["both"]
    assert result["third"] == ""
