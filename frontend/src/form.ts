import type { Story, WorkspaceData } from "./types.ts";

export type Draft = Record<keyof Story, string>;
export type FieldErrors = Partial<Record<keyof Draft, string>>;

export function validate(
  draft: Draft,
  window: Pick<WorkspaceData, "start" | "end">,
) {
  const errors: FieldErrors = {};
  const story: Story = {
    title: draft.title.trim(),
    description: draft.description.trim(),
    acceptance_criteria: draft.acceptance_criteria.trim(),
    deadline: draft.deadline.trim(),
    effort_hours: draft.effort_hours.trim() ? Number(draft.effort_hours) : null,
  };
  if (story.title.length < 3 || story.title.length > 160)
    errors.title = "Use 3–160 characters for the title.";
  if (story.description.length < 8 || story.description.length > 3000)
    errors.description = "Describe the work in 8–3,000 characters.";
  if (
    story.acceptance_criteria.length < 3 ||
    story.acceptance_criteria.length > 1800
  )
    errors.acceptance_criteria =
      "Add acceptance criteria in 3–1,800 characters.";
  const parsed = Date.parse(story.deadline + "T00:00:00Z");
  if (
    !Number.isFinite(parsed) ||
    new Date(parsed).toISOString().slice(0, 10) !== story.deadline ||
    story.deadline < window.start ||
    story.deadline > window.end
  ) {
    errors.deadline = "Choose a date inside the demo planning window.";
  }
  const h = story.effort_hours;
  if (
    h !== null &&
    (!Number.isFinite(h) || h <= 0 || h > 200 || !Number.isInteger(h * 4))
  ) {
    errors.effort_hours = "Use 0.25–200 hours in quarter-hour increments.";
  }
  return { story, errors };
}
