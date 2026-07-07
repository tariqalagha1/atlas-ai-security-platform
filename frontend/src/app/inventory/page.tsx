'use client';

import { useState, useMemo, useCallback } from 'react';
import { useRouter } from 'next/navigation';
import { useAuth } from '@/contexts/auth-context';
import { redirect } from 'next/navigation';
import { AppShell } from '@/components/layout';
import { AssessmentStatus, AISystemForm, ArchiveDialog } from '@/components/ai-system';
import type { AISystemFormData } from '@/components/ai-system';
import { MOCK_AI_SYSTEMS } from '@/lib/mock-data';
import { cn } from '@/lib/utils';
import type { AISystem, AISystemType, AISystemStatus } from '@/types/ai-system';
import { AI_SYSTEM_TYPES } from '@/types/ai-system';
import {
  Search,
  Plus,
  Filter,
  X,
  Archive,
  Pencil,
  ExternalLink,
  PackageSearch,
} from 'lucide-react';

export default function InventoryPage() {
  const { user, loading } = useAuth();
  const router = useRouter();

  // State
  const [systems, setSystems] = useState<AISystem[]>(MOCK_AI_SYSTEMS);
  const [search, setSearch] = useState('');
  const [typeFilter, setTypeFilter] = useState<AISystemType | 'all'>('all');
  const [statusFilter, setStatusFilter] = useState<AISystemStatus | 'all'>('all');
  const [tagFilter, setTagFilter] = useState('');
  const [showFilters, setShowFilters] = useState(false);

  // Form state
  const [formOpen, setFormOpen] = useState(false);
  const [editingSystem, setEditingSystem] = useState<AISystem | null>(null);

  // Archive state
  const [archiveTarget, setArchiveTarget] = useState<AISystem | null>(null);

  // Collect all unique tags for filter suggestions
  const allTags = useMemo(() => {
    const tagSet = new Set<string>();
    systems.forEach((s) => s.tags.forEach((t) => tagSet.add(t)));
    return [...tagSet].sort();
  }, [systems]);

  // Filter systems
  const filteredSystems = useMemo(() => {
    return systems.filter((s) => {
      // Search
      if (search) {
        const q = search.toLowerCase();
        const matchesSearch =
          s.name.toLowerCase().includes(q) ||
          s.provider.toLowerCase().includes(q) ||
          s.description.toLowerCase().includes(q) ||
          s.tags.some((t) => t.toLowerCase().includes(q));
        if (!matchesSearch) return false;
      }
      // Type filter
      if (typeFilter !== 'all' && s.type !== typeFilter) return false;
      // Status filter
      if (statusFilter !== 'all' && s.status !== statusFilter) return false;
      // Tag filter
      if (tagFilter && !s.tags.includes(tagFilter)) return false;
      return true;
    });
  }, [systems, search, typeFilter, statusFilter, tagFilter]);

  const hasActiveFilters = typeFilter !== 'all' || statusFilter !== 'all' || tagFilter !== '';

  // Auth guard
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

  const clearFilters = () => {
    setTypeFilter('all');
    setStatusFilter('all');
    setTagFilter('');
    setSearch('');
  };

  // Handlers
  const handleCreate = () => {
    setEditingSystem(null);
    setFormOpen(true);
  };

  const handleEdit = (system: AISystem) => {
    setEditingSystem(system);
    setFormOpen(true);
  };

  const handleFormSave = async (data: AISystemFormData) => {
    if (editingSystem) {
      // Edit
      setSystems((prev) =>
        prev.map((s) =>
          s.id === editingSystem.id
            ? {
                ...s,
                ...data,
                updatedAt: new Date().toISOString(),
              }
            : s
        )
      );
    } else {
      // Create
      const newSystem: AISystem = {
        id: `sys-${String(systems.length + 1).padStart(3, '0')}`,
        ...data,
        status: 'active',
        orgId: user.orgId || 'org-001',
        assessmentStatus: 'not_assessed',
        lastAssessedAt: null,
        createdAt: new Date().toISOString(),
        updatedAt: new Date().toISOString(),
      };
      setSystems((prev) => [...prev, newSystem]);
    }
    setFormOpen(false);
    setEditingSystem(null);
  };

  const handleArchive = async () => {
    if (!archiveTarget) return;
    setSystems((prev) =>
      prev.map((s) =>
        s.id === archiveTarget.id ? { ...s, status: 'archived' as const } : s
      )
    );
    setArchiveTarget(null);
  };

  const handleRowClick = (system: AISystem) => {
    router.push(`/orgs/${system.orgId}/targets/${system.id}`);
  };

  return (
    <AppShell>
      <div className="p-6">
        {/* Page header */}
        <div className="mb-6 flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
          <div>
            <h1 className="text-2xl font-bold">AI System Inventory</h1>
            <p className="mt-1 text-sm text-muted-foreground">
              {filteredSystems.length} of {systems.length} systems
              {hasActiveFilters && ' (filtered)'}
            </p>
          </div>
          <button
            onClick={handleCreate}
            className="inline-flex h-9 items-center justify-center gap-2 rounded-md bg-primary px-4 text-sm font-medium text-primary-foreground transition-colors hover:bg-primary/90"
          >
            <Plus className="h-4 w-4" />
            Add AI System
          </button>
        </div>

        {/* Search + Filters */}
        <div className="mb-6 space-y-3">
          <div className="flex items-center gap-3">
            {/* Search */}
            <div className="relative flex-1 max-w-md">
              <Search className="absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-muted-foreground" />
              <input
                type="text"
                placeholder="Search by name, provider, description, or tag..."
                value={search}
                onChange={(e) => setSearch(e.target.value)}
                className="flex h-10 w-full rounded-md border border-input bg-background pl-9 pr-4 text-sm placeholder:text-muted-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
              />
              {search && (
                <button
                  onClick={() => setSearch('')}
                  className="absolute right-3 top-1/2 -translate-y-1/2 text-muted-foreground hover:text-foreground"
                >
                  <X className="h-4 w-4" />
                </button>
              )}
            </div>

            {/* Filter toggle */}
            <button
              onClick={() => setShowFilters((v) => !v)}
              className={cn(
                'inline-flex h-10 items-center gap-2 rounded-md border px-3 text-sm font-medium transition-colors',
                hasActiveFilters
                  ? 'border-primary bg-primary/10 text-primary'
                  : 'border-input hover:bg-accent hover:text-accent-foreground'
              )}
            >
              <Filter className="h-4 w-4" />
              Filters
              {hasActiveFilters && (
                <span className="flex h-5 w-5 items-center justify-center rounded-full bg-primary text-[10px] font-bold text-primary-foreground">
                  {(typeFilter !== 'all' ? 1 : 0) +
                    (statusFilter !== 'all' ? 1 : 0) +
                    (tagFilter !== '' ? 1 : 0)}
                </span>
              )}
            </button>

            {hasActiveFilters && (
              <button
                onClick={clearFilters}
                className="text-sm text-muted-foreground hover:text-foreground"
              >
                Clear all
              </button>
            )}
          </div>

          {/* Expanded filter row */}
          {showFilters && (
            <div className="flex flex-wrap items-center gap-3 rounded-lg border border-border bg-card/50 p-3">
              {/* Type filter */}
              <select
                value={typeFilter}
                onChange={(e) =>
                  setTypeFilter(e.target.value as AISystemType | 'all')
                }
                className="h-9 rounded-md border border-input bg-background px-3 text-sm focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
              >
                <option value="all">All Types</option>
                {AI_SYSTEM_TYPES.map((t) => (
                  <option key={t.value} value={t.value}>
                    {t.label}
                  </option>
                ))}
              </select>

              {/* Status filter */}
              <select
                value={statusFilter}
                onChange={(e) =>
                  setStatusFilter(e.target.value as AISystemStatus | 'all')
                }
                className="h-9 rounded-md border border-input bg-background px-3 text-sm focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
              >
                <option value="all">All Statuses</option>
                <option value="active">Active</option>
                <option value="inactive">Inactive</option>
                <option value="archived">Archived</option>
              </select>

              {/* Tag filter */}
              <select
                value={tagFilter}
                onChange={(e) => setTagFilter(e.target.value)}
                className="h-9 rounded-md border border-input bg-background px-3 text-sm focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
              >
                <option value="">All Tags</option>
                {allTags.map((tag) => (
                  <option key={tag} value={tag}>
                    {tag}
                  </option>
                ))}
              </select>
            </div>
          )}
        </div>

        {/* Table */}
        <div className="overflow-hidden rounded-lg border border-border">
          {/* Desktop table */}
          <div className="hidden md:block overflow-x-auto">
            <table className="w-full">
              <thead>
                <tr className="border-b border-border bg-muted/50">
                  <th className="px-4 py-3 text-left text-xs font-medium text-muted-foreground uppercase tracking-wider">
                    Name
                  </th>
                  <th className="px-4 py-3 text-left text-xs font-medium text-muted-foreground uppercase tracking-wider">
                    Type
                  </th>
                  <th className="px-4 py-3 text-left text-xs font-medium text-muted-foreground uppercase tracking-wider">
                    Status
                  </th>
                  <th className="px-4 py-3 text-left text-xs font-medium text-muted-foreground uppercase tracking-wider">
                    Assessment
                  </th>
                  <th className="px-4 py-3 text-left text-xs font-medium text-muted-foreground uppercase tracking-wider">
                    Last Assessed
                  </th>
                  <th className="px-4 py-3 text-right text-xs font-medium text-muted-foreground uppercase tracking-wider">
                    Actions
                  </th>
                </tr>
              </thead>
              <tbody className="divide-y divide-border">
                {filteredSystems.length === 0 ? (
                  <tr>
                    <td colSpan={6} className="px-4 py-12 text-center">
                      <div className="flex flex-col items-center gap-2">
                        <PackageSearch className="h-8 w-8 text-muted-foreground/50" />
                        <p className="text-sm text-muted-foreground">
                          No AI systems found.
                        </p>
                        {hasActiveFilters && (
                          <button
                            onClick={clearFilters}
                            className="text-sm text-primary hover:underline"
                          >
                            Clear filters
                          </button>
                        )}
                      </div>
                    </td>
                  </tr>
                ) : (
                  filteredSystems.map((system) => (
                    <tr
                      key={system.id}
                      className="cursor-pointer transition-colors hover:bg-muted/50"
                      onClick={() => handleRowClick(system)}
                    >
                      {/* Name */}
                      <td className="px-4 py-3">
                        <div className="flex flex-col">
                          <span className="text-sm font-medium">
                            {system.name}
                          </span>
                          <span className="text-xs text-muted-foreground">
                            {system.provider}
                          </span>
                        </div>
                      </td>

                      {/* Type */}
                      <td className="px-4 py-3">
                        <span className="inline-flex items-center rounded-full bg-secondary px-2 py-0.5 text-xs font-medium text-secondary-foreground">
                          {system.type.toUpperCase()}
                        </span>
                      </td>

                      {/* Status */}
                      <td className="px-4 py-3">
                        <span
                          className={cn(
                            'inline-flex items-center rounded-full px-2 py-0.5 text-xs font-medium',
                            system.status === 'active' &&
                              'bg-emerald-500/10 text-emerald-400',
                            system.status === 'inactive' &&
                              'bg-yellow-500/10 text-yellow-400',
                            system.status === 'archived' &&
                              'bg-muted text-muted-foreground'
                          )}
                        >
                          {system.status}
                        </span>
                      </td>

                      {/* Assessment */}
                      <td className="px-4 py-3">
                        <AssessmentStatus
                          status={system.assessmentStatus}
                          lastAssessedAt={null}
                        />
                      </td>

                      {/* Last Assessed */}
                      <td className="px-4 py-3 text-sm text-muted-foreground">
                        {system.lastAssessedAt
                          ? new Intl.DateTimeFormat('en-US', {
                              month: 'short',
                              day: 'numeric',
                              year: 'numeric',
                            }).format(new Date(system.lastAssessedAt))
                          : '—'}
                      </td>

                      {/* Actions */}
                      <td className="px-4 py-3">
                        <div
                          className="flex items-center justify-end gap-1"
                          onClick={(e) => e.stopPropagation()}
                        >
                          <button
                            onClick={() => handleEdit(system)}
                            className="rounded-md p-1.5 text-muted-foreground hover:bg-accent hover:text-foreground"
                            title="Edit"
                          >
                            <Pencil className="h-4 w-4" />
                          </button>
                          {system.status !== 'archived' && (
                            <button
                              onClick={() => setArchiveTarget(system)}
                              className="rounded-md p-1.5 text-muted-foreground hover:bg-accent hover:text-foreground"
                              title="Archive"
                            >
                              <Archive className="h-4 w-4" />
                            </button>
                          )}
                          <button
                            onClick={() => handleRowClick(system)}
                            className="rounded-md p-1.5 text-muted-foreground hover:bg-accent hover:text-foreground"
                            title="View details"
                          >
                            <ExternalLink className="h-4 w-4" />
                          </button>
                        </div>
                      </td>
                    </tr>
                  ))
                )}
              </tbody>
            </table>
          </div>

          {/* Mobile cards */}
          <div className="md:hidden divide-y divide-border">
            {filteredSystems.length === 0 ? (
              <div className="px-4 py-12 text-center">
                <div className="flex flex-col items-center gap-2">
                  <PackageSearch className="h-8 w-8 text-muted-foreground/50" />
                  <p className="text-sm text-muted-foreground">
                    No AI systems found.
                  </p>
                  {hasActiveFilters && (
                    <button
                      onClick={clearFilters}
                      className="text-sm text-primary hover:underline"
                    >
                      Clear filters
                    </button>
                  )}
                </div>
              </div>
            ) : (
              filteredSystems.map((system) => (
                <div
                  key={system.id}
                  className="cursor-pointer p-4 transition-colors hover:bg-muted/50"
                  onClick={() => handleRowClick(system)}
                >
                  <div className="flex items-start justify-between">
                    <div className="flex-1 min-w-0">
                      <p className="text-sm font-medium truncate">
                        {system.name}
                      </p>
                      <p className="text-xs text-muted-foreground">
                        {system.provider}
                      </p>
                    </div>
                    <span
                      className={cn(
                        'ml-2 inline-flex shrink-0 items-center rounded-full px-2 py-0.5 text-xs font-medium',
                        system.status === 'active' &&
                          'bg-emerald-500/10 text-emerald-400',
                        system.status === 'inactive' &&
                          'bg-yellow-500/10 text-yellow-400',
                        system.status === 'archived' &&
                          'bg-muted text-muted-foreground'
                      )}
                    >
                      {system.status}
                    </span>
                  </div>
                  <div className="mt-2 flex flex-wrap items-center gap-2">
                    <span className="inline-flex items-center rounded-full bg-secondary px-2 py-0.5 text-xs text-secondary-foreground">
                      {system.type.toUpperCase()}
                    </span>
                    <AssessmentStatus
                      status={system.assessmentStatus}
                      lastAssessedAt={null}
                    />
                    {system.tags.slice(0, 3).map((tag) => (
                      <span
                        key={tag}
                        className="inline-flex items-center rounded-full bg-muted px-2 py-0.5 text-xs text-muted-foreground"
                      >
                        {tag}
                      </span>
                    ))}
                  </div>
                  <div className="mt-2 flex items-center gap-2">
                    <button
                      onClick={(e) => {
                        e.stopPropagation();
                        handleEdit(system);
                      }}
                      className="rounded-md p-1 text-muted-foreground hover:bg-accent hover:text-foreground"
                      title="Edit"
                    >
                      <Pencil className="h-3.5 w-3.5" />
                    </button>
                    {system.status !== 'archived' && (
                      <button
                        onClick={(e) => {
                          e.stopPropagation();
                          setArchiveTarget(system);
                        }}
                        className="rounded-md p-1 text-muted-foreground hover:bg-accent hover:text-foreground"
                        title="Archive"
                      >
                        <Archive className="h-3.5 w-3.5" />
                      </button>
                    )}
                  </div>
                </div>
              ))
            )}
          </div>
        </div>

        {/* Modals */}
        <AISystemForm
          open={formOpen}
          system={editingSystem}
          onSave={handleFormSave}
          onCancel={() => {
            setFormOpen(false);
            setEditingSystem(null);
          }}
        />

        <ArchiveDialog
          open={!!archiveTarget}
          systemName={archiveTarget?.name || ''}
          onConfirm={handleArchive}
          onCancel={() => setArchiveTarget(null)}
        />
      </div>
    </AppShell>
  );
}
