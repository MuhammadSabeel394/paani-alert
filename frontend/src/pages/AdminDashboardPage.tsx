import React, { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import {
  AlertTriangle,
  CheckCircle2,
  Lock,
  RefreshCw,
  ShieldCheck,
  Sparkles,
  Truck,
} from 'lucide-react';
import { api } from '../api/client';
import { useAuth } from '../context/AuthContext';
import {
  CATEGORY_LABELS,
  type AuditLog,
  type Incident,
  type IncidentSummary,
  type TankerRequest,
} from '../types';
import { AISourceBadge, StatusBadge, UrgencyBadge } from '../components/StatusBadge';
import { AIAssessmentPanel } from '../components/AIAssessmentPanel';
import { MediaGallery } from '../components/MediaGallery';

export const AdminDashboardPage: React.FC = () => {
  const { user, loading: authLoading } = useAuth();
  const [tab, setTab] = useState<'incidents' | 'tankers' | 'logs'>('incidents');
  const [counts, setCounts] = useState<Record<string, number>>({});
  const [incidents, setIncidents] = useState<Incident[]>([]);
  const [allIncidents, setAllIncidents] = useState<Incident[]>([]);
  const [filterArea, setFilterArea] = useState('all');
  const [filterLocality, setFilterLocality] = useState('all');
  const [filterCategory, setFilterCategory] = useState('all');
  const [filterSeverity, setFilterSeverity] = useState('all');
  const [filterStatus, setFilterStatus] = useState('all');
  const [filterMismatch, setFilterMismatch] = useState('all');
  const [tankers, setTankers] = useState<TankerRequest[]>([]);
  const [logs, setLogs] = useState<AuditLog[]>([]);
  const [summary, setSummary] = useState<IncidentSummary | null>(null);
  const [noteDrafts, setNoteDrafts] = useState<Record<string, string>>({});
  const [reviewNoteDrafts, setReviewNoteDrafts] = useState<Record<string, string>>({});
  const [tankerCodeDrafts, setTankerCodeDrafts] = useState<Record<string, string>>({});
  const [feedback, setFeedback] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  const loadData = async () => {
    if (!user || user.role !== 'admin') return;
    setLoading(true);
    try {
      const [ov, sm] = await Promise.all([api.adminOverview(), api.adminAiSummary()]);
      setCounts(ov.counts);
      setAllIncidents(ov.incidents);
      setIncidents(ov.incidents);
      setTankers(ov.tankers);
      setLogs(ov.audit_logs);
      setSummary(sm);
      const nd: Record<string, string> = {};
      ov.incidents.forEach((i) => (nd[i.complaint_id] = i.admin_notes || ''));
      setNoteDrafts(nd);
      const td: Record<string, string> = {};
      ov.tankers.forEach((t) => (td[t.request_id] = t.assigned_tanker_code || ''));
      setTankerCodeDrafts(td);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    const filtered = allIncidents.filter((inc) => {
      if (filterArea !== 'all' && inc.area !== filterArea) return false;
      if (filterLocality !== 'all' && (inc.locality || inc.area) !== filterLocality) return false;
      if (filterCategory !== 'all' && inc.category !== filterCategory) return false;
      if (filterSeverity !== 'all' && inc.urgency_level !== filterSeverity) return false;
      if (filterStatus !== 'all' && inc.status !== filterStatus) return false;
      if (filterMismatch !== 'all' && (inc.category_mismatch_status || 'not_evaluated') !== filterMismatch) return false;
      return true;
    });
    setIncidents(filtered);
  }, [allIncidents, filterArea, filterLocality, filterCategory, filterSeverity, filterStatus, filterMismatch]);

  const adminAreas = Array.from(new Set(allIncidents.map((i) => i.area))).sort();
  const adminLocalities = Array.from(
    new Set(
      allIncidents
        .filter((i) => filterArea === 'all' || i.area === filterArea)
        .map((i) => i.locality || i.area)
    )
  ).sort();

  useEffect(() => {
    loadData();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [user]);

  if (authLoading) {
    return <div className="p-8 text-center text-sm text-slate-500">Checking credentials…</div>;
  }

  if (!user || user.role !== 'admin') {
    return (
      <div className="mx-auto max-w-lg rounded-3xl border border-slate-200 bg-white p-8 text-center shadow-sm">
        <div className="mx-auto mb-4 flex h-12 w-12 items-center justify-center rounded-2xl bg-sky-100 text-civic-900">
          <Lock className="h-6 w-6" />
        </div>
        <h1 className="text-xl font-extrabold text-civic-900">Administrator Access Required</h1>
        <p className="mt-2 text-sm text-slate-600">
          This control panel is protected by JWT role-based access control (RBAC). Please sign in with an administrator account to verify complaints, update statuses, and manage water tankers.
        </p>
        <Link
          to="/login"
          className="mt-5 inline-flex items-center rounded-xl bg-civic-900 px-5 py-2.5 text-sm font-bold text-white hover:bg-civic-800"
        >
          Sign in as Admin
        </Link>
      </div>
    );
  }

  const updateIncident = async (complaintId: string, payload: Record<string, unknown>) => {
    setFeedback(null);
    await api.adminUpdateIncident(complaintId, payload);
    setFeedback(`Updated ${complaintId}`);
    await loadData();
  };

  const updateTanker = async (requestId: string, payload: Record<string, unknown>) => {
    setFeedback(null);
    await api.adminUpdateTanker(requestId, payload);
    setFeedback(`Updated tanker request ${requestId}`);
    await loadData();
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="text-2xl font-extrabold text-civic-900">Admin Operations Console</h1>
          <p className="mt-0.5 text-sm text-slate-600">
            Verify citizen reports, review AI assessments & duplicate warnings, and dispatch tankers.
          </p>
        </div>
        <button
          onClick={loadData}
          className="inline-flex items-center gap-1.5 rounded-xl border border-slate-300 bg-white px-4 py-2 text-xs font-bold text-slate-700 hover:bg-slate-50"
        >
          <RefreshCw className={`h-3.5 w-3.5 ${loading ? 'animate-spin' : ''}`} />
          Refresh
        </button>
      </div>

      {feedback && (
        <div className="rounded-xl border border-emerald-200 bg-emerald-50 px-4 py-2.5 text-xs font-semibold text-emerald-800">
          <CheckCircle2 className="mr-1.5 inline h-4 w-4" />
          {feedback}
        </div>
      )}

      {/* Counts */}
      <div className="grid grid-cols-2 gap-3 md:grid-cols-4 xl:grid-cols-7">
        {[
          { label: 'Total', val: counts.total_incidents },
          { label: 'New', val: counts.new },
          { label: 'In Progress', val: counts.in_progress },
          { label: 'Fixed', val: counts.fixed },
          { label: 'Unverified', val: counts.unverified },
          { label: 'Mismatches', val: counts.category_mismatches, highlight: (counts.category_mismatches ?? 0) > 0 },
          { label: 'Duplicates', val: counts.duplicate_warnings },
        ].map((c) => (
          <div
            key={c.label}
            className={`rounded-2xl border p-4 ${
              c.highlight ? 'border-amber-400 bg-amber-50' : 'border-slate-200 bg-white'
            }`}
          >
            <div className={`text-[11px] font-bold uppercase ${c.highlight ? 'text-amber-800' : 'text-slate-500'}`}>
              {c.label}
            </div>
            <div className={`mt-1 text-2xl font-extrabold ${c.highlight ? 'text-amber-900' : 'text-civic-900'}`}>
              {c.val ?? 0}
            </div>
          </div>
        ))}
      </div>

      {/* AI Summary */}
      {summary && (
        <div className="rounded-2xl border border-blue-200 bg-blue-50/70 p-5">
          <div className="mb-2 flex flex-wrap items-center justify-between gap-2">
            <div className="flex items-center gap-2 text-sm font-bold text-civic-900">
              <Sparkles className="h-4 w-4 text-blue-600" />
              AI Executive Incident Summary
            </div>
            <AISourceBadge
              source={summary.ai_source}
              model={summary.model_name}
              label={summary.provider_label}
            />
          </div>
          <p className="text-xs leading-relaxed text-slate-700">{summary.summary_text}</p>
        </div>
      )}

      {/* Tabs */}
      <div className="flex gap-2 border-b border-slate-200">
        {[
          { key: 'incidents', label: `Complaints (${incidents.length})`, icon: ShieldCheck },
          { key: 'tankers', label: `Tanker Queue (${tankers.length})`, icon: Truck },
          { key: 'logs', label: `Audit Logs (${logs.length})`, icon: AlertTriangle },
        ].map(({ key, label, icon: Icon }) => (
          <button
            key={key}
            onClick={() => setTab(key as 'incidents' | 'tankers' | 'logs')}
            className={`inline-flex items-center gap-1.5 border-b-2 px-4 py-2.5 text-xs font-bold transition ${
              tab === key
                ? 'border-civic-900 text-civic-900'
                : 'border-transparent text-slate-500 hover:text-slate-800'
            }`}
          >
            <Icon className="h-3.5 w-3.5" />
            {label}
          </button>
        ))}
      </div>

      {tab === 'incidents' && (
        <div className="space-y-4">
          {/* Admin Filter Bar: Broad Area, Exact Locality, Category, Severity */}
          <div className="flex flex-wrap items-center gap-2.5 rounded-2xl border border-slate-200 bg-white p-3.5 shadow-xs">
            <select
              value={filterArea}
              onChange={(e) => {
                setFilterArea(e.target.value);
                setFilterLocality('all');
              }}
              className="rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-xs font-medium"
            >
              <option value="all">All Broad Areas</option>
              {adminAreas.map((a) => (
                <option key={a} value={a}>
                  {a}
                </option>
              ))}
            </select>

            <select
              value={filterLocality}
              onChange={(e) => setFilterLocality(e.target.value)}
              className="rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-xs font-medium"
            >
              <option value="all">All Localities</option>
              {adminLocalities.map((l) => (
                <option key={l} value={l}>
                  {l}
                </option>
              ))}
            </select>

            <select
              value={filterCategory}
              onChange={(e) => setFilterCategory(e.target.value)}
              className="rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-xs font-medium"
            >
              <option value="all">All Categories</option>
              {Object.entries(CATEGORY_LABELS).map(([k, v]) => (
                <option key={k} value={k}>
                  {v}
                </option>
              ))}
            </select>

            <select
              value={filterSeverity}
              onChange={(e) => setFilterSeverity(e.target.value)}
              className="rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-xs font-medium"
            >
              <option value="all">All Severities</option>
              <option value="critical">Critical</option>
              <option value="high">High</option>
              <option value="medium">Medium</option>
              <option value="low">Low</option>
            </select>

            <select
              value={filterStatus}
              onChange={(e) => setFilterStatus(e.target.value)}
              className="rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-xs font-medium"
            >
              <option value="all">All Statuses</option>
              <option value="new">New</option>
              <option value="in_progress">In Progress</option>
              <option value="fixed">Fixed</option>
            </select>

            <select
              value={filterMismatch}
              onChange={(e) => setFilterMismatch(e.target.value)}
              className="rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-xs font-medium"
            >
              <option value="all">All Category Checks</option>
              <option value="mismatch_pending">Mismatch — Pending Review</option>
              <option value="ai_confirmed">AI Category Confirmed</option>
              <option value="ai_rejected">AI Category Rejected</option>
              <option value="matched">Categories Match</option>
              <option value="not_evaluated">Not Visually Evaluated</option>
            </select>

            {(filterArea !== 'all' ||
              filterLocality !== 'all' ||
              filterCategory !== 'all' ||
              filterSeverity !== 'all' ||
              filterStatus !== 'all' ||
              filterMismatch !== 'all') && (
              <button
                type="button"
                onClick={() => {
                  setFilterArea('all');
                  setFilterLocality('all');
                  setFilterCategory('all');
                  setFilterSeverity('all');
                  setFilterStatus('all');
                  setFilterMismatch('all');
                }}
                className="rounded-lg bg-slate-100 px-2.5 py-1.5 text-xs font-semibold text-slate-600 hover:bg-slate-200"
              >
                Reset
              </button>
            )}

            <span className="ml-auto text-xs font-semibold text-slate-500">
              Showing {incidents.length} of {allIncidents.length}
            </span>
          </div>

          {incidents.length === 0 ? (
            <div className="rounded-2xl border border-slate-200 bg-white p-8 text-center text-sm text-slate-500">
              No incidents match the selected filters.
            </div>
          ) : null}

          {incidents.map((inc) => (
            <div
              key={inc.complaint_id}
              className="grid gap-4 rounded-2xl border border-slate-200 bg-white p-4 shadow-xs lg:grid-cols-[160px_1.4fr_1fr]"
            >
              <div>
                <MediaGallery
                  attachments={inc.attachments}
                  fallbackPhotoUrl={inc.photo_url}
                  compact
                />
              </div>

              <div className="space-y-1.5">
                <div className="flex flex-wrap items-center gap-2">
                  <span className="text-sm font-extrabold text-civic-900">{inc.complaint_id}</span>
                  <StatusBadge status={inc.status} />
                  <UrgencyBadge level={inc.urgency_level} score={inc.urgency_score} />
                  <span className="rounded bg-sky-100 px-2 py-0.5 text-[10px] font-bold text-civic-900">
                    Priority {inc.priority_score}
                  </span>
                  <span
                    className={`rounded-full px-2 py-0.5 text-[10px] font-bold ${
                      inc.is_verified
                        ? 'bg-emerald-100 text-emerald-800'
                        : 'bg-slate-100 text-slate-700'
                    }`}
                  >
                    Human: {inc.human_verification_status || (inc.is_verified ? 'Verified' : 'Pending Review')}
                  </span>
                  {inc.category_mismatch_status === 'mismatch_pending' && (
                    <span className="rounded-full bg-amber-200 px-2 py-0.5 text-[10px] font-extrabold text-amber-950">
                      Category Mismatch — Human Verification Required
                    </span>
                  )}
                </div>
                <div className="text-sm font-bold text-slate-900">{inc.title}</div>
                <div className="text-xs text-slate-500">
                  {inc.place_name && inc.place_name !== inc.locality ? (
                    <>
                      <strong className="text-civic-900">{inc.place_name}</strong> ·{' '}
                    </>
                  ) : null}
                  <strong className="text-slate-700">{inc.locality || inc.area}</strong>
                  {inc.locality && inc.locality !== inc.area ? ` (${inc.area})` : ''}
                  {inc.address_hint ? ` · ${inc.address_hint}` : ''} · Active:{' '}
                  <strong>{CATEGORY_LABELS[inc.category] || inc.category}</strong>
                  {inc.citizen_category && inc.citizen_category !== inc.category
                    ? ` (Citizen original: ${CATEGORY_LABELS[inc.citizen_category] || inc.citizen_category})`
                    : ''}{' '}
                  · {inc.affected_people_estimate} affected
                </div>
                {inc.duplicate_warning && (
                  <div className="rounded-lg border border-amber-200 bg-amber-50 px-2.5 py-1.5 text-[11px] font-medium text-amber-900">
                    <AlertTriangle className="mr-1 inline h-3.5 w-3.5 text-amber-600" />
                    {inc.duplicate_warning}
                  </div>
                )}
                {inc.ai_analysis ? (
                  <AIAssessmentPanel
                    analysis={inc.ai_analysis}
                    citizenDescription={inc.description}
                    citizenCategory={inc.citizen_category || inc.category}
                    humanVerificationStatus={inc.human_verification_status || (inc.is_verified ? 'Verified' : 'Pending Review')}
                    compact
                  />
                ) : (
                  <div className="rounded-lg border border-slate-200 bg-slate-50 px-2.5 py-2 text-xs text-slate-700">
                    <div className="text-[10px] font-bold uppercase text-slate-500">Citizen Description (Original)</div>
                    {inc.description}
                  </div>
                )}
              </div>

              <div className="space-y-2.5 border-t border-slate-100 pt-3 lg:border-l lg:border-t-0 lg:pl-4 lg:pt-0">
                <div className="flex flex-wrap gap-2">
                  <select
                    value={inc.status}
                    onChange={(e) => updateIncident(inc.complaint_id, { status: e.target.value })}
                    className="rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-xs font-semibold"
                  >
                    <option value="new">New</option>
                    <option value="in_progress">In Progress</option>
                    <option value="fixed">Fixed</option>
                  </select>
                  <button
                    onClick={() =>
                      updateIncident(inc.complaint_id, { is_verified: !inc.is_verified })
                    }
                    className={`rounded-lg px-3 py-1.5 text-xs font-bold ${
                      inc.is_verified
                        ? 'bg-emerald-100 text-emerald-800 hover:bg-emerald-200'
                        : 'bg-civic-900 text-white hover:bg-civic-800'
                    }`}
                  >
                    {inc.is_verified ? 'Verified ✓' : 'Verify Report'}
                  </button>
                </div>

                {/* Category Mismatch Review Controls (Confirm / Reject AI Category) */}
                {inc.ai_analysis && inc.ai_analysis.detected_category && (
                  <div
                    className={`space-y-2 rounded-xl border p-2.5 text-[11px] ${
                      inc.category_mismatch_status === 'mismatch_pending'
                        ? 'border-amber-300 bg-amber-50'
                        : 'border-slate-200 bg-slate-50'
                    }`}
                  >
                    <div className="font-bold uppercase text-slate-700">
                      Category Review (No Auto-Dispatch)
                    </div>
                    <div className="grid grid-cols-2 gap-1.5 text-[10.5px]">
                      <div className="rounded bg-white px-2 py-1">
                        <div className="text-slate-500">Citizen Submitted</div>
                        <div className="font-bold text-slate-900">
                          {CATEGORY_LABELS[inc.citizen_category || inc.category] || inc.citizen_category || inc.category}
                        </div>
                      </div>
                      <div className="rounded bg-white px-2 py-1">
                        <div className="text-slate-500">
                          {inc.ai_analysis.vision_available ? 'AI Visual Category' : 'AI Text Suggestion'}
                        </div>
                        <div className="font-bold text-civic-900">
                          {CATEGORY_LABELS[inc.ai_analysis.detected_category] || inc.ai_analysis.detected_category}
                        </div>
                      </div>
                    </div>

                    {inc.category_review_decision && (
                      <div className="rounded bg-white px-2 py-1 text-[10.5px] text-slate-700">
                        <strong>
                          {inc.category_review_decision === 'confirmed_ai'
                            ? 'Decision: Confirmed AI Category'
                            : 'Decision: Rejected AI Category (Kept Citizen Original)'}
                        </strong>
                        {inc.category_reviewed_by ? ` · by ${inc.category_reviewed_by}` : ''}
                        {inc.category_review_note ? ` · "${inc.category_review_note}"` : ''}
                        <div className="text-[10px] text-slate-500">
                          Original citizen category and AI assessment remain preserved for audit.
                        </div>
                      </div>
                    )}

                    {(inc.category_mismatch_status === 'mismatch_pending' ||
                      (inc.ai_analysis.vision_available &&
                        inc.ai_analysis.detected_category !== (inc.citizen_category || inc.category))) && (
                      <>
                        <input
                          type="text"
                          value={reviewNoteDrafts[inc.complaint_id] ?? ''}
                          onChange={(e) =>
                            setReviewNoteDrafts((prev) => ({
                              ...prev,
                              [inc.complaint_id]: e.target.value,
                            }))
                          }
                          placeholder="Optional audit reason for category decision..."
                          className="w-full rounded-lg border border-slate-300 bg-white px-2 py-1 text-[11px]"
                        />
                        <div className="grid grid-cols-2 gap-1.5">
                          <button
                            type="button"
                            onClick={() =>
                              updateIncident(inc.complaint_id, {
                                category_decision: 'confirm_ai',
                                category_review_note: reviewNoteDrafts[inc.complaint_id] ?? '',
                              })
                            }
                            className="rounded-lg bg-emerald-600 px-2 py-1.5 text-[11px] font-bold text-white hover:bg-emerald-700"
                          >
                            Confirm AI Category
                          </button>
                          <button
                            type="button"
                            onClick={() =>
                              updateIncident(inc.complaint_id, {
                                category_decision: 'reject_ai',
                                category_review_note: reviewNoteDrafts[inc.complaint_id] ?? '',
                              })
                            }
                            className="rounded-lg border border-slate-300 bg-white px-2 py-1.5 text-[11px] font-bold text-slate-800 hover:bg-slate-100"
                          >
                            Reject AI Category
                          </button>
                        </div>
                      </>
                    )}
                  </div>
                )}
                <textarea
                  rows={2}
                  value={noteDrafts[inc.complaint_id] ?? ''}
                  onChange={(e) =>
                    setNoteDrafts((prev) => ({ ...prev, [inc.complaint_id]: e.target.value }))
                  }
                  placeholder="Add admin note..."
                  className="w-full rounded-lg border border-slate-300 px-2.5 py-1.5 text-xs"
                />
                <button
                  onClick={() =>
                    updateIncident(inc.complaint_id, {
                      admin_notes: noteDrafts[inc.complaint_id] ?? '',
                    })
                  }
                  className="w-full rounded-lg border border-sky-200 bg-sky-50 py-1.5 text-xs font-bold text-civic-900 hover:bg-sky-100"
                >
                  Save Note
                </button>
              </div>
            </div>
          ))}
        </div>
      )}

      {tab === 'tankers' && (
        <div className="overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-xs">
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="border-b border-slate-200 bg-slate-50 uppercase text-slate-500">
                <tr>
                  <th className="px-4 py-3">Request</th>
                  <th className="px-4 py-3">Citizen & Phone</th>
                  <th className="px-4 py-3">Area & Address</th>
                  <th className="px-4 py-3">Volume</th>
                  <th className="px-4 py-3">Status</th>
                  <th className="px-4 py-3">Tanker Code</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {tankers.map((t) => (
                  <tr key={t.request_id}>
                    <td className="px-4 py-3">
                      <div className="font-bold text-civic-900">{t.request_id}</div>
                      <div className="text-[11px] text-slate-500">
                        {t.queue_position ? `Queue #${t.queue_position}` : 'Completed'}
                      </div>
                    </td>
                    <td className="px-4 py-3">
                      <div className="font-semibold">{t.requester_name}</div>
                      <div className="text-slate-500">{t.phone || t.phone_masked}</div>
                    </td>
                    <td className="px-4 py-3">
                      <div className="font-medium">{t.locality || t.area}</div>
                      <div className="text-[11px] text-slate-500">
                        {t.locality && t.locality !== t.area ? `${t.area} · ` : ''}
                        {t.location_details}
                      </div>
                    </td>
                    <td className="px-4 py-3 font-semibold">{t.quantity_gallons.toLocaleString()} gal</td>
                    <td className="px-4 py-3">
                      <select
                        value={t.status}
                        onChange={(e) => updateTanker(t.request_id, { status: e.target.value })}
                        className="rounded-lg border border-slate-300 bg-white px-2 py-1 text-xs font-semibold"
                      >
                        <option value="queued">Queued</option>
                        <option value="approved">Approved</option>
                        <option value="dispatched">Dispatched</option>
                        <option value="delivered">Delivered</option>
                        <option value="cancelled">Cancelled</option>
                      </select>
                    </td>
                    <td className="px-4 py-3">
                      <div className="flex gap-1.5">
                        <input
                          value={tankerCodeDrafts[t.request_id] ?? ''}
                          onChange={(e) =>
                            setTankerCodeDrafts((prev) => ({
                              ...prev,
                              [t.request_id]: e.target.value,
                            }))
                          }
                          placeholder="KWS-T-12"
                          className="w-24 rounded border border-slate-300 px-2 py-1 text-xs"
                        />
                        <button
                          onClick={() =>
                            updateTanker(t.request_id, {
                              assigned_tanker_code: tankerCodeDrafts[t.request_id] ?? '',
                            })
                          }
                          className="rounded bg-civic-900 px-2 py-1 font-bold text-white"
                        >
                          Set
                        </button>
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {tab === 'logs' && (
        <div className="rounded-2xl border border-slate-200 bg-white p-4 shadow-xs">
          <div className="space-y-2">
            {logs.map((l) => (
              <div
                key={l.id}
                className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-slate-100 bg-slate-50 px-3.5 py-2 text-xs"
              >
                <div>
                  <span className="font-bold text-civic-900">{l.entity_ref}</span> ·{' '}
                  <span className="font-semibold text-sky-700">{l.action}</span> — {l.details}
                </div>
                <div className="text-[11px] text-slate-500">
                  {l.actor_email} · {new Date(l.created_at).toLocaleString()}
                </div>
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  );
};
