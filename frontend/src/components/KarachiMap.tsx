import React, { useEffect, useRef } from 'react';
import L from 'leaflet';
import { resolveMediaUrl } from '../api/client';
import { CATEGORY_LABELS, STATUS_LABELS, type Incident } from '../types';

const KARACHI_CENTER: [number, number] = [24.89, 67.06];

const STATUS_COLORS: Record<string, string> = {
  new: '#e11d48',
  in_progress: '#d97706',
  fixed: '#059669',
};

function createMarkerIcon(status: string, isUrgent: boolean) {
  const color = STATUS_COLORS[status] || '#0284c7';
  const ring = isUrgent && status !== 'fixed' ? 'box-shadow: 0 0 0 5px rgba(225,29,72,0.22);' : '';
  return L.divIcon({
    className: 'custom-paani-pin',
    html: `<div style="width:22px;height:22px;border-radius:50% 50% 50% 0;background:${color};transform:rotate(-45deg);border:2.5px solid #fff;${ring}display:flex;align-items:center;justify-content:center;">
             <div style="width:7px;height:7px;background:#fff;border-radius:50%;transform:rotate(45deg);"></div>
           </div>`,
    iconSize: [24, 24],
    iconAnchor: [12, 24],
    popupAnchor: [0, -24],
  });
}

function escapeHtml(str: string): string {
  return str
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;');
}

interface MapViewProps {
  incidents: Incident[];
  selectedId?: string | null;
  onSelectIncident?: (incident: Incident) => void;
  focusCoords?: [number, number] | null;
  height?: string;
}

export const KarachiIncidentMap: React.FC<MapViewProps> = ({
  incidents,
  selectedId,
  onSelectIncident,
  focusCoords,
  height = '540px',
}) => {
  const containerRef = useRef<HTMLDivElement | null>(null);
  const mapRef = useRef<L.Map | null>(null);
  const markersRef = useRef<L.LayerGroup | null>(null);

  useEffect(() => {
    if (!containerRef.current || mapRef.current) return;
    const map = L.map(containerRef.current, {
      center: KARACHI_CENTER,
      zoom: 12,
      zoomControl: true,
    });
    L.tileLayer('https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png', {
      attribution: '&copy; OpenStreetMap contributors',
      maxZoom: 19,
    }).addTo(map);
    markersRef.current = L.layerGroup().addTo(map);
    mapRef.current = map;

    return () => {
      map.remove();
      mapRef.current = null;
      markersRef.current = null;
    };
  }, []);

  useEffect(() => {
    const map = mapRef.current;
    const group = markersRef.current;
    if (!map || !group) return;
    group.clearLayers();

    incidents.forEach((inc) => {
      const marker = L.marker([inc.latitude, inc.longitude], {
        icon: createMarkerIcon(inc.status, inc.urgency_level === 'critical' || inc.urgency_level === 'high'),
      });

      const statusBg =
        inc.status === 'new' ? '#ffe4e6' : inc.status === 'in_progress' ? '#fef3c7' : '#d1fae5';
      const statusFg =
        inc.status === 'new' ? '#be123c' : inc.status === 'in_progress' ? '#92400e' : '#065f46';

      const resolvedPhoto = resolveMediaUrl(inc.photo_url);
      const imgHtml = resolvedPhoto
        ? `<img src="${escapeHtml(resolvedPhoto)}" alt="Incident" style="width:100%;height:132px;object-fit:cover;display:block;" />`
        : `<div style="height:64px;background:linear-gradient(135deg,#0B2D5C,#0EA5E9);color:#fff;display:flex;align-items:center;justify-content:center;font-size:12px;font-weight:600;">No Photo Uploaded</div>`;

      const isVisionOk = inc.ai_analysis?.ai_source === 'gemini' && Boolean(inc.ai_analysis?.vision_available);
      const aiTag = inc.ai_analysis
        ? inc.ai_analysis.ai_source === 'gemini'
          ? isVisionOk
            ? 'Gemini Vision'
            : 'Gemini Text'
          : inc.ai_analysis.ai_source === 'groq_text'
          ? 'Groq Text Fallback'
          : 'Heuristic Fallback'
        : '';
      const aiSummary = inc.ai_analysis
        ? `<div style="margin-top:8px;padding:7px 9px;background:#f0f9ff;border:1px solid #bae6fd;border-radius:8px;font-size:11px;color:#0c4a6e;">
             <strong>${escapeHtml(aiTag)}:</strong>
             ${escapeHtml(inc.ai_analysis.severity_category.toUpperCase())} (est., unverified) · Score ${inc.ai_analysis.urgency_score}/100<br/>
             ${!isVisionOk ? '<span style="font-size:10px;color:#92400e;font-weight:600;">Visual inspection: Not performed</span><br/>' : ''}
             <span>${escapeHtml(inc.ai_analysis.explanation.slice(0, 120))}${inc.ai_analysis.explanation.length > 120 ? '…' : ''}</span>
           </div>`
        : '';

      const popupHtml = `
        <div style="font-family:Inter,sans-serif;color:#0f172a;">
          ${imgHtml}
          <div style="padding:12px;">
            <div style="display:flex;align-items:center;justify-content:space-between;gap:6px;margin-bottom:4px;">
              <span style="font-size:11px;font-weight:700;color:#0B2D5C;">${escapeHtml(inc.complaint_id)}</span>
              <span style="font-size:10px;font-weight:700;padding:2px 8px;border-radius:999px;background:${statusBg};color:${statusFg};">
                ${escapeHtml(STATUS_LABELS[inc.status] || inc.status)}
              </span>
            </div>
            <div style="font-size:13px;font-weight:700;line-height:1.3;margin-bottom:4px;">${escapeHtml(inc.title)}</div>
            <div style="font-size:11px;color:#475569;margin-bottom:4px;">
              ${
                inc.place_name && inc.place_name !== inc.locality
                  ? `<strong>${escapeHtml(inc.place_name)}</strong> · `
                  : ''
              }<strong>${escapeHtml(inc.locality || inc.area)}</strong>${
                inc.locality && inc.locality !== inc.area ? ` (${escapeHtml(inc.area)})` : ''
              } · ${escapeHtml(CATEGORY_LABELS[inc.category] || inc.category)}
              ${inc.address_hint ? `<br/><span style="color:#64748b;">${escapeHtml(inc.address_hint)}</span>` : ''}
            </div>
            <div style="font-size:11.5px;color:#334155;line-height:1.4;">
              ${escapeHtml(inc.description.slice(0, 115))}${inc.description.length > 115 ? '…' : ''}
            </div>
            ${aiSummary}
            ${
              inc.is_demo_data
                ? `<div style="margin-top:6px;font-size:10px;color:#64748b;">Demo evaluation record${inc.location_masked ? ' · Privacy-masked coords' : ''}</div>`
                : ''
            }
          </div>
        </div>
      `;

      marker.bindPopup(popupHtml, {
        maxWidth: 300,
        autoPan: true,
        autoPanPaddingTopLeft: L.point(24, 36),
        autoPanPaddingBottomRight: L.point(24, 24),
      });
      marker.on('click', () => {
        if (onSelectIncident) onSelectIncident(inc);
      });
      marker.addTo(group);

      if (selectedId && inc.complaint_id === selectedId) {
        marker.openPopup();
        map.setView([inc.latitude, inc.longitude], 14, { animate: true });
      }
    });
  }, [incidents, selectedId, onSelectIncident]);

  useEffect(() => {
    if (focusCoords && mapRef.current) {
      mapRef.current.setView(focusCoords, 13, { animate: true });
    }
  }, [focusCoords]);

  return (
    <div
      ref={containerRef}
      style={{ height }}
      className="w-full overflow-hidden rounded-2xl border border-slate-200 bg-slate-100 shadow-sm"
    />
  );
};

interface PickerProps {
  latitude: number;
  longitude: number;
  onChange: (lat: number, lng: number, source: 'map_pin') => void;
  height?: string;
}

export const KarachiLocationPicker: React.FC<PickerProps> = ({
  latitude,
  longitude,
  onChange,
  height = '300px',
}) => {
  const containerRef = useRef<HTMLDivElement | null>(null);
  const mapRef = useRef<L.Map | null>(null);
  const markerRef = useRef<L.Marker | null>(null);

  useEffect(() => {
    if (!containerRef.current || mapRef.current) return;
    const map = L.map(containerRef.current, {
      center: [latitude, longitude],
      zoom: 13,
    });
    L.tileLayer('https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png', {
      attribution: '&copy; OpenStreetMap contributors',
      maxZoom: 19,
    }).addTo(map);

    const marker = L.marker([latitude, longitude], {
      draggable: true,
      icon: createMarkerIcon('new', true),
    }).addTo(map);

    marker.on('dragend', () => {
      const pos = marker.getLatLng();
      onChange(Number(pos.lat.toFixed(5)), Number(pos.lng.toFixed(5)), 'map_pin');
    });

    map.on('click', (e: L.LeafletMouseEvent) => {
      const lat = Number(e.latlng.lat.toFixed(5));
      const lng = Number(e.latlng.lng.toFixed(5));
      marker.setLatLng([lat, lng]);
      onChange(lat, lng, 'map_pin');
    });

    mapRef.current = map;
    markerRef.current = marker;

    return () => {
      map.remove();
      mapRef.current = null;
      markerRef.current = null;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  useEffect(() => {
    if (markerRef.current && mapRef.current) {
      markerRef.current.setLatLng([latitude, longitude]);
      mapRef.current.panTo([latitude, longitude], { animate: true });
    }
  }, [latitude, longitude]);

  return (
    <div
      ref={containerRef}
      style={{ height }}
      className="w-full overflow-hidden rounded-xl border border-slate-300 bg-slate-100"
    />
  );
};
