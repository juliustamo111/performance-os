import { NextRequest, NextResponse } from "next/server";

import { getAnalysisBackendUrl } from "@/lib/app-config";
import { enqueueStravaProcessing } from "@/lib/strava-job-queue";
import { fetchStravaActivityAndStreams } from "@/lib/strava";
import { buildQuickChartPng, buildRunSummaryText, sendTelegramMessage } from "@/lib/telegram";

const verifyToken = process.env.STRAVA_WEBHOOK_VERIFY_TOKEN ?? "";

function buildFallbackAnalysis(activity: any, streams: Record<string, any> = {}) {
  const velocity = streams.velocity_smooth?.data ?? [];
  const heartRate = streams.heartrate?.data ?? [];
  const distance = Number(activity?.distance ?? 0) / 1000;
  const paceValues = velocity
    .map((value: number | undefined) => {
      if (typeof value !== "number" || value <= 0) return null;
      return (1 / value) * 60 * 3.6;
    })
    .filter((value: number | null): value is number => Number.isFinite(value));

  const avgPace = paceValues.length ? paceValues.reduce((sum: number, val: number) => sum + val, 0) / paceValues.length : null;
  const avgHr = heartRate.length ? heartRate.reduce((sum: number, val: number) => sum + val, 0) / heartRate.length : null;

  return {
    headline: activity.name ?? "New run",
    distanceKm: Number.isFinite(distance) ? distance : null,
    paceMinKm: avgPace,
    avgHr,
    reps: Array.isArray(streams.cadence?.data) ? streams.cadence.data.length : null,
    focus: "Repeat your strongest rhythm and keep the effort controlled in the opener.",
    paceTrend: paceValues,
  };
}

async function runExistingAnalysisIfAvailable(activity: any) {
  const backendUrl = getAnalysisBackendUrl();
  const fitUrl = process.env.STRAVA_FIT_DOWNLOAD_URL;

  if (!backendUrl || !fitUrl) {
    return null;
  }

  const fitResponse = await fetch(fitUrl, { cache: "no-store" });
  if (!fitResponse.ok) {
    throw new Error(`FIT download failed: ${fitResponse.status}`);
  }

  const fileBuffer = Buffer.from(await fitResponse.arrayBuffer());
  const form = new FormData();
  form.append("file", new Blob([fileBuffer], { type: "application/octet-stream" }), `${activity?.id ?? "strava-run"}.fit`);
  form.append("athlete_id", "user-default");

  const response = await fetch(`${backendUrl}/analyze`, {
    method: "POST",
    body: form,
  });

  if (!response.ok) {
    throw new Error(`Existing analysis endpoint returned ${response.status}`);
  }

  return await response.json();
}

function formatPace(secondsPerKm: number | null | undefined): string | null {
  if (secondsPerKm == null || !Number.isFinite(secondsPerKm)) return null;
  const total = Math.round(secondsPerKm);
  const minutes = Math.floor(total / 60);
  const seconds = total % 60;
  return `${minutes}:${String(seconds).padStart(2, "0")}/km`;
}

function buildTelegramSummary(analysis: any, activity: any) {
  const headline = analysis?.headline ?? activity?.name ?? "New workout";
  const keyMetrics = analysis?.key_metrics ?? {};
  const distanceKm = keyMetrics.distance_m != null ? keyMetrics.distance_m / 1000 : (activity?.distance != null ? activity.distance / 1000 : null);
  const pace = keyMetrics.avg_hard_pace ?? keyMetrics.avg_total_pace ?? null;
  const avgHr = keyMetrics.avg_hr ?? activity?.average_heartrate ?? null;
  const reps = keyMetrics.completed_reps ?? null;
  const recommendation = analysis?.recommendation ?? analysis?.focus ?? "Keep the effort controlled and repeat the strongest rhythm.";
  const historyComparison = analysis?.history_comparison;

  const comparisonText = historyComparison?.metrics?.slice(0, 2).map((metric: any) => `${metric.label}: ${metric.change}`).join(" • ") ?? "No comparable baseline yet";
  const topObservation = analysis?.observations?.[0]
    ? `${analysis.observations[0].title}: ${analysis.observations[0].text}`
    : "No major standout pattern yet.";

  return [
    `<b>${headline}</b>`,
    "",
    `Distance: ${distanceKm != null ? `${distanceKm.toFixed(1)} km` : "n/a"}`,
    `Pace: ${pace ? formatPace(pace) ?? "n/a" : "n/a"}`,
    `Avg HR: ${avgHr != null ? `${Math.round(avgHr)} bpm` : "n/a"}`,
    `Reps: ${reps ?? "n/a"}`,
    "",
    `Comparison: ${comparisonText}`,
    `Key finding: ${topObservation}`,
    "",
    `<b>Next session focus:</b> ${recommendation}`,
  ].join("\n");
}

async function handleStravaRun(activityId: string) {
  const payload = await fetchStravaActivityAndStreams(activityId);

  let analysis: any = null;
  try {
    analysis = await runExistingAnalysisIfAvailable(payload.activity);
  } catch (error) {
    analysis = buildFallbackAnalysis(payload.activity, payload.streams);
  }

  const chartValues = Array.isArray(analysis?.paceTrend) && analysis.paceTrend.length
    ? analysis.paceTrend
    : (payload.streams.velocity_smooth?.data ?? []).filter((value: number) => Number.isFinite(value));

  const text = buildTelegramSummary(analysis, payload.activity);

  let imageBuffer: Buffer | undefined;
  if (chartValues.length > 1) {
    imageBuffer = await buildQuickChartPng({
      labels: chartValues.map((_: number, index: number) => String(index + 1)),
      values: chartValues,
      label: "Pace (min/km)",
    });
  }

  await sendTelegramMessage(text, imageBuffer);
  return { ok: true };
}

export async function GET(request: NextRequest) {
  const { searchParams } = new URL(request.url);
  const mode = searchParams.get("hub.mode");
  const verify = searchParams.get("hub.verify_token");
  const challenge = searchParams.get("hub.challenge");

  if (mode !== "subscribe" || verify !== verifyToken) {
    return NextResponse.json({ error: "Forbidden" }, { status: 403 });
  }

  if (!challenge) {
    return NextResponse.json({ error: "Missing challenge" }, { status: 400 });
  }

  return NextResponse.json({ "hub.challenge": challenge });
}

export async function POST(request: NextRequest) {
  const body = await request.json().catch(() => null);

  if (!body || body.aspect_type !== "create" || body.object_type !== "activity") {
    return NextResponse.json({ ok: true });
  }

  const activityId = body.object_id;
  if (!activityId) {
    return NextResponse.json({ ok: true });
  }

  enqueueStravaProcessing(String(activityId));

  return NextResponse.json({ ok: true });
}
