'use client';

import { useState, useEffect, useMemo } from 'react';
import { useAuth } from '@/contexts/auth-context';
import { redirect } from 'next/navigation';
import Link from 'next/link';
import { AppShell } from '@/components/layout';
import {
  PostureGauge,
  RiskSparkline,
  CertificationBadge,
  RecommendationsList,
} from '@/components/security';
import {
  Building2,
  Shield,
  PackageSearch,
  ClipboardCheck,
  AlertTriangle,
  TrendingUp,
  Activity,
} from 'lucide-react';
import {
  MOCK_POSTURE,
  MOCK_RISK,
  MOCK_RECOMMENDATIONS,
  MOCK_POSTURE_TREND,
} from '@/lib/mock-data';
import { cn } from '@/lib/utils';

export default function DashboardPage() {
  const { user, loading } = useAuth();

  // Simulate loading state
  const [dataLoading, setDataLoading] = useState(true);

  useEffect(() => {
    const timer = setTimeout(() => setDataLoading(false), 600);
    return () => clearTimeout(timer);
  }, []);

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

  const orgId = user.orgId || 'org-001';
  const posture = MOCK_POSTURE[orgId] || null;
  const risk = MOCK_RISK[orgId] || null;
  const recommendations = MOCK_RECOMMENDATIONS[orgId] || [];
  const trend = MOCK_POSTURE_TREND[orgId] || [];

  // Findings counts
  const totalFindings = risk
    ? risk.critical_findings +
      risk.high_findings +
      risk.medium_findings +
      risk.low_findings
    : 0;

  const criticalHigh = risk
    ? risk.critical_findings + risk.high_findings
    : 0;

  const openRecommendations = recommendations.filter(
    (r) => r.status === 'open'
  ).length;

  return (
    <AppShell>
      <div className="p-6">
        {/* Header */}
        <div className="mb-8">
          <h1 className="text-2xl font-bold">Dashboard</h1>
          <p className="mt-1 text-sm text-muted-foreground">
            Welcome back, {user.name || user.email}
          </p>
        </div>

        {/* Stats row */}
        <div className="mb-8 grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
          <Link
            href="/inventory"
            className="rounded-lg border border-border bg-card p-4 transition-colors hover:border-primary/50"
          >
            <div className="flex items-center justify-between">
              <div>
                <p className="text-sm text-muted-foreground">AI Systems</p>
                <p className="mt-1 text-2xl font-bold">10</p>
              </div>
              <div className="flex h-10 w-10 items-center justify-center rounded-md bg-primary/10">
                <PackageSearch className="h-5 w-5 text-primary" />
              </div>
            </div>
          </Link>

          <Link
            href="/orgs"
            className="rounded-lg border border-border bg-card p-4 transition-colors hover:border-primary/50"
          >
            <div className="flex items-center justify-between">
              <div>
                <p className="text-sm text-muted-foreground">Organizations</p>
                <p className="mt-1 text-2xl font-bold">2</p>
              </div>
              <div className="flex h-10 w-10 items-center justify-center rounded-md bg-primary/10">
                <Building2 className="h-5 w-5 text-primary" />
              </div>
            </div>
          </Link>

          <div className="rounded-lg border border-border bg-card p-4">
            <div className="flex items-center justify-between">
              <div>
                <p className="text-sm text-muted-foreground">Open Findings</p>
                <p className="mt-1 text-2xl font-bold">
                  {dataLoading ? '—' : totalFindings}
                </p>
              </div>
              <div
                className={cn(
                  'flex h-10 w-10 items-center justify-center rounded-md',
                  criticalHigh > 0 ? 'bg-red-500/10' : 'bg-emerald-500/10'
                )}
              >
                <AlertTriangle
                  className={cn(
                    'h-5 w-5',
                    criticalHigh > 0 ? 'text-red-400' : 'text-emerald-400'
                  )}
                />
              </div>
            </div>
          </div>

          <div className="rounded-lg border border-border bg-card p-4">
            <div className="flex items-center justify-between">
              <div>
                <p className="text-sm text-muted-foreground">Remediations</p>
                <p className="mt-1 text-2xl font-bold">
                  {dataLoading ? '—' : openRecommendations}
                </p>
              </div>
              <div
                className={cn(
                  'flex h-10 w-10 items-center justify-center rounded-md',
                  openRecommendations > 0 ? 'bg-yellow-500/10' : 'bg-emerald-500/10'
                )}
              >
                <Activity
                  className={cn(
                    'h-5 w-5',
                    openRecommendations > 0 ? 'text-yellow-400' : 'text-emerald-400'
                  )}
                />
              </div>
            </div>
          </div>
        </div>

        {/* Security Intelligence section */}
        <div className="mb-8">
          <div className="mb-4 flex items-center gap-2">
            <Shield className="h-5 w-5 text-primary" />
            <h2 className="text-lg font-semibold">Security Intelligence</h2>
            {!dataLoading && posture && (
              <span
                className={cn(
                  'ml-2 inline-flex items-center rounded-full px-2 py-0.5 text-xs font-medium',
                  posture.grade === 'A+' || posture.grade === 'A'
                    ? 'bg-emerald-500/10 text-emerald-400'
                    : posture.grade === 'B'
                      ? 'bg-blue-500/10 text-blue-400'
                      : posture.grade === 'C'
                        ? 'bg-yellow-500/10 text-yellow-400'
                        : 'bg-red-500/10 text-red-400'
                )}
              >
                {posture.grade}
              </span>
            )}
          </div>

          {/* Widget grid */}
          <div className="grid gap-6 lg:grid-cols-3">
            {/* Left column: gauge + cert */}
            <div className="space-y-6">
              <PostureGauge posture={posture} loading={dataLoading} />
              <CertificationBadge
                count={posture?.certification_count ?? 0}
                loading={dataLoading}
              />
            </div>

            {/* Middle column: risk sparkline + metrics */}
            <div className="space-y-6">
              <RiskSparkline trend={trend} loading={dataLoading} />

              {/* Coverage & Remediation metrics */}
              {!dataLoading && posture && (
                <div className="rounded-lg border border-border bg-card p-6">
                  <h3 className="mb-4 text-sm font-semibold">Coverage &amp; Progress</h3>
                  <div className="space-y-4">
                    <div>
                      <div className="mb-1 flex justify-between text-xs">
                        <span className="text-muted-foreground">
                          Assessment Coverage
                        </span>
                        <span className="font-medium">
                          {posture.assessment_coverage_pct}%
                        </span>
                      </div>
                      <div className="h-2 rounded-full bg-muted">
                        <div
                          className="h-2 rounded-full bg-blue-400 transition-all duration-500"
                          style={{
                            width: `${posture.assessment_coverage_pct}%`,
                          }}
                        />
                      </div>
                    </div>
                    <div>
                      <div className="mb-1 flex justify-between text-xs">
                        <span className="text-muted-foreground">
                          Remediation Rate
                        </span>
                        <span className="font-medium">
                          {posture.remediation_rate_pct}%
                        </span>
                      </div>
                      <div className="h-2 rounded-full bg-muted">
                        <div
                          className="h-2 rounded-full bg-emerald-400 transition-all duration-500"
                          style={{
                            width: `${posture.remediation_rate_pct}%`,
                          }}
                        />
                      </div>
                    </div>
                  </div>
                </div>
              )}
            </div>

            {/* Right column: findings breakdown */}
            <div className="space-y-6">
              {!dataLoading && risk && (
                <div className="rounded-lg border border-border bg-card p-6">
                  <h3 className="mb-4 text-sm font-semibold">Findings Breakdown</h3>
                  <div className="space-y-3">
                    <div className="flex items-center justify-between">
                      <div className="flex items-center gap-2">
                        <span className="h-3 w-3 rounded-full bg-red-500" />
                        <span className="text-xs text-muted-foreground">
                          Critical
                        </span>
                      </div>
                      <span className="text-sm font-bold text-red-400">
                        {risk.critical_findings}
                      </span>
                    </div>
                    <div className="flex items-center justify-between">
                      <div className="flex items-center gap-2">
                        <span className="h-3 w-3 rounded-full bg-orange-500" />
                        <span className="text-xs text-muted-foreground">
                          High
                        </span>
                      </div>
                      <span className="text-sm font-bold text-orange-400">
                        {risk.high_findings}
                      </span>
                    </div>
                    <div className="flex items-center justify-between">
                      <div className="flex items-center gap-2">
                        <span className="h-3 w-3 rounded-full bg-yellow-500" />
                        <span className="text-xs text-muted-foreground">
                          Medium
                        </span>
                      </div>
                      <span className="text-sm font-bold text-yellow-400">
                        {risk.medium_findings}
                      </span>
                    </div>
                    <div className="flex items-center justify-between">
                      <div className="flex items-center gap-2">
                        <span className="h-3 w-3 rounded-full bg-blue-500" />
                        <span className="text-xs text-muted-foreground">
                          Low
                        </span>
                      </div>
                      <span className="text-sm font-bold text-blue-400">
                        {risk.low_findings}
                      </span>
                    </div>

                    {/* Overall risk level */}
                    <div className="mt-4 border-t border-border pt-3">
                      <div className="flex items-center justify-between">
                        <span className="text-xs text-muted-foreground">
                          Risk Level
                        </span>
                        <span
                          className={cn(
                            'inline-flex items-center rounded-full border px-2 py-0.5 text-xs font-bold',
                            risk.risk_level === 'CRITICAL' &&
                              'border-red-500/30 bg-red-500/10 text-red-400',
                            risk.risk_level === 'HIGH' &&
                              'border-orange-500/30 bg-orange-500/10 text-orange-400',
                            risk.risk_level === 'MEDIUM' &&
                              'border-yellow-500/30 bg-yellow-500/10 text-yellow-400',
                            risk.risk_level === 'LOW' &&
                              'border-emerald-500/30 bg-emerald-500/10 text-emerald-400'
                          )}
                        >
                          {risk.risk_level}
                        </span>
                      </div>
                    </div>
                  </div>
                </div>
              )}
            </div>
          </div>
        </div>

        {/* Recommendations section */}
        <div className="mb-8">
          <h2 className="mb-4 text-lg font-semibold">Action Items</h2>
          <div className="grid gap-6 lg:grid-cols-2">
            <RecommendationsList
              recommendations={recommendations.filter((r) => r.status === 'open')}
              loading={dataLoading}
            />
            <RecommendationsList
              recommendations={recommendations.filter((r) => r.status === 'in_progress')}
              loading={dataLoading}
            />
          </div>
        </div>

        {/* Quick Links */}
        <div className="grid gap-6 sm:grid-cols-2 lg:grid-cols-3">
          <Link
            href="/orgs"
            className="rounded-lg border border-border bg-card p-6 transition-colors hover:border-primary/50"
          >
            <div className="mb-4 flex h-10 w-10 items-center justify-center rounded-md bg-primary/10">
              <Building2 className="h-5 w-5 text-primary" />
            </div>
            <h3 className="mb-2 font-semibold">Organizations</h3>
            <p className="mb-4 text-sm text-muted-foreground">
              Manage your organizations, teams, and permissions.
            </p>
            <span className="text-sm text-primary">View organizations →</span>
          </Link>

          <Link
            href="/inventory"
            className="rounded-lg border border-border bg-card p-6 transition-colors hover:border-primary/50"
          >
            <div className="mb-4 flex h-10 w-10 items-center justify-center rounded-md bg-primary/10">
              <ClipboardCheck className="h-5 w-5 text-primary" />
            </div>
            <h3 className="mb-2 font-semibold">Security Assessments</h3>
            <p className="mb-4 text-sm text-muted-foreground">
              View and manage ongoing security assessments across your
              organization.
            </p>
            <span className="text-sm text-primary">View inventory →</span>
          </Link>

          <div className="rounded-lg border border-border bg-card p-6">
            <div className="mb-4 flex h-10 w-10 items-center justify-center rounded-md bg-primary/10">
              <TrendingUp className="h-5 w-5 text-primary" />
            </div>
            <h3 className="mb-2 font-semibold">Reports</h3>
            <p className="mb-4 text-sm text-muted-foreground">
              Access security assessment reports and certification documents.
            </p>
            <span className="text-sm text-muted-foreground">Coming soon</span>
          </div>
        </div>
      </div>
    </AppShell>
  );
}
