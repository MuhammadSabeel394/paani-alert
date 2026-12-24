import type {
  AIAnalysis,
  AnalyticsData,
  AssistantResponse,
  AuditLog,
  DuplicateCandidate,
  HealthInfo,
  Incident,
  IncidentListResponse,
  IncidentSummary,
  KarachiArea,
  KarachiDistrict,
  KarachiLocality,
  MediaLimits,
  PlaceSearchResponse,
  ReverseGeocodeResult,
  TankerQueueResponse,
  TankerRequest,
  User,
} from '../types';

const TOKEN_KEY = 'paani_alert_token';

/**
 * Base URL for the separately hosted FastAPI backend.
 * Leave empty in local development (Vite proxy) or single-server FastAPI mode.
 * Set VITE_API_BASE_URL in Vercel (no trailing slash), e.g. https://paani-alert-api.onrender.com
 */
export const API_BASE_URL = (import.meta.env.VITE_API_BASE_URL || '').trim().replace(/\/+$/, '');

export function apiUrl(path: string): string {
  if (!path) return path;
  if (/^https?:\/\//i.test(path)) return path;
  const normalized = path.startsWith('/') ? path : `/${path}`;
  return API_BASE_URL ? `${API_BASE_URL}${normalized}` : normalized;
}

export function resolveMediaUrl(path?: string | null): string | null {
  if (!path) return null;
  if (/^(https?:|data:|blob:)/i.test(path)) return path;
  return apiUrl(path);
}

export function getStoredToken(): string | null {
  return localStorage.getItem(TOKEN_KEY);
}

export function setStoredToken(token: string | null): void {
  if (token) {
    localStorage.setItem(TOKEN_KEY, token);
  } else {
    localStorage.removeItem(TOKEN_KEY);
  }
}

async function request<T>(path: string, options: RequestInit = {}): Promise<T> {
  const token = getStoredToken();
  const headers = new Headers(options.headers);
  if (token) {
    headers.set('Authorization', `Bearer ${token}`);
  }
  if (!(options.body instanceof FormData) && options.body && !headers.has('Content-Type')) {
    headers.set('Content-Type', 'application/json');
  }

  const res = await fetch(apiUrl(path), { ...options, headers });
  if (!res.ok) {
    let detail = `Request failed (${res.status})`;
    try {
      const data = await res.json();
      detail = data.detail || detail;
    } catch {
      // ignore non-JSON
    }
    throw new Error(typeof detail === 'string' ? detail : JSON.stringify(detail));
  }
  return res.json() as Promise<T>;
}

function uploadWithProgress<T>(
  path: string,
  formData: FormData,
  onProgress?: (pct: number) => void
): Promise<T> {
  return new Promise((resolve, reject) => {
    const xhr = new XMLHttpRequest();
    xhr.open('POST', apiUrl(path), true);
    const token = getStoredToken();
    if (token) {
      xhr.setRequestHeader('Authorization', `Bearer ${token}`);
    }
    xhr.upload.onprogress = (ev) => {
      if (onProgress && ev.lengthComputable) {
        onProgress(Math.min(100, Math.round((ev.loaded / ev.total) * 100)));
      }
    };
    xhr.onload = () => {
      let parsed: unknown = null;
      try {
        parsed = JSON.parse(xhr.responseText);
      } catch {
        // non-JSON
      }
      if (xhr.status >= 200 && xhr.status < 300) {
        resolve(parsed as T);
      } else {
        const detail =
          parsed && typeof parsed === 'object' && 'detail' in parsed
            ? (parsed as { detail?: unknown }).detail
            : `Upload failed (${xhr.status})`;
        reject(new Error(typeof detail === 'string' ? detail : JSON.stringify(detail)));
      }
    };
    xhr.onerror = () => reject(new Error('Network error while uploading media.'));
    xhr.send(formData);
  });
}

export const api = {
  health: () => request<HealthInfo>('/api/health'),
  areas: () =>
    request<{
      districts: KarachiDistrict[];
      localities: KarachiLocality[];
      areas: KarachiArea[];
      media_limits?: MediaLimits;
      geocoding_provider?: string;
    }>('/api/incidents/meta/areas'),
  searchPlaces: (q: string, limit = 8) =>
    request<PlaceSearchResponse>(
      `/api/incidents/search-places?q=${encodeURIComponent(q)}&limit=${encodeURIComponent(limit)}`
    ),
  reverseGeocode: (lat: number, lng: number) =>
    request<ReverseGeocodeResult>(
      `/api/incidents/reverse-geocode?lat=${encodeURIComponent(lat)}&lng=${encodeURIComponent(lng)}`
    ),

  // Auth
  login: (email: string, password: string) =>
    request<{ access_token: string; user: User }>('/api/auth/login', {
      method: 'POST',
      body: JSON.stringify({ email, password }),
    }),
  register: (payload: { full_name: string; email: string; phone?: string; password: string }) =>
    request<{ access_token: string; user: User }>('/api/auth/register', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  me: () => request<User>('/api/auth/me'),

  // Incidents
  listIncidents: (params: Record<string, string | undefined> = {}) => {
    const q = new URLSearchParams();
    Object.entries(params).forEach(([k, v]) => {
      if (v && v !== 'all') q.set(k, v);
    });
    const qs = q.toString();
    return request<IncidentListResponse>(`/api/incidents${qs ? `?${qs}` : ''}`);
  },
  trackIncident: (complaintId: string) =>
    request<Incident>(`/api/incidents/track/${encodeURIComponent(complaintId.trim())}`),
  analyzePreview: (formData: FormData, onProgress?: (pct: number) => void) =>
    uploadWithProgress<AIAnalysis>('/api/incidents/analyze-preview', formData, onProgress),
  checkDuplicates: (params: {
    latitude: number;
    longitude: number;
    title: string;
    description: string;
    category: string;
  }) => {
    const q = new URLSearchParams({
      latitude: String(params.latitude),
      longitude: String(params.longitude),
      title: params.title,
      description: params.description,
      category: params.category,
    });
    return request<DuplicateCandidate[]>(`/api/incidents/check-duplicates?${q.toString()}`);
  },
  createIncident: (formData: FormData, onProgress?: (pct: number) => void) =>
    uploadWithProgress<Incident>('/api/incidents', formData, onProgress),
  getSummary: () => request<IncidentSummary>('/api/incidents/summary'),

  // Tankers
  requestTanker: (payload: {
    requester_name: string;
    phone: string;
    area: string;
    locality?: string;
    location_details: string;
    quantity_gallons: number;
    household_count: number;
    priority_reason?: string;
    latitude?: number | null;
    longitude?: number | null;
  }) =>
    request<TankerRequest>('/api/tankers', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  getTankerQueue: (area?: string) => {
    const q = new URLSearchParams({ include_completed: 'true' });
    if (area && area !== 'all') q.set('area', area);
    return request<TankerQueueResponse>(`/api/tankers/queue?${q.toString()}`);
  },
  trackTanker: (requestId: string) =>
    request<TankerRequest>(`/api/tankers/track/${encodeURIComponent(requestId.trim())}`),

  // Assistant
  chatAssistant: (payload: {
    message: string;
    history: Array<{ role: 'user' | 'assistant'; content: string }>;
    preferred_language?: 'auto' | 'en' | 'ur' | 'roman_ur';
  }) =>
    request<AssistantResponse>('/api/assistant/chat', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),

  // Analytics
  analytics: () => request<AnalyticsData>('/api/analytics'),

  // Admin
  adminOverview: (params: Record<string, string | undefined> = {}) => {
    const q = new URLSearchParams();
    Object.entries(params).forEach(([k, v]) => {
      if (v && v !== 'all') q.set(k, v);
    });
    const qs = q.toString();
    return request<{
      counts: Record<string, number>;
      incidents: Incident[];
      tankers: TankerRequest[];
      audit_logs: AuditLog[];
    }>(`/api/admin/overview${qs ? `?${qs}` : ''}`);
  },
  adminUpdateIncident: (
    complaintId: string,
    payload: {
      status?: string;
      is_verified?: boolean;
      urgency_level?: string;
      admin_notes?: string;
      category_decision?: 'confirm_ai' | 'reject_ai';
      category_review_note?: string;
    }
  ) =>
    request<Incident>(`/api/admin/incidents/${encodeURIComponent(complaintId)}`, {
      method: 'PATCH',
      body: JSON.stringify(payload),
    }),
  adminUpdateTanker: (
    requestId: string,
    payload: {
      status?: string;
      assigned_tanker_code?: string;
      admin_notes?: string;
      priority_flag?: boolean;
      estimated_delivery_hours?: number;
    }
  ) =>
    request<TankerRequest>(`/api/admin/tankers/${encodeURIComponent(requestId)}`, {
      method: 'PATCH',
      body: JSON.stringify(payload),
    }),
  adminAiSummary: () => request<IncidentSummary>('/api/admin/ai-summary'),
};
