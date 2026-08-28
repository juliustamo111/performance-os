export type StravaTokenRecord = {
  access_token: string;
  refresh_token: string;
  expires_at: number;
  token_type: string;
  updated_at: string;
};

export async function upsertStravaTokens(tokens: {
  access_token: string;
  refresh_token: string;
  expires_at: number;
  token_type?: string;
}): Promise<StravaTokenRecord> {
  const { getStravaTokenRecord, upsertStravaTokenRecord } = await import("@/lib/db");
  await upsertStravaTokenRecord(tokens);
  const latest = await getStravaTokenRecord();
  return {
    access_token: latest?.access_token ?? tokens.access_token,
    refresh_token: latest?.refresh_token ?? tokens.refresh_token,
    expires_at: Number(latest?.expires_at ?? tokens.expires_at),
    token_type: latest?.token_type ?? tokens.token_type ?? "Bearer",
    updated_at: latest?.updated_at ? new Date(latest.updated_at).toISOString() : new Date().toISOString(),
  };
}

export async function getStravaTokens(): Promise<StravaTokenRecord | null> {
  const { getStravaTokenRecord } = await import("@/lib/db");
  const record = await getStravaTokenRecord();

  if (!record) {
    return null;
  }

  return {
    access_token: record.access_token,
    refresh_token: record.refresh_token,
    expires_at: Number(record.expires_at),
    token_type: record.token_type ?? "Bearer",
    updated_at: new Date(record.updated_at).toISOString(),
  };
}

export async function clearStravaTokens(): Promise<void> {
  const { getSql } = await import("@/lib/db");
  const db = getSql();
  await db`DELETE FROM strava_tokens`;
}
