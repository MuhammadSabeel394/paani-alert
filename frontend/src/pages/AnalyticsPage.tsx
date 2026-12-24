import React, { useEffect, useState } from 'react';
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Legend,
  Line,
  LineChart,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import { api } from '../api/client';
import { CATEGORY_LABELS, STATUS_LABELS, type AnalyticsData } from '../types';

const STATUS_COLORS: Record<string, string> = {
  new: '#e11d48',
  in_progress: '#d97706',
  fixed: '#059669',
};

const CAT_COLORS = ['#0B2D5C', '#0284c7', '#0EA5E9', '#38bdf8', '#64748b'];

export const AnalyticsPage: React.FC = () => {
  const [data, setData] = useState<AnalyticsData | null>(null);

  useEffect(() => {
    api.analytics().then(setData).catch(() => {});
  }, []);

  if (!data) {
    return <div className="p-8 text-center text-sm text-slate-500">Loading analytics from database…</div>;
  }

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-extrabold text-civic-900">Karachi Water Analytics</h1>
        <p className="mt-1 text-sm text-slate-600">{data.data_note}</p>
      </div>

      {/* Top Metrics */}
      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <div className="rounded-2xl border border-slate-200 bg-white p-5">
          <div className="text-xs font-semibold uppercase text-slate-500">Total Reports</div>
          <div className="mt-1 text-3xl font-extrabold text-civic-900">{data.totals.total_reports}</div>
          <div className="text-xs text-slate-500">{data.totals.verified_reports} verified</div>
        </div>
        <div className="rounded-2xl border border-slate-200 bg-white p-5">
          <div className="text-xs font-semibold uppercase text-slate-500">Avg Resolution Time</div>
          <div className="mt-1 text-3xl font-extrabold text-emerald-700">{data.avg_resolution_hours}h</div>
          <div className="text-xs text-slate-500">Across {data.totals.fixed_reports} resolved reports</div>
        </div>
        <div className="rounded-2xl border border-slate-200 bg-white p-5">
          <div className="text-xs font-semibold uppercase text-slate-500">Tanker Volume Requested</div>
          <div className="mt-1 text-3xl font-extrabold text-sky-700">
            {data.totals.total_gallons_requested.toLocaleString()}
          </div>
          <div className="text-xs text-slate-500">Gallons across {data.totals.total_tanker_requests} requests</div>
        </div>
        <div className="rounded-2xl border border-slate-200 bg-white p-5">
          <div className="text-xs font-semibold uppercase text-slate-500">Duplicate Warnings</div>
          <div className="mt-1 text-3xl font-extrabold text-amber-600">{data.totals.duplicate_warnings}</div>
          <div className="text-xs text-slate-500">Flagged via geo + text similarity</div>
        </div>
      </div>

      {/* Charts Grid */}
      <div className="grid gap-6 lg:grid-cols-2">
        <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-xs">
          <h2 className="mb-4 text-sm font-bold text-civic-900">Reports by Broad Administrative Area</h2>
          <div className="h-72">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={data.by_area.slice(0, 8)} layout="vertical" margin={{ left: 24 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                <XAxis type="number" allowDecimals={false} />
                <YAxis type="category" dataKey="area" width={115} tick={{ fontSize: 11 }} />
                <Tooltip />
                <Legend />
                <Bar dataKey="new" stackId="a" fill="#e11d48" name="New" />
                <Bar dataKey="in_progress" stackId="a" fill="#d97706" name="In Progress" />
                <Bar dataKey="fixed" stackId="a" fill="#059669" name="Fixed" />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>

        {data.by_locality && data.by_locality.length > 0 && (
          <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-xs">
            <h2 className="mb-4 text-sm font-bold text-civic-900">Top Localities by Incident Volume</h2>
            <div className="h-72">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={data.by_locality.slice(0, 8)} layout="vertical" margin={{ left: 28 }}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                  <XAxis type="number" allowDecimals={false} />
                  <YAxis type="category" dataKey="locality" width={125} tick={{ fontSize: 11 }} />
                  <Tooltip />
                  <Legend />
                  <Bar dataKey="new" stackId="b" fill="#e11d48" name="New" />
                  <Bar dataKey="in_progress" stackId="b" fill="#d97706" name="In Progress" />
                  <Bar dataKey="fixed" stackId="b" fill="#059669" name="Fixed" />
                </BarChart>
              </ResponsiveContainer>
            </div>
          </div>
        )}

        <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-xs">
          <h2 className="mb-4 text-sm font-bold text-civic-900">7-Day Incident Trend (Reported vs Resolved)</h2>
          <div className="h-72">
            <ResponsiveContainer width="100%" height="100%">
              <LineChart data={data.daily_trend}>
                <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                <XAxis dataKey="date" tick={{ fontSize: 11 }} />
                <YAxis allowDecimals={false} />
                <Tooltip />
                <Legend />
                <Line type="monotone" dataKey="reported" stroke="#0B2D5C" strokeWidth={2.5} name="Reported" />
                <Line type="monotone" dataKey="resolved" stroke="#059669" strokeWidth={2.5} name="Resolved" />
              </LineChart>
            </ResponsiveContainer>
          </div>
        </div>

        <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-xs">
          <h2 className="mb-4 text-sm font-bold text-civic-900">Reports by Category</h2>
          <div className="h-72">
            <ResponsiveContainer width="100%" height="100%">
              <PieChart>
                <Pie
                  data={data.by_category.map((c) => ({
                    name: CATEGORY_LABELS[c.label] || c.label,
                    value: c.count,
                  }))}
                  dataKey="value"
                  nameKey="name"
                  outerRadius={90}
                  label
                >
                  {data.by_category.map((c, idx) => (
                    <Cell key={c.label} fill={CAT_COLORS[idx % CAT_COLORS.length]} />
                  ))}
                </Pie>
                <Tooltip />
                <Legend />
              </PieChart>
            </ResponsiveContainer>
          </div>
        </div>

        <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-xs">
          <h2 className="mb-4 text-sm font-bold text-civic-900">Tanker Demand by Area (Gallons)</h2>
          <div className="h-72">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={data.tanker_demand_by_area}>
                <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                <XAxis dataKey="area" tick={{ fontSize: 10 }} angle={-18} textAnchor="end" height={54} />
                <YAxis />
                <Tooltip />
                <Bar dataKey="gallons" fill="#0284c7" radius={[6, 6, 0, 0]} name="Gallons Requested" />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>
      </div>

      <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-xs">
        <h2 className="mb-3 text-sm font-bold text-civic-900">New vs In Progress vs Fixed</h2>
        <div className="grid gap-3 sm:grid-cols-3">
          {data.by_status.map((s) => (
            <div key={s.label} className="rounded-xl border border-slate-100 bg-slate-50 p-4">
              <div className="flex items-center gap-2 text-xs font-bold uppercase text-slate-600">
                <span
                  className="h-2.5 w-2.5 rounded-full"
                  style={{ backgroundColor: STATUS_COLORS[s.label] || '#0284c7' }}
                />
                {STATUS_LABELS[s.label] || s.label}
              </div>
              <div className="mt-1 text-2xl font-extrabold text-civic-900">{s.count}</div>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
};
