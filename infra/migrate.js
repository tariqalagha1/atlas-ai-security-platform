#!/usr/bin/env node
/**
 * AISP Platform — Migration Runner
 * Applies migrations in numbered order from infra/migrations/
 * Usage: node infra/migrate.js [up|down|status]
 */
const { Pool } = require('pg');
const fs = require('fs');
const path = require('path');

const pool = new Pool({
  connectionString: process.env.DATABASE_URL || 'postgresql://aisp:aisp_secret@localhost:5432/aisp_platform',
});

async function ensureMigrationsTable() {
  await pool.query(`
    CREATE TABLE IF NOT EXISTS _migrations (
      id serial PRIMARY KEY,
      name text NOT NULL UNIQUE,
      applied_at timestamptz NOT NULL DEFAULT now()
    )
  `);
}

async function getAppliedMigrations() {
  const { rows } = await pool.query('SELECT name FROM _migrations ORDER BY id');
  return new Set(rows.map(r => r.name));
}

async function getMigrationFiles() {
  const dir = path.join(__dirname, 'migrations');
  return fs.readdirSync(dir)
    .filter(f => f.endsWith('.sql') && !f.includes('_rollback'))
    .sort();
}

async function applyMigration(name, sql) {
  const client = await pool.connect();
  try {
    await client.query('BEGIN');
    await client.query(sql);
    await client.query('INSERT INTO _migrations (name) VALUES ($1)', [name]);
    await client.query('COMMIT');
    console.log(`  ✓ Applied: ${name}`);
  } catch (err) {
    await client.query('ROLLBACK');
    throw err;
  } finally {
    client.release();
  }
}

async function rollbackMigration(name, sql) {
  const client = await pool.connect();
  try {
    await client.query('BEGIN');
    await client.query(sql);
    await client.query('DELETE FROM _migrations WHERE name = $1', [name]);
    await client.query('COMMIT');
    console.log(`  ↩ Rolled back: ${name}`);
  } catch (err) {
    await client.query('ROLLBACK');
    throw err;
  } finally {
    client.release();
  }
}

async function migrate(direction = 'up') {
  await ensureMigrationsTable();
  const applied = await getAppliedMigrations();
  const files = await getMigrationFiles();
  const dir = path.join(__dirname, 'migrations');

  console.log(`Migration direction: ${direction}`);
  console.log(`Found ${files.length} migration files, ${applied.size} already applied\n`);

  if (direction === 'up') {
    for (const file of files) {
      if (applied.has(file)) {
        console.log(`  - Skipped: ${file} (already applied)`);
        continue;
      }
      const sql = fs.readFileSync(path.join(dir, file), 'utf8');
      await applyMigration(file, sql);
    }
  } else if (direction === 'down') {
    const reversedFiles = [...files].reverse();
    for (const file of reversedFiles) {
      if (!applied.has(file)) {
        console.log(`  - Skipped: ${file} (not applied)`);
        continue;
      }
      const rollbackFile = file.replace('.sql', '_rollback.sql');
      const rollbackPath = path.join(dir, rollbackFile);
      if (!fs.existsSync(rollbackPath)) {
        console.log(`  ⚠ No rollback for: ${file}`);
        continue;
      }
      const sql = fs.readFileSync(rollbackPath, 'utf8');
      await rollbackMigration(file, sql);
    }
  } else if (direction === 'status') {
    for (const file of files) {
      const status = applied.has(file) ? 'APPLIED' : 'PENDING';
      console.log(`  [${status}] ${file}`);
    }
  }

  console.log('\nDone.');
  await pool.end();
}

const direction = process.argv[2] || 'up';
migrate(direction).catch(err => {
  console.error('Migration failed:', err.message);
  process.exit(1);
});
