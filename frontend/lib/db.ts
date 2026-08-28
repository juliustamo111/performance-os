import postgres from "postgres";

const connectionString = process.env.DATABASE_URL;

export const sql = connectionString
  ? postgres(connectionString, {
      ssl: process.env.NODE_ENV === "production" ? "require" : false,
      max: 10,
      idle_timeout: 20,
      connect_timeout: 20,
    })
  : null;

export function getSql() {
  if (!sql) {
    throw new Error("DATABASE_URL is not set. Add your Supabase or Postgres connection string before running Strava webhook/database features.");
  }

  return sql;
}

export async function ensureDatabaseReady() {
  const db = getSql();
  await initializeDatabase();
  return db;
}

export async function initializeDatabase() {
  const db = getSql();
  await db`
    CREATE TABLE IF NOT EXISTS strava_tokens (
      id INTEGER PRIMARY KEY CHECK (id = 1),
      access_token TEXT NOT NULL,
      refresh_token TEXT NOT NULL,
      expires_at BIGINT NOT NULL,
      token_type TEXT NOT NULL DEFAULT 'Bearer',
      updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
    );
  `;

  await db`
    CREATE TABLE IF NOT EXISTS athlete_sessions (
      id SERIAL PRIMARY KEY,
      athlete_id TEXT NOT NULL,
      source TEXT NOT NULL DEFAULT 'strava',
      external_activity_id TEXT NOT NULL,
      workout_title TEXT,
      created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
      payload JSONB NOT NULL DEFAULT '{}'::jsonb,
      UNIQUE (athlete_id, external_activity_id)
    );
  `;
}

export async function getStravaTokenRecord() {
  const db = getSql();
  const rows = await db`SELECT access_token, refresh_token, expires_at, token_type, updated_at FROM strava_tokens ORDER BY id DESC LIMIT 1`;
  return rows[0] ?? null;
}

export async function upsertStravaTokenRecord(data: {
  access_token: string;
  refresh_token: string;
  expires_at: number;
  token_type?: string;
}) {
  const db = getSql();
  await db`
    INSERT INTO strava_tokens (id, access_token, refresh_token, expires_at, token_type, updated_at)
    VALUES (1, ${data.access_token}, ${data.refresh_token}, ${data.expires_at}, ${data.token_type ?? "Bearer"}, NOW())
    ON CONFLICT (id) DO UPDATE SET
      access_token = EXCLUDED.access_token,
      refresh_token = EXCLUDED.refresh_token,
      expires_at = EXCLUDED.expires_at,
      token_type = EXCLUDED.token_type,
      updated_at = NOW()
  `;
}

export async function saveStravaSessionSummary(data: {
  athlete_id: string;
  external_activity_id: string;
  workout_title: string | null;
  payload: Record<string, any>;
}) {
  const db = getSql();
  await db`
    INSERT INTO athlete_sessions (athlete_id, source, external_activity_id, workout_title, payload)
    VALUES (${data.athlete_id}, 'strava', ${data.external_activity_id}, ${data.workout_title}, ${JSON.stringify(data.payload)})
    ON CONFLICT (athlete_id, external_activity_id)
    DO UPDATE SET
      workout_title = EXCLUDED.workout_title,
      payload = EXCLUDED.payload,
      created_at = NOW()
  `;
}
