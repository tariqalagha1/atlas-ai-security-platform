-- MIGRATION: 009_evidence_refs
CREATE TABLE evidence_refs (
    id              uuid PRIMARY KEY DEFAULT uuid_v7(),
    finding_id      uuid NOT NULL REFERENCES findings(id) ON DELETE CASCADE,
    type            text NOT NULL CHECK (type IN ('screenshot','log','packet_capture','code_snippet','file','url','note','raw_output')),
    storage_path    text NOT NULL,
    mime_type       text,
    size_bytes      bigint,
    hash_sha256     text,
    config          jsonb NOT NULL DEFAULT '{}'::jsonb,
    created_at      timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX idx_evidence_refs_finding ON evidence_refs(finding_id);

ALTER TABLE evidence_refs ENABLE ROW LEVEL SECURITY;
CREATE POLICY evidence_refs_isolation ON evidence_refs
    FOR ALL USING (finding_id IN (
        SELECT id FROM findings
        WHERE tenant_id = current_setting('app.current_tenant_id', true)::uuid
    ));
