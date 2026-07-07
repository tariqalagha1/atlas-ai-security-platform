'use client';

import { useState, useEffect, useCallback } from 'react';
import { cn } from '@/lib/utils';
import {
  ChevronDown,
  ChevronRight,
  ShieldCheck,
  ShieldAlert,
  ShieldX,
  Link2,
  Link2Off,
  Clock,
  User,
  Hash,
  Fingerprint,
  ExternalLink,
} from 'lucide-react';
import type {
  EvidenceRecord,
  EvidenceListResponse,
  EvidenceType,
  ChainCustodyEntry,
} from '@/types/evidence';
import { EVIDENCE_TYPE_LABELS, EVIDENCE_TYPE_ICONS } from '@/types/evidence';

// ── Props ─────────────────────────────────────────────────────────

interface EvidenceExplorerProps {
  targetId?: string;
  assessmentId?: string;
  findingId?: string;
  className?: string;
  title?: string;
  apiBaseUrl?: string;
}

// ── Component ─────────────────────────────────────────────────────

export default function EvidenceExplorer({
  targetId,
  assessmentId,
  findingId,
  className,
  title = 'Evidence Explorer',
  apiBaseUrl = 'http://localhost:8008',
}: EvidenceExplorerProps) {
  const [evidence, setEvidence] = useState<EvidenceRecord[]>([]);
  const [total, setTotal] = useState(0);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [expandedRows, setExpandedRows] = useState<Set<string>>(new Set());
  const [verifying, setVerifying] = useState<Set<string>>(new Set());

  // ── Fetch evidence ──────────────────────────────────────────────

  const fetchEvidence = useCallback(async () => {
    setLoading(true);
    setError(null);

    try {
      const params = new URLSearchParams();
      if (targetId) params.set('target_id', targetId);
      if (assessmentId) params.set('assessment_id', assessmentId);
      if (findingId) params.set('finding_id', findingId);
      params.set('limit', '100');

      // Note: in production, auth token would come from auth context
      const headers: Record<string, string> = {
        'Content-Type': 'application/json',
      };

      const res = await fetch(`${apiBaseUrl}/evidence?${params.toString()}`, {
        headers,
      });

      if (!res.ok) {
        throw new Error(`Failed to fetch evidence: ${res.status} ${res.statusText}`);
      }

      const data: EvidenceListResponse = await res.json();
      setEvidence(data.evidence);
      setTotal(data.total);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to fetch evidence');
    } finally {
      setLoading(false);
    }
  }, [targetId, assessmentId, findingId, apiBaseUrl]);

  useEffect(() => {
    fetchEvidence();
  }, [fetchEvidence]);

  // ── Row expansion ───────────────────────────────────────────────

  const toggleRow = (id: string) => {
    setExpandedRows((prev) => {
      const next = new Set(prev);
      if (next.has(id)) {
        next.delete(id);
      } else {
        next.add(id);
      }
      return next;
    });
  };

  // ── Individual verification ─────────────────────────────────────

  const verifySingle = async (evidenceId: string) => {
    setVerifying((prev) => new Set(prev).add(evidenceId));
    try {
      const res = await fetch(`${apiBaseUrl}/evidence/${evidenceId}?verify=true`, {
        headers: { 'Content-Type': 'application/json' },
      });
      if (res.ok) {
        const updated: EvidenceRecord = await res.json();
        setEvidence((prev) =>
          prev.map((e) => (e.id === evidenceId ? updated : e))
        );
      }
    } catch {
      // Silently fail verification
    } finally {
      setVerifying((prev) => {
        const next = new Set(prev);
        next.delete(evidenceId);
        return next;
      });
    }
  };

  // ── Format helpers ──────────────────────────────────────────────

  const formatDate = (dateStr: string) => {
    try {
      return new Intl.DateTimeFormat('en-US', {
        dateStyle: 'medium',
        timeStyle: 'short',
      }).format(new Date(dateStr));
    } catch {
      return dateStr;
    }
  };

  const truncateHash = (hash: string | null) => {
    if (!hash) return '—';
    return `${hash.substring(0, 12)}...${hash.substring(hash.length - 8)}`;
  };

  const truncateContent = (content: string, maxLen: number = 120) => {
    if (content.length <= maxLen) return content;
    return content.substring(0, maxLen) + '...';
  };

  // ── Verification badge ──────────────────────────────────────────

  const VerificationBadge = ({ record }: { record: EvidenceRecord }) => {
    if (record.verified === null) {
      return (
        <span className="inline-flex items-center gap-1 rounded-full border border-muted-foreground/30 px-2 py-0.5 text-xs text-muted-foreground">
          <Clock className="h-3 w-3" />
          Unchecked
        </span>
      );
    }

    if (record.verified && !record.tampered) {
      return (
        <span className="inline-flex items-center gap-1 rounded-full border border-emerald-500/30 bg-emerald-500/10 px-2 py-0.5 text-xs text-emerald-400">
          <ShieldCheck className="h-3 w-3" />
          Verified
        </span>
      );
    }

    return (
      <span className="inline-flex items-center gap-1 rounded-full border border-red-500/30 bg-red-500/10 px-2 py-0.5 text-xs text-red-400 cursor-pointer"
            title="Click to re-verify"
            onClick={() => verifySingle(record.id)}>
        <ShieldAlert className="h-3 w-3" />
        Tampered
      </span>
    );
  };

  // ── Chain visualization ─────────────────────────────────────────

  const ChainVisualization = ({ record, allEvidence }: { record: EvidenceRecord; allEvidence: EvidenceRecord[] }) => {
    const prevEntry = record.chain_prev_hash
      ? allEvidence.find((e) => e.hash_sha256 === record.chain_prev_hash)
      : null;
    const nextEntry = allEvidence.find((e) => e.chain_prev_hash === record.hash_sha256);

    return (
      <div className="mt-3 rounded-lg border border-border bg-card/50 p-4">
        <h4 className="mb-3 text-sm font-semibold text-foreground">Chain Visualization</h4>
        <div className="flex items-center gap-2 text-xs">
          {/* Previous link */}
          <div className="flex flex-col items-center">
            <span className="text-muted-foreground">Prev</span>
            {prevEntry ? (
              <Link2 className="h-4 w-4 text-emerald-400" />
            ) : (
              <Link2Off className="h-4 w-4 text-muted-foreground/40" />
            )}
          </div>

          <div className="flex-1 rounded bg-muted/50 px-2 py-1 font-mono text-[10px] text-muted-foreground">
            {prevEntry ? truncateHash(record.chain_prev_hash) : 'Genesis Block'}
          </div>

          {/* Current */}
          <div className="flex flex-col items-center">
            <span className="font-semibold text-foreground">Current</span>
            <div className="h-4 w-4 rounded-full border-2 border-primary bg-primary/20" />
          </div>

          <div className="flex-1 rounded bg-primary/10 px-2 py-1 font-mono text-[10px] text-primary">
            {truncateHash(record.hash_sha256)}
          </div>

          {/* Next link */}
          <div className="flex flex-col items-center">
            <span className="text-muted-foreground">Next</span>
            {nextEntry ? (
              <Link2 className="h-4 w-4 text-emerald-400" />
            ) : (
              <Link2Off className="h-4 w-4 text-muted-foreground/40" />
            )}
          </div>

          <div className="flex-1 rounded bg-muted/50 px-2 py-1 font-mono text-[10px] text-muted-foreground">
            {nextEntry ? truncateHash(nextEntry.hash_sha256) : 'Tip of chain'}
          </div>
        </div>
      </div>
    );
  };

  // ── Custody log ─────────────────────────────────────────────────

  const CustodyLog = ({ entries }: { entries: ChainCustodyEntry[] }) => {
    if (!entries || entries.length === 0) {
      return (
        <div className="mt-3 text-xs text-muted-foreground">
          No custody entries recorded.
        </div>
      );
    }

    return (
      <div className="mt-3 rounded-lg border border-border bg-card/50">
        <div className="border-b border-border px-4 py-2">
          <h4 className="text-sm font-semibold text-foreground">
            Chain of Custody ({entries.length} {entries.length === 1 ? 'entry' : 'entries'})
          </h4>
        </div>
        <div className="max-h-64 overflow-y-auto">
          {entries.map((entry, idx) => (
            <div
              key={idx}
              className={cn(
                'flex items-start gap-3 border-b border-border/50 px-4 py-2 text-xs',
                idx === entries.length - 1 && 'border-b-0'
              )}
            >
              <div className="mt-0.5 flex h-5 w-5 shrink-0 items-center justify-center rounded-full bg-muted text-[10px] font-medium text-muted-foreground">
                {idx + 1}
              </div>
              <div className="min-w-0 flex-1">
                <div className="flex flex-wrap items-center gap-2">
                  <span className="rounded bg-primary/10 px-1.5 py-0.5 font-mono text-[10px] text-primary">
                    {entry.action}
                  </span>
                  <span className="text-muted-foreground">
                    <Clock className="mr-0.5 inline h-3 w-3" />
                    {formatDate(entry.timestamp)}
                  </span>
                </div>
                <div className="mt-1 flex flex-wrap items-center gap-2 text-muted-foreground">
                  <span>
                    <User className="mr-0.5 inline h-3 w-3" />
                    {entry.user_email || entry.user_id}
                  </span>
                  <span className="text-muted-foreground/60">via {entry.source}</span>
                </div>
                {entry.details && (
                  <p className="mt-1 text-muted-foreground/70">{entry.details}</p>
                )}
              </div>
            </div>
          ))}
        </div>
      </div>
    );
  };

  // ── Expanded row content ────────────────────────────────────────

  const ExpandedContent = ({ record }: { record: EvidenceRecord }) => (
    <div className="border-t border-border bg-card/30 px-6 py-4">
      {/* Content */}
      <div className="mb-3">
        <h4 className="mb-1 text-xs font-semibold uppercase tracking-wider text-muted-foreground">
          Content
        </h4>
        <pre className="max-h-48 overflow-y-auto whitespace-pre-wrap rounded-lg border border-border bg-muted/30 p-3 font-mono text-xs text-foreground">
          {record.content}
        </pre>
      </div>

      {/* Hash details */}
      <div className="mb-3 grid grid-cols-1 gap-2 sm:grid-cols-2">
        <div>
          <h4 className="mb-1 text-xs font-semibold uppercase tracking-wider text-muted-foreground">
            <Hash className="mr-1 inline h-3 w-3" />
            SHA-256 Hash
          </h4>
          <code className="block break-all rounded bg-muted/50 px-2 py-1 font-mono text-[11px] text-foreground">
            {record.hash_sha256}
          </code>
        </div>
        <div>
          <h4 className="mb-1 text-xs font-semibold uppercase tracking-wider text-muted-foreground">
            <Fingerprint className="mr-1 inline h-3 w-3" />
            HMAC Signature
          </h4>
          <code className="block break-all rounded bg-muted/50 px-2 py-1 font-mono text-[11px] text-muted-foreground">
            {record.signature ? truncateHash(record.signature) : '—'}
          </code>
        </div>
      </div>

      {/* Chain visualization */}
      <ChainVisualization record={record} allEvidence={evidence} />

      {/* Custody log */}
      <CustodyLog entries={record.chain_custody} />
    </div>
  );

  // ── Main render ─────────────────────────────────────────────────

  if (loading && evidence.length === 0) {
    return (
      <div className={cn('rounded-lg border border-border bg-card p-8', className)}>
        <div className="flex items-center justify-center gap-2 text-muted-foreground">
          <div className="h-4 w-4 animate-spin rounded-full border-2 border-primary border-t-transparent" />
          Loading evidence...
        </div>
      </div>
    );
  }

  if (error) {
    return (
      <div className={cn('rounded-lg border border-red-500/30 bg-red-500/5 p-8', className)}>
        <div className="flex items-center gap-2 text-red-400">
          <ShieldX className="h-5 w-5" />
          <span className="text-sm font-medium">Error loading evidence</span>
        </div>
        <p className="mt-2 text-xs text-red-400/70">{error}</p>
        <button
          onClick={fetchEvidence}
          className="mt-3 rounded-md border border-red-500/30 px-3 py-1 text-xs text-red-400 hover:bg-red-500/10"
        >
          Retry
        </button>
      </div>
    );
  }

  return (
    <div className={cn('flex flex-col', className)}>
      {/* Header */}
      <div className="flex items-center justify-between rounded-t-lg border border-border bg-card px-4 py-3">
        <div className="flex items-center gap-3">
          <h3 className="text-sm font-semibold text-foreground">{title}</h3>
          <span className="rounded-full bg-muted px-2 py-0.5 text-xs text-muted-foreground">
            {total} {total === 1 ? 'item' : 'items'}
          </span>
          {findingId && (
            <span className="rounded bg-primary/10 px-2 py-0.5 text-xs text-primary">
              Correlated: {findingId}
            </span>
          )}
        </div>
        <button
          onClick={fetchEvidence}
          className="rounded-md border border-border px-3 py-1 text-xs text-muted-foreground hover:bg-muted hover:text-foreground transition-colors"
        >
          Refresh
        </button>
      </div>

      {/* Empty state */}
      {evidence.length === 0 && !loading && (
        <div className="flex flex-col items-center justify-center rounded-b-lg border-x border-b border-border bg-card px-4 py-12 text-center">
          <ShieldCheck className="mb-3 h-10 w-10 text-muted-foreground/40" />
          <p className="text-sm text-muted-foreground">No evidence records found</p>
          <p className="mt-1 text-xs text-muted-foreground/60">
            Evidence will appear here as assessments generate findings
          </p>
        </div>
      )}

      {/* Evidence table */}
      {evidence.length > 0 && (
        <div className="overflow-x-auto rounded-b-lg border-x border-b border-border">
          <table className="w-full">
            <thead>
              <tr className="border-b border-border bg-muted/50">
                <th className="w-10 px-4 py-2 text-left text-xs font-medium text-muted-foreground">
                  #
                </th>
                <th className="px-3 py-2 text-left text-xs font-medium text-muted-foreground">
                  Type
                </th>
                <th className="px-3 py-2 text-left text-xs font-medium text-muted-foreground">
                  Content
                </th>
                <th className="px-3 py-2 text-left text-xs font-medium text-muted-foreground">
                  Finding
                </th>
                <th className="px-3 py-2 text-left text-xs font-medium text-muted-foreground">
                  Timestamp
                </th>
                <th className="px-3 py-2 text-left text-xs font-medium text-muted-foreground">
                  Integrity
                </th>
                <th className="px-3 py-2 text-left text-xs font-medium text-muted-foreground">
                  Hash
                </th>
                <th className="w-10 px-4 py-2"></th>
              </tr>
            </thead>
            <tbody>
              {evidence.map((record, idx) => {
                const isExpanded = expandedRows.has(record.id);
                const isVerifying = verifying.has(record.id);

                return (
                  <tr key={record.id} className="group">
                    <td
                      colSpan={8}
                      className={cn(
                        'p-0',
                        isExpanded && 'border-b border-border'
                      )}
                    >
                      <table className="w-full">
                        <tbody>
                          <tr
                            className={cn(
                              'cursor-pointer transition-colors hover:bg-muted/30',
                              isExpanded && 'bg-muted/20',
                              record.tampered && 'bg-red-500/5 hover:bg-red-500/10'
                            )}
                            onClick={() => toggleRow(record.id)}
                          >
                            <td className="w-10 px-4 py-2.5 text-xs text-muted-foreground">
                              {record.chain_index}
                            </td>
                            <td className="px-3 py-2.5">
                              <span
                                className={cn(
                                  'inline-flex items-center gap-1 rounded-full border px-2 py-0.5 text-xs',
                                  record.tampered
                                    ? 'border-red-500/30 bg-red-500/10 text-red-400'
                                    : 'border-border bg-muted/50 text-foreground'
                                )}
                              >
                                {EVIDENCE_TYPE_ICONS[record.evidence_type as EvidenceType]}
                                {EVIDENCE_TYPE_LABELS[record.evidence_type as EvidenceType]}
                              </span>
                            </td>
                            <td className="max-w-[200px] px-3 py-2.5 text-xs text-foreground">
                              <span className="line-clamp-1">
                                {truncateContent(record.content, 80)}
                              </span>
                            </td>
                            <td className="px-3 py-2.5">
                              <code className="rounded bg-muted/50 px-1.5 py-0.5 font-mono text-[11px] text-muted-foreground">
                                {record.finding_id.length > 16
                                  ? `${record.finding_id.substring(0, 16)}...`
                                  : record.finding_id}
                              </code>
                            </td>
                            <td className="whitespace-nowrap px-3 py-2.5 text-xs text-muted-foreground">
                              {formatDate(record.timestamp)}
                            </td>
                            <td className="px-3 py-2.5">
                              {isVerifying ? (
                                <span className="inline-flex items-center gap-1 text-xs text-muted-foreground">
                                  <div className="h-3 w-3 animate-spin rounded-full border-2 border-primary border-t-transparent" />
                                  Verifying...
                                </span>
                              ) : (
                                <VerificationBadge record={record} />
                              )}
                            </td>
                            <td className="px-3 py-2.5">
                              <code className="rounded bg-muted/50 px-1.5 py-0.5 font-mono text-[10px] text-muted-foreground">
                                {truncateHash(record.hash_sha256)}
                              </code>
                            </td>
                            <td className="w-10 px-4 py-2.5 text-right">
                              {isExpanded ? (
                                <ChevronDown className="ml-auto h-4 w-4 text-muted-foreground" />
                              ) : (
                                <ChevronRight className="ml-auto h-4 w-4 text-muted-foreground" />
                              )}
                            </td>
                          </tr>
                          {isExpanded && (
                            <tr>
                              <td colSpan={8} className="p-0">
                                <ExpandedContent record={record} />
                              </td>
                            </tr>
                          )}
                        </tbody>
                      </table>
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}

      {/* Footer */}
      <div className="flex items-center justify-between rounded-b-lg border-x border-b border-border bg-card px-4 py-2">
        <div className="flex items-center gap-4 text-xs text-muted-foreground">
          <span className="flex items-center gap-1">
            <ShieldCheck className="h-3 w-3 text-emerald-400" />
            {evidence.filter((e) => e.verified && !e.tampered).length} verified
          </span>
          <span className="flex items-center gap-1">
            <ShieldAlert className="h-3 w-3 text-red-400" />
            {evidence.filter((e) => e.tampered).length} tampered
          </span>
          <span className="flex items-center gap-1">
            <Clock className="h-3 w-3" />
            {evidence.filter((e) => e.verified === null).length} unchecked
          </span>
        </div>
        <span className="text-xs text-muted-foreground/60">
          Immutable evidence chain — SHA-256 linked
        </span>
      </div>
    </div>
  );
}
