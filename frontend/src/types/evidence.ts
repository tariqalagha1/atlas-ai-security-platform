export type EvidenceType = 'prompt' | 'response' | 'screenshot' | 'network' | 'log' | 'document' | 'other';

export interface ChainCustodyEntry {
  action: string;
  timestamp: string;
  user_id: string;
  user_email: string;
  source: string;
  details?: string;
}

export interface EvidenceRecord {
  id: string;
  finding_id: string;
  assessment_id: string;
  target_id: string;
  evidence_type: EvidenceType;
  content: string;
  timestamp: string;
  hash_sha256: string;
  chain_prev_hash: string | null;
  signature: string | null;
  submitted_by: string;
  submitted_by_email: string;
  source: string;
  metadata_json: string;
  chain_index: number;
  verified: boolean | null;
  tampered: boolean;
  chain_custody: ChainCustodyEntry[];
  created_at: string;
  updated_at: string;
}

export interface EvidenceListResponse {
  evidence: EvidenceRecord[];
  total: number;
  limit: number;
  offset: number;
}

export interface EvidenceVerificationResponse {
  evidence_id: string;
  valid: boolean;
  stored_hash: string;
  recalculated_hash: string;
  chain_valid: boolean;
  chain_prev_hash: string;
  chain_custody_entries: number;
  tampered: boolean;
  message: string;
}

export interface ChainVerificationResponse {
  target_id: string;
  chain_length: number;
  intact: boolean;
  broken_at: number | null;
  entries_checked: number;
  entries_failed: number;
  message: string;
}

export interface FindingCorrelationResponse {
  finding_id: string;
  evidence: EvidenceRecord[];
  total: number;
  chain_integrity: 'intact' | 'partial' | 'broken';
}

export const EVIDENCE_TYPE_LABELS: Record<EvidenceType, string> = {
  prompt: 'Prompt',
  response: 'Response',
  screenshot: 'Screenshot',
  network: 'Network',
  log: 'Log',
  document: 'Document',
  other: 'Other',
};

export const EVIDENCE_TYPE_ICONS: Record<EvidenceType, string> = {
  prompt: '💬',
  response: '🤖',
  screenshot: '📸',
  network: '🌐',
  log: '📋',
  document: '📄',
  other: '📎',
};
