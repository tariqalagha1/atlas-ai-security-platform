export type AISystemType = 'llm' | 'rag' | 'agent' | 'embedding' | 'other';

export type AISystemStatus = 'active' | 'inactive' | 'archived';

export type AssessmentStatus = 'not_assessed' | 'in_progress' | 'completed';

export interface AISystem {
  id: string;
  name: string;
  type: AISystemType;
  provider: string;
  endpoint: string;
  capabilities: string[];
  description: string;
  tags: string[];
  status: AISystemStatus;
  orgId: string;
  assessmentStatus: AssessmentStatus;
  lastAssessedAt: string | null;
  createdAt: string;
  updatedAt: string;
}

export interface AISystemFormData {
  name: string;
  type: AISystemType;
  provider: string;
  endpoint: string;
  capabilities: string[];
  description: string;
  tags: string[];
}

export const AI_SYSTEM_TYPES: { value: AISystemType; label: string }[] = [
  { value: 'llm', label: 'LLM' },
  { value: 'rag', label: 'RAG' },
  { value: 'agent', label: 'Agent' },
  { value: 'embedding', label: 'Embedding' },
  { value: 'other', label: 'Other' },
];

export const AI_SYSTEM_CAPABILITIES = [
  'Text Generation',
  'Code Generation',
  'Image Generation',
  'Audio Generation',
  'Chat / Conversational',
  'Function Calling',
  'Tool Use',
  'Vector Search',
  'Retrieval',
  'Planning',
  'Multi-modal',
  'Streaming',
  'Fine-tuning',
  'Guardrails',
  'Monitoring',
];
