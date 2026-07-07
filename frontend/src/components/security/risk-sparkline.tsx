'use client';

import { cn } from '@/lib/utils';
import type { PostureTrend } from '@/types/security';

interface RiskSparklineProps {
  trend: PostureTrend[];
  loading?: boolean;
  className?: string;
}

export default function RiskSparkline({
  trend,
  loading,
  className,
}: RiskSparklineProps) {
  if (loading) {
    return (
      <div className={cn('rounded-lg border border-border bg-card p-6', className)}>
        <div className="animate-pulse space-y-4">
          <div className="h-4 w-24 rounded bg-muted" />
          <div className="h-16 rounded bg-muted" />
        </div>
      </div>
    );
  }

  if (!trend || trend.length === 0) {
    return (
      <div className={cn('rounded-lg border border-border bg-card p-6', className)}>
        <p className="text-sm text-muted-foreground">No trend data available</p>
      </div>
    );
  }

  const scores = trend.map((t) => t.score);
  const min = Math.min(...scores);
  const max = Math.max(...scores);
  const range = max - min || 1;
  const current = scores[scores.length - 1];
  const previous = scores[0];
  const delta = current - previous;

  // Sparkline points
  const width = 200;
  const height = 40;
  const padding = 2;
  const plotWidth = width - padding * 2;
  const plotHeight = height - padding * 2;

  const points = scores
    .map((s, i) => {
      const x = padding + (i / (scores.length - 1)) * plotWidth;
      const y = padding + plotHeight - ((s - min) / range) * plotHeight;
      return `${x},${y}`;
    })
    .join(' ');

  return (
    <div className={cn('rounded-lg border border-border bg-card p-6', className)}>
      <div className="mb-3 flex items-center justify-between">
        <h3 className="text-sm font-semibold">Risk Trend</h3>
        <span
          className={cn(
            'text-xs font-medium',
            delta > 0
              ? 'text-emerald-400'
              : delta < 0
                ? 'text-red-400'
                : 'text-muted-foreground'
          )}
        >
          {delta > 0 ? '↑' : delta < 0 ? '↓' : '→'}{' '}
          {Math.abs(delta)} pts (30d)
        </span>
      </div>

      {/* Sparkline */}
      <svg width="100%" height={height} viewBox={`0 0 ${width} ${height}`}>
        {/* Fill area */}
        <polygon
          points={`${padding},${height - padding} ${points} ${width - padding},${height - padding}`}
          fill="currentColor"
          className="text-primary/10"
        />
        {/* Line */}
        <polyline
          points={points}
          fill="none"
          stroke="currentColor"
          strokeWidth="2"
          strokeLinecap="round"
          strokeLinejoin="round"
          className="text-primary"
        />
      </svg>

      {/* Min/Max labels */}
      <div className="mt-1 flex justify-between text-[10px] text-muted-foreground">
        <span>{min}</span>
        <span className={cn('font-medium', delta > 0 ? 'text-emerald-400' : 'text-red-400')}>
          Current: {current}
        </span>
        <span>{max}</span>
      </div>
    </div>
  );
}
