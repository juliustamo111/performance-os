"use client";

import { ChangeEvent, DragEvent, useState } from "react";
import { TrendChart } from "@/components/trend-chart";
import { ProfileSetupModal } from "@/components/profile-setup-modal";
import { PerformanceLab } from "@/components/performance-lab";

// ── Types ──────────────────────────────────────────────────────────────────

type Verdict = { title: string; subtitle: string; category: string };
type Hero = { workout_type: string; date: string | null; sport: string; duration: number | null; distance: number | null; completed_reps: number };
type KeyMetrics = { distance_m: number | null; avg_total_pace: number | null; avg_hard_pace: number | null; avg_hr: number | null; completed_reps: number; completion_pct: number };
type TimelineSection = { section: string; count: number; avg_pace: number | null; avg_hr: number | null; total_duration: number | null };
type TrendPoint = { rep: number; pace?: number | null; power?: number | null; hr?: number | null; recovery_hr?: number | null; cadence?: number | null; elevation?: number | null };
type Observation = { rank: number; title: string; text: string; evidence: string; coach_note: string; learn_more: string; confidence: number; theme: string; flagged_reps: number[] };
type HistoryComparison = {
  title: string;
  subtitle: string;
  compared_against: string;
  last_completed_days_ago?: number | null;
  previous_avg_pace?: string;
  today_pace?: string;
  metrics: {
    key: string;
    icon: string;
    label: string;
    today: string;
    previous: string;
    change: string;
    note: string;
    trend: number[];
    trend_dates?: string[];
    trend_hr?: (number | null)[];
    today_numeric: number | null;
    lower_is_better: boolean;
  }[];
  badges: string[];
  takeaway: string;
};
type SimilarWorkoutRank = {
  workout_title: string;
  date: string;
  workout_family: string;
  similarity: number;
  reasons: string[];
};
type Interval = { id: string | number; rep_number: number; type: string; duration: number | null; distance: number | null; avg_pace: number | null; avg_hr: number | null; avg_cadence: number | null; elevation_gain: number | null; recovery_hr: number | null; flagged: boolean; classification?: string | null };
type Analysis = {
  sport: string; verdict: Verdict; hero: Hero; key_metrics: KeyMetrics;
  timeline: TimelineSection[]; pace_trend: TrendPoint[]; power_trend: TrendPoint[];
  hr_trend: TrendPoint[]; recovery_trend: TrendPoint[];
  observations: Observation[]; recommendation: string; intervals: Interval[];
  headline?: string;
  history_context?: { session_count: number; comparison_label: string } | null;
  history_comparison?: HistoryComparison | null;
  workout_structure?: any;
  similar_workout_ranking?: SimilarWorkoutRank[];
  pace_pattern?: { classification: string; details: string };
  fade?: { classification: string; fade_point: number | null; details: string };
  events?: { rep: number; type: string; details: string; exclude_from_fade?: boolean }[];
  recent_training_context?: Record<string, any>;
};

// ── Formatters ─────────────────────────────────────────────────────────────

const fmtPace = (v: number | null | undefined): string => {
  if (v == null || !Number.isFinite(v)) return "—";
  const s = Math.round(v);
  return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}/km`;
};
const fmtDist = (m: number | null | undefined): string => {
  if (m == null) return "—";
  return m >= 1000 ? `${(m / 1000).toFixed(2)} km` : `${Math.round(m)} m`;
};
const fmtDur = (s: number | null | undefined): string => {
  if (s == null) return "—";
  const h = Math.floor(s / 3600), m = Math.floor((s % 3600) / 60), sec = Math.round(s % 60);
  if (h > 0) return `${h}h ${m}m`;
  if (m > 0) return `${m}m ${String(sec).padStart(2, "0")}s`;
  return `${sec}s`;
};

const SPARK_BLOCKS = ["▁", "▂", "▃", "▄", "▅", "▆", "▇"];
const sparkline = (series: number[] | undefined, today: number | null | undefined): string => {
  if (!series?.length || today == null || !Number.isFinite(today)) return "—";
  const values = [...series, today].filter((v) => Number.isFinite(v));
  if (!values.length) return "—";
  const min = Math.min(...values);
  const max = Math.max(...values);
  const range = max - min;
  const toBlock = (v: number) => {
    if (range <= 0.0001) return SPARK_BLOCKS[2];
    const idx = Math.max(0, Math.min(SPARK_BLOCKS.length - 1, Math.round(((v - min) / range) * (SPARK_BLOCKS.length - 1))));
    return SPARK_BLOCKS[idx];
  };
  const prev = series.map((v) => toBlock(v)).join("");
  return `${prev}●`;
};

const THEME_COLOR: Record<string, string> = {
  execution: "#60a5fa", heart_rate: "#f87171", cadence: "#34d399", recovery: "#fbbf24", event: "#a78bfa",
};
const THEME_LABEL: Record<string, string> = {
  execution: "Execution", heart_rate: "Heart Rate", cadence: "Cadence", recovery: "Recovery", event: "Event",
};
const VERDICT_STYLE: Record<string, { border: string; bg: string; badge: string }> = {
  excellent: { border: "border-emerald-500/25", bg: "bg-emerald-500/5", badge: "bg-emerald-500/15 text-emerald-300" },
  good:      { border: "border-blue-500/20",    bg: "bg-blue-500/5",    badge: "bg-blue-500/15 text-blue-300" },
  warning:   { border: "border-amber-500/25",   bg: "bg-amber-500/5",   badge: "bg-amber-500/15 text-amber-300" },
  concern:   { border: "border-rose-500/25",    bg: "bg-rose-500/5",    badge: "bg-rose-500/15 text-rose-300" },
};
const SECTION_COLOR: Record<string, string> = {
  warmup: "bg-zinc-600", interval: "bg-blue-500", recovery: "bg-zinc-700", cooldown: "bg-zinc-600", steady: "bg-emerald-600",
};
const SECTION_LABEL: Record<string, string> = {
  warmup: "Warm-up", interval: "Intervals", recovery: "Recoveries", cooldown: "Cool-down", steady: "Steady",
};
const LEG_FEEL_OPTIONS = ["Very Fresh", "Fresh", "Normal", "Heavy", "Very Heavy"] as const;

// ── Page ───────────────────────────────────────────────────────────────────

export default function Home() {
  const api = process.env.NEXT_PUBLIC_API_URL ?? "http://127.0.0.1:8000";
  const [athleteId, setAthleteId] = useState("user-default");

  const apiWithAthlete = (path: string): string => {
    const sep = path.includes("?") ? "&" : "?";
    return `${api}${path}${sep}athlete_id=${encodeURIComponent(athleteId)}`;
  };

  // Upload
  const [isDragging, setIsDragging] = useState(false);
  const [selectedFile, setSelectedFile] = useState<File | null>(null);
  const [isAnalyzing, setIsAnalyzing] = useState(false);
  const [analysis, setAnalysis] = useState<Analysis | null>(null);
  const [error, setError] = useState<string | null>(null);

  // Pre-analysis form
  const [legFeel, setLegFeel] = useState<string | null>(null);
  const [rating, setRating] = useState<number>(0);

  // UI state
  const [expandedReps, setExpandedReps] = useState<Set<number>>(new Set());
  const [showProfileModal, setShowProfileModal] = useState(false);
  const [showImportPanel, setShowImportPanel] = useState(false);
  const [bulkFiles, setBulkFiles] = useState<FileList | null>(null);
  const [isImporting, setIsImporting] = useState(false);
  const [importDone, setImportDone] = useState<string | null>(null);
  const [historyData, setHistoryData] = useState<{ total: number; by_type: { sport: string; workout_type: string; count: number; latest: string | null }[] } | null>(null);
  const [performanceLabData, setPerformanceLabData] = useState<any[]>([]);

  // ── Handlers ───────────────────────────────────────────────────────

  const pickFile = (f: File) => {
    setSelectedFile(f); setAnalysis(null); setError(null);
    setLegFeel(null); setRating(0);
  };
  const onDrop = (e: DragEvent) => {
    e.preventDefault(); setIsDragging(false);
    const f = e.dataTransfer.files[0]; if (f) pickFile(f);
  };
  const onFileChange = (e: ChangeEvent<HTMLInputElement>) => {
    const f = e.target.files?.[0]; if (f) pickFile(f);
  };

  const handleAnalyze = async () => {
    if (!selectedFile) return;
    setIsAnalyzing(true); setAnalysis(null); setError(null);
    const body = new FormData();
    body.append("file", selectedFile);
    try {
      const res = await fetch(apiWithAthlete("/analyze"), { method: "POST", body });
      if (!res.ok) throw new Error((await res.text()) || "Analysis failed.");
      const data = await res.json() as Analysis;
      setAnalysis(data);
      // Save leg feel + rating silently
      if (legFeel || rating) {
        fetch(apiWithAthlete(`/workout/${encodeURIComponent(selectedFile.name)}/investigate`), {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ leg_feel: legFeel, satisfaction_rating: rating }),
        }).catch(() => {});
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Analysis failed.");
    } finally {
      setIsAnalyzing(false);
    }
  };

  const handleBulkImport = async () => {
    if (!bulkFiles?.length) return;
    setIsImporting(true);
    const body = new FormData();
    for (const f of Array.from(bulkFiles)) body.append("files", f);
    try {
      const res = await fetch(apiWithAthlete("/import-activities"), { method: "POST", body });
      const r = await res.json();
      setImportDone(`Imported ${r.total_imported} workouts.`);
      setShowImportPanel(false);
      fetch(apiWithAthlete("/athlete/history")).then(res2 => res2.json()).then(setHistoryData).catch(() => {});
    } catch { setImportDone("Import failed."); }
    finally { setIsImporting(false); }
  };

  const handleProfileSave = async (profileData: Record<string, any>) => {
    await fetch(apiWithAthlete("/athlete/profile"), {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify(profileData),
    });
    setShowProfileModal(false);
  };

  const toggleRep = (rep: number) =>
    setExpandedReps((prev) => { const n = new Set(prev); n.has(rep) ? n.delete(rep) : n.add(rep); return n; });

  const canAnalyze = !!selectedFile && !!legFeel && rating > 0;

  // ── Render ─────────────────────────────────────────────────────────

  return (
    <main className="min-h-screen bg-zinc-950 pb-24 pt-10 text-white">
      <div className="mx-auto max-w-2xl px-4 space-y-8">

        {/* Header */}
        <div className="flex items-center justify-between">
          <div>
            <h1 className="text-2xl font-bold tracking-tight">Performance OS</h1>
            <p className="mt-0.5 text-sm text-zinc-500">What actually happened.</p>
          </div>
          <div className="flex items-center gap-2">
            <input
              type="text"
              value={athleteId}
              onChange={(e) => setAthleteId(e.target.value || "user-default")}
              placeholder="athlete id"
              className="w-40 rounded-lg border border-white/10 bg-zinc-900 px-2.5 py-2 text-xs text-zinc-300 placeholder-zinc-600 focus:outline-none focus:ring-1 focus:ring-blue-500/40"
            />
          </div>
          <div className="flex gap-2">
            <button onClick={() => setShowProfileModal(true)}
              className="rounded-xl border border-white/10 bg-zinc-900 px-3.5 py-2 text-xs text-zinc-400 hover:text-white transition">
              Profile
            </button>
            <button onClick={() => {
              setShowImportPanel((v) => {
                if (!v) fetch(apiWithAthlete("/athlete/history")).then(r => r.json()).then(setHistoryData).catch(() => {});
                return !v;
              });
            }}
              className="rounded-xl border border-white/10 bg-zinc-900 px-3.5 py-2 text-xs text-zinc-400 hover:text-white transition">
              Import history
            </button>
          </div>
        </div>

        {/* Modals */}
        <ProfileSetupModal isOpen={showProfileModal} onClose={() => setShowProfileModal(false)} onComplete={handleProfileSave} />

        {/* Import panel */}
        {showImportPanel && (
          <div className="rounded-[24px] border border-white/8 bg-zinc-900 p-6 space-y-5">
            {/* Stored history summary */}
            {historyData && historyData.total > 0 && (
              <div>
                <p className="text-xs font-semibold uppercase tracking-widest text-zinc-500 mb-3">
                  {historyData.total} workouts in memory
                </p>
                <div className="space-y-1.5">
                  {historyData.by_type.map((t) => (
                    <div key={`${t.sport}_${t.workout_type}`} className="flex items-center justify-between rounded-xl bg-zinc-800/50 px-3 py-2">
                      <span className="text-sm text-zinc-300 capitalize">{t.sport} · {t.workout_type.replace(/_/g, ' ')}</span>
                      <span className="text-xs text-zinc-500">{t.count} sessions{t.latest ? ` · last ${t.latest}` : ''}</span>
                    </div>
                  ))}
                </div>
              </div>
            )}
            {historyData && historyData.total === 0 && (
              <p className="text-sm text-zinc-600">No workouts stored yet. Import FIT files below to build your baseline.</p>
            )}
            <div className="border-t border-white/5 pt-4 space-y-3">
              <p className="text-xs text-zinc-500">Add more past workouts</p>
              <input type="file" multiple accept=".fit"
                onChange={(e) => setBulkFiles(e.target.files)}
                className="block w-full text-sm text-zinc-500 file:mr-3 file:rounded-lg file:border-0 file:bg-zinc-700 file:px-3 file:py-1.5 file:text-xs file:text-zinc-200" />
              <button onClick={handleBulkImport} disabled={isImporting || !bulkFiles?.length}
                className="w-full rounded-xl bg-blue-600 py-2.5 text-sm font-medium disabled:opacity-40 hover:bg-blue-500 transition">
                {isImporting ? "Importing…" : `Import ${bulkFiles?.length ?? 0} files`}
              </button>
            </div>
          </div>
        )}
        {importDone && (
          <p className="rounded-xl border border-emerald-500/20 bg-emerald-500/5 px-4 py-3 text-sm text-emerald-300">
            {importDone}
          </p>
        )}

        {/* Upload zone */}
        {!analysis && (
          <section className="rounded-[28px] border border-white/8 bg-zinc-900 p-6 space-y-5">
            <div
              onDragOver={(e) => { e.preventDefault(); setIsDragging(true); }}
              onDragLeave={() => setIsDragging(false)}
              onDrop={onDrop}
              className={`flex flex-col items-center gap-3 rounded-2xl border-2 border-dashed py-10 transition cursor-pointer ${
                isDragging ? "border-blue-400 bg-blue-500/5" : "border-zinc-800 hover:border-zinc-600"
              }`}
            >
              <svg className="h-7 w-7 text-zinc-600" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={1.5}>
                <path strokeLinecap="round" strokeLinejoin="round" d="M3 16.5v2.25A2.25 2.25 0 005.25 21h13.5A2.25 2.25 0 0021 18.75V16.5m-13.5-9L12 3m0 0l4.5 4.5M12 3v13.5" />
              </svg>
              {selectedFile
                ? <span className="text-sm font-medium text-zinc-200">{selectedFile.name}</span>
                : <span className="text-sm text-zinc-600">Drop a FIT file here, or</span>
              }
              <label className="cursor-pointer rounded-lg border border-white/10 bg-zinc-800 px-4 py-2 text-xs text-zinc-300 hover:bg-zinc-700 transition">
                Choose file
                <input type="file" accept=".fit" className="hidden" onChange={onFileChange} />
              </label>
            </div>

            {/* Pre-analysis micro-form */}
            {selectedFile && (
              <div className="space-y-6 border-t border-white/5 pt-5">
                <div>
                  <p className="text-sm font-medium text-zinc-300 mb-3">How did your legs feel today?</p>
                  <div className="flex flex-wrap gap-2">
                    {LEG_FEEL_OPTIONS.map((opt) => (
                      <button key={opt} onClick={() => setLegFeel(opt)}
                        className={`rounded-full border px-4 py-1.5 text-sm transition ${
                          legFeel === opt
                            ? "border-blue-500 bg-blue-500/15 text-blue-300"
                            : "border-white/10 bg-zinc-800 text-zinc-400 hover:border-zinc-500 hover:text-zinc-200"
                        }`}>
                        {opt}
                      </button>
                    ))}
                  </div>
                </div>

                <div>
                  <p className="text-sm font-medium text-zinc-300 mb-3">Overall, how would you rate this workout?</p>
                  <div className="flex gap-2">
                    {[1, 2, 3, 4, 5].map((n) => (
                      <button key={n} onClick={() => setRating(n)}
                        className={`text-2xl transition ${n <= rating ? "text-amber-400" : "text-zinc-700 hover:text-zinc-500"}`}>
                        ★
                      </button>
                    ))}
                  </div>
                </div>

                <button onClick={handleAnalyze} disabled={!canAnalyze || isAnalyzing}
                  className="w-full rounded-xl bg-blue-600 py-3 text-sm font-semibold tracking-wide disabled:opacity-40 hover:bg-blue-500 transition">
                  {isAnalyzing ? "Analyzing…" : "Analyze workout →"}
                </button>
                {!canAnalyze && selectedFile && (
                  <p className="text-center text-xs text-zinc-600">Select leg feel and rating to continue</p>
                )}
              </div>
            )}
            {error && <p className="text-center text-sm text-rose-400">{error}</p>}
          </section>
        )}

        {/* Results */}
        {analysis && (
          <div className="space-y-10">
            <button onClick={() => { setAnalysis(null); setSelectedFile(null); }}
              className="flex items-center gap-1.5 text-xs text-zinc-600 hover:text-zinc-400 transition">
              ← Analyze another workout
            </button>

            {/* ── A. WORKOUT HERO ──────────────────────────────────────── */}
            <section className="rounded-[28px] border border-white/8 bg-zinc-900 p-8">
              <p className="text-xs font-semibold uppercase tracking-widest text-zinc-500">
                {analysis.hero.sport} · {analysis.hero.date ?? "—"}
              </p>
              <h2 className="mt-3 text-3xl font-bold text-white leading-tight">{analysis.hero.workout_type}</h2>
              {analysis.headline && (
                <p className="mt-3 text-lg text-zinc-300 leading-snug">{analysis.headline}</p>
              )}
              <div className="mt-6 flex flex-wrap gap-x-8 gap-y-3">
                <div><p className="text-xs text-zinc-600">Distance</p><p className="mt-0.5 text-base font-semibold text-white">{fmtDist(analysis.key_metrics.distance_m)}</p></div>
                <div><p className="text-xs text-zinc-600">Interval pace</p><p className="mt-0.5 text-base font-semibold text-white">{fmtPace(analysis.key_metrics.avg_hard_pace)}</p></div>
                <div><p className="text-xs text-zinc-600">Interval HR</p><p className="mt-0.5 text-base font-semibold text-white">{analysis.key_metrics.avg_hr ? `${analysis.key_metrics.avg_hr} bpm` : "—"}</p></div>
                <div><p className="text-xs text-zinc-600">Reps</p><p className="mt-0.5 text-base font-semibold text-white">{analysis.key_metrics.completed_reps}</p></div>
                <div><p className="text-xs text-zinc-600">Duration</p><p className="mt-0.5 text-base font-semibold text-white">{fmtDur(analysis.hero.duration)}</p></div>
              </div>
            </section>

            {/* ── B. SESSION AT A GLANCE ───────────────────────────────── */}
            {analysis.timeline.length > 0 && (
              <section className="rounded-[24px] border border-white/8 bg-zinc-900 px-6 py-5">
                <p className="mb-4 text-xs font-semibold uppercase tracking-widest text-zinc-500">Session structure</p>
                <div className="flex flex-wrap items-center gap-2">
                  {analysis.timeline.map((s, idx) => (
                    <div key={s.section} className="flex items-center gap-2">
                      {idx > 0 && <span className="text-zinc-700">→</span>}
                      <div className="rounded-xl bg-zinc-800 px-3 py-2 text-center">
                        <p className="text-xs font-semibold text-zinc-300">
                          {s.count > 1 ? `${s.count}×` : ""}{SECTION_LABEL[s.section] ?? s.section}
                        </p>
                        <p className="mt-0.5 text-xs text-zinc-600">{fmtDur(s.total_duration)}</p>
                      </div>
                    </div>
                  ))}
                </div>
              </section>
            )}

            {/* ── C. INTERVAL BREAKDOWN ────────────────────────────────── */}
            {analysis.intervals.filter(i => i.type.toLowerCase() === "interval").length > 0 && (
              <section className="rounded-[28px] border border-white/8 bg-zinc-900 p-7">
                <p className="mb-5 text-xs font-semibold uppercase tracking-widest text-zinc-500">Interval breakdown</p>
                <IntervalTable intervals={analysis.intervals} expanded={expandedReps} onToggle={toggleRep} />
              </section>
            )}

            {/* ── D. HOW THIS COMPARES TO YOU ──────────────────────────── */}
            {analysis.history_comparison && (
              <ComparisonSection comparison={analysis.history_comparison} analysis={analysis} />
            )}

            {/* ── E. WHAT STOOD OUT ────────────────────────────────────── */}
            {analysis.observations.length > 0 && (
              <section className="space-y-5">
                <p className="text-xs font-semibold uppercase tracking-widest text-zinc-500">What stood out</p>
                {analysis.observations.map((obs) => (
                  <ObservationCard key={obs.rank} obs={obs} />
                ))}
              </section>
            )}

            {/* ── F. EVENTS ────────────────────────────────────────────── */}
            {analysis.events && analysis.events.length > 0 && (
              <EventsSection
                events={analysis.events}
                intervals={analysis.intervals}
                workoutId={analysis.hero.date ?? ""}
                apiWithAthlete={apiWithAthlete}
              />
            )}

            {/* ── G. NEXT SESSION FOCUS ────────────────────────────────── */}
            {analysis.recommendation && (
              <section className="rounded-[24px] border border-zinc-700/50 bg-zinc-900 px-7 py-6">
                <p className="text-xs font-semibold uppercase tracking-widest text-zinc-500 mb-3">Next session focus</p>
                <p className="text-base leading-relaxed text-zinc-200">{analysis.recommendation}</p>
              </section>
            )}

            {/* ── H. DETAILED EVIDENCE (collapsed) ────────────────────── */}
            <DetailedEvidence analysis={analysis} expandedReps={expandedReps} onToggle={toggleRep} />

          </div>
        )}
      </div>
    </main>
  );
}

// ── Sub-components ─────────────────────────────────────────────────────────

function ComparisonSection({ comparison, analysis }: { comparison: HistoryComparison; analysis: Analysis }) {
  const pm = comparison.metrics.find((m) => m.key === "pace");
  const hrm = comparison.metrics.find((m) => m.key === "efficiency");
  const cm = comparison.metrics.find((m) => m.key === "consistency");
  const fm = comparison.metrics.find((m) => m.key === "execution");

  // Only show metrics with actual data
  const tableRows = [
    pm && { label: "Interval pace", today: pm.today, prev: pm.previous, change: pm.change },
    hrm && { label: "Interval HR", today: hrm.today, prev: hrm.previous, change: hrm.change },
    cm && cm.today_numeric != null && { label: "Consistency (spread)", today: cm.today, prev: cm.previous, change: cm.change },
    fm && fm.today_numeric != null && { label: "Fade point", today: fm.today, prev: fm.previous, change: fm.change },
  ].filter(Boolean) as { label: string; today: string; prev: string; change: string }[];

  const hasPaceHistory = pm && (pm.trend?.length ?? 0) >= 2;
  const hasHrHistory = hrm && (hrm.trend?.length ?? 0) >= 2;

  return (
    <section className="space-y-5">
      <div>
        <p className="text-xs font-semibold uppercase tracking-widest text-zinc-500">How this compares to you</p>
        <p className="mt-1.5 text-sm text-zinc-400">{comparison.compared_against}</p>
      </div>

      {/* Comparison table */}
      {tableRows.length > 0 && (
        <div className="rounded-[24px] border border-white/8 bg-zinc-900 overflow-hidden">
          <div className="grid grid-cols-4 px-5 py-3 bg-zinc-800/60 text-xs font-semibold uppercase tracking-widest text-zinc-500">
            <div className="col-span-1">Metric</div>
            <div className="text-right">Today</div>
            <div className="text-right">Your baseline</div>
            <div className="text-right">Difference</div>
          </div>
          {tableRows.map((row) => (
            <div key={row.label} className="grid grid-cols-4 items-center px-5 py-3.5 border-t border-white/5">
              <div className="text-sm text-zinc-400 col-span-1">{row.label}</div>
              <div className="text-sm font-semibold text-white text-right">{row.today}</div>
              <div className="text-sm text-zinc-400 text-right">{row.prev}</div>
              <div className="text-xs text-zinc-300 text-right">{row.change}</div>
            </div>
          ))}
        </div>
      )}

      {comparison.badges?.length > 0 && (
        <div className="flex flex-wrap gap-2">
          {comparison.badges.map((b) => (
            <span key={b} className="rounded-full border border-amber-400/30 bg-amber-500/10 px-3 py-1 text-xs text-amber-200">{b}</span>
          ))}
        </div>
      )}

      {comparison.takeaway && (
        <p className="text-sm text-zinc-400 leading-relaxed">{comparison.takeaway}</p>
      )}

      {/* Historical pace progression */}
      {hasPaceHistory && (
        <div className="rounded-[24px] border border-white/8 bg-zinc-900 p-6">
          <p className="text-sm font-semibold text-white mb-1">Interval pace — recent comparable sessions</p>
          <p className="text-xs text-zinc-600 mb-5">Lower = faster</p>
          <TrendChart
            data={(() => {
              const dates = pm!.trend_dates ?? [];
              const hist = (pm!.trend ?? []).map((v, i) => ({
                rep: dates[i] ? dates[i].slice(0, 10) : `S${i + 1}`,
                value: v ?? null,
              }));
              return [...hist, { rep: "Today", value: pm!.today_numeric ?? null }];
            })()}
            color="#22c55e"
            formatValue={fmtPace}
            xLabel=""
          />
        </div>
      )}

      {/* Historical HR progression — separate chart */}
      {hasHrHistory && (hrm!.trend?.filter(v => v != null).length ?? 0) >= 2 && (
        <div className="rounded-[24px] border border-white/8 bg-zinc-900 p-6">
          <p className="text-sm font-semibold text-white mb-1">Interval HR — recent comparable sessions</p>
          <p className="text-xs text-zinc-600 mb-5">Stable HR at improving pace = aerobic progress</p>
          <TrendChart
            data={(() => {
              const dates = pm?.trend_dates ?? [];
              const hist = (hrm!.trend ?? []).map((v, i) => ({
                rep: dates[i] ? dates[i].slice(0, 10) : `S${i + 1}`,
                value: v ?? null,
              }));
              const todayHr = analysis.key_metrics.avg_hr ?? null;
              return [...hist, { rep: "Today", value: todayHr }];
            })()}
            color="#f87171"
            formatValue={(v) => `${Math.round(v)} bpm`}
            showPeakMarker
            xLabel=""
          />
        </div>
      )}
    </section>
  );
}

function EventsSection({ events, intervals, workoutId, apiWithAthlete }: {
  events: NonNullable<Analysis["events"]>;
  intervals: Interval[];
  workoutId: string;
  apiWithAthlete: (path: string) => string;
}) {
  const [expanded, setExpanded] = useState(false);
  const [annotations, setAnnotations] = useState<Record<number, string>>({});
  const [saved, setSaved] = useState<Record<number, boolean>>({});
  const EVENT_OPTIONS = ["Traffic", "Roadworks", "Hill", "GPS issue", "Legs felt heavy", "Other"];

  const saveAnnotation = async (rep: number) => {
    const note = annotations[rep];
    if (!note) return;
    await fetch(apiWithAthlete(`/workout/${encodeURIComponent(workoutId)}/investigate`), {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ event_annotation: { rep, note } }),
    }).catch(() => {});
    setSaved((s) => ({ ...s, [rep]: true }));
  };

  const repPaces = Object.fromEntries(
    intervals.filter(i => i.type.toLowerCase() === "interval").map(i => [i.rep_number, i.avg_pace])
  );

  // Only surface isolated slow reps — skip generic anomalies
  const notable = events.filter(e => e.type === "isolated_slow_rep");
  if (!notable.length) return null;

  return (
    <section className="rounded-[24px] border border-amber-500/20 bg-amber-500/5 overflow-hidden">
      <button
        onClick={() => setExpanded(v => !v)}
        className="flex w-full items-center justify-between px-6 py-4 text-left"
      >
        <div>
          <p className="text-sm font-semibold text-amber-200">
            {notable.length === 1 ? "Something unusual happened" : `${notable.length} unusual intervals detected`}
          </p>
          <p className="mt-0.5 text-xs text-amber-200/60">
            {notable.map(e => `Rep ${e.rep}`).join(", ")} · isolated event{notable.length > 1 ? "s" : ""}, not a fade
          </p>
        </div>
        <span className="text-amber-200/60 text-sm ml-4">{expanded ? "▲" : "▼"}</span>
      </button>

      {expanded && (
        <div className="border-t border-amber-500/15 px-6 pb-6 space-y-6 pt-5">
          {notable.map((ev) => {
            const repIdx = ev.rep;
            const prevPace = repPaces[repIdx - 1];
            const thisPace = repPaces[repIdx];
            const nextPace = repPaces[repIdx + 1];
            return (
              <div key={repIdx} className="space-y-3">
                <div>
                  <p className="text-sm font-semibold text-amber-200">Rep {repIdx} was unusually slow</p>
                  {prevPace != null && thisPace != null && nextPace != null && (
                    <p className="mt-1 text-sm text-zinc-400 font-mono">
                      {fmtPace(prevPace)} → <span className="text-amber-300 font-semibold">{fmtPace(thisPace)}</span> → {fmtPace(nextPace)}
                    </p>
                  )}
                  <p className="mt-1 text-sm text-zinc-500">
                    Immediately rebounded — treated as an isolated event, not a sustained fade.
                  </p>
                </div>
                {!saved[repIdx] ? (
                  <div className="space-y-2">
                    <p className="text-xs text-zinc-600">What happened? <span className="text-zinc-700">(optional — improves future analysis)</span></p>
                    <div className="flex flex-wrap gap-1.5">
                      {EVENT_OPTIONS.map((opt) => (
                        <button key={opt}
                          onClick={() => setAnnotations((a) => ({ ...a, [repIdx]: opt }))}
                          className={`rounded-full border px-3 py-1 text-xs transition ${
                            annotations[repIdx] === opt
                              ? "border-amber-400/60 bg-amber-500/15 text-amber-200"
                              : "border-white/10 bg-zinc-800 text-zinc-400 hover:text-zinc-200"
                          }`}>{opt}</button>
                      ))}
                    </div>
                    {annotations[repIdx] && (
                      <button onClick={() => saveAnnotation(repIdx)}
                        className="rounded-lg bg-zinc-700 px-4 py-1.5 text-xs text-zinc-200 hover:bg-zinc-600 transition">
                        Save note
                      </button>
                    )}
                  </div>
                ) : (
                  <p className="text-xs text-emerald-400">Noted: {annotations[repIdx]}</p>
                )}
              </div>
            );
          })}
        </div>
      )}
    </section>
  );
}

function DetailedEvidence({ analysis, expandedReps, onToggle }: {
  analysis: Analysis;
  expandedReps: Set<number>;
  onToggle: (rep: number) => void;
}) {
  const [open, setOpen] = useState(false);
  const hasRepPace = analysis.pace_trend.filter(d => d.pace).length >= 3;
  const hasHR = analysis.hr_trend.filter(d => d.hr).length >= 3;
  const hasRecovery = analysis.recovery_trend.filter(d => d.hr).length >= 3;

  return (
    <section className="rounded-[24px] border border-white/6 bg-zinc-900/50">
      <button
        onClick={() => setOpen(v => !v)}
        className="flex w-full items-center justify-between px-6 py-4 text-left"
      >
        <p className="text-xs font-semibold uppercase tracking-widest text-zinc-600">Detailed evidence</p>
        <span className="text-zinc-600 text-sm">{open ? "▲" : "▼"}</span>
      </button>

      {open && (
        <div className="px-6 pb-6 space-y-8 border-t border-white/5 pt-6">

          {/* Rep-by-rep pace chart */}
          {hasRepPace && (
            <div>
              <p className="text-sm font-semibold text-white mb-1">Rep-by-rep pace</p>
              <p className="text-xs text-zinc-600 mb-4">Hover for HR, cadence and recovery HR</p>
              <TrendChart
                data={analysis.pace_trend.map((d) => ({
                  rep: d.rep, value: d.pace ?? null,
                  hr: d.hr, recovery_hr: d.recovery_hr,
                  cadence: d.cadence, elevation: d.elevation,
                }))}
                color="#60a5fa"
                avgValue={analysis.key_metrics.avg_hard_pace}
                formatValue={fmtPace}
                showPaceMarkers
                tooltipLabels={{ hr: "HR", recovery_hr: "Rec HR", cadence: "Cadence", elevation: "Elev" }}
              />
            </div>
          )}

          {/* Rep-by-rep HR chart */}
          {hasHR && (
            <div>
              <p className="text-sm font-semibold text-white mb-1">Rep-by-rep HR</p>
              <TrendChart
                data={analysis.hr_trend.map(d => ({ rep: d.rep, value: d.hr ?? null, pace: d.pace }))}
                color="#f87171"
                avgValue={analysis.key_metrics.avg_hr}
                formatValue={(v) => `${Math.round(v)} bpm`}
                showPeakMarker
                tooltipLabels={{ pace: "Pace" }}
              />
            </div>
          )}

          {/* Recovery HR chart */}
          {hasRecovery && (
            <div>
              <p className="text-sm font-semibold text-white mb-1">Recovery HR between reps</p>
              <TrendChart
                data={analysis.recovery_trend.map(d => ({ rep: d.rep, value: d.hr ?? null }))}
                color="#fbbf24"
                formatValue={(v) => `${Math.round(v)} bpm`}
                showPeakMarker
              />
            </div>
          )}

          {/* Comparable ranking */}
          {analysis.similar_workout_ranking && analysis.similar_workout_ranking.length > 0 && (
            <div>
              <p className="text-sm font-semibold text-white mb-3">Comparable workout selection</p>
              <div className="space-y-2">
                {analysis.similar_workout_ranking.map((item, idx) => (
                  <div key={idx} className="flex items-center justify-between rounded-xl bg-zinc-800/50 px-3 py-2">
                    <div>
                      <p className="text-sm text-zinc-300">{item.workout_title}</p>
                      <p className="text-xs text-zinc-600">{item.date} · {item.workout_family.replace(/_/g, " ")}</p>
                    </div>
                    <p className="text-sm font-semibold text-blue-300">{Math.round(item.similarity)}%</p>
                  </div>
                ))}
              </div>
            </div>
          )}
        </div>
      )}
    </section>
  );
}

function ChartCard({ title, subtitle, children }: { title: string; subtitle?: string; children: React.ReactNode }) {
  return (
    <section className="rounded-[28px] border border-white/8 bg-zinc-900 p-7">
      <div className="mb-5">
        <p className="text-base font-semibold text-white">{title}</p>
        {subtitle && <p className="mt-1 text-xs text-zinc-600">{subtitle}</p>}
      </div>
      {children}
    </section>
  );
}

function ObservationCard({ obs }: { obs: Observation }) {
  const [learnOpen, setLearnOpen] = useState(false);
  const themeColor = THEME_COLOR[obs.theme] ?? "#a1a1aa";
  const themeLabel = THEME_LABEL[obs.theme] ?? obs.theme;
  const confidence = obs.confidence >= 0.88 ? "High" : obs.confidence >= 0.80 ? "Medium" : "Low";
  const confColor = obs.confidence >= 0.88 ? "text-emerald-400" : obs.confidence >= 0.80 ? "text-zinc-400" : "text-zinc-600";

  return (
    <div className="rounded-[24px] border border-white/8 bg-zinc-900 p-6 space-y-4">
      <div className="flex items-center gap-3">
        <span className="text-xs font-semibold uppercase tracking-widest" style={{ color: themeColor }}>{themeLabel}</span>
        <span className={`text-xs ${confColor}`}>{confidence} confidence</span>
      </div>
      <div>
        <h3 className="text-lg font-bold text-white">{obs.title}</h3>
        <p className="mt-2 text-zinc-300 leading-relaxed">{obs.text}</p>
      </div>
      {obs.evidence && (
        <div className="rounded-xl bg-zinc-800/60 px-4 py-3">
          <p className="text-xs font-medium uppercase tracking-wider text-zinc-600 mb-1">Data</p>
          <p className="text-sm text-zinc-300">{obs.evidence}</p>
        </div>
      )}
      {obs.coach_note && (
        <p className="text-sm text-zinc-500 italic leading-relaxed">{obs.coach_note}</p>
      )}
      {obs.learn_more && (
        <div>
          <button onClick={() => setLearnOpen(v => !v)} className="text-xs font-medium text-blue-500 hover:text-blue-400 transition">
            {learnOpen ? "Less ↑" : "Why this matters ↓"}
          </button>
          {learnOpen && (
            <p className="mt-3 text-sm text-zinc-500 leading-relaxed border-t border-white/5 pt-3">{obs.learn_more}</p>
          )}
        </div>
      )}
    </div>
  );
}

function IntervalTable({ intervals, expanded, onToggle }: {
  intervals: Interval[]; expanded: Set<number>; onToggle: (rep: number) => void;
}) {
  const hard = intervals.filter((i) => i.type.toLowerCase() === "interval");
  if (!hard.length) return null;

  const paces = hard.map(i => i.avg_pace).filter(Boolean) as number[];
  const avgPace = paces.length ? paces.reduce((a, b) => a + b, 0) / paces.length : null;

  return (
    <div className="overflow-hidden rounded-2xl border border-white/6">
      <div className="grid grid-cols-6 gap-x-2 bg-zinc-800/50 px-4 py-2.5 text-xs font-semibold uppercase tracking-wider text-zinc-600">
        <div>Rep</div><div>Pace</div><div>HR</div><div>Cad</div><div>Rec HR</div><div>Note</div>
      </div>
      {hard.map((interval) => {
        const isExp = expanded.has(interval.rep_number);
        // Mark fastest and notable reps relative to session avg
        const paceDeviation = (interval.avg_pace && avgPace) ? interval.avg_pace - avgPace : null;
        const isFastest = paces.length > 1 && interval.avg_pace === Math.min(...paces);
        const isSlowest = paces.length > 1 && interval.avg_pace === Math.max(...paces);
        const isOutlier = paceDeviation != null && Math.abs(paceDeviation) > 12;

        return (
          <div key={interval.id}>
            <button
              onClick={() => onToggle(interval.rep_number)}
              className="grid w-full grid-cols-6 gap-x-2 px-4 py-3.5 text-left text-sm transition hover:bg-zinc-800/40"
            >
              <div className="flex items-center gap-1.5 font-semibold text-zinc-200">
                {interval.rep_number}
                {interval.flagged && <span className="text-amber-400 text-xs">⚠</span>}
              </div>
              <div className={`${isFastest ? "text-emerald-300" : isSlowest ? "text-rose-300" : "text-zinc-300"}`}>
                {fmtPace(interval.avg_pace)}
              </div>
              <div className="text-zinc-300">{interval.avg_hr ? `${Math.round(interval.avg_hr)}` : "—"}</div>
              <div className="text-zinc-300">{interval.avg_cadence ? `${Math.round(interval.avg_cadence)}` : "—"}</div>
              <div className="text-zinc-400">{interval.recovery_hr ? `${interval.recovery_hr}` : "—"}</div>
              <div className="text-xs text-zinc-500">
                {isFastest && paces.length > 1 ? "fastest" : isSlowest && paces.length > 1 ? "slowest" : isOutlier ? "unusual" : ""}
              </div>
            </button>
            {isExp && (
              <div className="grid grid-cols-3 gap-4 border-t border-white/5 bg-zinc-800/25 px-4 py-3 text-xs">
                <div><p className="text-zinc-600">Duration</p><p className="mt-1 text-zinc-300">{fmtDur(interval.duration)}</p></div>
                <div><p className="text-zinc-600">Distance</p><p className="mt-1 text-zinc-300">{fmtDist(interval.distance)}</p></div>
                <div><p className="text-zinc-600">Elevation</p><p className="mt-1 text-zinc-300">{interval.elevation_gain != null ? `+${Math.round(interval.elevation_gain)}m` : "—"}</p></div>
              </div>
            )}
          </div>
        );
      })}
    </div>
  );
}
