'use client';

import { useState, useEffect, useCallback } from 'react';
import type { AISystem, AISystemFormData, AISystemType } from '@/types/ai-system';
import {
  AI_SYSTEM_TYPES,
  AI_SYSTEM_CAPABILITIES,
} from '@/types/ai-system';
import { cn } from '@/lib/utils';
import { X, Loader2, Plus } from 'lucide-react';

interface AISystemFormProps {
  open: boolean;
  system?: AISystem | null; // null = create, AISystem = edit
  onSave: (data: AISystemFormData) => Promise<void> | void;
  onCancel: () => void;
}

const EMPTY_FORM: AISystemFormData = {
  name: '',
  type: 'llm',
  provider: '',
  endpoint: '',
  capabilities: [],
  description: '',
  tags: [],
};

function validate(data: AISystemFormData): Record<string, string> {
  const errors: Record<string, string> = {};
  if (!data.name.trim()) errors.name = 'Name is required';
  if (!data.provider.trim()) errors.provider = 'Provider is required';
  if (!data.endpoint.trim()) {
    errors.endpoint = 'Endpoint is required';
  } else if (!data.endpoint.startsWith('https://')) {
    errors.endpoint = 'Must be a valid HTTPS URL';
  }
  if (data.capabilities.length === 0)
    errors.capabilities = 'Select at least one capability';
  return errors;
}

export default function AISystemForm({
  open,
  system,
  onSave,
  onCancel,
}: AISystemFormProps) {
  const [form, setForm] = useState<AISystemFormData>(EMPTY_FORM);
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [saving, setSaving] = useState(false);
  const [tagInput, setTagInput] = useState('');

  const isEdit = !!system;

  // Populate form when editing
  useEffect(() => {
    if (system) {
      setForm({
        name: system.name,
        type: system.type,
        provider: system.provider,
        endpoint: system.endpoint,
        capabilities: [...system.capabilities],
        description: system.description,
        tags: [...system.tags],
      });
    } else {
      setForm(EMPTY_FORM);
    }
    setErrors({});
    setTagInput('');
  }, [system, open]);

  const updateField = <K extends keyof AISystemFormData>(
    key: K,
    value: AISystemFormData[K]
  ) => {
    setForm((prev) => ({ ...prev, [key]: value }));
    setErrors((prev) => {
      const next = { ...prev };
      delete next[key];
      return next;
    });
  };

  const toggleCapability = (cap: string) => {
    setForm((prev) => ({
      ...prev,
      capabilities: prev.capabilities.includes(cap)
        ? prev.capabilities.filter((c) => c !== cap)
        : [...prev.capabilities, cap],
    }));
    setErrors((prev) => {
      const next = { ...prev };
      delete next.capabilities;
      return next;
    });
  };

  const addTag = useCallback(() => {
    const tag = tagInput.trim().toLowerCase().replace(/\s+/g, '-');
    if (tag && !form.tags.includes(tag)) {
      setForm((prev) => ({ ...prev, tags: [...prev.tags, tag] }));
    }
    setTagInput('');
  }, [tagInput, form.tags]);

  const removeTag = (tag: string) => {
    setForm((prev) => ({
      ...prev,
      tags: prev.tags.filter((t) => t !== tag),
    }));
  };

  const handleTagKeyDown = (e: React.KeyboardEvent) => {
    if (e.key === 'Enter' || e.key === ',') {
      e.preventDefault();
      addTag();
    }
    if (e.key === 'Backspace' && !tagInput && form.tags.length > 0) {
      removeTag(form.tags[form.tags.length - 1]);
    }
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    const validationErrors = validate(form);
    if (Object.keys(validationErrors).length > 0) {
      setErrors(validationErrors);
      return;
    }
    setSaving(true);
    try {
      await onSave(form);
    } finally {
      setSaving(false);
    }
  };

  if (!open) return null;

  return (
    <div className="fixed inset-0 z-50 flex items-start justify-center overflow-y-auto p-4 pt-[10vh]">
      {/* Backdrop */}
      <div
        className="absolute inset-0 bg-black/60"
        onClick={saving ? undefined : onCancel}
      />

      {/* Form modal */}
      <div className="relative w-full max-w-xl rounded-lg border border-border bg-card shadow-xl">
        {/* Header */}
        <div className="flex items-center justify-between border-b border-border px-6 py-4">
          <h2 className="text-lg font-semibold">
            {isEdit ? 'Edit AI System' : 'Create AI System'}
          </h2>
          <button
            onClick={onCancel}
            disabled={saving}
            className="rounded-md p-1 text-muted-foreground hover:bg-accent hover:text-foreground disabled:opacity-50"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        {/* Body */}
        <form onSubmit={handleSubmit} className="space-y-4 px-6 py-4">
          {/* Name */}
          <div className="space-y-1.5">
            <label
              htmlFor="ai-name"
              className="text-sm font-medium"
            >
              Name <span className="text-destructive">*</span>
            </label>
            <input
              id="ai-name"
              type="text"
              placeholder="e.g., Customer Support Agent"
              value={form.name}
              onChange={(e) => updateField('name', e.target.value)}
              className={cn(
                'flex h-10 w-full rounded-md border bg-background px-3 py-2 text-sm placeholder:text-muted-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring disabled:cursor-not-allowed disabled:opacity-50',
                errors.name ? 'border-destructive' : 'border-input'
              )}
            />
            {errors.name && (
              <p className="text-xs text-destructive">{errors.name}</p>
            )}
          </div>

          {/* Type + Provider row */}
          <div className="grid grid-cols-2 gap-4">
            <div className="space-y-1.5">
              <label
                htmlFor="ai-type"
                className="text-sm font-medium"
              >
                Type <span className="text-destructive">*</span>
              </label>
              <select
                id="ai-type"
                value={form.type}
                onChange={(e) =>
                  updateField('type', e.target.value as AISystemType)
                }
                className="flex h-10 w-full rounded-md border border-input bg-background px-3 py-2 text-sm focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
              >
                {AI_SYSTEM_TYPES.map((t) => (
                  <option key={t.value} value={t.value}>
                    {t.label}
                  </option>
                ))}
              </select>
            </div>
            <div className="space-y-1.5">
              <label
                htmlFor="ai-provider"
                className="text-sm font-medium"
              >
                Provider <span className="text-destructive">*</span>
              </label>
              <input
                id="ai-provider"
                type="text"
                placeholder="e.g., OpenAI, Anthropic"
                value={form.provider}
                onChange={(e) => updateField('provider', e.target.value)}
                className={cn(
                  'flex h-10 w-full rounded-md border bg-background px-3 py-2 text-sm placeholder:text-muted-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring',
                  errors.provider ? 'border-destructive' : 'border-input'
                )}
              />
              {errors.provider && (
                <p className="text-xs text-destructive">{errors.provider}</p>
              )}
            </div>
          </div>

          {/* Endpoint */}
          <div className="space-y-1.5">
            <label
              htmlFor="ai-endpoint"
              className="text-sm font-medium"
            >
              Endpoint URL <span className="text-destructive">*</span>
            </label>
            <input
              id="ai-endpoint"
              type="url"
              placeholder="https://api.example.com/v1"
              value={form.endpoint}
              onChange={(e) => updateField('endpoint', e.target.value)}
              className={cn(
                'flex h-10 w-full rounded-md border bg-background px-3 py-2 text-sm placeholder:text-muted-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring',
                errors.endpoint ? 'border-destructive' : 'border-input'
              )}
            />
            {errors.endpoint && (
              <p className="text-xs text-destructive">{errors.endpoint}</p>
            )}
          </div>

          {/* Description */}
          <div className="space-y-1.5">
            <label
              htmlFor="ai-description"
              className="text-sm font-medium"
            >
              Description
            </label>
            <textarea
              id="ai-description"
              rows={3}
              placeholder="Brief description of the AI system..."
              value={form.description}
              onChange={(e) => updateField('description', e.target.value)}
              className="flex w-full rounded-md border border-input bg-background px-3 py-2 text-sm placeholder:text-muted-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring resize-none"
            />
          </div>

          {/* Capabilities */}
          <div className="space-y-1.5">
            <label className="text-sm font-medium">
              Capabilities <span className="text-destructive">*</span>
            </label>
            <div className="flex flex-wrap gap-2">
              {AI_SYSTEM_CAPABILITIES.map((cap) => {
                const selected = form.capabilities.includes(cap);
                return (
                  <button
                    key={cap}
                    type="button"
                    onClick={() => toggleCapability(cap)}
                    className={cn(
                      'inline-flex items-center rounded-full border px-2.5 py-0.5 text-xs font-medium transition-colors',
                      selected
                        ? 'border-primary bg-primary/10 text-primary'
                        : 'border-muted-foreground/30 text-muted-foreground hover:border-primary/50 hover:text-foreground'
                    )}
                  >
                    {cap}
                  </button>
                );
              })}
            </div>
            {errors.capabilities && (
              <p className="text-xs text-destructive">
                {errors.capabilities}
              </p>
            )}
          </div>

          {/* Tags */}
          <div className="space-y-1.5">
            <label className="text-sm font-medium">Tags</label>
            <div
              className={cn(
                'flex min-h-10 flex-wrap items-center gap-1.5 rounded-md border border-input bg-background px-3 py-1.5',
                'focus-within:ring-2 focus-within:ring-ring'
              )}
            >
              {form.tags.map((tag) => (
                <span
                  key={tag}
                  className="inline-flex items-center gap-1 rounded-md bg-secondary px-2 py-0.5 text-xs text-secondary-foreground"
                >
                  {tag}
                  <button
                    type="button"
                    onClick={() => removeTag(tag)}
                    className="rounded-sm text-muted-foreground hover:text-foreground"
                  >
                    <X className="h-3 w-3" />
                  </button>
                </span>
              ))}
              <input
                type="text"
                placeholder={form.tags.length === 0 ? 'Type tag and press Enter...' : ''}
                value={tagInput}
                onChange={(e) => setTagInput(e.target.value)}
                onKeyDown={handleTagKeyDown}
                onBlur={addTag}
                className="min-w-[120px] flex-1 bg-transparent py-1 text-sm outline-none placeholder:text-muted-foreground"
              />
            </div>
          </div>

          {/* Footer */}
          <div className="flex justify-end gap-3 border-t border-border pt-4">
            <button
              type="button"
              onClick={onCancel}
              disabled={saving}
              className="inline-flex h-9 items-center justify-center rounded-md border border-input px-4 text-sm font-medium transition-colors hover:bg-accent hover:text-accent-foreground disabled:opacity-50"
            >
              Cancel
            </button>
            <button
              type="submit"
              disabled={saving}
              className="inline-flex h-9 items-center justify-center gap-2 rounded-md bg-primary px-4 text-sm font-medium text-primary-foreground transition-colors hover:bg-primary/90 disabled:opacity-50"
            >
              {saving && <Loader2 className="h-4 w-4 animate-spin" />}
              {saving
                ? 'Saving...'
                : isEdit
                  ? 'Save Changes'
                  : 'Create System'}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}

export type { AISystemFormData };
