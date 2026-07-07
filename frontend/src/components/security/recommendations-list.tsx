'use client';

import { SeverityIcon } from './severity-icon';
import type { Recommendation } from '@/types/security';
import { cn } from '@/lib/utils';

interface RecommendationsListProps {
  recommendations: Recommendation[];
  loading?: boolean;
  className?: string;
}

export default function RecommendationsList({
  recommendations,
  loading,
  className,
}: RecommendationsListProps) {
  if (loading) {
    return (
      <div className={cn('rounded-lg border border-border bg-card p-6', className)}>
        <div className="animate-pulse space-y-4">
          <div className="h-4 w-32 rounded bg-muted" />
          {[1, 2, 3].map((i) => (
            <div key={i} className="h-12 rounded bg-muted" />
          ))}
        </div>
      </div>
    );
  }

  return (
    <div className={cn('rounded-lg border border-border bg-card', className)}>
      <div className="border-b border-border px-6 py-4">
        <h3 className="text-sm font-semibold">
          Top Recommendations
          {recommendations.length > 0 && (
            <span className="ml-2 text-xs font-normal text-muted-foreground">
              ({recommendations.length})
            </span>
          )}
        </h3>
      </div>
      <div className="divide-y divide-border max-h-80 overflow-y-auto">
        {recommendations.length === 0 ? (
          <div className="px-6 py-8 text-center text-sm text-muted-foreground">
            No open recommendations
          </div>
        ) : (
          recommendations.map((rec) => (
            <div key={rec.id} className="px-6 py-3">
              <div className="flex items-start gap-3">
                <SeverityIcon severity={rec.severity} className="mt-0.5" />
                <div className="flex-1 min-w-0">
                  <p className="text-sm font-medium truncate">{rec.title}</p>
                  <p className="mt-0.5 text-xs text-muted-foreground line-clamp-2">
                    {rec.description}
                  </p>
                  <div className="mt-1 flex items-center gap-2">
                    <span className="text-[10px] text-muted-foreground">
                      {rec.target_name}
                    </span>
                    <span
                      className={cn(
                        'inline-flex items-center rounded-full px-1.5 py-0 text-[10px] font-medium',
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
              </div>
            </div>
          ))
        )}
      </div>
    </div>
  );
}
