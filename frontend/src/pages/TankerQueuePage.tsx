import React, { useEffect, useState } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import { Clock, Search, Truck } from 'lucide-react';
import { api } from '../api/client';
import type { TankerQueueResponse, TankerRequest } from '../types';
import { StatusBadge } from '../components/StatusBadge';

export const TankerQueuePage: React.FC = () => {
  const [searchParams] = useSearchParams();
  const [queue, setQueue] = useState<TankerQueueResponse | null>(null);
  const [lookupId, setLookupId] = useState(searchParams.get('id') || '');
  const [tracked, setTracked] = useState<TankerRequest | null>(null);
  const [lookupErr, setLookupErr] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);

  const loadQueue = () => {
    setLoading(true);
    api
      .getTankerQueue()
      .then(setQueue)
      .finally(() => setLoading(false));
  };

  useEffect(() => {
    loadQueue();
    const initial = searchParams.get('id');
    if (initial) {
      handleLookup(initial);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const handleLookup = async (id: string) => {
    if (!id.trim()) return;
    setLookupErr(null);
    try {
      const res = await api.trackTanker(id);
      setTracked(res);
    } catch (err) {
      setTracked(null);
      setLookupErr(err instanceof Error ? err.message : 'Request not found.');
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="text-2xl font-extrabold text-civic-900">Water Tanker Queue</h1>
          <p className="mt-0.5 text-sm text-slate-600">
            Live queue positions calculated from active database records (phones privacy-masked).
          </p>
        </div>
        <Link
          to="/request-tanker"
          className="inline-flex items-center gap-1.5 rounded-xl bg-civic-900 px-4 py-2 text-xs font-bold text-white hover:bg-civic-800"
        >
          <Truck className="h-3.5 w-3.5" />
          Request Tanker
        </Link>
      </div>

      {/* Summary KPIs */}
      <div className="grid gap-4 sm:grid-cols-3">
        <div className="rounded-2xl border border-slate-200 bg-white p-5">
          <div className="text-xs font-semibold uppercase text-slate-500">Active in Queue</div>
          <div className="mt-1 text-3xl font-extrabold text-civic-900">
            {queue?.total_active_in_queue ?? '—'}
          </div>
        </div>
        <div className="rounded-2xl border border-slate-200 bg-white p-5">
          <div className="text-xs font-semibold uppercase text-slate-500">Pending Volume</div>
          <div className="mt-1 text-3xl font-extrabold text-sky-700">
            {queue ? `${queue.total_gallons_pending.toLocaleString()} gal` : '—'}
          </div>
        </div>
        <div className="rounded-2xl border border-slate-200 bg-white p-5">
          <div className="text-xs font-semibold uppercase text-slate-500">Delivered</div>
          <div className="mt-1 text-3xl font-extrabold text-emerald-700">
            {queue?.total_delivered ?? '—'}
          </div>
        </div>
      </div>

      {/* Search by ID */}
      <form
        onSubmit={(e) => {
          e.preventDefault();
          handleLookup(lookupId);
        }}
        className="flex flex-col gap-3 rounded-2xl border border-slate-200 bg-white p-4 sm:flex-row"
      >
        <div className="relative flex-1">
          <Search className="absolute left-3.5 top-3 h-4 w-4 text-slate-400" />
          <input
            value={lookupId}
            onChange={(e) => setLookupId(e.target.value.toUpperCase())}
            placeholder="Track Request ID (e.g., TK-2026-2003)"
            className="w-full rounded-xl border border-slate-300 py-2.5 pl-10 pr-4 text-sm font-semibold uppercase focus:border-sky-500 focus:outline-none"
          />
        </div>
        <button
          type="submit"
          className="rounded-xl bg-civic-900 px-6 py-2.5 text-sm font-bold text-white hover:bg-civic-800"
        >
          Find My Spot
        </button>
      </form>

      {lookupErr && (
        <div className="rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-800">
          {lookupErr}
        </div>
      )}

      {tracked && (
        <div className="rounded-2xl border-2 border-sky-300 bg-sky-50/70 p-5">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div>
              <div className="text-xs font-bold uppercase text-sky-700">Your Tanker Status</div>
              <div className="text-xl font-extrabold text-civic-900">{tracked.request_id}</div>
              <div className="text-xs text-slate-600">
                <strong className="text-slate-800">{tracked.locality || tracked.area}</strong>
                {tracked.locality && tracked.locality !== tracked.area ? `, ${tracked.area}` : ''} ·{' '}
                {tracked.quantity_gallons.toLocaleString()} gal · {tracked.location_details}
              </div>
            </div>
            <div className="flex items-center gap-4">
              <StatusBadge status={tracked.status} type="tanker" />
              {tracked.queue_position ? (
                <div className="rounded-xl bg-white px-4 py-2 text-center shadow-xs">
                  <div className="text-[10px] font-bold uppercase text-slate-500">Queue Pos</div>
                  <div className="text-2xl font-extrabold text-civic-900">#{tracked.queue_position}</div>
                </div>
              ) : null}
            </div>
          </div>
          {tracked.assigned_tanker_code && (
            <div className="mt-2 text-xs font-semibold text-civic-900">
              Assigned Vehicle: {tracked.assigned_tanker_code}
            </div>
          )}
        </div>
      )}

      {/* Full Queue Table */}
      <div className="overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-xs">
        <div className="overflow-x-auto">
          <table className="w-full text-left text-sm">
            <thead className="border-b border-slate-200 bg-slate-50 text-[11px] font-bold uppercase tracking-wider text-slate-500">
              <tr>
                <th className="px-4 py-3">Queue #</th>
                <th className="px-4 py-3">Request ID</th>
                <th className="px-4 py-3">Locality & Area</th>
                <th className="px-4 py-3">Volume</th>
                <th className="px-4 py-3">Status</th>
                <th className="px-4 py-3">Est. Wait</th>
                <th className="px-4 py-3">Tanker</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {loading ? (
                <tr>
                  <td colSpan={7} className="px-4 py-8 text-center text-sm text-slate-500">
                    Loading live queue…
                  </td>
                </tr>
              ) : (
                queue?.items.map((r) => (
                  <tr
                    key={r.request_id}
                    className={
                      tracked?.request_id === r.request_id
                        ? 'bg-sky-50'
                        : 'hover:bg-slate-50/70'
                    }
                  >
                    <td className="px-4 py-3 font-extrabold text-civic-900">
                      {r.queue_position ? `#${r.queue_position}` : '—'}
                    </td>
                    <td className="px-4 py-3">
                      <div className="font-semibold text-slate-900">{r.request_id}</div>
                      <div className="flex items-center gap-1.5 text-[11px] text-slate-500">
                        {r.priority_flag && (
                          <span className="rounded bg-amber-100 px-1.5 py-0.5 font-bold text-amber-800">
                            PRIORITY
                          </span>
                        )}
                        {r.is_demo_data && (
                          <span className="rounded bg-slate-100 px-1.5 py-0.5 font-semibold text-slate-600">
                            DEMO
                          </span>
                        )}
                      </div>
                    </td>
                    <td className="px-4 py-3">
                      <div className="font-medium text-slate-800">{r.locality || r.area}</div>
                      <div className="text-[11px] text-slate-500">
                        {r.locality && r.locality !== r.area ? `${r.area} · ` : ''}
                        {r.location_details}
                      </div>
                    </td>
                    <td className="px-4 py-3 font-semibold text-slate-700">
                      {r.quantity_gallons.toLocaleString()} gal
                    </td>
                    <td className="px-4 py-3">
                      <StatusBadge status={r.status} type="tanker" />
                    </td>
                    <td className="px-4 py-3 text-xs text-slate-600">
                      {r.estimated_wait_hours ? (
                        <span className="inline-flex items-center gap-1">
                          <Clock className="h-3.5 w-3.5 text-sky-600" />~{r.estimated_wait_hours}h
                        </span>
                      ) : (
                        'Done'
                      )}
                    </td>
                    <td className="px-4 py-3 text-xs font-semibold text-civic-900">
                      {r.assigned_tanker_code || 'Unassigned'}
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
};
