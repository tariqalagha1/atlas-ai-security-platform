/** Security Intelligence types for CI-0002. */

export interface PostureScore {
  org_id: string;
  score: number;
  grade: string; // A+, A, B, C, D, F
  assessment_coverage_pct: number;
  findings_severity_avg: number;
  certification_count: number;
  remediation_rate_pct: number;
  change_frequency_score: number;
  trend: string; // improving, stable, declining
  last_calculated: string;
}

export interface RiskAnalytics {
  org_id: string;
  overall_risk_score: number;
  risk_level: string; // CRITICAL, HIGH, MEDIUM, LOW
  critical_findings: number;
  high_findings: number;
  medium_findings: number;
  low_findings: number;
  risk_by_type: Record<string, number>;
  risk_by_target: RiskTarget[];
  last_calculated: string;
}

export interface RiskTarget {
  target_id: string;
  target_name: string;
  risk_score: number;
  finding_count: number;
}

export interface Recommendation {
  id: string;
  title: string;
  description: string;
  severity: string; // CRITICAL, HIGH, MEDIUM, LOW
  target_id: string;
  target_name: string;
  status: string; // open, in_progress, resolved
  created_at: string;
}

export interface RecommendationList {
  org_id: string;
  recommendations: Recommendation[];
  total: number;
  open_count: number;
  critical_count: number;
}

export interface PostureTrend {
  date: string;
  score: number;
  grade: string;
}

export interface FindingsVelocity {
  org_id: string;
  period_days: number;
  findings_opened: number;
  findings_closed: number;
  net_change: number;
  daily_data: { date: string; opened: number; closed: number; net: number }[];
}

export interface RemediationRate {
  org_id: string;
  total_recommendations: number;
  resolved: number;
  in_progress: number;
  open: number;
  resolution_rate_pct: number;
  avg_time_to_resolve_days: number;
}

export interface TrendsResponse {
  org_id: string;
  posture_trend: PostureTrend[];
  findings_velocity: FindingsVelocity;
  remediation_rate: RemediationRate;
}

export interface TargetAssessment {
  target_id: string;
  assessment_status: string; // not_assessed, in_progress, completed
  last_assessed_at: string | null;
  score: number | null;
  findings_count: number;
  recommendations_count: number;
}
