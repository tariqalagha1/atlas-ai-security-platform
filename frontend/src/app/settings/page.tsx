'use client';

import { useAuth } from '@/contexts/auth-context';
import { redirect } from 'next/navigation';
import { AppShell } from '@/components/layout';
import { Settings as SettingsIcon, User, Bell, Shield, Palette } from 'lucide-react';

export default function SettingsPage() {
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

  const settingsSections = [
    {
      icon: User,
      title: 'Profile',
      description: 'Manage your account information and preferences.',
    },
    {
      icon: Bell,
      title: 'Notifications',
      description: 'Configure assessment alerts and notification settings.',
    },
    {
      icon: Shield,
      title: 'Security',
      description: 'Manage API keys, 2FA, and security settings.',
    },
    {
      icon: Palette,
      title: 'Appearance',
      description: 'Customize theme, layout, and display preferences.',
    },
  ];

  return (
    <AppShell>
      <div className="p-6">
        <div className="mb-8">
          <h1 className="text-2xl font-bold">Settings</h1>
          <p className="mt-1 text-sm text-muted-foreground">
            Manage your account and application preferences.
          </p>
        </div>

        <div className="grid gap-4 sm:grid-cols-2">
          {settingsSections.map((section) => {
            const Icon = section.icon;
            return (
              <div
                key={section.title}
                className="rounded-lg border border-border bg-card p-6 transition-colors hover:border-primary/50"
              >
                <div className="mb-4 flex h-10 w-10 items-center justify-center rounded-md bg-primary/10">
                  <Icon className="h-5 w-5 text-primary" />
                </div>
                <h3 className="mb-1 font-semibold">{section.title}</h3>
                <p className="text-sm text-muted-foreground">
                  {section.description}
                </p>
              </div>
            );
          })}
        </div>

        <div className="mt-8 rounded-lg border border-border bg-card p-6 text-center">
          <SettingsIcon className="mx-auto mb-3 h-8 w-8 text-muted-foreground/50" />
          <p className="text-sm text-muted-foreground">
            Additional settings and configuration options coming soon.
          </p>
        </div>
      </div>
    </AppShell>
  );
}
