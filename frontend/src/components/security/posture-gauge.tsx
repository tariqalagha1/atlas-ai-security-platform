'use client';

import { cn } from '@/lib/utils';
import type { PostureScore } from '@/types/security';

interface PostureGaugeProps {
  posture: PostureScore | null;
  loading?: boolean;
  className?: string;
}

const GRADE_COLORS: Record<string, string> = {
  'A+': 'text-emerald-400',
  'A': 'text-emerald-400',
  'B': 'text-blue-400',
  'C': 'text-yellow-400',
  'D': 'text-orange-400',
  'F': 'text-red-400',
};

const GRADE_BG: Record<string, string> = {
  'A+': 'bg-emerald-500/10 border-emerald-500/30',
  'A': 'bg-emerald-500/10 border-emerald-500/30',
  'B': 'bg-blue-500/10 border-blue-500/30',
  'C': 'bg-yellow-500/10 border-yellow-500/30',
  'D': 'bg-orange-500/10 border-orange-500/30',
  'F': 'bg-red-500/10 border-red-500/30',
};

const TREND_LABELS: Record<string, string> = {
  improving: '↑ Improving',
  stable: '→ Stable',
  declining: '↓ Declining',
};

const TREND_COLORS: Record<string, string> = {
  improving: 'text-emerald-400',
  stable: 'text-blue-400',
  declining: 'text-red-400',
};

export default function PostureGauge({
  posture,
  loading,
  className,
}: PostureGaugeProps) {
  if (loading) {
    return (
      <div className={cn('rounded-lg border border-border bg-card p-6', className)}>
        <div className="animate-pulse space-y-4">
          <div className="h-4 w-24 rounded bg-muted" />
          <div className="h-20 w-20 mx-auto rounded-full bg-muted" />
          <div className="h-3 w-16 mx-auto rounded bg-muted" />
        </div>
      </div>
    );
  }

  if (!posture) {
    return (
      <div className={cn('rounded-lg border border-border bg-card p-6', className)}>
        <p className="text-sm text-muted-foreground text-center">
          No posture data available
        </p>
      </div>
    );
  }

  const { score, grade, trend } = posture;
  const gradeColor = GRADE_COLORS[grade] || 'text-muted-foreground';
  const gradeBg = GRADE_BG[grade] || 'bg-muted';
  const trendLabel = TREND_LABELS[trend] || trend;
  const trendColor = TREND_COLORS[trend] || 'text-muted-foreground';

  // Arc gauge: 0-100 scale, score determines filled arc
  const radius = 48;
  const circumference = 2 * Math.PI * radius;
  const fillPct = score / 100;
  const dashOffset = circumference * (1 - fillPct);

  return (
    <div className={cn('rounded-lg border border-border bg-card p-6', className)}>
      <h3 className="mb-4 text-sm font-semibold">Posture Score</h3>
      <div className="flex flex-col items-center">
        {/* Gauge */}
        <div className="relative mb-3">
          <svg width="120" height="80" viewBox="0 0 120 80">
            {/* Background arc */}
            <path
              d="M 16 68 A 48 48 0 0 1 104 68"
              fill="none"
              stroke="currentColor"
              strokeWidth="10"
              strokeLinecap="round"
              className="text-muted/30"
            />
            {/* Filled arc */}
            <path
              d="M 16 68 A 48 48 0 0 1 104 68"
              fill="none"
              stroke="currentColor"
              strokeWidth="10"
              strokeLinecap="round"
              strokeDasharray={circumference}
              strokeDashoffset={dashOffset}
              className={cn(gradeColor, 'transition-all duration-700')}
              style={{
                strokeDasharray: circumference,
                strokeDashoffset: dashOffset,
              }}
            />
          </svg>
          {/* Score label */}
          <div className="absolute inset-0 flex flex-col items-center justify-center">
            <span className={cn('text-2xl font-bold', gradeColor)}>
              {score}
            </span>
          </div>
        </div>

        {/* Grade badge */}
        <div
          className={cn(
            'mb-2 inline-flex items-center rounded-full border px-3 py-0.5 text-sm font-bold',
            gradeBg,
            gradeColor
          )}
        >
          Grade: {grade}
        </div>

        {/* Trend */}
        <span className={cn('text-xs font-medium', trendColor)}>
          {trendLabel}
        </span>
      </div>
    </div>
  );
}
