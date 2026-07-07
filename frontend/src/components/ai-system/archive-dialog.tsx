'use client';

import { useState } from 'react';
import { cn } from '@/lib/utils';
import { AlertTriangle, Loader2, X } from 'lucide-react';

interface ArchiveDialogProps {
  open: boolean;
  systemName: string;
  onConfirm: () => Promise<void> | void;
  onCancel: () => void;
}

export default function ArchiveDialog({
  open,
  systemName,
  onConfirm,
  onCancel,
}: ArchiveDialogProps) {
  const [confirming, setConfirming] = useState(false);

  if (!open) return null;

  const handleConfirm = async () => {
    setConfirming(true);
    try {
      await onConfirm();
    } finally {
      setConfirming(false);
    }
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center p-4">
      {/* Backdrop */}
      <div
        className="absolute inset-0 bg-black/60"
        onClick={confirming ? undefined : onCancel}
      />

      {/* Dialog */}
      <div
        className={cn(
          'relative w-full max-w-md rounded-lg border border-border bg-card p-6 shadow-xl',
          'animate-in fade-in zoom-in-95'
        )}
      >
        <button
          onClick={onCancel}
          disabled={confirming}
          className="absolute right-4 top-4 rounded-md p-1 text-muted-foreground hover:bg-accent hover:text-foreground disabled:opacity-50"
        >
          <X className="h-4 w-4" />
        </button>

        <div className="mb-4 flex h-12 w-12 items-center justify-center rounded-full bg-destructive/10">
          <AlertTriangle className="h-6 w-6 text-destructive" />
        </div>

        <h2 className="mb-2 text-lg font-semibold">Archive AI System</h2>
        <p className="mb-4 text-sm text-muted-foreground">
          Are you sure you want to archive{' '}
          <strong className="text-foreground">{systemName}</strong>? This will
          remove it from the active inventory and hide it from assessments.
          This action can be reversed later.
        </p>

        <div className="flex justify-end gap-3">
          <button
            onClick={onCancel}
            disabled={confirming}
            className="inline-flex h-9 items-center justify-center rounded-md border border-input px-4 text-sm font-medium transition-colors hover:bg-accent hover:text-accent-foreground disabled:opacity-50"
          >
            Cancel
          </button>
          <button
            onClick={handleConfirm}
            disabled={confirming}
            className="inline-flex h-9 items-center justify-center gap-2 rounded-md bg-destructive px-4 text-sm font-medium text-destructive-foreground transition-colors hover:bg-destructive/90 disabled:opacity-50"
          >
            {confirming && <Loader2 className="h-4 w-4 animate-spin" />}
            {confirming ? 'Archiving...' : 'Archive'}
          </button>
        </div>
      </div>
    </div>
  );
}
