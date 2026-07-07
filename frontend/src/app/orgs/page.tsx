'use client';

import { useAuth } from '@/contexts/auth-context';
import { redirect } from 'next/navigation';
import { AppShell } from '@/components/layout';
import { Building2, Users, Shield } from 'lucide-react';

const MOCK_ORGS = [
  {
    id: 'org-001',
    name: 'Acme Corp',
    memberCount: 24,
    systemCount: 7,
    plan: 'Enterprise',
  },
  {
    id: 'org-002',
    name: 'TechStart Inc',
    memberCount: 12,
    systemCount: 3,
    plan: 'Pro',
  },
];

export default function OrgsPage() {
  const { user, loading } = useAuth();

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

  return (
    <AppShell>
      <div className="p-6">
        <div className="mb-8 flex items-center justify-between">
          <div>
            <h1 className="text-2xl font-bold">Organizations</h1>
            <p className="mt-1 text-sm text-muted-foreground">
              Manage your organizations, teams, and AI systems.
            </p>
          </div>
        </div>

        <div className="grid gap-4 sm:grid-cols-2">
          {MOCK_ORGS.map((org) => (
            <div
              key={org.id}
              className="rounded-lg border border-border bg-card p-6 transition-colors hover:border-primary/50"
            >
              <div className="mb-4 flex h-10 w-10 items-center justify-center rounded-md bg-primary/10">
                <Building2 className="h-5 w-5 text-primary" />
              </div>
              <h3 className="mb-1 text-lg font-semibold">{org.name}</h3>
              <p className="mb-4 text-sm text-muted-foreground">
                {org.plan} Plan
              </p>

              <div className="flex items-center gap-4 text-sm text-muted-foreground">
                <span className="inline-flex items-center gap-1">
                  <Users className="h-4 w-4" />
                  {org.memberCount} members
                </span>
                <span className="inline-flex items-center gap-1">
                  <Shield className="h-4 w-4" />
                  {org.systemCount} systems
                </span>
              </div>
            </div>
          ))}
        </div>

        {/* Placeholder for future org management */}
        <div className="mt-8 rounded-lg border border-border bg-card p-8 text-center">
          <div className="mx-auto mb-4 flex h-12 w-12 items-center justify-center rounded-md bg-primary/10">
            <Building2 className="h-6 w-6 text-primary" />
          </div>
          <h2 className="mb-2 text-lg font-semibold">Organization Management</h2>
          <p className="text-muted-foreground">
            Full organization management, team configuration, and access control
            will be available in an upcoming release.
          </p>
        </div>
      </div>
    </AppShell>
  );
}
