import assert from "node:assert/strict";
import test from "node:test";
import { validate } from "../src/form.ts";
import {
  escapeHtml,
  guide,
  problem,
  results,
  sampleList,
  shell,
  starter,
  waitPanel,
} from "../src/views.ts";

const windowDates = { start: "2026-12-07", end: "2026-12-11" };
const draft = {
  title: "  Investigate totals  ",
  description: "Compare reporting totals.",
  acceptance_criteria: "Find the mismatch.",
  deadline: "2026-12-11",
  effort_hours: "6",
};
test("valid form trims text and sends numeric effort", () => {
  const { story, errors } = validate(draft, windowDates);
  assert.deepEqual(errors, {});
  assert.equal(story.effort_hours, 6);
  assert.equal(story.title, "Investigate totals");
});
test("unknown effort is sent as null", () =>
  assert.equal(
    validate({ ...draft, effort_hours: " " }, windowDates).story.effort_hours,
    null,
  ));
test("blank, oversized or out-of-window data produces the correct field error", () => {
  for (const [key, value] of [
    ["title", "  "],
    ["title", "x".repeat(161)],
    ["description", "x".repeat(3001)],
    ["acceptance_criteria", " "],
    ["deadline", "2026-02-30"],
    ["deadline", "2026-12-12"],
    ["deadline", ""],
    ["effort_hours", "0"],
    ["effort_hours", "-2"],
    ["effort_hours", ".1"],
    ["effort_hours", "201"],
    ["effort_hours", "Infinity"],
  ]) {
    assert.ok(
      validate({ ...draft, [key]: value }, windowDates).errors[key],
      key + " " + value.slice(0, 10),
    );
  }
});
test("inclusive cutoff and effort increments are accepted", () => {
  assert.deepEqual(
    validate(
      { ...draft, deadline: windowDates.start, effort_hours: ".25" },
      windowDates,
    ).errors,
    {},
  );
});
test("untrusted text is rendered as readable text and cannot become markup", () => {
  assert.equal(
    escapeHtml('<b>"x"&</b>'),
    "&lt;b&gt;&quot;x&quot;&amp;&lt;/b&gt;",
  );
  assert.match(problem("<b>offline</b>"), /&lt;b&gt;offline/);
  assert.match(
    sampleList([
      { key: "reporting", label: "A < B", domain: "D", effort_hours: 6 },
    ]),
    /A &lt; B/,
  );
});
test("initial shell exposes actual labels and actions", () => {
  assert.match(shell(), /for="story-description"/);
  assert.match(shell(), /Analyze and recommend/);
  assert.match(starter([]), /Find a feasible owner/);
  assert.match(guide(), /MongoDB/);
});
test("loading and retry states have accessible messages", () => {
  assert.match(waitPanel(), /Analyzing story/);
  assert.match(problem("offline"), /role="alert"/);
  assert.match(problem("offline"), /Retry analysis/);
});
test("zero results keep analysis before the shortlist and explain the absence", () => {
  const html = results({
    story: { title: "Unique query" },
    analysis: {
      work_type: "Investigation",
      summary: "Observed fact.",
      expected_outcome: "Known outcome.",
      signals: [],
      clarifications: [],
    },
    message: "No experience record met the relevance threshold.",
    snapshot: "abc",
    people_considered: 14,
    relevant_people: 0,
    recommendations: [],
    conditional: [],
    constrained: [],
  });
  assert.ok(
    html.indexOf("Story analysis") < html.indexOf("Recommended owners"),
  );
  assert.match(html, /No experience record met/);
  assert.doesNotMatch(html, /data-candidate=/);
});
