'use client';

import React from 'react';

type Correlation = {
  metric: string;
  value: string;
  correlation_type: 'positive' | 'negative' | 'neutral';
  evidence_count: number;
  comparable_workouts: number;
  avg_satisfaction: number;
  confidence: 'low' | 'medium' | 'high';
};

type PerformanceLabProps = {
  correlations: Correlation[];
};

export function PerformanceLab({ correlations }: PerformanceLabProps) {
  if (!correlations || correlations.length === 0) {
    return (
      <section className="rounded-[32px] border border-white/10 bg-zinc-950/80 p-6 lg:p-8">
        <div className="mb-6">
          <div className="text-xs uppercase tracking-[0.25em] text-zinc-500">Performance Laboratory</div>
          <h2 className="mt-2 text-2xl font-semibold text-white">Your recipe for success</h2>
          <p className="mt-1 text-sm text-zinc-400">More data needed — complete investigations after 5+ workouts to discover patterns.</p>
        </div>
      </section>
    );
  }

  // Group by metric type
  const grouped: Record<string, Correlation[]> = {};
  for (const corr of correlations) {
    if (!grouped[corr.metric]) grouped[corr.metric] = [];
    grouped[corr.metric].push(corr);
  }

  const getMetricLabel = (metric: string): string => {
    const labels: Record<string, string> = {
      'sleep_hours': 'Sleep patterns',
      'pre_fuel': 'Pre-workout fueling',
      'hydration': 'Hydration',
      'leg_feel': 'Physical readiness',
      'stress': 'Stress levels',
    };
    return labels[metric] || metric;
  };

  const getCorrelationEmoji = (type: string): string => {
    if (type === 'positive') return '✓';
    if (type === 'negative') return '✗';
    return '~';
  };

  const getCorrelationColor = (type: string): string => {
    if (type === 'positive') return 'border-emerald-500/20 bg-emerald-500/10';
    if (type === 'negative') return 'border-rose-500/20 bg-rose-500/10';
    return 'border-amber-500/20 bg-amber-500/10';
  };

  const getConfidenceBadge = (confidence: string): string => {
    if (confidence === 'high') return 'bg-emerald-500/20 text-emerald-200';
    if (confidence === 'medium') return 'bg-amber-500/20 text-amber-200';
    return 'bg-zinc-500/20 text-zinc-200';
  };

  return (
    <section className="rounded-[32px] border border-white/10 bg-zinc-950/80 p-6 lg:p-8">
      <div className="mb-8">
        <div className="text-xs uppercase tracking-[0.25em] text-zinc-500">Performance Laboratory</div>
        <h2 className="mt-2 text-2xl font-semibold text-white">Your recipe for success</h2>
        <p className="mt-1 text-sm text-zinc-400">Patterns discovered from your workout history. These are YOUR athlete-specific relationships.</p>
      </div>

      <div className="space-y-8">
        {Object.entries(grouped).map(([metric, corrs]) => (
          <div key={metric}>
            <h3 className="mb-4 text-sm font-semibold uppercase tracking-wider text-zinc-400">
              {getMetricLabel(metric)}
            </h3>
            
            <div className="space-y-3">
              {corrs.map((corr, i) => (
                <div key={i} className={`rounded-[20px] border px-4 py-4 ${getCorrelationColor(corr.correlation_type)}`}>
                  <div className="flex items-start gap-4">
                    <div className="shrink-0 flex h-8 w-8 items-center justify-center rounded-full border border-current text-lg font-bold">
                      {getCorrelationEmoji(corr.correlation_type)}
                    </div>
                    
                    <div className="flex-1">
                      <div className="font-medium text-white">
                        {corr.value.charAt(0).toUpperCase() + corr.value.slice(1)}
                      </div>
                      <div className="mt-1 text-xs text-zinc-300">
                        {corr.correlation_type === 'positive' && `Linked to your best sessions (avg satisfaction: ${corr.avg_satisfaction}/5)`}
                        {corr.correlation_type === 'negative' && `Associated with lower satisfaction (avg: ${corr.avg_satisfaction}/5)`}
                        {corr.correlation_type === 'neutral' && `No clear pattern yet (avg: ${corr.avg_satisfaction}/5)`}
                      </div>
                      <div className="mt-2 flex gap-2 text-xs text-zinc-400">
                        <span>{corr.evidence_count} sessions with this condition</span>
                        <span>•</span>
                        <span>{corr.comparable_workouts} similar sessions analyzed</span>
                      </div>
                    </div>
                    
                    <div className={`shrink-0 rounded-full px-3 py-1 text-xs font-medium uppercase tracking-wider ${getConfidenceBadge(corr.confidence)}`}>
                      {corr.confidence}
                    </div>
                  </div>
                </div>
              ))}
            </div>
          </div>
        ))}
      </div>

      <div className="mt-8 rounded-[20px] border border-white/10 bg-white/[0.03] p-4">
        <p className="text-xs text-zinc-400">
          💡 <strong>Interpretation:</strong> These patterns are specific to you based on your data. They don't establish causation—just recurring relationships in your history. As you collect more data, these patterns become more reliable.
        </p>
      </div>
    </section>
  );
}
