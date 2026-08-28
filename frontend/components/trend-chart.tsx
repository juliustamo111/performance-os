'use client';

import React, { useRef, useState } from 'react';

export type ChartPoint = {
  rep: number | string;
  value: number | null;
  // optional supplemental data shown in tooltip
  hr?: number | null;
  pace?: number | null;
  power?: number | null;
  recovery_hr?: number | null;
  cadence?: number | null;
  elevation?: number | null;
};

type EventMarker = {
  idx: number;
  symbol: string;
  label: string;
  color: string;
};

type TrendChartProps = {
  data: ChartPoint[];
  color?: string;
  avgValue?: number | null;
  formatValue?: (v: number) => string;
  invertY?: boolean;
  showPaceMarkers?: boolean;
  showPeakMarker?: boolean;
  tooltipLabels?: Record<string, string>;
  /** Optional second data series rendered as an overlay line (independent Y scale) */
  secondaryData?: { value: number | null; label?: string }[];
  secondaryColor?: string;
  secondaryLabel?: string;
  formatSecondary?: (v: number) => string;
  /** X-axis footer label. Pass empty string to suppress. Default: 'rep' */
  xLabel?: string;
};

// SVG viewport constants
const W = 560;
const H = 248;
const PL = 60;
const PR = 20;
const PT = 32;
const PB = 48;
const CW = W - PL - PR;
const CH = H - PT - PB;

function fmtPace(secs: number): string {
  const s = Math.round(secs);
  return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, '0')}/km`;
}

export function TrendChart({
  data,
  color = '#60a5fa',
  avgValue,
  formatValue = (v) => String(Math.round(v)),
  invertY = false,
  showPaceMarkers = false,
  showPeakMarker = false,
  tooltipLabels = {},
  secondaryData,
  secondaryColor = '#f87171',
  secondaryLabel = 'HR',
  formatSecondary = (v) => `${Math.round(v)} bpm`,
  xLabel = 'rep',
}: TrendChartProps) {
  const [hoveredIdx, setHoveredIdx] = useState<number | null>(null);
  const svgRef = useRef<SVGSVGElement>(null);

  const valid = data.filter((d) => d.value !== null) as (ChartPoint & { value: number })[];
  if (valid.length < 2) {
    return (
      <div className="flex h-40 items-center justify-center text-sm text-zinc-600">
        Not enough data
      </div>
    );
  }

  const vals = valid.map((d) => d.value);
  const minVal = Math.min(...vals);
  const maxVal = Math.max(...vals);
  const range = maxVal - minVal || 8;

  // Secondary series — independently scaled to the same pixel frame
  const secValid = secondaryData
    ? secondaryData
        .map((d, i) => ({ idx: i, value: d.value }))
        .filter((d): d is { idx: number; value: number } => d.value !== null)
    : [];
  const secVals = secValid.map((d) => d.value);
  const secMin = secVals.length ? Math.min(...secVals) : 0;
  const secMax = secVals.length ? Math.max(...secVals) : 1;
  const secRange = secMax - secMin || 10;
  const secDMin = secMin - secRange * 0.18;
  const secDMax = secMax + secRange * 0.18;
  // Secondary always renders low=bottom, high=top (HR higher = visually higher)
  const toSecY = (v: number) => PT + CH - ((v - secDMin) / (secDMax - secDMin)) * CH;
  const dMin = minVal - range * 0.18;
  const dMax = maxVal + range * 0.18;

  const toX = (i: number) => PL + (i / (valid.length - 1)) * CW;
  const toY = (v: number) =>
    invertY
      ? PT + ((v - dMin) / (dMax - dMin)) * CH
      : PT + CH - ((v - dMin) / (dMax - dMin)) * CH;

  // Event markers
  const markers: EventMarker[] = [];
  if (showPaceMarkers && valid.length >= 3) {
    const avg = vals.reduce((a, b) => a + b, 0) / vals.length;
    const fastestIdx = vals.indexOf(Math.min(...vals));
    markers.push({ idx: fastestIdx, symbol: '⭐', label: 'Fastest', color: '#fbbf24' });
    // First meaningful slowdown (>avg+10, skip rep 0)
    const slowIdx = vals.findIndex((v, i) => i >= 1 && v > avg + 10);
    if (slowIdx !== -1 && slowIdx !== fastestIdx) {
      markers.push({ idx: slowIdx, symbol: '⚠', label: 'Slowdown', color: '#f97316' });
    }
    // Strong finish: last rep faster than avg by 4+
    const last = vals.length - 1;
    if (vals[last] < avg - 4 && last !== fastestIdx) {
      markers.push({ idx: last, symbol: '📈', label: 'Finish', color: '#34d399' });
    }
  }
  if (showPeakMarker && valid.length >= 3) {
    const peakIdx = vals.indexOf(Math.max(...vals));
    markers.push({ idx: peakIdx, symbol: '↑', label: 'Peak', color: '#f87171' });
  }

  const linePath = valid
    .map((d, i) => `${i === 0 ? 'M' : 'L'} ${toX(i).toFixed(1)} ${toY(d.value).toFixed(1)}`)
    .join(' ');

  const areaPath =
    `M ${toX(0).toFixed(1)} ${(PT + CH).toFixed(1)} ` +
    valid.map((d, i) => `L ${toX(i).toFixed(1)} ${toY(d.value).toFixed(1)}`).join(' ') +
    ` L ${toX(valid.length - 1).toFixed(1)} ${(PT + CH).toFixed(1)} Z`;

  const avgY = avgValue != null ? toY(avgValue) : null;

  // Grid lines (3 horizontal guides)
  const gridVals = [0.25, 0.5, 0.75].map((t) => dMin + t * (dMax - dMin));

  // Hover interaction
  const handleMouseMove = (e: React.MouseEvent<SVGSVGElement>) => {
    if (!svgRef.current) return;
    const rect = svgRef.current.getBoundingClientRect();
    const svgX = ((e.clientX - rect.left) / rect.width) * W;
    let closest = 0;
    let minDist = Infinity;
    valid.forEach((_, i) => {
      const d = Math.abs(toX(i) - svgX);
      if (d < minDist) { minDist = d; closest = i; }
    });
    setHoveredIdx(closest);
  };

  const hov = hoveredIdx !== null ? valid[hoveredIdx] : null;

  // Format a rep label — dates become '22 Jul 2026', numbers stay 'Rep N'
  const fmtRepLabel = (rep: number | string): string => {
    if (rep === 'Today') return 'Today';
    if (typeof rep === 'string' && /^\d{4}-\d{2}-\d{2}/.test(rep)) {
      try {
        return new Date(rep).toLocaleDateString('en-GB', { day: 'numeric', month: 'short', year: 'numeric' });
      } catch { return rep; }
    }
    return `Rep ${rep}`;
  };

  // Build tooltip lines
  const tooltipLines: { label: string; value: string; highlight?: boolean }[] = [];
  if (hov) {
    tooltipLines.push({ label: fmtRepLabel(hov.rep), value: '', highlight: true });
    tooltipLines.push({ label: '', value: formatValue(hov.value), highlight: true });    // Show secondary value if available for this index
    if (secondaryData && hoveredIdx !== null) {
      const secVal = secondaryData[hoveredIdx]?.value;
      if (secVal != null) tooltipLines.push({ label: secondaryLabel, value: formatSecondary(secVal) });
    }    const suppKeys: Array<keyof ChartPoint> = ['hr', 'pace', 'power', 'recovery_hr', 'cadence', 'elevation'];
    for (const key of suppKeys) {
      const v = hov[key];
      if (v != null) {
        const label = tooltipLabels[key] ?? key.replace('_', ' ');
        let valStr = String(Math.round(v as number));
        if (key === 'pace') valStr = fmtPace(v as number);
        else if (key === 'hr' || key === 'recovery_hr') valStr = `${valStr} bpm`;
        else if (key === 'cadence') valStr = `${valStr} spm`;
        else if (key === 'power') valStr = `${valStr} W`;
        else if (key === 'elevation') valStr = `+${valStr}m`;
        tooltipLines.push({ label, value: valStr });
      }
    }
  }

  return (
    <div className="relative w-full">
      <svg
        ref={svgRef}
        viewBox={`0 0 ${W} ${H}`}
        className="w-full"
        style={{ height: '248px' }}
        onMouseMove={handleMouseMove}
        onMouseLeave={() => setHoveredIdx(null)}
      >
        {/* Grid lines */}
        {gridVals.map((v, i) => {
          const y = toY(v);
          return (
            <g key={i}>
              <line x1={PL} y1={y} x2={W - PR} y2={y} stroke="#27272a" strokeWidth={1} />
              <text x={PL - 10} y={y + 4} textAnchor="end" fontSize={12} fill="#52525b">
                {formatValue(v)}
              </text>
            </g>
          );
        })}

        {/* Bottom axis line */}
        <line x1={PL} y1={PT + CH} x2={W - PR} y2={PT + CH} stroke="#3f3f46" strokeWidth={1} />

        {/* Avg dashed line */}
        {avgY != null && (
          <g>
            <line x1={PL} y1={avgY} x2={W - PR} y2={avgY}
              stroke={color} strokeOpacity={0.45} strokeDasharray="8 5" strokeWidth={2} />
            <text x={W - PR - 2} y={avgY - 6} textAnchor="end" fontSize={11} fill={color} fillOpacity={0.65}>
              avg
            </text>
          </g>
        )}

        {/* Area fill */}
        <path d={areaPath} fill={color} fillOpacity={0.07} />

        {/* Main line */}
        <path d={linePath} fill="none" stroke={color} strokeWidth={2.5}
          strokeLinecap="round" strokeLinejoin="round" />

        {/* Secondary overlay line (e.g. HR) */}
        {secValid.length >= 2 && (() => {
          const secXStep = CW / Math.max(valid.length - 1, 1);
          const secPath = secValid
            .map((d, i) => `${i === 0 ? 'M' : 'L'} ${(PL + d.idx * secXStep).toFixed(1)} ${toSecY(d.value).toFixed(1)}`)
            .join(' ');
          return (
            <>
              <path d={secPath} fill="none" stroke={secondaryColor} strokeWidth={2}
                strokeLinecap="round" strokeLinejoin="round" strokeDasharray="5 3" opacity={0.75} />
              {secValid.map((d, i) => (
                <circle key={i} cx={PL + d.idx * secXStep} cy={toSecY(d.value)} r={3}
                  fill={secondaryColor} opacity={0.75} />
              ))}
              {/* Secondary axis label top-right */}
              <text x={W - PR} y={PT - 8} textAnchor="end" fontSize={11} fill={secondaryColor} fillOpacity={0.7}>
                {secondaryLabel}
              </text>
            </>
          );
        })()}

        {/* Hover indicator line */}
        {hoveredIdx !== null && (
          <line x1={toX(hoveredIdx)} y1={PT} x2={toX(hoveredIdx)} y2={PT + CH}
            stroke="white" strokeOpacity={0.12} strokeWidth={1.5} />
        )}

        {/* Data points */}
        {valid.map((d, i) => {
          const marker = markers.find((m) => m.idx === i);
          const isHovered = hoveredIdx === i;
          const isToday = String(d.rep) === 'Today';
          const r = isHovered ? 7 : isToday ? 7 : marker ? 6 : 4;
          const fill = isToday ? '#ffffff' : marker ? marker.color : color;
          return (
            <g key={i}>
              {isToday && (
                <circle cx={toX(i)} cy={toY(d.value)} r={12}
                  fill="none" stroke={color} strokeWidth={2} opacity={0.4} />
              )}
              <circle cx={toX(i)} cy={toY(d.value)} r={r}
                fill={fill} stroke={isHovered ? 'white' : isToday ? color : 'none'}
                strokeWidth={isHovered ? 2 : isToday ? 2 : 0}
              />
            </g>
          );
        })}

        {/* Event marker labels */}
        {markers.map((m, i) => {
          const x = toX(m.idx);
          const y = toY(valid[m.idx].value);
          const labelAbove = invertY ? y > PT + 30 : y > PT + 30;
          return (
            <g key={i}>
              <text x={x} y={labelAbove ? y - 14 : y + 24}
                textAnchor="middle" fontSize={15}
                style={{ userSelect: 'none', pointerEvents: 'none' }}>
                {m.symbol}
              </text>
            </g>
          );
        })}

        {/* X axis rep labels */}
        {valid.map((d, i) => {
          const step = Math.ceil(valid.length / 10);
          const show = i === 0 || i === valid.length - 1 || i % step === 0;
          if (!show) return null;
          const xLabel = (() => {
            if (d.rep === 'Today') return 'Today';
            if (typeof d.rep === 'string' && /^\d{4}-\d{2}-\d{2}/.test(d.rep)) {
              // Show as "Aug 4" style
              try { return new Date(d.rep).toLocaleDateString('en-GB', { day: 'numeric', month: 'short' }); } catch { return d.rep; }
            }
            return String(d.rep);
          })();
          return (
            <text key={i} x={toX(i)} y={H - 10} textAnchor="middle" fontSize={11} fill="#52525b">
              {xLabel}
            </text>
          );
        })}

        {/* X axis label */}
        {xLabel && (
          <text x={W / 2} y={H - 1} textAnchor="middle" fontSize={11} fill="#3f3f46">
            {xLabel}
          </text>
        )}

        {/* Inline tooltip */}
        {hoveredIdx !== null && hov && (() => {
          const tx = toX(hoveredIdx);
          const ty = toY(hov.value);
          const tipW = 130;
          const lineH = 17;
          const tipH = tooltipLines.length * lineH + 14;
          const tipX = tx + (tx > W * 0.65 ? -(tipW + 10) : 14);
          const tipY = Math.max(PT, Math.min(ty - tipH / 2, PT + CH - tipH));

          return (
            <g style={{ pointerEvents: 'none' }}>
              <rect x={tipX} y={tipY} width={tipW} height={tipH}
                fill="#18181b" stroke="#3f3f46" strokeWidth={1} rx={7} />
              {tooltipLines.map((line, li) => (
                <text key={li}
                  x={tipX + 10}
                  y={tipY + 12 + li * lineH}
                  fontSize={line.highlight ? 12 : 11}
                  fontWeight={line.highlight ? 'bold' : 'normal'}
                  fill={line.highlight ? '#e4e4e7' : '#a1a1aa'}
                >
                  {line.highlight ? (li === 0 ? line.label : line.value) : `${line.label}: ${line.value}`}
                </text>
              ))}
            </g>
          );
        })()}
      </svg>
    </div>
  );
}
