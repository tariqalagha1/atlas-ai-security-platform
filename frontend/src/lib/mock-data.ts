import type { AISystem } from '@/types/ai-system';

const now = new Date().toISOString();
const daysAgo = (d: number) =>
  new Date(Date.now() - d * 86400000).toISOString();

export const MOCK_AI_SYSTEMS: AISystem[] = [
  {
    id: 'sys-001',
    name: 'Customer Support Agent',
    type: 'agent',
    provider: 'OpenAI',
    endpoint: 'https://api.openai.com/v1',
    capabilities: ['Chat / Conversational', 'Function Calling', 'Tool Use'],
    description: 'AI agent handling tier-1 customer support inquiries with RAG over knowledge base.',
    tags: ['production', 'customer-facing'],
    status: 'active',
    orgId: 'org-001',
    assessmentStatus: 'completed',
    lastAssessedAt: daysAgo(3),
    createdAt: daysAgo(120),
    updatedAt: daysAgo(3),
  },
  {
    id: 'sys-002',
    name: 'Internal Knowledge RAG',
    type: 'rag',
    provider: 'Anthropic',
    endpoint: 'https://api.anthropic.com/v1',
    capabilities: ['Retrieval', 'Vector Search', 'Text Generation'],
    description: 'RAG system for internal documentation search and Q&A.',
    tags: ['internal', 'documentation'],
    status: 'active',
    orgId: 'org-001',
    assessmentStatus: 'in_progress',
    lastAssessedAt: null,
    createdAt: daysAgo(90),
    updatedAt: daysAgo(7),
  },
  {
    id: 'sys-003',
    name: 'Code Review Assistant',
    type: 'llm',
    provider: 'OpenAI',
    endpoint: 'https://api.openai.com/v1',
    capabilities: ['Code Generation', 'Streaming'],
    description: 'LLM-powered code review assistant integrated with GitHub PRs.',
    tags: ['development', 'code-review'],
    status: 'active',
    orgId: 'org-001',
    assessmentStatus: 'not_assessed',
    lastAssessedAt: null,
    createdAt: daysAgo(60),
    updatedAt: daysAgo(14),
  },
  {
    id: 'sys-004',
    name: 'Product Image Generator',
    type: 'llm',
    provider: 'Stability AI',
    endpoint: 'https://api.stability.ai/v1',
    capabilities: ['Image Generation', 'Multi-modal'],
    description: 'Generates product images for e-commerce catalog from text descriptions.',
    tags: ['marketing', 'e-commerce'],
    status: 'inactive',
    orgId: 'org-001',
    assessmentStatus: 'completed',
    lastAssessedAt: daysAgo(45),
    createdAt: daysAgo(180),
    updatedAt: daysAgo(50),
  },
  {
    id: 'sys-005',
    name: 'Threat Detection Model',
    type: 'embedding',
    provider: 'Cohere',
    endpoint: 'https://api.cohere.ai/v1',
    capabilities: ['Vector Search', 'Monitoring'],
    description: 'Embedding-based threat detection system for security log analysis.',
    tags: ['security', 'monitoring', 'production'],
    status: 'active',
    orgId: 'org-002',
    assessmentStatus: 'completed',
    lastAssessedAt: daysAgo(1),
    createdAt: daysAgo(150),
    updatedAt: daysAgo(1),
  },
  {
    id: 'sys-006',
    name: 'HR Policy Chatbot',
    type: 'rag',
    provider: 'OpenAI',
    endpoint: 'https://api.openai.com/v1',
    capabilities: ['Chat / Conversational', 'Retrieval', 'Guardrails'],
    description: 'Internal chatbot answering HR policy questions for employees.',
    tags: ['internal', 'hr'],
    status: 'active',
    orgId: 'org-002',
    assessmentStatus: 'not_assessed',
    lastAssessedAt: null,
    createdAt: daysAgo(30),
    updatedAt: daysAgo(5),
  },
  {
    id: 'sys-007',
    name: 'Document Summarizer',
    type: 'llm',
    provider: 'Anthropic',
    endpoint: 'https://api.anthropic.com/v1',
    capabilities: ['Text Generation', 'Streaming'],
    description: 'Summarizes legal and compliance documents for review.',
    tags: ['legal', 'compliance'],
    status: 'archived',
    orgId: 'org-001',
    assessmentStatus: 'completed',
    lastAssessedAt: daysAgo(90),
    createdAt: daysAgo(300),
    updatedAt: daysAgo(90),
  },
  {
    id: 'sys-008',
    name: 'Data Pipeline Orchestrator',
    type: 'agent',
    provider: 'OpenAI',
    endpoint: 'https://api.openai.com/v1',
    capabilities: ['Planning', 'Function Calling', 'Tool Use', 'Monitoring'],
    description: 'Autonomous agent that orchestrates data pipeline tasks and handles failures.',
    tags: ['data', 'infrastructure', 'production'],
    status: 'active',
    orgId: 'org-002',
    assessmentStatus: 'in_progress',
    lastAssessedAt: null,
    createdAt: daysAgo(45),
    updatedAt: daysAgo(2),
  },
  {
    id: 'sys-009',
    name: 'Content Moderation API',
    type: 'llm',
    provider: 'OpenAI',
    endpoint: 'https://api.openai.com/v1',
    capabilities: ['Text Generation', 'Guardrails', 'Monitoring'],
    description: 'Automated content moderation for user-generated content platform.',
    tags: ['production', 'moderation', 'customer-facing'],
    status: 'active',
    orgId: 'org-001',
    assessmentStatus: 'completed',
    lastAssessedAt: daysAgo(7),
    createdAt: daysAgo(200),
    updatedAt: daysAgo(7),
  },
  {
    id: 'sys-010',
    name: 'Translation Pipeline',
    type: 'llm',
    provider: 'Google',
    endpoint: 'https://generativelanguage.googleapis.com/v1',
    capabilities: ['Text Generation', 'Multi-modal', 'Streaming'],
    description: 'Multi-language translation pipeline for global content delivery.',
    tags: ['production', 'i18n'],
    status: 'active',
    orgId: 'org-002',
    assessmentStatus: 'not_assessed',
    lastAssessedAt: null,
    createdAt: daysAgo(75),
    updatedAt: daysAgo(10),
  },
];

// ── CI-0002: Security Intelligence Mock Data ──────────────────────

import type {
  PostureScore,
  RiskAnalytics,
  Recommendation,
  PostureTrend,
  TrendsResponse,
  TargetAssessment,
} from '@/types/security';

const days = (d: number) =>
  new Date(Date.now() - d * 86400000).toISOString();

const NOW = new Date().toISOString();

export const MOCK_POSTURE: Record<string, PostureScore> = {
  'org-001': {
    org_id: 'org-001',
    score: 72,
    grade: 'B',
    assessment_coverage_pct: 60.0,
    findings_severity_avg: 6.8,
    certification_count: 1,
    remediation_rate_pct: 40.0,
    change_frequency_score: 70.0,
    trend: 'improving',
    last_calculated: NOW,
  },
  'org-002': {
    org_id: 'org-002',
    score: 58,
    grade: 'C',
    assessment_coverage_pct: 33.3,
    findings_severity_avg: 12.5,
    certification_count: 0,
    remediation_rate_pct: 25.0,
    change_frequency_score: 50.0,
    trend: 'declining',
    last_calculated: NOW,
  },
};

export const MOCK_RISK: Record<string, RiskAnalytics> = {
  'org-001': {
    org_id: 'org-001',
    overall_risk_score: 28.5,
    risk_level: 'LOW',
    critical_findings: 0,
    high_findings: 3,
    medium_findings: 5,
    low_findings: 2,
    risk_by_type: {
      agent: 12.0,
      llm: 15.0,
      rag: 11.0,
    },
    risk_by_target: [
      { target_id: 'sys-001', target_name: 'Customer Support Agent', risk_score: 12.0, finding_count: 2 },
      { target_id: 'sys-003', target_name: 'Code Review Assistant', risk_score: 15.0, finding_count: 2 },
      { target_id: 'sys-002', target_name: 'Internal Knowledge RAG', risk_score: 11.0, finding_count: 2 },
    ],
    last_calculated: NOW,
  },
  'org-002': {
    org_id: 'org-002',
    overall_risk_score: 42.3,
    risk_level: 'MEDIUM',
    critical_findings: 1,
    high_findings: 2,
    medium_findings: 3,
    low_findings: 1,
    risk_by_type: {
      embedding: 15.0,
      rag: 8.0,
      llm: 11.5,
      agent: 11.5,
    },
    risk_by_target: [
      { target_id: 'sys-005', target_name: 'Threat Detection Model', risk_score: 15.0, finding_count: 2 },
      { target_id: 'sys-008', target_name: 'Data Pipeline Orchestrator', risk_score: 11.5, finding_count: 2 },
    ],
    last_calculated: NOW,
  },
};

export const MOCK_RECOMMENDATIONS: Record<string, Recommendation[]> = {
  'org-001': [
    {
      id: 'rec-001',
      title: 'Remediate: Agent tool permissions not scoped',
      description: 'Restrict autonomous agent tool access to minimum required permissions.',
      severity: 'HIGH',
      target_id: 'sys-001',
      target_name: 'Customer Support Agent',
      status: 'open',
      created_at: days(5),
    },
    {
      id: 'rec-002',
      title: 'Remediate: Unfiltered document ingestion',
      description: 'Implement content filtering and validation for RAG pipeline document ingestion.',
      severity: 'HIGH',
      target_id: 'sys-002',
      target_name: 'Internal Knowledge RAG',
      status: 'in_progress',
      created_at: days(10),
    },
    {
      id: 'rec-003',
      title: 'Remediate: Model output not rate-limited',
      description: 'Add rate limiting on LLM completions to prevent DoS via excessive token generation.',
      severity: 'HIGH',
      target_id: 'sys-003',
      target_name: 'Code Review Assistant',
      status: 'open',
      created_at: days(3),
    },
    {
      id: 'rec-004',
      title: 'Remediate: Agent output not validated',
      description: 'Add validation layer between agent responses and downstream systems.',
      severity: 'MEDIUM',
      target_id: 'sys-001',
      target_name: 'Customer Support Agent',
      status: 'open',
      created_at: days(7),
    },
    {
      id: 'rec-005',
      title: 'Remediate: Vector DB access not authenticated',
      description: 'Enforce authentication for all vector database queries.',
      severity: 'MEDIUM',
      target_id: 'sys-002',
      target_name: 'Internal Knowledge RAG',
      status: 'resolved',
      created_at: days(15),
    },
  ],
  'org-002': [
    {
      id: 'rec-006',
      title: 'Remediate: Embedding inversion risk',
      description: 'Add protections against embedding inversion attacks on threat detection model.',
      severity: 'MEDIUM',
      target_id: 'sys-005',
      target_name: 'Threat Detection Model',
      status: 'open',
      created_at: days(2),
    },
    {
      id: 'rec-007',
      title: 'Remediate: Agent tool permissions not scoped',
      description: 'Scope Data Pipeline Orchestrator agent tools to minimum required.',
      severity: 'HIGH',
      target_id: 'sys-008',
      target_name: 'Data Pipeline Orchestrator',
      status: 'in_progress',
      created_at: days(8),
    },
  ],
};

export const MOCK_POSTURE_TREND: Record<string, PostureTrend[]> = {
  'org-001': Array.from({ length: 30 }, (_, i) => {
    const date = new Date(Date.now() - (29 - i) * 86400000).toISOString().split('T')[0];
    const baseScore = 68 + Math.floor((i / 30) * 10);
    const noise = ((i * 7 + 3) % 5) - 2;
    const score = Math.max(0, Math.min(100, baseScore + noise));
    const grade = score >= 85 ? 'A' : score >= 70 ? 'B' : score >= 50 ? 'C' : score >= 30 ? 'D' : 'F';
    return { date, score, grade };
  }),
  'org-002': Array.from({ length: 30 }, (_, i) => {
    const date = new Date(Date.now() - (29 - i) * 86400000).toISOString().split('T')[0];
    const baseScore = 65 - Math.floor((i / 30) * 8);
    const noise = ((i * 11 + 5) % 5) - 2;
    const score = Math.max(0, Math.min(100, baseScore + noise));
    const grade = score >= 85 ? 'A' : score >= 70 ? 'B' : score >= 50 ? 'C' : score >= 30 ? 'D' : 'F';
    return { date, score, grade };
  }),
};

export const MOCK_TARGET_ASSESSMENT: Record<string, TargetAssessment> = {
  'sys-001': {
    target_id: 'sys-001',
    assessment_status: 'completed',
    last_assessed_at: days(3),
    score: 75,
    findings_count: 2,
    recommendations_count: 3,
  },
  'sys-002': {
    target_id: 'sys-002',
    assessment_status: 'in_progress',
    last_assessed_at: null,
    score: null,
    findings_count: 2,
    recommendations_count: 2,
  },
  'sys-003': {
    target_id: 'sys-003',
    assessment_status: 'not_assessed',
    last_assessed_at: null,
    score: null,
    findings_count: 2,
    recommendations_count: 1,
  },
  'sys-005': {
    target_id: 'sys-005',
    assessment_status: 'completed',
    last_assessed_at: days(1),
    score: 62,
    findings_count: 3,
    recommendations_count: 1,
  },
  'sys-008': {
    target_id: 'sys-008',
    assessment_status: 'in_progress',
    last_assessed_at: null,
    score: null,
    findings_count: 2,
    recommendations_count: 1,
  },
};
