import { getStravaTokens, upsertStravaTokens } from "@/lib/strava-db";
import { getStravaRedirectUri } from "@/lib/app-config";

const STRAVA_TOKEN_URL = "https://www.strava.com/oauth/token";
const STRAVA_API_BASE = "https://www.strava.com/api/v3";

export type StravaActivitySummary = {
  id: number;
  name: string;
  start_date: string;
  distance: number | null;
  moving_time: number | null;
  elapsed_time: number | null;
  average_heartrate: number | null;
  max_heartrate: number | null;
  average_speed: number | null;
  max_speed: number | null;
  sport_type: string | null;
};

export type StravaStreamBundle = {
  activity: StravaActivitySummary;
  streams: Record<string, { data: number[]; series_type?: string; unit?: string } | undefined>;
};

export function getStravaAuthUrl() {
  const clientId = process.env.STRAVA_CLIENT_ID;
  const redirectUri = getStravaRedirectUri();

  if (!clientId) {
    throw new Error("STRAVA_CLIENT_ID is not configured.");
  }

  const params = new URLSearchParams({
    client_id: String(clientId),
    redirect_uri: redirectUri,
    response_type: "code",
    scope: "activity:read_all,read",
    approval_prompt: "auto",
  });

  return `https://www.strava.com/oauth/authorize?${params.toString()}`;
}

export async function exchangeStravaCodeForToken(code: string) {
  const clientId = process.env.STRAVA_CLIENT_ID;
  const clientSecret = process.env.STRAVA_CLIENT_SECRET;

  if (!clientId || !clientSecret) {
    throw new Error("Missing STRAVA_CLIENT_ID or STRAVA_CLIENT_SECRET.");
  }

  const response = await fetch(STRAVA_TOKEN_URL, {
    method: "POST",
    headers: {
      "Content-Type": "application/x-www-form-urlencoded",
    },
    body: new URLSearchParams({
      client_id: String(clientId),
      client_secret: clientSecret,
      code,
      grant_type: "authorization_code",
    }).toString(),
  });

  const payload = (await response.json()) as {
    access_token?: string;
    refresh_token?: string;
    expires_at?: number;
    expires_in?: number;
    token_type?: string;
    errors?: Array<{ field?: string; message?: string }>;
  };

  if (!response.ok || !payload.access_token || !payload.refresh_token || !payload.expires_at) {
    const message = payload.errors?.map((e) => e.message).join(", ") ?? "Strava token exchange failed.";
    throw new Error(message);
  }

  const expiresAt = Number(payload.expires_at) * 1000;
  upsertStravaTokens({
    access_token: payload.access_token,
    refresh_token: payload.refresh_token,
    expires_at: expiresAt,
    token_type: payload.token_type ?? "Bearer",
  });

  return payload;
}

export async function getValidStravaToken(): Promise<string> {
  const stored = await getStravaTokens();

  if (!stored) {
    throw new Error("No Strava tokens are stored yet.");
  }

  const isExpired = Date.now() >= stored.expires_at - 60_000;
  if (!isExpired) {
    return stored.access_token;
  }

  const clientId = process.env.STRAVA_CLIENT_ID;
  const clientSecret = process.env.STRAVA_CLIENT_SECRET;

  if (!clientId || !clientSecret) {
    throw new Error("Missing STRAVA_CLIENT_ID or STRAVA_CLIENT_SECRET for token refresh.");
  }

  const response = await fetch(STRAVA_TOKEN_URL, {
    method: "POST",
    headers: {
      "Content-Type": "application/x-www-form-urlencoded",
    },
    body: new URLSearchParams({
      client_id: String(clientId),
      client_secret: clientSecret,
      refresh_token: stored.refresh_token,
      grant_type: "refresh_token",
    }).toString(),
  });

  const payload = (await response.json()) as {
    access_token?: string;
    refresh_token?: string;
    expires_at?: number;
    expires_in?: number;
    token_type?: string;
    errors?: Array<{ field?: string; message?: string }>;
  };

  if (!response.ok || !payload.access_token || !payload.refresh_token || !payload.expires_at) {
    const message = payload.errors?.map((e) => e.message).join(", ") ?? "Strava refresh failed.";
    throw new Error(message);
  }

  upsertStravaTokens({
    access_token: payload.access_token,
    refresh_token: payload.refresh_token,
    expires_at: Number(payload.expires_at) * 1000,
    token_type: payload.token_type ?? "Bearer",
  });

  return payload.access_token;
}

export async function fetchStravaActivityAndStreams(activityId: string): Promise<StravaStreamBundle> {
  const token = await getValidStravaToken();

  const activityResponse = await fetch(`${STRAVA_API_BASE}/activities/${activityId}?include_all_efforts=true`, {
    headers: {
      Authorization: `Bearer ${token}`,
      "Content-Type": "application/json",
    },
    cache: "no-store",
  });

  if (!activityResponse.ok) {
    throw new Error(`Strava activity fetch failed: ${activityResponse.status}`);
  }

  const activity = (await activityResponse.json()) as StravaActivitySummary;

  const streamResponse = await fetch(
    `${STRAVA_API_BASE}/activities/${activityId}/streams?keys=time,distance,heartrate,cadence,velocity_smooth,altitude&key_by_type=true`,
    {
      headers: {
        Authorization: `Bearer ${token}`,
      },
      cache: "no-store",
    },
  );

  if (!streamResponse.ok) {
    throw new Error(`Strava streams fetch failed: ${streamResponse.status}`);
  }

  const streams = (await streamResponse.json()) as Record<string, { data: number[]; series_type?: string; unit?: string }>;

  return {
    activity,
    streams,
  };
}
