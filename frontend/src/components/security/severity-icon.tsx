'use client';

import { cn } from '@/lib/utils';
import {
  AlertTriangle,
  AlertOctagon,
  AlertCircle,
  Info,
} from 'lucide-react';

interface SeverityIconProps {
  severity: string;
  className?: string;
}

const SEVERITY_CONFIG: Record<
  string,
  { icon: React.ComponentType<{ className?: string }>; colorClass: string }
> = {
  CRITICAL: {
    icon: AlertOctagon,
    colorClass: 'text-red-400',
  },
  HIGH: {
    icon: AlertTriangle,
    colorClass: 'text-orange-400',
  },
  MEDIUM: {
    icon: AlertCircle,
    colorClass: 'text-yellow-400',
  },
  LOW: {
    icon: Info,
    colorClass: 'text-blue-400',
  },
};

export function SeverityIcon({ severity, className }: SeverityIconProps) {
  const config = SEVERITY_CONFIG[severity?.toUpperCase()] || SEVERITY_CONFIG.LOW;
  const Icon = config.icon;
  return <Icon className={cn('h-4 w-4 shrink-0', config.colorClass, className)} />;
}
