import React, { useEffect, useRef, useState } from 'react';
import { Loader2, MapPin, Search, X } from 'lucide-react';
import { api } from '../api/client';
import type { PlaceSearchResult } from '../types';

interface GoogleMapsLocationSearchProps {
  value: string;
  onSelect: (result: PlaceSearchResult) => void;
  onManualChange?: (text: string) => void;
  placeholder?: string;
}

export const GoogleMapsLocationSearch: React.FC<GoogleMapsLocationSearchProps> = ({
  value,
  onSelect,
  onManualChange,
  placeholder = 'Search any Karachi place: Islamia College, Gurumandir, Bonni Masjid, Tariq Road, PECHS Block 2...',
}) => {
  const [query, setQuery] = useState(value);
  const [results, setResults] = useState<PlaceSearchResult[]>([]);
  const [loading, setLoading] = useState(false);
  const [open, setOpen] = useState(false);
  const [searched, setSearched] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [source, setSource] = useState<string | null>(null);
  const wrapperRef = useRef<HTMLDivElement | null>(null);
  const skipNextFetch = useRef(false);

  useEffect(() => {
    const handleOutside = (e: MouseEvent) => {
      if (wrapperRef.current && !wrapperRef.current.contains(e.target as Node)) {
        setOpen(false);
      }
    };
    document.addEventListener('mousedown', handleOutside);
    return () => document.removeEventListener('mousedown', handleOutside);
  }, []);

  useEffect(() => {
    if (skipNextFetch.current) {
      skipNextFetch.current = false;
      return;
    }
    const clean = query.trim();
    if (clean.length < 2) {
      setResults([]);
      setSearched(false);
      setError(null);
      return;
    }

    let cancelled = false;
    const timer = window.setTimeout(async () => {
      setLoading(true);
      setError(null);
      try {
        const res = await api.searchPlaces(clean, 8);
        if (!cancelled) {
          setResults(res.results || []);
          setSource(res.source || null);
          setError(res.error || null);
          setSearched(true);
          setOpen(true);
        }
      } catch (err) {
        if (!cancelled) {
          setResults([]);
          setSearched(true);
          setError(err instanceof Error ? err.message : 'Location search failed. You can still pin manually.');
          setOpen(true);
        }
      } finally {
        if (!cancelled) setLoading(false);
      }
    }, 350);

    return () => {
      cancelled = true;
      window.clearTimeout(timer);
    };
  }, [query]);

  const handleSelect = (item: PlaceSearchResult) => {
    skipNextFetch.current = true;
    setQuery(item.place_name);
    setOpen(false);
    onSelect(item);
  };

  return (
    <div ref={wrapperRef} className="relative">
      <div className="mb-1.5 flex items-center justify-between gap-2">
        <label className="text-xs font-bold uppercase tracking-wide text-civic-900">
          Search Any Place in Karachi (Google Maps-style)
        </label>
        <span className="text-[10px] font-medium text-slate-500">
          OpenStreetMap · Karachi bounded
        </span>
      </div>

      <div className="relative">
        <Search className="pointer-events-none absolute left-3.5 top-1/2 h-4 w-4 -translate-y-1/2 text-sky-600" />
        <input
          type="text"
          value={query}
          onFocus={() => {
            if (results.length > 0 || searched) setOpen(true);
          }}
          onChange={(e) => {
            const val = e.target.value;
            setQuery(val);
            if (onManualChange) onManualChange(val);
          }}
          placeholder={placeholder}
          className="w-full rounded-xl border-2 border-sky-200 bg-white py-2.5 pl-10 pr-16 text-sm shadow-xs transition focus:border-sky-500 focus:outline-none focus:ring-2 focus:ring-sky-100"
        />
        <div className="absolute right-2.5 top-1/2 flex -translate-y-1/2 items-center gap-1">
          {loading && <Loader2 className="h-4 w-4 animate-spin text-sky-600" />}
          {query && (
            <button
              type="button"
              onClick={() => {
                skipNextFetch.current = true;
                setQuery('');
                setResults([]);
                setSearched(false);
                setError(null);
                setOpen(false);
                if (onManualChange) onManualChange('');
              }}
              className="rounded-lg p-1 text-slate-400 hover:bg-slate-100 hover:text-slate-600"
              aria-label="Clear place search"
            >
              <X className="h-4 w-4" />
            </button>
          )}
        </div>
      </div>

      <p className="mt-1 text-[11px] text-slate-500">
        Search neighborhoods, roads, blocks, colleges, mosques, hospitals, markets, or landmarks (English, Urdu, or Roman Urdu).
      </p>

      {open && (loading || searched || error) && (
        <div className="absolute left-0 right-0 z-50 mt-1.5 max-h-80 overflow-y-auto rounded-2xl border border-slate-200 bg-white shadow-xl">
          {loading && results.length === 0 && (
            <div className="flex items-center justify-center gap-2 px-4 py-5 text-xs text-slate-500">
              <Loader2 className="h-4 w-4 animate-spin text-sky-600" />
              Searching Karachi places…
            </div>
          )}

          {error && (
            <div className="border-b border-amber-100 bg-amber-50 px-3.5 py-2 text-[11px] text-amber-900">
              {error}
            </div>
          )}

          {results.length > 0 && (
            <div className="divide-y divide-slate-100">
              {results.map((item, idx) => (
                <button
                  key={`${item.place_name}-${item.latitude}-${item.longitude}-${idx}`}
                  type="button"
                  onClick={() => handleSelect(item)}
                  className="flex w-full items-start gap-3 px-3.5 py-2.5 text-left transition hover:bg-sky-50"
                >
                  <div className="mt-0.5 rounded-lg bg-sky-100 p-1.5 text-civic-900">
                    <MapPin className="h-3.5 w-3.5" />
                  </div>
                  <div className="min-w-0 flex-1">
                    <div className="flex flex-wrap items-center gap-1.5">
                      <span className="text-xs font-bold text-slate-900">{item.place_name}</span>
                      <span className="rounded bg-slate-100 px-1.5 py-0.5 text-[10px] font-medium text-slate-600">
                        {item.place_type}
                      </span>
                    </div>
                    <div className="mt-0.5 truncate text-[11px] text-slate-600">
                      {item.subtitle || `${item.locality}, ${item.area}`}
                    </div>
                  </div>
                  <span className="shrink-0 text-[10px] font-semibold text-sky-700">
                    {item.source === 'nominatim' ? 'OSM' : 'Local'}
                  </span>
                </button>
              ))}
            </div>
          )}

          {!loading && searched && results.length === 0 && (
            <div className="px-4 py-4 text-center text-xs text-slate-600">
              <div className="font-semibold text-slate-800">
                No matching Karachi place found for &ldquo;{query.trim()}&rdquo;
              </div>
              <div className="mt-1 text-[11px] text-slate-500">
                No problem — you can keep this text as your manual landmark/street entry and pin the exact spot on the map below.
              </div>
            </div>
          )}

          {results.length > 0 && source && (
            <div className="border-t border-slate-100 bg-slate-50 px-3.5 py-1.5 text-[10px] text-slate-400">
              Results bounded to Karachi, Pakistan ({source === 'local_lookup' ? 'local fallback' : 'OpenStreetMap Nominatim'})
            </div>
          )}
        </div>
      )}
    </div>
  );
};
