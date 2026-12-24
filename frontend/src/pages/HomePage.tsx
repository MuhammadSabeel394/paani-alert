import React, { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import {
  AlertTriangle,
  ArrowRight,
  Bot,
  Camera,
  CheckCircle2,
  Clock,
  Droplets,
  MapPin,
  Sparkles,
  Truck,
} from 'lucide-react';
import { api, resolveMediaUrl } from '../api/client';
import { CATEGORY_LABELS, type Incident, type IncidentSummary, type TankerQueueResponse } from '../types';
import { AISourceBadge, StatusBadge, UrgencyBadge } from '../components/StatusBadge';

export const HomePage: React.FC = () => {
  const [incidents, setIncidents] = useState<Incident[]>([]);
  const [summary, setSummary] = useState<IncidentSummary | null>(null);
  const [tankerQueue, setTankerQueue] = useState<TankerQueueResponse | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    Promise.all([api.listIncidents({ limit: '50' }), api.getSummary(), api.getTankerQueue()])
      .then(([incRes, sumRes, tqRes]) => {
        setIncidents(incRes.items);
        setSummary(sumRes);
        setTankerQueue(tqRes);
      })
      .finally(() => setLoading(false));
  }, []);

  const newCount = incidents.filter((i) => i.status === 'new').length;
  const inProgCount = incidents.filter((i) => i.status === 'in_progress').length;
  const fixedCount = incidents.filter((i) => i.status === 'fixed').length;
  const highUrgent = incidents.filter(
    (i) => i.status !== 'fixed' && (i.urgency_level === 'critical' || i.urgency_level === 'high')
  ).length;
  const recent = incidents.slice(0, 6);

  return (
    <div className="space-y-6">
      {/* Hero Banner */}
      <section className="relative overflow-hidden rounded-3xl bg-gradient-to-br from-civic-950 via-civic-900 to-sky-700 p-6 text-white shadow-lg sm:p-9">
        <div className="pointer-events-none absolute -right-12 -top-12 h-64 w-64 rounded-full bg-sky-400/20 blur-3xl" />
        <div className="pointer-events-none absolute bottom-0 left-1/3 h-40 w-72 rounded-full bg-cyan-300/10 blur-2xl" />
        <div className="relative grid gap-6 lg:grid-cols-[1.5fr_1fr] lg:items-center">
          <div>
            <div className="mb-3 inline-flex items-center gap-2 rounded-full border border-white/20 bg-white/10 px-3 py-1 text-xs font-semibold text-sky-100">
              <Sparkles className="h-3.5 w-3.5" />
              CodeStorm Karachi 2026 · Water & Rain + Google Gemini
            </div>
            <h1 className="text-3xl font-extrabold tracking-tight sm:text-4xl">
              Report Karachi water crises in seconds.
            </h1>
            <p className="mt-3 max-w-2xl text-sm leading-relaxed text-sky-100 sm:text-base">
              Upload a photo of a leak, broken pipeline, or flooded street. PAANI ALERT uses Google
              Gemini to inspect visible hazards, score urgency transparently, detect nearby duplicates,
              and coordinate Karachi’s water tanker queue.
            </p>
            <div className="mt-6 flex flex-wrap gap-3">
              <Link
                to="/report"
                className="inline-flex items-center gap-2 rounded-xl bg-white px-5 py-2.5 text-sm font-bold text-civic-900 shadow hover:bg-sky-50"
              >
                <Camera className="h-4 w-4 text-sky-600" />
                Report Water Problem
              </Link>
              <Link
                to="/map"
                className="inline-flex items-center gap-2 rounded-xl border border-white/30 bg-white/10 px-5 py-2.5 text-sm font-semibold text-white backdrop-blur hover:bg-white/20"
              >
                <MapPin className="h-4 w-4" />
                Open Incident Map
              </Link>
              <Link
                to="/assistant"
                className="inline-flex items-center gap-2 rounded-xl border border-sky-300/40 bg-sky-500/20 px-5 py-2.5 text-sm font-semibold text-sky-50 hover:bg-sky-500/30"
              >
                <Bot className="h-4 w-4" />
                Urdu / Roman Urdu AI
              </Link>
            </div>
          </div>

          <div className="rounded-2xl border border-white/15 bg-white/10 p-5 backdrop-blur-md">
            <div className="mb-3 flex items-center justify-between text-xs font-semibold text-sky-100">
              <span>Live Civic Snapshot</span>
              <span>{loading ? 'Loading…' : `${incidents.length} DB Records`}</span>
            </div>
            <div className="grid grid-cols-2 gap-3">
              <div className="rounded-xl bg-white/10 p-3">
                <div className="text-2xl font-extrabold">{highUrgent}</div>
                <div className="text-[11px] text-sky-100">High/Critical Open</div>
              </div>
              <div className="rounded-xl bg-white/10 p-3">
                <div className="text-2xl font-extrabold">{tankerQueue?.total_active_in_queue ?? '—'}</div>
                <div className="text-[11px] text-sky-100">Tankers in Queue</div>
              </div>
              <div className="rounded-xl bg-white/10 p-3">
                <div className="text-2xl font-extrabold">{fixedCount}</div>
                <div className="text-[11px] text-sky-100">Resolved Reports</div>
              </div>
              <div className="rounded-xl bg-white/10 p-3">
                <div className="text-2xl font-extrabold">
                  {tankerQueue ? `${Math.round(tankerQueue.total_gallons_pending / 1000)}k` : '—'}
                </div>
                <div className="text-[11px] text-sky-100">Gallons Pending</div>
              </div>
            </div>
          </div>
        </div>
      </section>

      {/* KPI Row (Real DB counts) */}
      <section className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        {[
          {
            label: 'New Reports',
            value: newCount,
            sub: 'Awaiting field review',
            icon: AlertTriangle,
            color: 'text-rose-600 bg-rose-50',
          },
          {
            label: 'In Progress',
            value: inProgCount,
            sub: 'Crews assigned or inspecting',
            icon: Clock,
            color: 'text-amber-600 bg-amber-50',
          },
          {
            label: 'Fixed & Closed',
            value: fixedCount,
            sub: 'Verified resolved in DB',
            icon: CheckCircle2,
            color: 'text-emerald-600 bg-emerald-50',
          },
          {
            label: 'Tanker Deliveries',
            value: tankerQueue?.total_delivered ?? 0,
            sub: `${tankerQueue?.total_active_in_queue ?? 0} currently active`,
            icon: Truck,
            color: 'text-sky-600 bg-sky-50',
          },
        ].map((card) => (
          <div key={card.label} className="rounded-2xl border border-slate-200 bg-white p-5 shadow-xs">
            <div className="flex items-start justify-between">
              <div>
                <div className="text-xs font-semibold uppercase tracking-wide text-slate-500">
                  {card.label}
                </div>
                <div className="mt-1.5 text-3xl font-extrabold text-civic-900">
                  {loading ? '—' : card.value}
                </div>
                <div className="mt-1 text-xs text-slate-500">{card.sub}</div>
              </div>
              <div className={`rounded-xl p-2.5 ${card.color}`}>
                <card.icon className="h-5 w-5" />
              </div>
            </div>
          </div>
        ))}
      </section>

      {/* AI Operational Summary + Quick Citizen Actions */}
      <section className="grid gap-6 lg:grid-cols-[1.5fr_1fr]">
        <div className="rounded-2xl border border-sky-200 bg-white p-6 shadow-xs">
          <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
            <div className="flex items-center gap-2">
              <div className="rounded-lg bg-sky-100 p-2 text-sky-700">
                <Sparkles className="h-4 w-4" />
              </div>
              <div>
                <h2 className="text-base font-bold text-civic-900">Intelligent Incident Briefing</h2>
                <p className="text-xs text-slate-500">Summarized strictly from live database records</p>
              </div>
            </div>
            {summary && (
              <AISourceBadge
                source={summary.ai_source}
                model={summary.model_name}
                label={summary.provider_label}
              />
            )}
          </div>
          {summary ? (
            <>
              <p className="text-sm leading-relaxed text-slate-700">{summary.summary_text}</p>
              {summary.key_recommendations.length > 0 && (
                <ul className="mt-4 space-y-2">
                  {summary.key_recommendations.map((rec, i) => (
                    <li
                      key={i}
                      className="flex items-start gap-2 rounded-xl bg-sky-50/70 px-3 py-2 text-xs text-civic-900"
                    >
                      <Droplets className="mt-0.5 h-3.5 w-3.5 shrink-0 text-sky-600" />
                      <span>{rec}</span>
                    </li>
                  ))}
                </ul>
              )}
              {summary.hotspots.length > 0 && (
                <div className="mt-4 flex flex-wrap gap-2">
                  {summary.hotspots.map((h) => (
                    <Link
                      key={h.area}
                      to={`/map?area=${encodeURIComponent(h.area)}`}
                      className="rounded-full border border-slate-200 bg-slate-50 px-3 py-1 text-xs font-medium text-slate-700 hover:border-sky-300 hover:bg-sky-50 hover:text-civic-900"
                    >
                      {h.area} · <strong>{h.new + h.in_progress}</strong> active
                    </Link>
                  ))}
                </div>
              )}
            </>
          ) : (
            <p className="text-sm text-slate-500">Loading database briefing…</p>
          )}
        </div>

        <div className="rounded-2xl border border-slate-200 bg-white p-6 shadow-xs">
          <h2 className="text-base font-bold text-civic-900">Quick Citizen Services</h2>
          <p className="mt-0.5 text-xs text-slate-500">Everything required for Karachi water relief</p>
          <div className="mt-4 space-y-2.5">
            {[
              { to: '/report', title: 'Report Leak or Flooding', desc: 'Photo upload + Gemini analysis + GPS pin', icon: Camera },
              { to: '/track', title: 'Track Complaint ID', desc: 'Check live status (e.g. PA-2026-1001)', icon: CheckCircle2 },
              { to: '/request-tanker', title: 'Request Water Tanker', desc: 'Get a unique ID & live queue position', icon: Truck },
              { to: '/assistant', title: 'Multilingual AI Assistant', desc: 'English, Urdu & Roman Urdu support', icon: Bot },
            ].map((item) => (
              <Link
                key={item.to}
                to={item.to}
                className="group flex items-center justify-between rounded-xl border border-slate-200 p-3.5 transition hover:border-sky-300 hover:bg-sky-50/50"
              >
                <div className="flex items-center gap-3">
                  <div className="rounded-lg bg-sky-100 p-2 text-civic-900">
                    <item.icon className="h-4 w-4" />
                  </div>
                  <div>
                    <div className="text-sm font-semibold text-slate-900">{item.title}</div>
                    <div className="text-xs text-slate-500">{item.desc}</div>
                  </div>
                </div>
                <ArrowRight className="h-4 w-4 text-slate-400 transition group-hover:translate-x-0.5 group-hover:text-sky-600" />
              </Link>
            ))}
          </div>
        </div>
      </section>

      {/* Recent Incidents */}
      <section className="rounded-2xl border border-slate-200 bg-white p-6 shadow-xs">
        <div className="mb-4 flex items-center justify-between">
          <div>
            <h2 className="text-base font-bold text-civic-900">Recent Karachi Water Incidents</h2>
            <p className="text-xs text-slate-500">Live feed pulled directly from the database</p>
          </div>
          <Link to="/map" className="text-xs font-semibold text-sky-700 hover:underline">
            View all on map →
          </Link>
        </div>

        <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
          {recent.map((inc) => (
            <Link
              key={inc.complaint_id}
              to={`/map?id=${encodeURIComponent(inc.complaint_id)}`}
              className="group overflow-hidden rounded-2xl border border-slate-200 bg-white transition hover:border-sky-300 hover:shadow-md"
            >
              <div className="relative h-36 bg-slate-100">
                {inc.photo_url ? (
                  <img
                    src={resolveMediaUrl(inc.photo_url) || inc.photo_url}
                    alt={inc.title}
                    className="h-full w-full object-cover transition duration-300 group-hover:scale-105"
                  />
                ) : (
                  <div className="flex h-full items-center justify-center bg-sky-50 text-xs font-medium text-sky-700">
                    No photo attached
                  </div>
                )}
                <div className="absolute left-2.5 top-2.5 flex gap-1.5">
                  <StatusBadge status={inc.status} />
                  {inc.is_demo_data && (
                    <span className="rounded-full bg-slate-900/75 px-2 py-0.5 text-[10px] font-bold text-white">
                      DEMO
                    </span>
                  )}
                </div>
              </div>
              <div className="p-4">
                <div className="mb-1 flex items-center justify-between text-[11px] font-semibold text-slate-500">
                  <span className="text-civic-900">{inc.complaint_id}</span>
                  <UrgencyBadge level={inc.urgency_level} score={inc.urgency_score} />
                </div>
                <h3 className="line-clamp-1 text-sm font-bold text-slate-900">{inc.title}</h3>
                <p className="mt-1 line-clamp-2 text-xs text-slate-600">{inc.description}</p>
                <div className="mt-3 flex items-center justify-between gap-2 text-[11px] text-slate-500">
                  <span className="truncate">
                    <strong className="text-slate-700">
                      {inc.place_name && inc.place_name !== inc.locality
                        ? `${inc.place_name}, `
                        : ''}
                      {inc.locality || inc.area}
                    </strong>
                    {inc.locality && inc.locality !== inc.area ? ` · ${inc.area}` : ''}
                  </span>
                  <span className="shrink-0">{CATEGORY_LABELS[inc.category] || inc.category}</span>
                </div>
              </div>
            </Link>
          ))}
        </div>
      </section>
    </div>
  );
};
