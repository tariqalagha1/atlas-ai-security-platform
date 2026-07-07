'use client';

import { useState, useMemo } from 'react';
import { useParams, useRouter } from 'next/navigation';
import { useAuth } from '@/contexts/auth-context';
import { redirect } from 'next/navigation';
import { AppShell } from '@/components/layout';
import { AssessmentStatus, AISystemForm, ArchiveDialog } from '@/components/ai-system';
import type { AISystemFormData } from '@/components/ai-system';
import { SeverityIcon } from '@/components/security';
import { MOCK_AI_SYSTEMS, MOCK_TARGET_ASSESSMENT, MOCK_RECOMMENDATIONS } from '@/lib/mock-data';
import { cn } from '@/lib/utils';
import type { AISystem } from '@/types/ai-system';
import type { TargetAssessment, Recommendation } from '@/types/security';
import {
  ArrowLeft,
  Pencil,
  Archive,
  Globe,
  Cpu,
  Tag,
  Calendar,
  Clock,
  Shield,
  Building2,
  AlertTriangle,
  CheckCircle2,
  BarChart3,
} from 'lucide-react';

export default function TargetDetailPage() {
  const { user, loading } = useAuth();
  const router = useRouter();
  const params = useParams();
  const orgId = params.orgId as string;
  const targetId = params.targetId as string;

  // State
  const [systems, setSystems] = useState<AISystem[]>(MOCK_AI_SYSTEMS);
  const [formOpen, setFormOpen] = useState(false);
  const [archiveOpen, setArchiveOpen] = useState(false);

  // Find the system
  const system = useMemo(() => {
    return (
      systems.find((s) => s.id === targetId && s.orgId === orgId) || null
    );
  }, [systems, targetId, orgId]);

  // Get assessment data
  const assessment: TargetAssessment | null = useMemo(() => {
    return system ? MOCK_TARGET_ASSESSMENT[system.id] || null : null;
  }, [system]);

  // Get recommendations for this target
  const targetRecs: Recommendation[] = useMemo(() => {
    if (!system) return [];
    const orgRecs = MOCK_RECOMMENDATIONS[orgId] || [];
    return orgRecs.filter((r) => r.target_id === system.id);
  }, [system, orgId]);

  // Auth guard
  if (loading) {
    return (
      <div className="flex min-h-screen items-center justify-center">
        <div className="h-8 w-8 animate-spin rounded-full border-4 border-primary border-t-transparent" />
      </div>
    );
  }
  if (!user) {
    redirect('/login');
  }

  if (!system) {
    return (
      <AppShell>
        <div className="flex flex-col items-center justify-center p-12">
          <Shield className="mb-4 h-12 w-12 text-muted-foreground/50" />
          <h1 className="mb-2 text-xl font-semibold">System Not Found</h1>
          <p className="mb-6 text-sm text-muted-foreground">
            The AI system you&apos;re looking for does not exist or has been
            removed.
          </p>
          <button
            onClick={() => router.push('/inventory')}
            className="inline-flex h-9 items-center justify-center gap-2 rounded-md bg-primary px-4 text-sm font-medium text-primary-foreground transition-colors hover:bg-primary/90"
          >
            <ArrowLeft className="h-4 w-4" />
            Back to Inventory
          </button>
        </div>
      </AppShell>
    );
  }

  // Handlers
  const handleEditSave = async (data: AISystemFormData) => {
    setSystems((prev) =>
      prev.map((s) =>
        s.id === system.id
          ? { ...s, ...data, updatedAt: new Date().toISOString() }
          : s
      )
    );
    setFormOpen(false);
  };

  const handleArchive = async () => {
    setSystems((prev) =>
      prev.map((s) =>
        s.id === system.id ? { ...s, status: 'archived' as const } : s
      )
    );
    setArchiveOpen(false);
  };

  const formatDate = (date: string) =>
    new Intl.DateTimeFormat('en-US', {
      month: 'long',
      day: 'numeric',
      year: 'numeric',
      hour: 'numeric',
      minute: '2-digit',
    }).format(new Date(date));

  return (
    <AppShell>
      <div className="p-6">
        {/* Breadcrumb */}
        <button
          onClick={() => router.push('/inventory')}
          className="mb-4 inline-flex items-center gap-1 text-sm text-muted-foreground transition-colors hover:text-foreground"
        >
          <ArrowLeft className="h-4 w-4" />
          Back to Inventory
        </button>

        {/* Header */}
        <div className="mb-8 flex flex-col gap-4 sm:flex-row sm:items-start sm:justify-between">
          <div className="flex-1">
            <div className="flex items-center gap-3">
              <h1 className="text-2xl font-bold">{system.name}</h1>
              <span
                className={cn(
                  'inline-flex items-center rounded-full px-2.5 py-0.5 text-xs font-medium',
                  system.status === 'active' &&
                    'bg-emerald-500/10 text-emerald-400',
                  system.status === 'inactive' &&
                    'bg-yellow-500/10 text-yellow-400',
                  system.status === 'archived' &&
                    'bg-muted text-muted-foreground'
                )}
              >
                {system.status}
              </span>
            </div>
            <p className="mt-1 text-sm text-muted-foreground">
              {system.description}
            </p>
          </div>

          <div className="flex items-center gap-2">
            <button
              onClick={() => setFormOpen(true)}
              className="inline-flex h-9 items-center justify-center gap-2 rounded-md border border-input px-4 text-sm font-medium transition-colors hover:bg-accent hover:text-accent-foreground"
            >
              <Pencil className="h-4 w-4" />
              Edit
            </button>
            {system.status !== 'archived' && (
              <button
                onClick={() => setArchiveOpen(true)}
                className="inline-flex h-9 items-center justify-center gap-2 rounded-md border border-destructive/50 px-4 text-sm font-medium text-destructive transition-colors hover:bg-destructive/10"
              >
                <Archive className="h-4 w-4" />
                Archive
              </button>
            )}
          </div>
        </div>

        {/* Detail grid */}
        <div className="grid gap-6 lg:grid-cols-3">
          {/* Main details */}
          <div className="lg:col-span-2 space-y-6">
            {/* Info card */}
            <div className="rounded-lg border border-border bg-card">
              <div className="border-b border-border px-6 py-4">
                <h2 className="text-sm font-semibold">System Information</h2>
              </div>
              <div className="divide-y divide-border">
                <div className="flex items-center gap-4 px-6 py-3">
                  <Cpu className="h-4 w-4 shrink-0 text-muted-foreground" />
                  <span className="w-28 text-sm text-muted-foreground">
                    Type
                  </span>
                  <span className="inline-flex items-center rounded-full bg-secondary px-2.5 py-0.5 text-xs font-medium">
                    {system.type.toUpperCase()}
                  </span>
                </div>
                <div className="flex items-center gap-4 px-6 py-3">
                  <Globe className="h-4 w-4 shrink-0 text-muted-foreground" />
                  <span className="w-28 text-sm text-muted-foreground">
                    Provider
                  </span>
                  <span className="text-sm">{system.provider}</span>
                </div>
                <div className="flex items-center gap-4 px-6 py-3">
                  <Globe className="h-4 w-4 shrink-0 text-muted-foreground" />
                  <span className="w-28 text-sm text-muted-foreground">
                    Endpoint
                  </span>
                  <code className="rounded bg-muted px-2 py-0.5 text-xs">
                    {system.endpoint}
                  </code>
                </div>
                <div className="flex items-center gap-4 px-6 py-3">
                  <Shield className="h-4 w-4 shrink-0 text-muted-foreground" />
                  <span className="w-28 text-sm text-muted-foreground">
                    Status
                  </span>
                  <span
                    className={cn(
                      'inline-flex items-center rounded-full px-2.5 py-0.5 text-xs font-medium',
                      system.status === 'active' &&
                        'bg-emerald-500/10 text-emerald-400',
                      system.status === 'inactive' &&
                        'bg-yellow-500/10 text-yellow-400',
                      system.status === 'archived' &&
                        'bg-muted text-muted-foreground'
                    )}
                  >
                    {system.status}
                  </span>
                </div>
              </div>
            </div>

            {/* Capabilities */}
            <div className="rounded-lg border border-border bg-card">
              <div className="border-b border-border px-6 py-4">
                <h2 className="text-sm font-semibold">Capabilities</h2>
              </div>
              <div className="px-6 py-4">
                <div className="flex flex-wrap gap-2">
                  {system.capabilities.map((cap) => (
                    <span
                      key={cap}
                      className="inline-flex items-center rounded-full border border-primary/30 bg-primary/5 px-2.5 py-1 text-xs font-medium text-primary"
                    >
                      {cap}
                    </span>
                  ))}
                </div>
              </div>
            </div>

            {/* Description */}
            <div className="rounded-lg border border-border bg-card">
              <div className="border-b border-border px-6 py-4">
                <h2 className="text-sm font-semibold">Description</h2>
              </div>
              <div className="px-6 py-4">
                <p className="text-sm text-muted-foreground">
                  {system.description}
                </p>
              </div>
            </div>
          </div>

          {/* Sidebar */}
          <div className="space-y-6">
            {/* Assessment Status — enhanced with real data */}
            <div className="rounded-lg border border-border bg-card">
              <div className="border-b border-border px-6 py-4">
                <h2 className="text-sm font-semibold">Assessment</h2>
              </div>
              <div className="px-6 py-4 space-y-4">
                {/* Status badge */}
                <AssessmentStatus
                  status={system.assessmentStatus}
                  lastAssessedAt={system.lastAssessedAt}
                />

                {/* Score (if assessed) */}
                {assessment?.score != null && (
                  <div className="flex items-center gap-3 rounded-md bg-muted/50 p-3">
                    <BarChart3 className="h-5 w-5 text-primary" />
                    <div>
                      <p className="text-xs text-muted-foreground">
                        Assessment Score
                      </p>
                      <p className="text-lg font-bold text-primary">
                        {assessment.score}/100
                      </p>
                    </div>
                  </div>
                )}

                {/* Findings summary */}
                {assessment && assessment.findings_count > 0 && (
                  <div className="space-y-2">
                    <p className="text-xs font-medium text-muted-foreground">
                      Findings ({assessment.findings_count})
                    </p>
                    <div className="flex items-center gap-2 text-xs">
                      <AlertTriangle className="h-3.5 w-3.5 text-orange-400" />
                      <span>
                        {assessment.findings_count} finding
                        {assessment.findings_count !== 1 ? 's' : ''} detected
                      </span>
                    </div>
                  </div>
                )}

                {/* Recommendations for this target */}
                {targetRecs.length > 0 && (
                  <div className="space-y-2">
                    <p className="text-xs font-medium text-muted-foreground">
                      Recommendations ({targetRecs.length})
                    </p>
                    <div className="space-y-2">
                      {targetRecs.map((rec) => (
                        <div
                          key={rec.id}
                          className="flex items-start gap-2 rounded-md border border-border p-2"
                        >
                          <SeverityIcon severity={rec.severity} className="mt-0.5" />
                          <div className="flex-1 min-w-0">
                            <p className="text-xs font-medium truncate">
                              {rec.title}
                            </p>
                            <span
                              className={cn(
                                'inline-flex items-center rounded-full px-1.5 py-0 text-[10px] font-medium mt-1',
                                rec.status === 'open' &&
                                  'bg-red-500/10 text-red-400',
                                rec.status === 'in_progress' &&
                                  'bg-blue-500/10 text-blue-400',
                                rec.status === 'resolved' &&
                                  'bg-emerald-500/10 text-emerald-400'
                              )}
                            >
                              {rec.status.replace('_', ' ')}
                            </span>
                          </div>
                        </div>
                      ))}
                    </div>
                  </div>
                )}

                {/* No assessment data */}
                {!assessment && (
                  <p className="text-xs text-muted-foreground">
                    No assessment data available for this system.
                  </p>
                )}
              </div>
            </div>

            {/* Tags */}
            <div className="rounded-lg border border-border bg-card">
              <div className="border-b border-border px-6 py-4">
                <h2 className="text-sm font-semibold">Tags</h2>
              </div>
              <div className="px-6 py-4">
                <div className="flex flex-wrap gap-1.5">
                  {system.tags.length > 0 ? (
                    system.tags.map((tag) => (
                      <span
                        key={tag}
                        className="inline-flex items-center gap-1 rounded-md bg-secondary px-2 py-0.5 text-xs text-secondary-foreground"
                      >
                        <Tag className="h-3 w-3" />
                        {tag}
                      </span>
                    ))
                  ) : (
                    <p className="text-xs text-muted-foreground">
                      No tags assigned
                    </p>
                  )}
                </div>
              </div>
            </div>

            {/* Dates */}
            <div className="rounded-lg border border-border bg-card">
              <div className="border-b border-border px-6 py-4">
                <h2 className="text-sm font-semibold">Timestamps</h2>
              </div>
              <div className="divide-y divide-border">
                <div className="flex items-center gap-2 px-6 py-3">
                  <Calendar className="h-4 w-4 shrink-0 text-muted-foreground" />
                  <span className="text-xs text-muted-foreground">
                    Created: {formatDate(system.createdAt)}
                  </span>
                </div>
                <div className="flex items-center gap-2 px-6 py-3">
                  <Clock className="h-4 w-4 shrink-0 text-muted-foreground" />
                  <span className="text-xs text-muted-foreground">
                    Modified: {formatDate(system.updatedAt)}
                  </span>
                </div>
              </div>
            </div>

            {/* Organization */}
            <div className="rounded-lg border border-border bg-card">
              <div className="border-b border-border px-6 py-4">
                <h2 className="text-sm font-semibold">Organization</h2>
              </div>
              <div className="px-6 py-4">
                <button
                  onClick={() => router.push('/orgs')}
                  className="inline-flex items-center gap-2 text-sm text-muted-foreground transition-colors hover:text-foreground"
                >
                  <Building2 className="h-4 w-4" />
                  View Organization
                </button>
              </div>
            </div>
          </div>
        </div>

        {/* Modals */}
        <AISystemForm
          open={formOpen}
          system={system}
          onSave={handleEditSave}
          onCancel={() => setFormOpen(false)}
        />

        <ArchiveDialog
          open={archiveOpen}
          systemName={system.name}
          onConfirm={handleArchive}
          onCancel={() => setArchiveOpen(false)}
        />
      </div>
    </AppShell>
  );
}
