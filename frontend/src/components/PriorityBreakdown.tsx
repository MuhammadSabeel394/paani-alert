import React from 'react';
import type { PriorityBreakdown } from '../types';

const LABELS: Record<string, string> = {
  ai_severity_urgency: 'AI Severity & Urgency (40%)',
  category_risk: 'Category Risk (20%)',
  reported_impact: 'Reported Impact (20%)',
  proximity_cluster: 'Nearby Cluster (15%)',
  age_factor: 'Unresolved Age (5%)',
};

export const PriorityBreakdownCard: React.FC<{ breakdown?: PriorityBreakdown | null; score: number }> = ({
  breakdown,
  score,
}) => {
  if (!breakdown) return null;
  return (
    <div className="rounded-xl border border-sky-100 bg-sky-50/60 p-4">
      <div className="mb-3 flex items-center justify-between">
        <div>
          <h4 className="text-xs font-bold uppercase tracking-wider text-civic-900">
            Explainable Priority Score
          </h4>
          <p className="text-[11px] text-slate-600">Transparent weighted triage model</p>
        </div>
        <div className="text-right">
          <span className="text-2xl font-extrabold text-civic-900">{score.toFixed(1)}</span>
          <span className="text-xs font-semibold text-slate-500">/100</span>
        </div>
      </div>
      <div className="space-y-2">
        {Object.entries(breakdown.components).map(([key, val]) => (
          <div key={key}>
            <div className="mb-1 flex justify-between text-[11px] font-medium text-slate-700">
              <span>{LABELS[key] || key}</span>
              <span className="font-semibold text-civic-900">
                +{val.weighted.toFixed(1)} <span className="text-slate-400">(raw {val.raw})</span>
              </span>
            </div>
            <div className="h-1.5 w-full overflow-hidden rounded-full bg-white">
              <div
                className="h-full rounded-full bg-gradient-to-r from-sky-500 to-civic-800"
                style={{ width: `${Math.min(100, Math.max(0, val.raw))}%` }}
              />
            </div>
          </div>
        ))}
      </div>
      <p className="mt-3 text-[11px] leading-relaxed text-slate-500">{breakdown.formula_note}</p>
    </div>
  );
};
