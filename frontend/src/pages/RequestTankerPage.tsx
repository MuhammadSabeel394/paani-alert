import React, { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { CheckCircle2, Droplets, Loader2, Truck } from 'lucide-react';
import { api } from '../api/client';
import type { KarachiDistrict, KarachiLocality, TankerRequest } from '../types';
import { LocalityAutocomplete } from '../components/LocalityAutocomplete';
import { StatusBadge } from '../components/StatusBadge';

export const RequestTankerPage: React.FC = () => {
  const [districts, setDistricts] = useState<KarachiDistrict[]>([]);
  const [localities, setLocalities] = useState<KarachiLocality[]>([]);
  const [requesterName, setRequesterName] = useState('');
  const [phone, setPhone] = useState('');
  const [area, setArea] = useState('Karachi West');
  const [locality, setLocality] = useState('Orangi Town');
  const [locationDetails, setLocationDetails] = useState('');
  const [quantity, setQuantity] = useState(2000);
  const [households, setHouseholds] = useState(4);
  const [priorityReason, setPriorityReason] = useState('');
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [created, setCreated] = useState<TankerRequest | null>(null);

  useEffect(() => {
    api
      .areas()
      .then((r) => {
        if (r.districts?.length) setDistricts(r.districts);
        if (r.localities?.length) setLocalities(r.localities);
      })
      .catch(() => {});
  }, []);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setSubmitting(true);
    try {
      const match =
        localities.find((l) => l.name.toLowerCase() === locality.trim().toLowerCase()) ||
        districts.find((d) => d.name === area);
      const res = await api.requestTanker({
        requester_name: requesterName.trim(),
        phone: phone.trim(),
        area,
        locality: locality.trim() || undefined,
        location_details: locationDetails.trim(),
        quantity_gallons: quantity,
        household_count: households,
        priority_reason: priorityReason.trim() || undefined,
        latitude: match?.lat ?? null,
        longitude: match?.lng ?? null,
      });
      setCreated(res);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Could not submit tanker request.');
    } finally {
      setSubmitting(false);
    }
  };

  if (created) {
    return (
      <div className="mx-auto max-w-2xl rounded-3xl border border-emerald-200 bg-white p-8 shadow-sm">
        <div className="flex items-start gap-4">
          <div className="rounded-2xl bg-emerald-100 p-3 text-emerald-700">
            <CheckCircle2 className="h-7 w-7" />
          </div>
          <div>
            <div className="text-xs font-bold uppercase text-emerald-700">Tanker Request Confirmed</div>
            <h1 className="mt-1 text-3xl font-extrabold text-civic-900">{created.request_id}</h1>
            <p className="mt-1 text-sm text-slate-600">
              Your request for <strong>{created.quantity_gallons.toLocaleString()} gallons</strong> in{' '}
              <strong>
                {created.locality ? `${created.locality}, ${created.area}` : created.area}
              </strong>{' '}
              is now in the live dispatch queue.
            </p>
          </div>
        </div>

        <div className="mt-6 grid grid-cols-3 gap-3 rounded-2xl bg-sky-50 p-5 text-center">
          <div>
            <div className="text-[11px] font-bold uppercase text-slate-500">Queue Position</div>
            <div className="mt-1 text-3xl font-extrabold text-civic-900">#{created.queue_position ?? '—'}</div>
          </div>
          <div>
            <div className="text-[11px] font-bold uppercase text-slate-500">Status</div>
            <div className="mt-2">
              <StatusBadge status={created.status} type="tanker" />
            </div>
          </div>
          <div>
            <div className="text-[11px] font-bold uppercase text-slate-500">Est. Wait</div>
            <div className="mt-1 text-2xl font-extrabold text-sky-700">
              ~{created.estimated_wait_hours ?? '—'}h
            </div>
          </div>
        </div>

        {created.priority_flag && (
          <div className="mt-4 rounded-xl border border-amber-200 bg-amber-50 p-3 text-xs text-amber-900">
            <strong>Priority Flag Applied:</strong> Reason mentions essential/medical need; flagged for expedited review.
          </div>
        )}

        <p className="mt-4 text-[11px] text-slate-500">
          Your phone number is masked publicly ({created.phone_masked}) and visible only to authorized administrators.
        </p>

        <div className="mt-6 flex flex-wrap gap-3">
          <Link
            to={`/tanker-queue?id=${encodeURIComponent(created.request_id)}`}
            className="rounded-xl bg-civic-900 px-5 py-2.5 text-sm font-bold text-white hover:bg-civic-800"
          >
            Track Live Queue
          </Link>
          <button
            onClick={() => {
              setCreated(null);
              setRequesterName('');
              setPhone('');
              setLocationDetails('');
              setPriorityReason('');
            }}
            className="rounded-xl border border-slate-300 bg-white px-5 py-2.5 text-sm font-semibold text-slate-700 hover:bg-slate-50"
          >
            New Request
          </button>
        </div>
      </div>
    );
  }

  return (
    <div className="mx-auto max-w-3xl space-y-6">
      <div>
        <h1 className="text-2xl font-extrabold text-civic-900">Request a Water Tanker</h1>
        <p className="mt-1 text-sm text-slate-600">
          Submit your Karachi area, delivery location, and required gallons to receive a unique Request ID and transparent queue position.
        </p>
      </div>

      {error && (
        <div className="rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-sm font-medium text-rose-800">
          {error}
        </div>
      )}

      <form onSubmit={handleSubmit} className="space-y-5 rounded-3xl border border-slate-200 bg-white p-6 shadow-xs sm:p-8">
        <div className="grid gap-4 sm:grid-cols-2">
          <div>
            <label className="mb-1.5 block text-xs font-bold uppercase text-slate-600">
              Full Name *
            </label>
            <input
              required
              minLength={2}
              value={requesterName}
              onChange={(e) => setRequesterName(e.target.value)}
              placeholder="e.g., Bilal Ahmed"
              className="w-full rounded-xl border border-slate-300 px-3.5 py-2.5 text-sm focus:border-sky-500 focus:outline-none"
            />
          </div>
          <div>
            <label className="mb-1.5 block text-xs font-bold uppercase text-slate-600">
              Phone Number * (masked publicly)
            </label>
            <input
              required
              minLength={7}
              value={phone}
              onChange={(e) => setPhone(e.target.value)}
              placeholder="0300-1234567"
              className="w-full rounded-xl border border-slate-300 px-3.5 py-2.5 text-sm focus:border-sky-500 focus:outline-none"
            />
          </div>
        </div>

        <div className="grid gap-4 sm:grid-cols-2">
          <div>
            <label className="mb-1.5 block text-xs font-bold uppercase text-slate-600">
              Broad Administrative Area *
            </label>
            <select
              value={area}
              onChange={(e) => {
                const next = e.target.value;
                setArea(next);
                const cur = localities.find((l) => l.name.toLowerCase() === locality.trim().toLowerCase());
                if (cur && cur.area !== next) setLocality('');
              }}
              className="w-full rounded-xl border border-slate-300 bg-white px-3.5 py-2.5 text-sm focus:border-sky-500 focus:outline-none"
            >
              {districts.map((d) => (
                <option key={d.name} value={d.name}>
                  {d.name}
                </option>
              ))}
            </select>
          </div>
          <div>
            <label className="mb-1.5 block text-xs font-bold uppercase text-slate-600">
              Water Quantity (Gallons) *
            </label>
            <select
              value={quantity}
              onChange={(e) => setQuantity(Number(e.target.value))}
              className="w-full rounded-xl border border-slate-300 bg-white px-3.5 py-2.5 text-sm focus:border-sky-500 focus:outline-none"
            >
              {[1000, 1500, 2000, 3000, 5000, 6000].map((g) => (
                <option key={g} value={g}>
                  {g.toLocaleString()} Gallons
                </option>
              ))}
            </select>
          </div>
        </div>

        <LocalityAutocomplete
          localities={localities}
          selectedArea={area}
          value={locality}
          onChange={(val, matched) => {
            setLocality(val);
            if (matched) setArea(matched.area);
          }}
          label="Exact Locality / Neighborhood *"
          required
          helperText="Choose a Karachi locality or type a custom neighborhood in English, Urdu, or Roman Urdu."
        />

        <div>
          <label className="mb-1.5 block text-xs font-bold uppercase text-slate-600">
            Street / House / Landmark Address *
          </label>
          <input
            required
            minLength={5}
            value={locationDetails}
            onChange={(e) => setLocationDetails(e.target.value)}
            placeholder="Block, Street, House/Flat No., nearest landmark"
            className="w-full rounded-xl border border-slate-300 px-3.5 py-2.5 text-sm focus:border-sky-500 focus:outline-none"
          />
        </div>

        <div className="grid gap-4 sm:grid-cols-2">
          <div>
            <label className="mb-1.5 block text-xs font-bold uppercase text-slate-600">
              Households Served
            </label>
            <input
              type="number"
              min={1}
              max={500}
              value={households}
              onChange={(e) => setHouseholds(Number(e.target.value) || 1)}
              className="w-full rounded-xl border border-slate-300 px-3.5 py-2.5 text-sm focus:border-sky-500 focus:outline-none"
            />
          </div>
          <div>
            <label className="mb-1.5 block text-xs font-bold uppercase text-slate-600">
              Priority Note (optional)
            </label>
            <input
              value={priorityReason}
              onChange={(e) => setPriorityReason(e.target.value)}
              placeholder="e.g., Medical clinic, school, 5 days no supply"
              className="w-full rounded-xl border border-slate-300 px-3.5 py-2.5 text-sm focus:border-sky-500 focus:outline-none"
            />
          </div>
        </div>

        <div className="flex items-start gap-2 rounded-xl bg-sky-50 p-3.5 text-xs text-civic-900">
          <Droplets className="mt-0.5 h-4 w-4 shrink-0 text-sky-600" />
          <span>
            Queue order is calculated transparently: <strong>Dispatched/Approved → Priority-flagged essential requests → FIFO timestamp</strong>.
          </span>
        </div>

        <button
          type="submit"
          disabled={submitting}
          className="flex w-full items-center justify-center gap-2 rounded-xl bg-civic-900 px-5 py-3.5 text-sm font-extrabold text-white shadow hover:bg-civic-800 disabled:opacity-60"
        >
          {submitting ? <Loader2 className="h-4 w-4 animate-spin" /> : <Truck className="h-4 w-4" />}
          {submitting ? 'Submitting Request…' : 'Submit Tanker Request'}
        </button>
      </form>
    </div>
  );
};
