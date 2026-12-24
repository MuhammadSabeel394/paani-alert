import React, { useEffect, useRef, useState } from 'react';
import { Link } from 'react-router-dom';
import {
  AlertTriangle,
  Camera,
  CheckCircle2,
  Crosshair,
  Film,
  Loader2,
  MapPin,
  Sparkles,
  Trash2,
  Upload,
} from 'lucide-react';
import { api } from '../api/client';
import {
  CATEGORY_LABELS,
  type AIAnalysis,
  type DuplicateCandidate,
  type Incident,
  type KarachiDistrict,
  type KarachiLocality,
  type MediaLimits,
  type PlaceSearchResult,
  type ReverseGeocodeResult,
} from '../types';
import { KarachiLocationPicker } from '../components/KarachiMap';
import { GoogleMapsLocationSearch } from '../components/GoogleMapsLocationSearch';
import { LocalityAutocomplete } from '../components/LocalityAutocomplete';
import { MediaGallery } from '../components/MediaGallery';
import { AIAssessmentPanel } from '../components/AIAssessmentPanel';
import { PriorityBreakdownCard } from '../components/PriorityBreakdown';

const FALLBACK_DISTRICTS: KarachiDistrict[] = [
  { name: 'Karachi East', short_name: 'East', lat: 24.906, lng: 67.088 },
  { name: 'Karachi Central', short_name: 'Central', lat: 24.933, lng: 67.048 },
  { name: 'Karachi South', short_name: 'South', lat: 24.842, lng: 67.022 },
  { name: 'Karachi West', short_name: 'West', lat: 24.962, lng: 66.988 },
  { name: 'Korangi', short_name: 'Korangi', lat: 24.845, lng: 67.152 },
  { name: 'Malir', short_name: 'Malir', lat: 24.894, lng: 67.21 },
  { name: 'Keamari', short_name: 'Keamari', lat: 24.879, lng: 66.942 },
];

const DEFAULT_MEDIA_LIMITS: MediaLimits = {
  max_images: 5,
  max_image_mb: 8,
  max_videos: 1,
  max_video_mb: 35,
  max_video_duration_seconds: 90,
  video_frames_to_analyze: 4,
};

const ALLOWED_IMAGE_EXTS = ['.jpg', '.jpeg', '.png', '.webp'];
const ALLOWED_VIDEO_EXTS = ['.mp4', '.mov'];

interface SelectedImage {
  id: string;
  file: File;
  previewUrl: string;
}

function formatBytes(bytes: number): string {
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

export const ReportPage: React.FC = () => {
  const [districts, setDistricts] = useState<KarachiDistrict[]>(FALLBACK_DISTRICTS);
  const [localities, setLocalities] = useState<KarachiLocality[]>([]);
  const [limits, setLimits] = useState<MediaLimits>(DEFAULT_MEDIA_LIMITS);

  const [title, setTitle] = useState('');
  const [description, setDescription] = useState('');
  const [category, setCategory] = useState('water_leakage');

  // 5-tier location hierarchy
  const [searchText, setSearchText] = useState('');
  const [area, setArea] = useState('Karachi East');
  const [locality, setLocality] = useState('Gurumandir');
  const [placeName, setPlaceName] = useState('');
  const [addressHint, setAddressHint] = useState('');
  const [latitude, setLatitude] = useState(24.8816);
  const [longitude, setLongitude] = useState(67.0372);
  const [locationSource, setLocationSource] = useState<'gps' | 'map_pin' | 'area_center' | 'search'>('map_pin');
  const [geoSuggestion, setGeoSuggestion] = useState<ReverseGeocodeResult | null>(null);
  const [revLoading, setRevLoading] = useState(false);

  const [affectedPeople, setAffectedPeople] = useState(50);
  const [reporterName, setReporterName] = useState('');
  const [reporterContact, setReporterContact] = useState('');
  const [hideExact, setHideExact] = useState(true);

  // Media attachments (multiple images + optional video)
  const [images, setImages] = useState<SelectedImage[]>([]);
  const [videoFile, setVideoFile] = useState<File | null>(null);
  const [videoPreviewUrl, setVideoPreviewUrl] = useState<string | null>(null);
  const [videoDuration, setVideoDuration] = useState<number | null>(null);
  const [mediaError, setMediaError] = useState<string | null>(null);
  const videoInputRef = useRef<HTMLInputElement | null>(null);

  const [analyzing, setAnalyzing] = useState(false);
  const [uploadProgress, setUploadProgress] = useState<number | null>(null);
  const [analysis, setAnalysis] = useState<AIAnalysis | null>(null);
  const [duplicates, setDuplicates] = useState<DuplicateCandidate[]>([]);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [gpsLoading, setGpsLoading] = useState(false);
  const [submitted, setSubmitted] = useState<Incident | null>(null);

  useEffect(() => {
    api
      .areas()
      .then((r) => {
        if (r.districts?.length) setDistricts(r.districts);
        if (r.localities?.length) setLocalities(r.localities);
        if (r.media_limits) setLimits(r.media_limits);
      })
      .catch(() => {});
  }, []);

  // Clean up object URLs on unmount
  useEffect(() => {
    return () => {
      images.forEach((img) => URL.revokeObjectURL(img.previewUrl));
      if (videoPreviewUrl) URL.revokeObjectURL(videoPreviewUrl);
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const fetchReverseGeocode = async (lat: number, lng: number) => {
    setRevLoading(true);
    try {
      const suggestion = await api.reverseGeocode(lat, lng);
      setGeoSuggestion(suggestion);
    } catch {
      setGeoSuggestion(null);
    } finally {
      setRevLoading(false);
    }
  };

  const handlePlaceSearchSelect = (item: PlaceSearchResult) => {
    setSearchText(item.place_name);
    setPlaceName(item.place_name);
    setLocality(item.locality);
    setArea(item.area);
    if (item.address_hint) {
      setAddressHint(item.address_hint);
    }
    setLatitude(Number(item.latitude.toFixed(5)));
    setLongitude(Number(item.longitude.toFixed(5)));
    setLocationSource('search');
    setGeoSuggestion(null);
    setError(null);
  };

  const handleDistrictSelect = (newDistrict: string) => {
    setArea(newDistrict);
    setGeoSuggestion(null);
    const match = districts.find((d) => d.name === newDistrict);
    if (match) {
      setLatitude(match.lat);
      setLongitude(match.lng);
      setLocationSource('area_center');
    }
    const currentLoc = localities.find((l) => l.name.toLowerCase() === locality.trim().toLowerCase());
    if (currentLoc && currentLoc.area !== newDistrict) {
      setLocality('');
    }
  };

  const handleLocalityChange = (val: string, matched?: KarachiLocality) => {
    setLocality(val);
    if (matched) {
      setArea(matched.area);
      setLatitude(matched.lat);
      setLongitude(matched.lng);
      setLocationSource('area_center');
      setGeoSuggestion(null);
    }
  };

  const handleApplyGeoSuggestion = () => {
    if (!geoSuggestion) return;
    setArea(geoSuggestion.area);
    setLocality(geoSuggestion.locality || geoSuggestion.suggested_locality);
    if (geoSuggestion.place_name && geoSuggestion.place_name !== geoSuggestion.locality) {
      setPlaceName(geoSuggestion.place_name);
    }
    if (geoSuggestion.address_hint && !addressHint.trim()) {
      setAddressHint(geoSuggestion.address_hint);
    }
    setGeoSuggestion(null);
  };

  const handleCaptureGPS = () => {
    if (!navigator.geolocation) {
      setError('Geolocation is not supported in this browser. Pin your location on the map instead.');
      return;
    }
    setGpsLoading(true);
    setError(null);
    navigator.geolocation.getCurrentPosition(
      (pos) => {
        const lat = Number(pos.coords.latitude.toFixed(5));
        const lng = Number(pos.coords.longitude.toFixed(5));
        setLatitude(lat);
        setLongitude(lng);
        setLocationSource('gps');
        setGpsLoading(false);
        fetchReverseGeocode(lat, lng);
      },
      () => {
        setGpsLoading(false);
        setError('Could not retrieve GPS location (permission denied or unavailable). Please tap the map to pin.');
      },
      { timeout: 10000 }
    );
  };

  const handleAddImages = (e: React.ChangeEvent<HTMLInputElement>) => {
    const fileList = e.target.files;
    if (!fileList || fileList.length === 0) return;
    setMediaError(null);

    const incoming = Array.from(fileList);
    if (images.length + incoming.length > limits.max_images) {
      setMediaError(`You can upload up to ${limits.max_images} images per report.`);
      e.target.value = '';
      return;
    }

    const accepted: SelectedImage[] = [];
    for (const file of incoming) {
      const ext = file.name.slice(file.name.lastIndexOf('.')).toLowerCase();
      if (!ALLOWED_IMAGE_EXTS.includes(ext)) {
        setMediaError(`Unsupported image format "${file.name}". Allowed: JPG, JPEG, PNG, WebP.`);
        continue;
      }
      if (file.size > limits.max_image_mb * 1024 * 1024) {
        setMediaError(`Image "${file.name}" exceeds the ${limits.max_image_mb} MB limit.`);
        continue;
      }
      accepted.push({
        id: `${Date.now()}-${Math.random().toString(36).slice(2)}`,
        file,
        previewUrl: URL.createObjectURL(file),
      });
    }

    if (accepted.length > 0) {
      setImages((prev) => [...prev, ...accepted]);
      setAnalysis(null);
    }
    e.target.value = '';
  };

  const handleRemoveImage = (id: string) => {
    setImages((prev) => {
      const target = prev.find((x) => x.id === id);
      if (target) URL.revokeObjectURL(target.previewUrl);
      return prev.filter((x) => x.id !== id);
    });
    setAnalysis(null);
  };

  const handleSelectVideo = (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    setMediaError(null);

    const ext = file.name.slice(file.name.lastIndexOf('.')).toLowerCase();
    if (!ALLOWED_VIDEO_EXTS.includes(ext)) {
      setMediaError(`Unsupported video format "${file.name}". Allowed formats: MP4, MOV.`);
      e.target.value = '';
      return;
    }
    if (file.size > limits.max_video_mb * 1024 * 1024) {
      setMediaError(`Video "${file.name}" (${formatBytes(file.size)}) exceeds the ${limits.max_video_mb} MB limit.`);
      e.target.value = '';
      return;
    }

    const objUrl = URL.createObjectURL(file);
    // Probe duration client-side before upload
    const probe = document.createElement('video');
    probe.preload = 'metadata';
    probe.onloadedmetadata = () => {
      const dur = probe.duration;
      if (Number.isFinite(dur) && dur > limits.max_video_duration_seconds) {
        URL.revokeObjectURL(objUrl);
        setMediaError(
          `Video duration (${Math.round(dur)}s) exceeds maximum allowed ${limits.max_video_duration_seconds} seconds.`
        );
        return;
      }
      if (videoPreviewUrl) URL.revokeObjectURL(videoPreviewUrl);
      setVideoFile(file);
      setVideoPreviewUrl(objUrl);
      setVideoDuration(Number.isFinite(dur) ? dur : null);
      setAnalysis(null);
    };
    probe.onerror = () => {
      // Fall back to server-side OpenCV validation if browser cannot preview codec (e.g., some MOV codecs)
      if (videoPreviewUrl) URL.revokeObjectURL(videoPreviewUrl);
      setVideoFile(file);
      setVideoPreviewUrl(objUrl);
      setVideoDuration(null);
      setAnalysis(null);
    };
    probe.src = objUrl;
    e.target.value = '';
  };

  const handleRemoveVideo = () => {
    if (videoPreviewUrl) URL.revokeObjectURL(videoPreviewUrl);
    setVideoFile(null);
    setVideoPreviewUrl(null);
    setVideoDuration(null);
    setAnalysis(null);
  };

  const buildMediaFormData = (includeReportFields: boolean) => {
    const fd = new FormData();
    if (includeReportFields) {
      fd.append('title', title.trim());
      fd.append('description', description.trim());
      fd.append('latitude', String(latitude));
      fd.append('longitude', String(longitude));
      fd.append('location_source', locationSource);
      fd.append('hide_exact_location', String(hideExact));
      fd.append('affected_people_estimate', String(affectedPeople));
      if (addressHint.trim()) fd.append('address_hint', addressHint.trim());
      if (reporterName.trim()) fd.append('reporter_name', reporterName.trim());
      if (reporterContact.trim()) fd.append('reporter_contact', reporterContact.trim());
    } else {
      fd.append('description', `${title}. ${description}`.trim());
    }
    fd.append('category', category);
    fd.append('area', area);
    if (locality.trim()) fd.append('locality', locality.trim());
    if (placeName.trim()) fd.append('place_name', placeName.trim());

    images.forEach((img) => fd.append('photos', img.file));
    if (videoFile) fd.append('video', videoFile);
    return fd;
  };

  const handleAnalyzeWithGemini = async () => {
    if (images.length === 0 && !videoFile && description.trim().length < 6) {
      setError('Upload a photo/video or write a brief description before asking Gemini to analyze.');
      return;
    }
    setAnalyzing(true);
    setUploadProgress(0);
    setError(null);
    try {
      const fd = buildMediaFormData(false);
      const res = await api.analyzePreview(fd, (pct) => setUploadProgress(pct));
      setAnalysis(res);
      if (res.detected_category && Object.keys(CATEGORY_LABELS).includes(res.detected_category)) {
        setCategory(res.detected_category);
      }
      const dups = await api.checkDuplicates({
        latitude,
        longitude,
        title: title || description.slice(0, 60),
        description,
        category: res.detected_category || category,
      });
      setDuplicates(dups);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'AI analysis failed.');
    } finally {
      setAnalyzing(false);
      setUploadProgress(null);
    }
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    if (title.trim().length < 4 || description.trim().length < 8) {
      setError('Please enter a descriptive title and details (at least 8 characters).');
      return;
    }
    setSubmitting(true);
    setUploadProgress(0);
    try {
      const fd = buildMediaFormData(true);
      const created = await api.createIncident(fd, (pct) => setUploadProgress(pct));
      setSubmitted(created);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Submission failed.');
    } finally {
      setSubmitting(false);
      setUploadProgress(null);
    }
  };

  if (submitted) {
    return (
      <div className="mx-auto max-w-3xl space-y-6">
        <div className="rounded-3xl border border-emerald-200 bg-white p-8 shadow-sm">
          <div className="flex items-start gap-4">
            <div className="rounded-2xl bg-emerald-100 p-3 text-emerald-700">
              <CheckCircle2 className="h-7 w-7" />
            </div>
            <div className="flex-1">
              <div className="text-xs font-bold uppercase tracking-wider text-emerald-700">
                Complaint Registered
              </div>
              <h1 className="mt-1 text-2xl font-extrabold text-civic-900">
                {submitted.complaint_id}
              </h1>
              <p className="mt-1 text-sm text-slate-600">
                Saved at{' '}
                <strong>
                  {submitted.place_name ? `${submitted.place_name} · ` : ''}
                  {submitted.locality ? `${submitted.locality}, ${submitted.area}` : submitted.area}
                </strong>
                {submitted.address_hint ? ` (${submitted.address_hint})` : ''}.
              </p>
            </div>
          </div>

          {submitted.attachments && submitted.attachments.length > 0 && (
            <div className="mt-5">
              <MediaGallery attachments={submitted.attachments} />
            </div>
          )}

          {submitted.duplicate_warning && (
            <div className="mt-5 flex items-start gap-3 rounded-xl border border-amber-200 bg-amber-50 p-4 text-xs text-amber-900">
              <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-amber-600" />
              <div>
                <strong>Duplicate Warning Flagged for Admin Review:</strong> {submitted.duplicate_warning}
              </div>
            </div>
          )}

          <div className="mt-6 grid gap-4 md:grid-cols-2">
            {submitted.ai_analysis && (
              <AIAssessmentPanel
                analysis={submitted.ai_analysis}
                citizenDescription={submitted.description}
                citizenCategory={submitted.citizen_category || submitted.category}
                humanVerificationStatus={submitted.human_verification_status || (submitted.is_verified ? 'Verified' : 'Pending Review')}
                compact
              />
            )}
            <PriorityBreakdownCard
              breakdown={submitted.priority_breakdown}
              score={submitted.priority_score}
            />
          </div>

          <div className="mt-6 flex flex-wrap gap-3">
            <Link
              to={`/map?id=${encodeURIComponent(submitted.complaint_id)}`}
              className="rounded-xl bg-civic-900 px-5 py-2.5 text-sm font-bold text-white hover:bg-civic-800"
            >
              View on Karachi Map
            </Link>
            <Link
              to={`/track?id=${encodeURIComponent(submitted.complaint_id)}`}
              className="rounded-xl border border-slate-300 bg-white px-5 py-2.5 text-sm font-semibold text-slate-700 hover:bg-slate-50"
            >
              Track Complaint
            </Link>
            <button
              onClick={() => {
                images.forEach((i) => URL.revokeObjectURL(i.previewUrl));
                handleRemoveVideo();
                setSubmitted(null);
                setTitle('');
                setDescription('');
                setImages([]);
                setPlaceName('');
                setSearchText('');
                setAddressHint('');
                setAnalysis(null);
                setDuplicates([]);
              }}
              className="rounded-xl border border-sky-200 bg-sky-50 px-5 py-2.5 text-sm font-semibold text-civic-900 hover:bg-sky-100"
            >
              Submit Another Report
            </button>
          </div>
        </div>
      </div>
    );
  }

  return (
    <div className="mx-auto max-w-6xl space-y-6">
      <div>
        <h1 className="text-2xl font-extrabold text-civic-900">Report a Water Problem</h1>
        <p className="mt-1 text-sm text-slate-600">
          Search any Karachi landmark, road, or neighborhood, pin the exact spot, attach photos or a short video, and run Gemini AI inspection.
        </p>
      </div>

      {error && (
        <div className="rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-sm font-medium text-rose-800">
          {error}
        </div>
      )}

      <form onSubmit={handleSubmit} className="grid gap-6 lg:grid-cols-[1.35fr_1fr]">
        {/* Left: Details + Google Maps-style Location Hierarchy + Map */}
        <div className="space-y-5 rounded-2xl border border-slate-200 bg-white p-6 shadow-xs">
          <div>
            <label className="mb-1.5 block text-xs font-bold uppercase tracking-wide text-slate-600">
              Incident Headline *
            </label>
            <input
              type="text"
              required
              minLength={4}
              value={title}
              onChange={(e) => setTitle(e.target.value)}
              placeholder="e.g., Broken pipeline flooding street near Islamia College"
              className="w-full rounded-xl border border-slate-300 px-3.5 py-2.5 text-sm focus:border-sky-500 focus:outline-none focus:ring-2 focus:ring-sky-200"
            />
          </div>

          <div className="grid gap-4 sm:grid-cols-2">
            <div>
              <label className="mb-1.5 block text-xs font-bold uppercase tracking-wide text-slate-600">
                Problem Category *
              </label>
              <select
                value={category}
                onChange={(e) => setCategory(e.target.value)}
                className="w-full rounded-xl border border-slate-300 bg-white px-3.5 py-2.5 text-sm focus:border-sky-500 focus:outline-none"
              >
                {Object.entries(CATEGORY_LABELS).map(([k, v]) => (
                  <option key={k} value={k}>
                    {v}
                  </option>
                ))}
              </select>
            </div>
            <div>
              <label className="mb-1.5 block text-xs font-bold uppercase tracking-wide text-slate-600">
                Estimated People Affected
              </label>
              <input
                type="number"
                min={1}
                max={5000}
                value={affectedPeople}
                onChange={(e) => setAffectedPeople(Number(e.target.value) || 1)}
                className="w-full rounded-xl border border-slate-300 px-3.5 py-2.5 text-sm focus:border-sky-500 focus:outline-none"
              />
            </div>
          </div>

          <div>
            <label className="mb-1.5 block text-xs font-bold uppercase tracking-wide text-slate-600">
              Description (English, Urdu, or Roman Urdu) *
            </label>
            <textarea
              rows={3}
              required
              minLength={8}
              value={description}
              onChange={(e) => setDescription(e.target.value)}
              placeholder="e.g., Jamshed Road mein Bonni Masjid ke qareeb pani leak ho raha hai..."
              className="w-full rounded-xl border border-slate-300 px-3.5 py-2.5 text-sm focus:border-sky-500 focus:outline-none focus:ring-2 focus:ring-sky-200"
            />
          </div>

          {/* Google Maps-Style Location Section */}
          <div className="space-y-4 rounded-2xl border border-sky-100 bg-sky-50/40 p-4">
            <GoogleMapsLocationSearch
              value={searchText}
              onSelect={handlePlaceSearchSelect}
              onManualChange={(text) => {
                setSearchText(text);
                if (text.trim()) setPlaceName(text.trim());
              }}
            />

            <div className="grid gap-3 sm:grid-cols-2">
              <div>
                <label className="mb-1.5 block text-xs font-bold uppercase tracking-wide text-slate-600">
                  1. Administrative Area *
                </label>
                <select
                  value={area}
                  onChange={(e) => handleDistrictSelect(e.target.value)}
                  className="w-full rounded-xl border border-slate-300 bg-white px-3.5 py-2.5 text-sm focus:border-sky-500 focus:outline-none"
                >
                  {districts.map((d) => (
                    <option key={d.name} value={d.name}>
                      {d.name}
                    </option>
                  ))}
                </select>
              </div>
              <LocalityAutocomplete
                localities={localities}
                selectedArea={area}
                value={locality}
                onChange={handleLocalityChange}
                label="2. Locality / Neighborhood *"
                required
              />
            </div>

            <div className="grid gap-3 sm:grid-cols-2">
              <div>
                <label className="mb-1.5 block text-xs font-bold uppercase tracking-wide text-slate-600">
                  3. Specific Place / Landmark
                </label>
                <input
                  type="text"
                  value={placeName}
                  onChange={(e) => setPlaceName(e.target.value)}
                  placeholder="e.g., Islamia College, Bonni Masjid"
                  className="w-full rounded-xl border border-slate-300 bg-white px-3.5 py-2.5 text-sm focus:border-sky-500 focus:outline-none"
                />
              </div>
              <div>
                <label className="mb-1.5 block text-xs font-bold uppercase tracking-wide text-slate-600">
                  4. Street / House / Details
                </label>
                <input
                  type="text"
                  value={addressHint}
                  onChange={(e) => setAddressHint(e.target.value)}
                  placeholder="e.g., Opposite Gate 2, Block 13, Lane 4"
                  className="w-full rounded-xl border border-slate-300 bg-white px-3.5 py-2.5 text-sm focus:border-sky-500 focus:outline-none"
                />
              </div>
            </div>

            {/* Interactive Map Picker + GPS */}
            <div className="space-y-2.5">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <label className="text-xs font-bold uppercase tracking-wide text-slate-600">
                  5. Pin Exact Spot (Click or Drag Marker)
                </label>
                <button
                  type="button"
                  onClick={handleCaptureGPS}
                  disabled={gpsLoading}
                  className="inline-flex items-center gap-1.5 rounded-lg bg-sky-100 px-3 py-1.5 text-xs font-bold text-civic-900 hover:bg-sky-200 disabled:opacity-60"
                >
                  {gpsLoading ? (
                    <Loader2 className="h-3.5 w-3.5 animate-spin" />
                  ) : (
                    <Crosshair className="h-3.5 w-3.5" />
                  )}
                  Use My GPS
                </button>
              </div>
              <KarachiLocationPicker
                latitude={latitude}
                longitude={longitude}
                onChange={(lat, lng, src) => {
                  setLatitude(lat);
                  setLongitude(lng);
                  setLocationSource(src);
                  fetchReverseGeocode(lat, lng);
                }}
                height="270px"
              />

              {(revLoading || geoSuggestion) && (
                <div className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-sky-200 bg-white px-3 py-2 text-xs text-civic-900">
                  {revLoading ? (
                    <span className="inline-flex items-center gap-1.5 text-slate-600">
                      <Loader2 className="h-3.5 w-3.5 animate-spin text-sky-600" />
                      Reverse-geocoding pinned location…
                    </span>
                  ) : geoSuggestion ? (
                    <>
                      <span>
                        Map suggests:{' '}
                        <strong>
                          {geoSuggestion.place_name && geoSuggestion.place_name !== geoSuggestion.locality
                            ? `${geoSuggestion.place_name}, `
                            : ''}
                          {geoSuggestion.locality} ({geoSuggestion.area})
                        </strong>
                        {geoSuggestion.address_hint ? ` · ${geoSuggestion.address_hint}` : ''}{' '}
                        <span className="text-[10px] text-slate-500">
                          [{geoSuggestion.source === 'nominatim' ? 'OSM' : 'Nearest'}]
                        </span>
                      </span>
                      <div className="flex items-center gap-1.5">
                        <button
                          type="button"
                          onClick={handleApplyGeoSuggestion}
                          className="rounded-lg bg-civic-900 px-2.5 py-1 text-[11px] font-bold text-white hover:bg-civic-800"
                        >
                          Apply
                        </button>
                        <button
                          type="button"
                          onClick={() => setGeoSuggestion(null)}
                          className="rounded-lg px-2 py-1 text-[11px] font-medium text-slate-500 hover:bg-slate-100"
                        >
                          Keep Mine
                        </button>
                      </div>
                    </>
                  ) : null}
                </div>
              )}

              {/* Final Selected Location Confirmation */}
              <div className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-slate-200 bg-white px-3.5 py-2.5 text-[11px]">
                <div className="flex items-start gap-2 text-slate-700">
                  <MapPin className="mt-0.5 h-3.5 w-3.5 shrink-0 text-sky-600" />
                  <div>
                    <strong className="text-civic-900">Selected:</strong>{' '}
                    {placeName ? `${placeName} → ` : ''}
                    {locality || '—'} → {area}
                    {addressHint ? ` (${addressHint})` : ''}
                    <div className="text-slate-500">
                      Lat/Lng: <strong>{latitude.toFixed(5)}, {longitude.toFixed(5)}</strong> · Source:{' '}
                      <strong className="uppercase">{locationSource}</strong>
                    </div>
                  </div>
                </div>
                <label className="inline-flex cursor-pointer items-center gap-1.5 text-slate-600">
                  <input
                    type="checkbox"
                    checked={hideExact}
                    onChange={(e) => setHideExact(e.target.checked)}
                    className="rounded border-slate-300 text-sky-600"
                  />
                  Mask exact coords publicly
                </label>
              </div>
            </div>
          </div>

          <div className="grid gap-4 border-t border-slate-100 pt-4 sm:grid-cols-2">
            <input
              type="text"
              value={reporterName}
              onChange={(e) => setReporterName(e.target.value)}
              placeholder="Your Name (optional)"
              className="w-full rounded-xl border border-slate-300 px-3.5 py-2 text-sm focus:border-sky-500 focus:outline-none"
            />
            <input
              type="text"
              value={reporterContact}
              onChange={(e) => setReporterContact(e.target.value)}
              placeholder="Phone / Email (private to admins)"
              className="w-full rounded-xl border border-slate-300 px-3.5 py-2 text-sm focus:border-sky-500 focus:outline-none"
            />
          </div>
        </div>

        {/* Right: Image & Video Attachments + Gemini Analysis */}
        <div className="space-y-5">
          <div className="space-y-4 rounded-2xl border border-slate-200 bg-white p-6 shadow-xs">
            <div className="flex items-center justify-between">
              <div className="flex items-center gap-2">
                <Camera className="h-4 w-4 text-sky-600" />
                <h2 className="text-sm font-bold text-civic-900">1. Upload Photos & Video</h2>
              </div>
              <span className="text-[11px] font-medium text-slate-500">
                {images.length}/{limits.max_images} img · {videoFile ? 1 : 0}/{limits.max_videos} vid
              </span>
            </div>

            {mediaError && (
              <div className="rounded-xl border border-rose-200 bg-rose-50 px-3 py-2 text-xs font-medium text-rose-800">
                {mediaError}
              </div>
            )}

            {/* Image Upload */}
            <div className="space-y-2.5">
              <label className="flex cursor-pointer flex-col items-center justify-center rounded-2xl border-2 border-dashed border-sky-200 bg-sky-50/40 p-4 text-center transition hover:border-sky-400 hover:bg-sky-50">
                <Upload className="mb-1.5 h-6 w-6 text-sky-500" />
                <span className="text-xs font-bold text-civic-900">
                  Add Photos (JPG, PNG, WebP — max {limits.max_image_mb} MB each)
                </span>
                <span className="mt-0.5 text-[10px] text-slate-500">
                  Multiple photos supported · EXIF/GPS metadata stripped automatically
                </span>
                <input
                  type="file"
                  multiple
                  accept="image/jpeg,image/png,image/webp,.jpg,.jpeg,.png,.webp"
                  onChange={handleAddImages}
                  className="hidden"
                />
              </label>

              {images.length > 0 && (
                <div className="grid grid-cols-2 gap-2.5 sm:grid-cols-3">
                  {images.map((img) => (
                    <div
                      key={img.id}
                      className="group relative overflow-hidden rounded-xl border border-slate-200 bg-slate-100"
                    >
                      <img
                        src={img.previewUrl}
                        alt={img.file.name}
                        className="h-24 w-full object-cover"
                      />
                      <button
                        type="button"
                        onClick={() => handleRemoveImage(img.id)}
                        className="absolute right-1.5 top-1.5 rounded-full bg-slate-900/75 p-1 text-white hover:bg-rose-600"
                        title="Remove image"
                      >
                        <Trash2 className="h-3 w-3" />
                      </button>
                      <div className="truncate bg-white/95 px-2 py-1 text-[10px] font-medium text-slate-600">
                        {formatBytes(img.file.size)}
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </div>

            {/* Video Upload */}
            <div className="space-y-2.5 border-t border-slate-100 pt-3">
              {!videoFile ? (
                <label className="flex cursor-pointer flex-col items-center justify-center rounded-2xl border-2 border-dashed border-indigo-200 bg-indigo-50/30 p-4 text-center transition hover:border-indigo-400 hover:bg-indigo-50/60">
                  <Film className="mb-1.5 h-6 w-6 text-indigo-500" />
                  <span className="text-xs font-bold text-civic-900">
                    Add Short Video (MP4, MOV — max {limits.max_video_mb} MB, {limits.max_video_duration_seconds}s)
                  </span>
                  <span className="mt-0.5 text-[10px] text-slate-500">
                    Gemini analyzes {limits.video_frames_to_analyze} sampled representative frames honestly
                  </span>
                  <input
                    ref={videoInputRef}
                    type="file"
                    accept="video/mp4,video/quicktime,.mp4,.mov"
                    onChange={handleSelectVideo}
                    className="hidden"
                  />
                </label>
              ) : (
                <div className="overflow-hidden rounded-xl border border-indigo-200 bg-slate-950">
                  {videoPreviewUrl && (
                    <video controls preload="metadata" className="max-h-52 w-full bg-black">
                      <source src={videoPreviewUrl} type={videoFile.type || 'video/mp4'} />
                    </video>
                  )}
                  <div className="flex items-center justify-between gap-2 bg-slate-900 px-3 py-2 text-[11px] text-white">
                    <div className="min-w-0 truncate">
                      <Film className="mr-1.5 inline h-3.5 w-3.5 text-sky-400" />
                      {videoFile.name} · {formatBytes(videoFile.size)}
                      {videoDuration ? ` · ${videoDuration.toFixed(1)}s` : ''}
                    </div>
                    <div className="flex shrink-0 items-center gap-1.5">
                      <label className="cursor-pointer rounded bg-white/15 px-2 py-1 text-[10px] font-bold hover:bg-white/25">
                        Replace
                        <input
                          type="file"
                          accept="video/mp4,video/quicktime,.mp4,.mov"
                          onChange={handleSelectVideo}
                          className="hidden"
                        />
                      </label>
                      <button
                        type="button"
                        onClick={handleRemoveVideo}
                        className="rounded bg-rose-600/80 p-1 hover:bg-rose-600"
                        title="Remove video"
                      >
                        <Trash2 className="h-3.5 w-3.5" />
                      </button>
                    </div>
                  </div>
                </div>
              )}
            </div>

            {/* Upload progress bar */}
            {uploadProgress !== null && (
              <div className="space-y-1">
                <div className="flex justify-between text-[11px] font-semibold text-civic-900">
                  <span>{analyzing ? 'Uploading & running Gemini analysis…' : 'Uploading & submitting report…'}</span>
                  <span>{uploadProgress}%</span>
                </div>
                <div className="h-2 w-full overflow-hidden rounded-full bg-slate-200">
                  <div
                    className="h-full rounded-full bg-gradient-to-r from-sky-500 to-civic-900 transition-all"
                    style={{ width: `${uploadProgress}%` }}
                  />
                </div>
              </div>
            )}

            <button
              type="button"
              onClick={handleAnalyzeWithGemini}
              disabled={analyzing || submitting}
              className="flex w-full items-center justify-center gap-2 rounded-xl bg-gradient-to-r from-civic-900 to-sky-600 px-4 py-3 text-sm font-bold text-white shadow hover:opacity-95 disabled:opacity-60"
            >
              {analyzing ? (
                <Loader2 className="h-4 w-4 animate-spin" />
              ) : (
                <Sparkles className="h-4 w-4" />
              )}
              {analyzing
                ? 'Analyzing Media with Gemini…'
                : videoFile && images.length > 0
                ? '2. Analyze Photos + Video with Gemini AI'
                : videoFile
                ? '2. Analyze Video with Gemini AI'
                : '2. Analyze Photo(s) with Gemini AI'}
            </button>
          </div>

          {analysis && (
            <AIAssessmentPanel
              analysis={analysis}
              citizenDescription={description}
              citizenCategory={category}
            />
          )}

          {duplicates.length > 0 && (
            <div className="rounded-2xl border border-amber-200 bg-amber-50 p-4">
              <div className="mb-2 flex items-center gap-1.5 text-xs font-bold text-amber-900">
                <AlertTriangle className="h-4 w-4 text-amber-600" />
                Nearby Similar Reports Detected ({duplicates.length})
              </div>
              <div className="space-y-2">
                {duplicates.slice(0, 3).map((d) => (
                  <div key={d.complaint_id} className="rounded-lg bg-white p-2.5 text-xs">
                    <div className="flex justify-between font-bold text-civic-900">
                      <span>{d.complaint_id}</span>
                      <span className="text-amber-700">{Math.round(d.combined_score * 100)}% match</span>
                    </div>
                    <div className="text-slate-700">{d.title}</div>
                    <div className="text-[11px] text-slate-500">{d.reason}</div>
                  </div>
                ))}
              </div>
            </div>
          )}

          <button
            type="submit"
            disabled={submitting || analyzing}
            className="flex w-full items-center justify-center gap-2 rounded-xl bg-civic-900 px-5 py-3.5 text-sm font-extrabold text-white shadow-md hover:bg-civic-800 disabled:opacity-60"
          >
            {submitting ? (
              <Loader2 className="h-4 w-4 animate-spin" />
            ) : (
              <CheckCircle2 className="h-4 w-4" />
            )}
            {submitting ? 'Submitting Report…' : '3. Submit Official Report'}
          </button>
        </div>
      </form>
    </div>
  );
};
