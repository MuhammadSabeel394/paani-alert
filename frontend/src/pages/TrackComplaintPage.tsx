import React, { useEffect, useState } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import { CheckCircle2, Clock, MapPin, Search, ShieldCheck, AlertTriangle } from 'lucide-react';
import { api } from '../api/client';
import { CATEGORY_LABELS, type Incident } from '../types';
import { StatusBadge, UrgencyBadge } from '../components/StatusBadge';
import { AIAssessmentPanel } from '../components/AIAssessmentPanel';
import { MediaGallery } from '../components/MediaGallery';
import { PriorityBreakdownCard } from '../components/PriorityBreakdown';

export const TrackComplaintPage: React.FC = () => {
  const [searchParams] = useSearchParams();
  const [code, setCode] = useState(searchParams.get('id') || 'PA-2026-1001');
  const [incident, setIncident] = useState<Incident | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const lookup = async (target: string) => {
    if (!target.trim()) return;
    setLoading(true);
    setError(null);
    try {
      const res = await api.trackIncident(target);
      setIncident(res);
    } catch (err) {
      setIncident(null);
      setError(err instanceof Error ? err.message : 'Complaint not found.');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    const initial = searchParams.get('id');
    if (initial) {
      setCode(initial);
      lookup(initial);
    }
  }, [searchParams]);

  const stepIndex = incident
    ? incident.status === 'fixed'
      ? 2
      : incident.status === 'in_progress'
      ? 1
      : 0
    : -1;

  return (
    <div className="mx-auto max-w-4xl space-y-6">
      <div>
        <h1 className="text-2xl font-extrabold text-civic-900">Track Your Complaint</h1>
        <p className="mt-1 text-sm text-slate-600">
          Enter your unique PAANI ALERT complaint ID (e.g., <code className="rounded bg-slate-200 px-1.5 py-0.5 text-xs">PA-2026-1001</code>) to check live status and AI triage details.
        </p>
      </div>

      <form
        onSubmit={(e) => {
          e.preventDefault();
          lookup(code);
        }}
        className="flex flex-col gap-3 rounded-2xl border border-slate-200 bg-white p-4 shadow-xs sm:flex-row"
      >
        <div className="relative flex-1">
          <Search className="absolute left-3.5 top-3 h-4 w-4 text-slate-400" />
          <input
            type="text"
            value={code}
            onChange={(e) => setCode(e.target.value.toUpperCase())}
            placeholder="PA-2026-1001"
            className="w-full rounded-xl border border-slate-300 py-2.5 pl-10 pr-4 text-sm font-semibold uppercase tracking-wide focus:border-sky-500 focus:outline-none"
          />
        </div>
        <button
          type="submit"
          disabled={loading}
          className="rounded-xl bg-civic-900 px-6 py-2.5 text-sm font-bold text-white hover:bg-civic-800 disabled:opacity-60"
        >
          {loading ? 'Searching…' : 'Check Status'}
        </button>
      </form>

      <div className="flex flex-wrap gap-2 text-xs">
        <span className="text-slate-500">Try sample IDs:</span>
        {['PA-2026-1001', 'PA-2026-1002', 'PA-2026-1006', 'PA-2026-1003'].map((sample) => (
          <button
            key={sample}
            type="button"
            onClick={() => {
              setCode(sample);
              lookup(sample);
            }}
            className="rounded-full border border-sky-200 bg-sky-50 px-3 py-1 font-semibold text-civic-900 hover:bg-sky-100"
          >
            {sample}
          </button>
        ))}
      </div>

      {error && (
        <div className="rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-sm font-medium text-rose-800">
          {error}
        </div>
      )}

      {incident && (
        <div className="overflow-hidden rounded-3xl border border-slate-200 bg-white shadow-sm">
          <div className="grid gap-6 p-6 md:grid-cols-[1fr_1.4fr]">
            <div>
              <MediaGallery
                attachments={incident.attachments}
                fallbackPhotoUrl={incident.photo_url}
              />
              <div className="mt-4">
                <PriorityBreakdownCard
                  breakdown={incident.priority_breakdown}
                  score={incident.priority_score}
                />
              </div>
            </div>

            <div className="space-y-4">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <span className="text-lg font-extrabold text-civic-900">{incident.complaint_id}</span>
                <div className="flex items-center gap-2">
                  <StatusBadge status={incident.status} />
                  <UrgencyBadge level={incident.urgency_level} score={incident.urgency_score} />
                </div>
              </div>

              <h2 className="text-xl font-bold text-slate-900">{incident.title}</h2>
              <div className="flex flex-wrap items-center gap-3 text-xs text-slate-600">
                <span className="inline-flex items-center gap-1">
                  <MapPin className="h-3.5 w-3.5 text-sky-600" />
                  {incident.place_name && incident.place_name !== incident.locality ? (
                    <>
                      <strong className="text-civic-900">{incident.place_name}</strong> ·{' '}
                    </>
                  ) : null}
                  <strong className="text-slate-800">{incident.locality || incident.area}</strong>
                  {incident.locality && incident.locality !== incident.area
                    ? `, ${incident.area}`
                    : ''}
                  {incident.address_hint ? ` · ${incident.address_hint}` : ''}
                </span>
                <span>•</span>
                <span>{CATEGORY_LABELS[incident.category] || incident.category}</span>
                {incident.is_verified && (
                  <span className="inline-flex items-center gap-1 font-semibold text-emerald-700">
                    <ShieldCheck className="h-3.5 w-3.5" /> Admin Verified
                  </span>
                )}
              </div>

              {/* Status Timeline */}
              <div className="grid grid-cols-3 gap-2 rounded-2xl bg-slate-50 p-3">
                {[
                  { label: 'New', icon: Clock },
                  { label: 'In Progress', icon: AlertTriangle },
                  { label: 'Fixed', icon: CheckCircle2 },
                ].map((s, idx) => {
                  const active = idx <= stepIndex;
                  return (
                    <div
                      key={s.label}
                      className={`flex flex-col items-center rounded-xl py-2.5 text-center ${
                        active ? 'bg-civic-900 text-white shadow-sm' : 'text-slate-400'
                      }`}
                    >
                      <s.icon className="mb-1 h-4 w-4" />
                      <span className="text-[11px] font-bold">{s.label}</span>
                    </div>
                  );
                })}
              </div>

              <p className="text-sm leading-relaxed text-slate-700">{incident.description}</p>

              {incident.ai_analysis && (
                <AIAssessmentPanel
                  analysis={incident.ai_analysis}
                  citizenDescription={incident.description}
                  citizenCategory={incident.citizen_category || incident.category}
                  humanVerificationStatus={incident.human_verification_status || (incident.is_verified ? 'Verified' : 'Pending Review')}
                />
              )}

              {incident.admin_notes && (
                <div className="rounded-xl border border-slate-200 bg-slate-50 p-3.5 text-xs text-slate-800">
                  <strong>Official Admin Note:</strong> {incident.admin_notes}
                </div>
              )}

              <Link
                to={`/map?id=${encodeURIComponent(incident.complaint_id)}`}
                className="inline-flex items-center rounded-xl border border-sky-200 bg-sky-50 px-4 py-2 text-xs font-bold text-civic-900 hover:bg-sky-100"
              >
                Show on Interactive Map →
              </Link>
            </div>
          </div>
        </div>
      )}
    </div>
  );
};
