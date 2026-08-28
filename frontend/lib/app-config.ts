export function getAppPublicUrl(): string {
  const configured = process.env.APP_PUBLIC_URL ?? process.env.NEXT_PUBLIC_APP_URL;

  if (configured) {
    return configured.replace(/\/$/, "");
  }

  if (process.env.VERCEL_URL) {
    return `https://${process.env.VERCEL_URL}`;
  }

  return "http://127.0.0.1:3000";
}

export function getStravaRedirectUri(): string {
  return process.env.STRAVA_REDIRECT_URI ?? `${getAppPublicUrl()}/api/strava/callback`;
}

export function getAnalysisBackendUrl(): string {
  return process.env.STRAVA_ANALYSIS_BACKEND_URL ?? process.env.NEXT_PUBLIC_API_URL ?? "";
}
