export type IncidentType = {
  id: string;
  name: string;
  description: string;
  enabled: boolean;
  risk: "low" | "medium" | "high";
};

export type Evidence = {
  source: "loki" | "prometheus" | "kubernetes";
  title: string;
  query?: string;
  summary: string;
  samples: string[];
  status: "ok" | "warning" | "error" | "unavailable";
};

export type Investigation = {
  investigation_id: string;
  query: string;
  namespace: string;
  pod: string;
  started_at: string;
  completed_at: string;
  analysis_mode: "llm" | "heuristic";
  summary: string;
  severity: "critical" | "high" | "medium" | "low" | "unknown";
  confidence: number;
  probable_causes: string[];
  recommendations: string[];
  timeline: { time: string; event: string; source: string }[];
  evidence: Evidence[];
};
