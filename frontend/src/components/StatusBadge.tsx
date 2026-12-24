import React from 'react';
import { STATUS_LABELS, TANKER_STATUS_LABELS } from '../types';

export const StatusBadge: React.FC<{ status: string; type?: 'incident' | 'tanker' }> = ({
  status,
  type = 'incident',
}) => {
  const styles: Record<string, string> = {
    new: 'bg-rose-50 text-rose-700 border-rose-200',
    in_progress: 'bg-amber-50 text-amber-800 border-amber-200',
    fixed: 'bg-emerald-50 text-emerald-700 border-emerald-200',
    queued: 'bg-sky-50 text-sky-700 border-sky-200',
    approved: 'bg-indigo-50 text-indigo-700 border-indigo-200',
    dispatched: 'bg-amber-50 text-amber-800 border-amber-200',
    delivered: 'bg-emerald-50 text-emerald-700 border-emerald-200',
    cancelled: 'bg-slate-100 text-slate-600 border-slate-200',
  };
  const label = type === 'tanker' ? TANKER_STATUS_LABELS[status] || status : STATUS_LABELS[status] || status;
  return (
    <span
      className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-0.5 text-xs font-semibold ${
        styles[status] || 'bg-slate-100 text-slate-700 border-slate-200'
      }`}
    >
      <span
        className={`h-1.5 w-1.5 rounded-full ${
          status === 'new'
            ? 'bg-rose-500'
            : status === 'in_progress' || status === 'dispatched'
            ? 'bg-amber-500'
            : status === 'fixed' || status === 'delivered'
            ? 'bg-emerald-500'
            : status === 'approved'
            ? 'bg-indigo-500'
            : 'bg-sky-500'
        }`}
      />
      {label}
    </span>
  );
};

export const UrgencyBadge: React.FC<{ level: string; score?: number }> = ({ level, score }) => {
  const styles: Record<string, string> = {
    critical: 'bg-red-600 text-white',
    high: 'bg-orange-500 text-white',
    medium: 'bg-sky-100 text-sky-800',
    low: 'bg-slate-100 text-slate-700',
  };
  return (
    <span
      className={`inline-flex items-center gap-1 rounded-md px-2 py-0.5 text-[11px] font-bold uppercase tracking-wide ${
        styles[level] || styles.medium
      }`}
    >
      {level}
      {score !== undefined ? <span className="opacity-90">· {score}</span> : null}
    </span>
  );
};

export const AISourceBadge: React.FC<{ source: string; model?: string; label?: string }> = ({
  source,
  model,
  label,
}) => {
  const isGemini = source === 'gemini';
  const isGroq = source === 'groq_text';
  const cls = isGemini
    ? 'border-blue-200 bg-blue-50 text-blue-700'
    : isGroq
    ? 'border-violet-200 bg-violet-50 text-violet-800'
    : 'border-slate-200 bg-slate-100 text-slate-600';
  const dot = isGemini ? 'bg-blue-600' : isGroq ? 'bg-violet-600' : 'bg-slate-400';
  const text =
    label ||
    (isGemini
      ? `Gemini Vision${model ? ` (${model})` : ''}`
      : isGroq
      ? `Groq Text Fallback${model ? ` (${model})` : ''}`
      : 'Heuristic Fallback');
  return (
    <span
      title={model || source}
      className={`inline-flex items-center gap-1 rounded-full border px-2 py-0.5 text-[11px] font-semibold ${cls}`}
    >
      <span className={`h-1.5 w-1.5 rounded-full ${dot}`} />
      {text}
    </span>
  );
};
