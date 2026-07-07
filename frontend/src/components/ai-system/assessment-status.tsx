'use client';

import type { AssessmentStatus as TAssessmentStatus } from '@/types/ai-system';
import { cn } from '@/lib/utils';
import { CheckCircle2, Clock, AlertCircle, Loader2 } from 'lucide-react';

interface AssessmentStatusProps {
  status: TAssessmentStatus;
  lastAssessedAt: string | null;
  className?: string;
}

const STATUS_CONFIG: Record<
  TAssessmentStatus,
  { label: string; icon: React.ComponentType<{ className?: string }>; colorClass: string }
> = {
  not_assessed: {
    label: 'Not Assessed',
    icon: AlertCircle,
    colorClass: 'bg-muted text-muted-foreground border-muted-foreground/30',
  },
  in_progress: {
    label: 'Assessment in Progress',
    icon: Loader2,
    colorClass: 'bg-blue-500/10 text-blue-400 border-blue-500/30',
  },
  completed: {
    label: 'Assessed',
    icon: CheckCircle2,
    colorClass: 'bg-emerald-500/10 text-emerald-400 border-emerald-500/30',
  },
};

export default function AssessmentStatus({
  status,
  lastAssessedAt,
  className,
}: AssessmentStatusProps) {
  const config = STATUS_CONFIG[status];
  const Icon = config.icon;

  const formatDate = (date: string | null) => {
    if (!date) return null;
    return new Intl.DateTimeFormat('en-US', {
      month: 'short',
      day: 'numeric',
      year: 'numeric',
    }).format(new Date(date));
  };

  return (
    <div className={cn('flex items-center gap-2', className)}>
      <div
        className={cn(
          'inline-flex items-center gap-1.5 rounded-full border px-2.5 py-0.5 text-xs font-medium',
          config.colorClass
        )}
      >
        <Icon
          className={cn(
            'h-3 w-3',
            status === 'in_progress' && 'animate-spin'
          )}
        />
        {config.label}
      </div>
      {lastAssessedAt && (
        <span className="text-xs text-muted-foreground">
          Last assessed: {formatDate(lastAssessedAt)}
        </span>
      )}
    </div>
  );
}
