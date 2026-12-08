import type { Assessment, WorkspaceData } from "./types.ts";
import { validate, type Draft, type FieldErrors } from "./form.ts";
import {
  dateLabel,
  guide,
  problem,
  results,
  sampleList,
  starter,
  waitPanel,
} from "./views.ts";

export function connectWorkspace(root: HTMLElement) {
  const form = root.querySelector<HTMLFormElement>("#story-form")!;
  const region = root.querySelector<HTMLElement>("#result-region")!;
  const dialog = root.querySelector<HTMLDialogElement>("dialog")!;
  const analyze = root.querySelector<HTMLButtonElement>("#analyze")!;
  const sampleButton = root.querySelector<HTMLButtonElement>(
    '[data-action="samples"]',
  )!;
  const fieldNames: (keyof Draft)[] = [
    "title",
    "description",
    "acceptance_criteria",
    "deadline",
    "effort_hours",
  ];
  const field = (key: keyof Draft) =>
    form.elements.namedItem(key) as HTMLInputElement | HTMLTextAreaElement;
  let workspace: WorkspaceData | undefined;
  let pending: AbortController | undefined;
  let revision = 0;
  let showingResults = false;
  let dialogTrigger: HTMLElement | null = null;
  const lifecycle = new AbortController();
  const announce = (text: string) => {
    root.querySelector<HTMLElement>("#announce")!.textContent = text;
  };

  function setErrors(errors: FieldErrors) {
    for (const key of fieldNames) {
      root.querySelector<HTMLElement>("#error-" + key)!.textContent =
        errors[key] || "";
      field(key).setAttribute("aria-invalid", String(Boolean(errors[key])));
    }
  }
  function cancelAssessment() {
    revision++;
    pending?.abort();
    pending = undefined;
    analyze.disabled = !workspace;
    analyze.textContent = "Analyze and recommend";
    region.setAttribute("aria-busy", "false");
    if (workspace && showingResults)
      region.innerHTML = starter(workspace.samples);
    showingResults = false;
    announce("");
  }
  async function loadWorkspace() {
    try {
      const r = await fetch("/api/workspace", {
        signal: lifecycle.signal,
        cache: "no-store",
      });
      if (!r.ok) throw new Error();
      const meta: WorkspaceData = await r.json();
      if (lifecycle.signal.aborted) return;
      workspace = meta;
      const deadline = field("deadline") as HTMLInputElement;
      deadline.min = meta.start;
      deadline.max = meta.end;
      deadline.value = meta.end;
      root.querySelector<HTMLElement>("[data-window]")!.textContent =
        dateLabel(meta.start) + " – " + dateLabel(meta.end);
      analyze.disabled = false;
      sampleButton.disabled = false;
      region.innerHTML = starter(meta.samples);
    } catch {
      if (!lifecycle.signal.aborted) {
        root.querySelector<HTMLElement>("[data-window]")!.textContent =
          "Dates unavailable";
        region.innerHTML = problem(
          "Start the FastAPI server and check the backend origin.",
          true,
        );
      }
    }
  }
  function loadSample(key: string) {
    const sample = workspace?.samples.find((s) => s.key === key);
    if (!sample) return;
    cancelAssessment();
    setErrors({});
    for (const name of fieldNames)
      field(name).value = String(sample[name] ?? "");
    if (dialog.open) {
      dialogTrigger = field("title");
      dialog.close();
    }
    field("title").focus();
    announce("Sample story loaded.");
  }
  async function submit(event: Event) {
    event.preventDefault();
    if (!workspace) return;
    cancelAssessment();
    const draft = Object.fromEntries(
      fieldNames.map((k) => [k, field(k).value]),
    ) as Draft;
    const { story, errors } = validate(draft, workspace);
    setErrors(errors);
    const first = fieldNames.find((k) => errors[k]);
    if (first) {
      field(first).focus();
      return;
    }
    const ticket = revision;
    const abort = new AbortController();
    pending = abort;
    analyze.disabled = true;
    analyze.textContent = "Analyzing…";
    showingResults = true;
    region.setAttribute("aria-busy", "true");
    region.innerHTML = waitPanel();
    announce("Analyzing story.");
    try {
      const response = await fetch("/api/recommendations", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(story),
        signal: abort.signal,
        cache: "no-store",
      });
      const data = await response.json().catch(() => null);
      if (ticket !== revision) return;
      if (!response.ok) {
        if (Array.isArray(data?.errors)) {
          const errors: FieldErrors = {};
          for (const e of data.errors)
            if (fieldNames.includes(e.field))
              errors[e.field as keyof Draft] = String(e.message);
          setErrors(errors);
        }
        throw new Error(
          typeof data?.detail === "string"
            ? data.detail
            : "Check that the backend and database are available.",
        );
      }
      region.innerHTML = results(data as Assessment);
      announce(
        `Assessment ready. ${data.recommendations.length} recommended owners.`,
      );
      const heading = root.querySelector<HTMLElement>("#assessment-head");
      heading?.focus({ preventScroll: true });
      if (window.matchMedia("(max-width: 900px)").matches)
        heading?.scrollIntoView({ block: "start" });
    } catch (error) {
      if (ticket !== revision || abort.signal.aborted) return;
      const message =
        error instanceof TypeError
          ? "Could not reach the service. Check the connection and retry."
          : error instanceof Error
            ? error.message
            : "Please retry.";
      region.innerHTML = problem(message);
    } finally {
      if (ticket === revision) {
        pending = undefined;
        analyze.disabled = false;
        analyze.textContent = "Analyze and recommend";
        region.setAttribute("aria-busy", "false");
      }
    }
  }
  function click(event: MouseEvent) {
    const button = (event.target as Element).closest<HTMLElement>("button");
    if (!button || !root.contains(button)) return;
    if (button.dataset.sample) {
      loadSample(button.dataset.sample);
      return;
    }
    const action = button.dataset.action;
    if (action === "retry") form.requestSubmit();
    if (action === "reload") void loadWorkspace();
    if (action === "close") dialog.close();
    if (action === "guide" || (action === "samples" && workspace)) {
      dialogTrigger = button;
      root.querySelector<HTMLElement>("#dialog-title")!.textContent =
        action === "guide" ? "Matching guide" : "Load a sample story";
      root.querySelector<HTMLElement>("#dialog-content")!.innerHTML =
        action === "guide" ? guide() : sampleList(workspace!.samples);
      dialog.showModal();
    }
  }
  form.addEventListener("submit", submit, { signal: lifecycle.signal });
  form.addEventListener(
    "input",
    () => {
      cancelAssessment();
      setErrors({});
    },
    { signal: lifecycle.signal },
  );
  root.addEventListener("click", click, { signal: lifecycle.signal });
  dialog.addEventListener(
    "close",
    () => {
      if (dialogTrigger?.isConnected) dialogTrigger.focus();
    },
    { signal: lifecycle.signal },
  );
  void loadWorkspace();
  return () => {
    revision++;
    pending?.abort();
    lifecycle.abort();
  };
}
