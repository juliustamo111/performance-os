import { NextResponse } from "next/server";

import { getAppPublicUrl, getAnalysisBackendUrl } from "@/lib/app-config";
import { ensureDatabaseReady, saveStravaSessionSummary } from "@/lib/db";
import { drainQueuedStravaJobs } from "@/lib/strava-job-queue";
import { fetchStravaActivityAndStreams } from "@/lib/strava";
import { buildQuickChartPng, sendTelegramMessage } from "@/lib/telegram";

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
  const recommendation = analysis?.recommendation ?? "Keep the effort controlled and repeat the strongest rhythm.";
  const comparisonText = analysis?.history_comparison?.metrics?.slice(0, 2).map((metric: any) => `${metric.label}: ${metric.change}`).join(" • ") ?? "No comparable baseline yet";
  const topObservation = analysis?.observations?.[0] ? `${analysis.observations[0].title}: ${analysis.observations[0].text}` : "No major standout pattern yet.";
  const publicUrl = getAppPublicUrl();
  const sessionLink = `${publicUrl}/session/${encodeURIComponent(String(activity?.id ?? "unknown"))}`;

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
    "",
    `<a href="${sessionLink}">Open in Performance OS</a>`,
  ].join("\n");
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

export async function POST() {
  await ensureDatabaseReady();

  const jobs = drainQueuedStravaJobs();

  if (!jobs.length) {
    return NextResponse.json({ ok: true, processed: 0 });
  }

  for (const job of jobs) {
    try {
      const payload = await fetchStravaActivityAndStreams(job.activityId);
      let analysis: any = null;
      try {
        analysis = await runExistingAnalysisIfAvailable(payload.activity);
      } catch {
        analysis = {
          headline: payload.activity?.name ?? "New run",
          key_metrics: {
            distance_m: payload.activity?.distance ?? null,
            avg_hard_pace: null,
            avg_hr: payload.activity?.average_heartrate ?? null,
            completed_reps: null,
          },
          recommendation: "Keep the effort controlled and repeat the strongest rhythm.",
          observations: [],
          history_comparison: null,
        };
      }

      await saveStravaSessionSummary({
        athlete_id: "user-default",
        external_activity_id: String(payload.activity.id),
        workout_title: analysis?.headline ?? payload.activity?.name ?? null,
        payload: {
          ...analysis,
          activity: payload.activity,
        },
      });

      const text = buildTelegramSummary(analysis, payload.activity);
      const paceValues = (payload.streams.velocity_smooth?.data ?? []).filter((value: number) => Number.isFinite(value));
      let imageBuffer: Buffer | undefined;
      if (paceValues.length > 1) {
        imageBuffer = await buildQuickChartPng({
          labels: paceValues.map((_: number, index: number) => String(index + 1)),
          values: paceValues,
          label: "Pace (min/km)",
        });
      }

      await sendTelegramMessage(text, imageBuffer);
    } catch (error) {
      console.error("Strava job failed:", error);
    }
  }

  return NextResponse.json({ ok: true, processed: jobs.length });
}
