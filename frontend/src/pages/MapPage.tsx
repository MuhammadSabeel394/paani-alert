import React, { useEffect, useState } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import { AlertTriangle, Filter, MapPin, ShieldCheck, X } from 'lucide-react';
import { api, resolveMediaUrl } from '../api/client';
import { CATEGORY_LABELS, STATUS_LABELS, type Incident } from '../types';
import { KarachiIncidentMap } from '../components/KarachiMap';
import { MediaGallery } from '../components/MediaGallery';
import { StatusBadge, UrgencyBadge } from '../components/StatusBadge';
import { AIAssessmentPanel } from '../components/AIAssessmentPanel';
import { PriorityBreakdownCard } from '../components/PriorityBreakdown';

export const MapPage: React.FC = () => {
  const [searchParams] = useSearchParams();
  const [incidents, setIncidents] = useState<Incident[]>([]);
  const [category, setCategory] = useState('all');
  const [status, setStatus] = useState('all');
  const [urgency, setUrgency] = useState('all');
  const [area, setArea] = useState(searchParams.get('area') || 'all');
  const [locality, setLocality] = useState(searchParams.get('locality') || 'all');
  const [allAreas, setAllAreas] = useState<string[]>([]);
  const [allLocalities, setAllLocalities] = useState<string[]>([]);
  const [selected, setSelected] = useState<Incident | null>(null);
  const [loading, setLoading] = useState(true);

  const focusedId = searchParams.get('id');

  useEffect(() => {
    setLoading(true);
    api
      .listIncidents({ category, status, urgency, area, locality, limit: '200' })
      .then((res) => {
        setIncidents(res.items);
        if (allAreas.length === 0) {
          setAllAreas(Array.from(new Set(res.items.map((i) => i.area))).sort());
        }
        if (allLocalities.length === 0) {
          setAllLocalities(
            Array.from(new Set(res.items.map((i) => i.locality || i.area))).sort()
          );
        }
        if (focusedId) {
          const found = res.items.find((i) => i.complaint_id === focusedId);
          if (found) setSelected(found);
        }
      })
      .finally(() => setLoading(false));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [category, status, urgency, area, locality, focusedId]);

  const areas = Array.from(new Set([...allAreas, ...incidents.map((i) => i.area)])).sort();
  const localities = Array.from(
    new Set([...allLocalities, ...incidents.map((i) => i.locality || i.area)])
  ).sort();

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="text-2xl font-extrabold text-civic-900">Karachi Water Incident Map</h1>
          <p className="mt-0.5 text-sm text-slate-600">
            Interactive Leaflet & OpenStreetMap view showing New, In Progress, and Fixed reports.
          </p>
        </div>
        <Link
          to="/report"
          className="rounded-xl bg-civic-900 px-4 py-2 text-xs font-bold text-white hover:bg-civic-800"
        >
          + Report New Issue
        </Link>
      </div>

      {/* Filters */}
      <div className="flex flex-wrap items-center gap-3 rounded-2xl border border-slate-200 bg-white p-4 shadow-xs">
        <div className="flex items-center gap-1.5 text-xs font-bold uppercase text-slate-500">
          <Filter className="h-3.5 w-3.5" />
          Filter:
        </div>
        <select
          value={category}
          onChange={(e) => setCategory(e.target.value)}
          className="rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-xs font-medium"
        >
          <option value="all">All Categories</option>
          {Object.entries(CATEGORY_LABELS).map(([k, v]) => (
            <option key={k} value={k}>
              {v}
            </option>
          ))}
        </select>

        <select
          value={status}
          onChange={(e) => setStatus(e.target.value)}
          className="rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-xs font-medium"
        >
          <option value="all">All Statuses</option>
          {Object.entries(STATUS_LABELS).map(([k, v]) => (
            <option key={k} value={k}>
              {v}
            </option>
          ))}
        </select>

        <select
          value={urgency}
          onChange={(e) => setUrgency(e.target.value)}
          className="rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-xs font-medium"
        >
          <option value="all">All Urgency Levels</option>
          <option value="critical">Critical</option>
          <option value="high">High</option>
          <option value="medium">Medium</option>
          <option value="low">Low</option>
        </select>

        <select
          value={area}
          onChange={(e) => setArea(e.target.value)}
          className="rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-xs font-medium"
        >
          <option value="all">All Broad Areas</option>
          {areas.map((a) => (
            <option key={a} value={a}>
              {a}
            </option>
          ))}
        </select>

        <select
          value={locality}
          onChange={(e) => setLocality(e.target.value)}
          className="rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-xs font-medium"
        >
          <option value="all">All Localities</option>
          {localities.map((l) => (
            <option key={l} value={l}>
              {l}
            </option>
          ))}
        </select>

        <div className="ml-auto flex items-center gap-3 text-[11px] font-semibold">
          <span className="inline-flex items-center gap-1">
            <span className="h-2.5 w-2.5 rounded-full bg-rose-600" /> New
          </span>
          <span className="inline-flex items-center gap-1">
            <span className="h-2.5 w-2.5 rounded-full bg-amber-600" /> In Progress
          </span>
          <span className="inline-flex items-center gap-1">
            <span className="h-2.5 w-2.5 rounded-full bg-emerald-600" /> Fixed
          </span>
          <span className="rounded-full bg-slate-100 px-2 py-0.5 text-slate-600">
            {loading ? '…' : `${incidents.length} shown`}
          </span>
        </div>
      </div>

      {/* Map + Details Side Panel */}
      <div className={`grid gap-5 ${selected ? 'lg:grid-cols-[1.45fr_1fr]' : 'grid-cols-1'}`}>
        <KarachiIncidentMap
          incidents={incidents}
          selectedId={selected?.complaint_id || focusedId}
          onSelectIncident={(inc) => setSelected(inc)}
          height="580px"
        />

        {selected && (
          <div className="max-h-[580px] overflow-y-auto rounded-2xl border border-slate-200 bg-white shadow-sm">
            <div className="relative h-48 bg-slate-100">
              {selected.photo_url ? (
                <img
                  src={resolveMediaUrl(selected.photo_url) || selected.photo_url}
                  alt={selected.title}
                  className="h-full w-full object-cover"
                />
              ) : (
                <div className="flex h-full items-center justify-center bg-sky-50 text-xs font-medium text-sky-700">
                  No photograph attached
                </div>
              )}
              <button
                onClick={() => setSelected(null)}
                className="absolute right-3 top-3 rounded-full bg-slate-900/70 p-1.5 text-white hover:bg-slate-900"
                aria-label="Close panel"
              >
                <X className="h-4 w-4" />
              </button>
              <div className="absolute bottom-3 left-3 flex gap-1.5">
                <StatusBadge status={selected.status} />
                <UrgencyBadge level={selected.urgency_level} score={selected.urgency_score} />
              </div>
            </div>

            <div className="space-y-4 p-5">
              <div>
                <div className="flex items-center justify-between text-xs font-semibold">
                  <span className="text-civic-900">{selected.complaint_id}</span>
                  {selected.is_verified && (
                    <span className="inline-flex items-center gap-1 text-emerald-700">
                      <ShieldCheck className="h-3.5 w-3.5" /> Verified
                    </span>
                  )}
                </div>
                <h2 className="mt-1 text-lg font-bold text-slate-900">{selected.title}</h2>
                <div className="mt-1 flex items-center gap-1 text-xs text-slate-500">
                  <MapPin className="h-3.5 w-3.5 shrink-0 text-sky-600" />
                  <span>
                    {selected.place_name && selected.place_name !== selected.locality ? (
                      <>
                        <strong className="text-civic-900">{selected.place_name}</strong> ·{' '}
                      </>
                    ) : null}
                    <strong className="text-slate-700">{selected.locality || selected.area}</strong>
                    {selected.locality && selected.locality !== selected.area
                      ? `, ${selected.area}`
                      : ''}
                    {selected.address_hint ? ` · ${selected.address_hint}` : ''}
                  </span>
                </div>
              </div>

              {selected.attachments && selected.attachments.length > 0 && (
                <MediaGallery
                  attachments={selected.attachments}
                  fallbackPhotoUrl={selected.photo_url}
                  compact
                />
              )}

              <p className="text-xs leading-relaxed text-slate-700">{selected.description}</p>

              {selected.duplicate_warning && (
                <div className="flex items-start gap-2 rounded-xl border border-amber-200 bg-amber-50 p-3 text-xs text-amber-900">
                  <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-amber-600" />
                  <span>{selected.duplicate_warning}</span>
                </div>
              )}

              {selected.ai_analysis && (
                <AIAssessmentPanel
                  analysis={selected.ai_analysis}
                  citizenDescription={selected.description}
                  citizenCategory={selected.citizen_category || selected.category}
                  humanVerificationStatus={selected.human_verification_status || (selected.is_verified ? 'Verified' : 'Pending Review')}
                  compact
                />
              )}

              <PriorityBreakdownCard
                breakdown={selected.priority_breakdown}
                score={selected.priority_score}
              />

              {selected.admin_notes && (
                <div className="rounded-xl bg-slate-100 p-3 text-xs text-slate-700">
                  <strong>Municipal Note:</strong> {selected.admin_notes}
                </div>
              )}

              <Link
                to={`/track?id=${encodeURIComponent(selected.complaint_id)}`}
                className="block rounded-xl border border-civic-900/20 bg-white py-2 text-center text-xs font-bold text-civic-900 hover:bg-sky-50"
              >
                Open Full Tracking View →
              </Link>
            </div>
          </div>
        )}
      </div>
    </div>
  );
};
