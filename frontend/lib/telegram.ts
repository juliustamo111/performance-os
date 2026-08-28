import { Buffer } from "buffer";

export type TelegramChartPayload = {
  labels: string[];
  values: number[];
  label?: string;
};

export async function buildQuickChartPng(chart: TelegramChartPayload): Promise<Buffer> {
  const safeValues = chart.values.filter((value) => Number.isFinite(value));
  const safeLabels = chart.labels.filter((_, index) => Number.isFinite(chart.values[index]));

  const spec = {
    type: "line",
    data: {
      labels: safeLabels.length ? safeLabels : ["start", "mid", "end"],
      datasets: [
        {
          label: chart.label ?? "Pace (min/km)",
          data: safeValues.length ? safeValues : [0, 1, 2],
          borderColor: "#60a5fa",
          fill: false,
          borderWidth: 3,
          tension: 0.25,
        },
      ],
    },
    options: {
      plugins: {
        legend: { display: true },
      },
      scales: {
        x: { display: false },
        y: {
          ticks: { color: "#cbd5e1" },
          grid: { color: "rgba(148, 163, 184, 0.35)" },
        },
      },
      backgroundColor: "#0f172a",
    },
  };

  const url = `https://quickchart.io/chart?c=${encodeURIComponent(JSON.stringify(spec))}&width=900&height=300`;
  const response = await fetch(url);
  if (!response.ok) {
    throw new Error(`QuickChart request failed: ${response.status}`);
  }

  const arrayBuffer = await response.arrayBuffer();
  return Buffer.from(arrayBuffer);
}

export async function sendTelegramMessage(text: string, imageBuffer?: Buffer): Promise<void> {
  const botToken = process.env.TELEGRAM_BOT_TOKEN;
  const chatId = process.env.TELEGRAM_CHAT_ID;

  if (!botToken || !chatId) {
    throw new Error("Telegram bot configuration is missing. Set TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID.");
  }

  if (imageBuffer) {
    const form = new FormData();
    form.append("chat_id", String(chatId));
    form.append("caption", text);
    form.append("photo", new Blob([new Uint8Array(imageBuffer)], { type: "image/png" }), "run-chart.png");

    const response = await fetch(`https://api.telegram.org/bot${botToken}/sendPhoto`, {
      method: "POST",
      body: form,
    });

    if (!response.ok) {
      const payload = await response.text();
      throw new Error(`Telegram sendPhoto failed: ${payload}`);
    }

    return;
  }

  const response = await fetch(`https://api.telegram.org/bot${botToken}/sendMessage`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
    },
    body: JSON.stringify({
      chat_id: chatId,
      text,
      parse_mode: "HTML",
      disable_web_page_preview: false,
    }),
  });

  if (!response.ok) {
    const payload = await response.text();
    throw new Error(`Telegram sendMessage failed: ${payload}`);
  }
}

export function buildRunSummaryText(summary: {
  headline?: string;
  distanceKm?: number | null;
  paceMinKm?: number | null;
  avgHr?: number | null;
  reps?: number | null;
  focus?: string;
}): string {
  const headline = summary.headline ?? "New run analyzed";
  const distance = typeof summary.distanceKm === "number" ? `${summary.distanceKm.toFixed(2)} km` : "distance unavailable";
  const pace = typeof summary.paceMinKm === "number" ? `${summary.paceMinKm.toFixed(2)} min/km` : "pace unavailable";
  const heartRate = typeof summary.avgHr === "number" ? `${Math.round(summary.avgHr)} bpm` : "HR unavailable";
  const reps = typeof summary.reps === "number" ? String(summary.reps) : "reps unavailable";
  const focus = summary.focus ?? "Next session: keep it steady and repeat the strongest rhythm.";

  return [
    `<b>${headline}</b>`,
    `Distance: ${distance}`,
    `Pace: ${pace}`,
    `Avg HR: ${heartRate}`,
    `Reps: ${reps}`,
    ``,
    `<b>Next session focus:</b> ${focus}`,
  ].join("\n");
}
