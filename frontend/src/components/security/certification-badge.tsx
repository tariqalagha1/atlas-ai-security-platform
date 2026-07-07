'use client';

import { cn } from '@/lib/utils';
import { Shield, ShieldCheck, ShieldAlert, ShieldX } from 'lucide-react';

interface CertificationBadgeProps {
  count: number;
  loading?: boolean;
  className?: string;
}

const CERT_CONFIG = {
  none: {
    label: 'No Certifications',
    icon: ShieldX,
    colorClass: 'bg-muted text-muted-foreground border-muted-foreground/30',
  },
  basic: {
    label: 'Basic Certified',
    icon: Shield,
    colorClass: 'bg-blue-500/10 text-blue-400 border-blue-500/30',
  },
  advanced: {
    label: 'Advanced Certified',
    icon: ShieldCheck,
    colorClass: 'bg-emerald-500/10 text-emerald-400 border-emerald-500/30',
  },
  expert: {
    label: 'Expert Certified',
    icon: ShieldCheck,
    colorClass: 'bg-emerald-500/10 text-emerald-300 border-emerald-500/50',
  },
};

export default function CertificationBadge({
  count,
  loading,
  className,
}: CertificationBadgeProps) {
  if (loading) {
    return (
      <div className={cn('rounded-lg border border-border bg-card p-6', className)}>
        <div className="animate-pulse space-y-4">
          <div className="h-4 w-24 rounded bg-muted" />
          <div className="h-8 w-32 rounded bg-muted" />
        </div>
      </div>
    );
  }

  let level: keyof typeof CERT_CONFIG;
  if (count >= 3) level = 'expert';
  else if (count >= 2) level = 'advanced';
  else if (count >= 1) level = 'basic';
  else level = 'none';

  const config = CERT_CONFIG[level];
  const Icon = config.icon;

  return (
    <div className={cn('rounded-lg border border-border bg-card p-6', className)}>
      <h3 className="mb-4 text-sm font-semibold">Certification Status</h3>
      <div
        className={cn(
          'inline-flex items-center gap-2 rounded-full border px-3 py-1.5 text-sm font-medium',
          config.colorClass
        )}
      >
        <Icon className="h-4 w-4" />
        {config.label}
      </div>
      {count > 0 && (
        <p className="mt-2 text-xs text-muted-foreground">
          {count} certification{count !== 1 ? 's' : ''} held
        </p>
      )}
    </div>
  );
}
