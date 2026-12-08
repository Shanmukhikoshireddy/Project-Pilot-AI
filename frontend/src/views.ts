import type { Assessment, Candidate, Sample } from "./types.ts";

export function escapeHtml(value: string | number): string {
  const replacements: Record<string, string> = {
    "&": "&amp;",
    "<": "&lt;",
    ">": "&gt;",
    '"': "&quot;",
    "'": "&#39;",
  };
  return String(value).replace(/[&<>"']/g, (char) => replacements[char]);
}
const esc = escapeHtml;
const hours = (n: number | null) => (n === null ? "Unknown" : `${n} h`);
export function dateLabel(iso: string) {
  return new Intl.DateTimeFormat("en-GB", {
    day: "numeric",
    month: "short",
    year: "numeric",
    timeZone: "UTC",
  }).format(new Date(iso + "T00:00:00Z"));
}
function tags(values: string[], tone = "") {
  return values
    .map((v) => `<span class="tag ${tone}">${esc(v)}</span>`)
    .join("");
}
function fieldError(name: string) {
  return `<small class="field-error" id="error-${name}"></small>`;
}
export function shell() {
  return `<a class="skip" href="#story-title">Skip to story</a>
<header class="topbar"><div class="top-inner"><div class="brand"><span class="brandmark" aria-hidden="true"><i></i><i></i><i></i></span>ProjectPilot <span class="ai">AI</span></div>
<div class="top-actions"><span class="workspace-tag"><i></i> Synthetic workspace</span><button type="button" data-action="guide" class="guide-button">Matching guide</button></div></div></header>
<main class="canvas">
  <section class="intro"><div><h1>Ownership planner</h1><p>Find developers who have the experience, time and support to take a story.</p></div>
    <div class="window-box"><span class="calendar" aria-hidden="true"></span><div><span class="caption">Demo planning window</span><strong data-window>Loading dates…</strong></div></div>
  </section>
  <div class="columns">
    <section class="panel brief" aria-labelledby="brief-head"><div class="panel-header"><h2 id="brief-head">Story brief</h2><button type="button" class="text-button" data-action="samples" disabled>Load sample story</button></div>
      <form id="story-form" novalidate>
        <div class="field"><label for="story-title">Story title</label><input id="story-title" name="title" minlength="3" maxlength="160" required placeholder="e.g. Investigate inconsistent monthly totals" aria-describedby="error-title">${fieldError("title")}</div>
        <div class="field"><label for="story-description">Description</label><textarea id="story-description" name="description" rows="4" maxlength="3000" required placeholder="Describe the work, the context and the problem to solve." aria-describedby="error-description"></textarea>${fieldError("description")}</div>
        <div class="field"><label for="story-criteria">Acceptance criteria</label><textarea id="story-criteria" name="acceptance_criteria" rows="3" maxlength="1800" required placeholder="What should the team verify before handoff?" aria-describedby="error-acceptance_criteria"></textarea>${fieldError("acceptance_criteria")}</div>
        <div class="field-pair"><div class="field"><label for="story-date">Deadline</label><input type="date" id="story-date" name="deadline" required aria-describedby="error-deadline">${fieldError("deadline")}</div>
        <div class="field"><label for="story-effort">Est. hours <span>optional</span></label><input type="number" id="story-effort" name="effort_hours" step="0.25" min="0.25" max="200" placeholder="e.g. 6" aria-describedby="error-effort_hours">${fieldError("effort_hours")}</div></div>
        <button id="analyze" class="primary" disabled>Analyze and recommend</button>
      </form>
    </section>
    <div id="result-region" class="result-region" aria-label="Story assessment"><section class="panel starter"><h2>Sample stories</h2><p>Loading workspace…</p></section></div>
  </div>
  <p id="announce" role="status" class="sr-only"></p>
</main>
<dialog id="workspace-dialog" aria-labelledby="dialog-title"><div class="dialog-top"><h2 id="dialog-title"></h2><button type="button" data-action="close" class="close-button" aria-label="Close dialog">×</button></div><div id="dialog-content"></div></dialog>`;
}

const sampleSymbol: Record<string, string> = {
  reporting: "∑",
  accessibility: "Aa",
  release: "↻",
};
export function sampleList(samples: Sample[]) {
  return `<div class="sample-list">${samples
    .map(
      (s) => `<button type="button" class="sample" data-sample="${esc(s.key)}">
  <span class="symbol symbol-${esc(s.key)}" aria-hidden="true">${esc(sampleSymbol[s.key] || "•")}</span>
  <span class="sample-content"><small>${esc(s.domain)}</small><b>${esc(s.label)}</b></span><span class="effort">${esc(hours(s.effort_hours))}</span></button>`,
    )
    .join("")}</div>`;
}
export function starter(samples: Sample[]) {
  return `<section class="panel starter"><div class="intro-band"><div class="orbit" aria-hidden="true"><i></i><i></i><i></i><i></i></div><span class="section-kind">Story assessment</span><h2>Find a feasible owner</h2><p>Enter a brief or choose a sample below to compare developers.</p></div><div class="starter-content"><h3>Sample stories</h3>${sampleList(samples)}</div></section>`;
}
export function guide() {
  return `<div class="guide-body"><h3>Relevant experience</h3><p>MiniLM embeds the story and prior work. MongoDB compares their meaning. Expand a candidate to inspect the source record and cosine similarity.</p>
  <h3>Capacity through the cutoff</h3><p>Daily net hours already account for existing work and leave. A missing day or an unknown effort estimate requires confirmation.</p>
  <h3>Supported growth</h3><p>A learning assignment needs relevant experience, a declared goal covering the inferred gaps, enough ramp-up time, and a qualified mentor with a confirmed review slot.</p>
  <h3>Ranking</h3><p>Feasible candidates are ranked by semantic relevance (70%), skill coverage (18%), capacity headroom (8%) and learning-goal alignment (4%). Thresholds and weights are demo assumptions. The shortlist shows up to three alternatives for the same story.</p></div>`;
}
export function waitPanel() {
  return `<section class="panel state-panel"><span class="spinner"></span><h2>Analyzing story</h2><p>Retrieving experience and checking capacity…</p></section>`;
}
export function problem(message: string, workspace = false) {
  return `<section role="alert" class="panel state-panel"><h2>${workspace ? "Workspace unavailable" : "Assessment unavailable"}</h2><p>${esc(message)}</p><button type="button" class="secondary" data-action="${workspace ? "reload" : "retry"}">${workspace ? "Reload workspace" : "Retry analysis"}</button></section>`;
}
function card(c: Candidate, rank?: number) {
  const initials = c.name
    .split(/\s+/)
    .slice(0, 2)
    .map((word) => word[0])
    .join("");
  const balance =
    c.balance_hours === null
      ? "Needs confirmation"
      : c.balance_hours < 0
        ? `${-c.balance_hours} h short`
        : `${c.balance_hours} h left`;
  const tone =
    c.status === "constrained"
      ? "warn"
      : c.status === "conditional"
        ? "pending"
        : c.fit === "Supported growth"
          ? "growth"
          : "direct";
  const statusText =
    c.status === "constrained"
      ? "Outside constraints"
      : c.status === "conditional"
        ? "Needs confirmation"
        : c.fit;
  const slot = c.mentor_note
    ? `<div><dt>Mentor support</dt><dd>${esc(c.mentor_note)}</dd></div>`
    : "";
  return `<article class="person" data-candidate="${esc(c.id)}">
    <div class="person-head"><span class="avatar ${tone}" aria-hidden="true">${esc(initials)}</span><div class="person-id"><h4>${rank ? `<small class="rank">#${rank}</small> ` : ""}${esc(c.name)}</h4><span>${esc(c.role)} · ${esc(c.team)}</span></div><span class="tag ${tone}">${esc(statusText)}</span></div>
    <p class="why">${esc(c.evidence[0].text)}</p>
    <div class="capacity-line"><span>${c.available_hours === null ? "Capacity unknown" : `${esc(hours(c.available_hours))} available`}</span><span>${c.required_hours === null ? "Effort to confirm" : `${esc(hours(c.required_hours))} needed`}</span><b class="${tone}">${esc(balance)}</b></div>
    <p class="confirm"><b>Check</b> ${c.checks.map(esc).join(" ")}</p>
    <details class="evidence"><summary>Evidence &amp; capacity calculation</summary>
    <dl class="facts"><div><dt>Fit rationale</dt><dd>${esc(c.why)}</dd></div>
    <div><dt>Matched skills</dt><dd>${c.matched_skills.length ? c.matched_skills.map(esc).join(", ") : "Review transferable experience"}</dd></div>
    <div><dt>Skill gaps</dt><dd>${c.skill_gaps.length ? c.skill_gaps.map(esc).join(", ") : "None identified by the analyzer"}</dd></div>
    <div><dt>Aligned goals</dt><dd>${c.aligned_goals.length ? c.aligned_goals.map(esc).join(", ") : "No relevant goal recorded"}</dd></div>
    <div><dt>Net hours by working day</dt><dd class="daily-line">${c.capacity_days.map((d) => `<span>${esc(d.date.slice(5))} · ${esc(hours(d.net_hours))}</span>`).join("")}</dd></div>
    <div><dt>Developer hours</dt><dd>${esc(hours(c.estimated_hours))} estimated + ${esc(hours(c.ramp_hours))} ramp-up. Available through cutoff: ${esc(hours(c.available_hours))}.</dd></div>${slot}</dl>
    ${c.evidence.map((e) => `<blockquote><strong>${esc(e.source_id)}</strong> <small>· cosine ${esc(e.cosine.toFixed(3))}</small><p>${esc(e.text)}</p></blockquote>`).join("")}
    </details></article>`;
}
function otherGroup(label: string, values: Candidate[], open: boolean) {
  if (!values.length) return "";
  return `<details class="panel other" ${open ? "open" : ""}><summary>${esc(label)} <span class="count">${values.length}</span></summary>${values.map((c) => card(c)).join("")}</details>`;
}
export function results(data: Assessment) {
  const a = data.analysis;
  return `<section class="panel analysis"><div class="row"><h2 tabindex="-1" id="assessment-head">Story analysis</h2><span class="tag neutral">${esc(a.work_type)}</span></div>
    <h3 class="story-name">${esc(data.story.title)}</h3><p class="summary-text">${esc(a.summary)}</p>
    <dl class="analysis-facts"><dt>Expected outcome · from your criteria</dt><dd>${esc(a.expected_outcome)}</dd>
    <dt>Inferred skills · confirm with the lead</dt><dd class="chips">${a.signals.length ? tags(a.signals.map((s) => s.skill)) : "No skill signals identified."}</dd></dl>
    ${a.clarifications.length ? `<div class="clarify"><b>Clarify before assignment</b><ul>${a.clarifications.map((q) => `<li>${esc(q)}</li>`).join("")}</ul></div>` : ""}
    </section>
    <section class="panel shortlist"><div class="row"><h2>Recommended owners</h2><span class="count">${data.recommendations.length}</span></div>
    <p class="muted">${esc(data.message)}</p>
    ${data.recommendations.map((c, i) => card(c, i + 1)).join("")}
    <small class="provenance">${data.people_considered} developers assessed · ${data.relevant_people} with relevant evidence · snapshot ${esc(data.snapshot)}</small></section>
    ${otherGroup("Needs confirmation", data.conditional, !data.recommendations.length)}
    ${otherGroup("Relevant but constrained", data.constrained, !data.recommendations.length && !data.conditional.length)}`;
}
