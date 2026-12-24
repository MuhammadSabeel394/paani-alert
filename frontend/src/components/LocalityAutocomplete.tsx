import React, { useEffect, useMemo, useRef, useState } from 'react';
import { ChevronDown, MapPin, PlusCircle, Search, X } from 'lucide-react';
import type { KarachiLocality } from '../types';

interface LocalityAutocompleteProps {
  localities: KarachiLocality[];
  selectedArea: string;
  value: string;
  onChange: (locality: string, matched?: KarachiLocality) => void;
  placeholder?: string;
  required?: boolean;
  label?: string;
  helperText?: string;
}

export const LocalityAutocomplete: React.FC<LocalityAutocompleteProps> = ({
  localities,
  selectedArea,
  value,
  onChange,
  placeholder = 'Search locality, neighborhood, or type custom (English / اردو / Roman Urdu)',
  required = false,
  label,
  helperText,
}) => {
  const [open, setOpen] = useState(false);
  const [query, setQuery] = useState(value);
  const wrapperRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    setQuery(value);
  }, [value]);

  useEffect(() => {
    const handleOutside = (e: MouseEvent) => {
      if (wrapperRef.current && !wrapperRef.current.contains(e.target as Node)) {
        setOpen(false);
      }
    };
    document.addEventListener('mousedown', handleOutside);
    return () => document.removeEventListener('mousedown', handleOutside);
  }, []);

  const { inArea, otherAreas, exactMatch } = useMemo(() => {
    const q = query.trim().toLowerCase();
    const matches = localities.filter((loc) => {
      if (!q) return true;
      if (loc.name.toLowerCase().includes(q)) return true;
      if (loc.area.toLowerCase().includes(q)) return true;
      return (loc.keywords || []).some((k) => k.toLowerCase().includes(q));
    });

    const exact = localities.find((l) => l.name.toLowerCase() === q);
    const inDist = matches.filter((l) => !selectedArea || l.area === selectedArea);
    const others = matches.filter((l) => selectedArea && l.area !== selectedArea);
    return {
      inArea: inDist.slice(0, 30),
      otherAreas: others.slice(0, 20),
      exactMatch: exact,
    };
  }, [localities, query, selectedArea]);

  const handleSelectPredefined = (loc: KarachiLocality) => {
    setQuery(loc.name);
    onChange(loc.name, loc);
    setOpen(false);
  };

  const handleUseCustom = (customText: string) => {
    const clean = customText.trim();
    if (!clean) return;
    setQuery(clean);
    onChange(clean, undefined);
    setOpen(false);
  };

  const isCustomValue = Boolean(value.trim()) && !localities.some((l) => l.name.toLowerCase() === value.trim().toLowerCase());

  return (
    <div ref={wrapperRef} className="relative">
      {label && (
        <div className="mb-1.5 flex items-center justify-between gap-2">
          <label className="text-xs font-bold uppercase tracking-wide text-slate-600">{label}</label>
          {isCustomValue && (
            <span className="rounded-full bg-amber-100 px-2 py-0.5 text-[10px] font-bold text-amber-800">
              Custom Locality
            </span>
          )}
        </div>
      )}

      <div className="relative">
        <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
        <input
          type="text"
          required={required}
          value={query}
          onFocus={() => setOpen(true)}
          onChange={(e) => {
            const val = e.target.value;
            setQuery(val);
            onChange(val, undefined);
            setOpen(true);
          }}
          placeholder={placeholder}
          className="w-full rounded-xl border border-slate-300 bg-white py-2.5 pl-9 pr-14 text-sm focus:border-sky-500 focus:outline-none focus:ring-2 focus:ring-sky-200"
        />
        <div className="absolute right-2 top-1/2 flex -translate-y-1/2 items-center gap-0.5">
          {query && (
            <button
              type="button"
              onClick={() => {
                setQuery('');
                onChange('', undefined);
                setOpen(true);
              }}
              className="rounded p-1 text-slate-400 hover:bg-slate-100 hover:text-slate-600"
              aria-label="Clear locality"
            >
              <X className="h-3.5 w-3.5" />
            </button>
          )}
          <button
            type="button"
            onClick={() => setOpen((o) => !o)}
            className="rounded p-1 text-slate-400 hover:bg-slate-100 hover:text-slate-600"
            aria-label="Toggle locality list"
          >
            <ChevronDown className="h-4 w-4" />
          </button>
        </div>
      </div>

      {helperText && <p className="mt-1 text-[11px] text-slate-500">{helperText}</p>}

      {open && (
        <div className="absolute left-0 right-0 z-50 mt-1.5 max-h-72 overflow-y-auto rounded-2xl border border-slate-200 bg-white shadow-xl">
          {query.trim().length > 0 && !exactMatch && (
            <button
              type="button"
              onClick={() => handleUseCustom(query)}
              className="flex w-full items-center gap-2 border-b border-slate-100 bg-amber-50/80 px-3.5 py-2.5 text-left text-xs font-semibold text-amber-900 hover:bg-amber-100"
            >
              <PlusCircle className="h-4 w-4 shrink-0 text-amber-600" />
              <span>
                Use <strong>&ldquo;{query.trim()}&rdquo;</strong> as custom locality
              </span>
            </button>
          )}

          {inArea.length > 0 && (
            <div>
              <div className="sticky top-0 bg-slate-50 px-3.5 py-1.5 text-[10px] font-bold uppercase tracking-wider text-slate-500">
                {selectedArea ? `In ${selectedArea}` : 'Karachi Localities'} ({inArea.length})
              </div>
              {inArea.map((loc) => (
                <button
                  key={`${loc.area}-${loc.name}`}
                  type="button"
                  onClick={() => handleSelectPredefined(loc)}
                  className={`flex w-full items-center justify-between gap-2 px-3.5 py-2 text-left text-xs hover:bg-sky-50 ${
                    value.toLowerCase() === loc.name.toLowerCase() ? 'bg-sky-50 font-bold text-civic-900' : 'text-slate-700'
                  }`}
                >
                  <span className="flex items-center gap-2">
                    <MapPin className="h-3.5 w-3.5 shrink-0 text-sky-600" />
                    <span>{loc.name}</span>
                  </span>
                  <span className="text-[10px] font-medium text-slate-400">{loc.area}</span>
                </button>
              ))}
            </div>
          )}

          {otherAreas.length > 0 && (
            <div>
              <div className="sticky top-0 border-t border-slate-100 bg-slate-50 px-3.5 py-1.5 text-[10px] font-bold uppercase tracking-wider text-slate-500">
                Other Karachi Areas ({otherAreas.length})
              </div>
              {otherAreas.map((loc) => (
                <button
                  key={`${loc.area}-${loc.name}`}
                  type="button"
                  onClick={() => handleSelectPredefined(loc)}
                  className="flex w-full items-center justify-between gap-2 px-3.5 py-2 text-left text-xs text-slate-700 hover:bg-sky-50"
                >
                  <span className="flex items-center gap-2">
                    <MapPin className="h-3.5 w-3.5 shrink-0 text-slate-400" />
                    <span>{loc.name}</span>
                  </span>
                  <span className="text-[10px] font-medium text-sky-700">{loc.area}</span>
                </button>
              ))}
            </div>
          )}

          {inArea.length === 0 && otherAreas.length === 0 && query.trim().length === 0 && (
            <div className="px-3.5 py-4 text-center text-xs text-slate-500">
              Start typing to search or enter a custom locality.
            </div>
          )}
        </div>
      )}
    </div>
  );
};
