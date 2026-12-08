export interface Story {
  title: string;
  description: string;
  acceptance_criteria: string;
  deadline: string;
  effort_hours: number | null;
}
export interface Sample extends Story {
  key: string;
  label: string;
  domain: string;
}
export interface WorkspaceData {
  start: string;
  end: string;
  samples: Sample[];
}
export interface Candidate {
  id: string;
  name: string;
  role: string;
  team: string;
  fit: "Direct fit" | "Supported growth" | "Transferable experience";
  status: "feasible" | "conditional" | "constrained";
  ranking_score: number;
  matched_skills: string[];
  skill_gaps: string[];
  aligned_goals: string[];
  available_hours: number | null;
  estimated_hours: number | null;
  ramp_hours: number | null;
  capacity_days: { date: string; net_hours: number | null }[];
  required_hours: number | null;
  balance_hours: number | null;
  mentor_note: string | null;
  why: string;
  checks: string[];
  evidence: { source_id: string; text: string; cosine: number }[];
}
export interface Assessment {
  story: Story;
  analysis: {
    work_type: string;
    summary: string;
    expected_outcome: string;
    signals: { skill: string; phrase: string }[];
    clarifications: string[];
  };
  recommendations: Candidate[];
  conditional: Candidate[];
  constrained: Candidate[];
  people_considered: number;
  relevant_people: number;
  feasible_people: number;
  snapshot: string;
  message: string;
}
