export type IncidentCategory =
  | 'water_leakage'
  | 'flooded_street'
  | 'water_accumulation'
  | 'broken_pipeline'
  | 'other_water_issue';

export type IncidentStatus = 'new' | 'in_progress' | 'fixed';
export type SeverityLevel = 'low' | 'medium' | 'high' | 'critical';
export type TankerStatus = 'queued' | 'approved' | 'dispatched' | 'delivered' | 'cancelled';

export interface User {
  id: number;
  full_name: string;
  email: string;
  phone?: string | null;
  role: 'citizen' | 'admin';
  created_at: string;
}

export interface KarachiDistrict {
  name: string;
  short_name: string;
  lat: number;
  lng: number;
}

export interface KarachiLocality {
  name: string;
  area: string;
  lat: number;
  lng: number;
  keywords?: string[];
}

export interface KarachiArea {
  name: string;
  lat: number;
  lng: number;
  district: string;
  area?: string;
}

export interface ReverseGeocodeResult {
  area: string;
  locality: string;
  place_name?: string;
  suggested_locality: string;
  address_hint: string;
  display_name?: string;
  distance_to_locality_m?: number;
  source: 'nominatim' | 'local_lookup';
}

export interface PlaceSearchResult {
  place_name: string;
  locality: string;
  area: string;
  address_hint: string;
  display_name: string;
  subtitle: string;
  place_type: string;
  latitude: number;
  longitude: number;
  source: string;
}

export interface PlaceSearchResponse {
  query: string;
  results: PlaceSearchResult[];
  source: string;
  provider?: string;
  error?: string | null;
}

export interface MediaLimits {
  max_images: number;
  max_image_mb: number;
  max_videos: number;
  max_video_mb: number;
  max_video_duration_seconds: number;
  video_frames_to_analyze: number;
}

export interface IncidentAttachment {
  id: number;
  attachment_type: 'image' | 'video';
  url: string;
  thumbnail_url?: string | null;
  original_filename: string;
  file_size_bytes: number;
  mime_type: string;
  duration_seconds?: number | null;
  ai_metadata?: Record<string, unknown> | null;
  created_at: string;
}

export interface AIAnalysis {
  ai_source: string;
  provider_label?: string;
  model_name: string;
  analysis_mode?: 'image' | 'video_frames' | 'mixed' | 'text_only' | string;
  analysis_status?: 'succeeded' | 'partial' | 'failed' | string;
  vision_available?: boolean;
  vision_status?: 'succeeded' | 'unavailable' | 'not_applicable' | string;
  visual_inspection_status?: string;
  visually_verified?: boolean;
  subcategory?: string | null;
  frames_analyzed?: number | null;
  video_duration_seconds?: number | null;
  water_problem_detected: boolean;
  citizen_category?: string | null;
  detected_category: string;
  category_mismatch?: boolean;
  category_mismatch_status?: string;
  category_mismatch_label?: string | null;
  severity_category: SeverityLevel;
  urgency_score: number;
  confidence_estimate: number | null;
  confidence_is_validated?: boolean;
  confidence_note?: string;
  observed_evidence?: string[];
  user_reported_context?: string | null;
  ai_inferences?: string[];
  safety_concerns: string[];
  visible_observations: string[];
  explanation: string;
  urgency_reasoning: string;
  recommended_action: string;
  limitations_note: string;
  human_verification_required?: boolean;
  error_code?: string | null;
  error_detail?: string | null;
  disclaimer?: string;
}

export interface PriorityBreakdown {
  total_score: number;
  tier: SeverityLevel;
  components: Record<string, { raw: number; weight: number; weighted: number; related_reports?: number; age_hours?: number }>;
  formula_note: string;
}

export interface Incident {
  id: number;
  complaint_id: string;
  title: string;
  description: string;
  category: IncidentCategory;
  citizen_category?: IncidentCategory | string;
  ai_detected_category?: string | null;
  category_mismatch?: boolean;
  category_mismatch_status?: string;
  category_mismatch_label?: string | null;
  category_review_decision?: 'confirmed_ai' | 'rejected_ai' | string | null;
  category_reviewed_by?: string | null;
  category_reviewed_at?: string | null;
  category_review_note?: string | null;
  status: IncidentStatus;
  area: string;
  locality?: string | null;
  place_name?: string | null;
  address_hint?: string | null;
  latitude: number;
  longitude: number;
  location_masked: boolean;
  location_source: string;
  photo_url?: string | null;
  attachments?: IncidentAttachment[];
  reporter_name?: string | null;
  affected_people_estimate: number;
  urgency_level: SeverityLevel;
  urgency_score: number;
  priority_score: number;
  priority_breakdown?: PriorityBreakdown | null;
  possible_duplicate_of?: string | null;
  duplicate_confidence?: number | null;
  duplicate_warning?: string | null;
  related_reports_count: number;
  is_verified: boolean;
  human_verification_status?: string;
  verified_at?: string | null;
  verified_by?: string | null;
  admin_notes?: string | null;
  is_demo_data: boolean;
  created_at: string;
  updated_at: string;
  resolved_at?: string | null;
  ai_analysis?: AIAnalysis | null;
}

export interface IncidentListResponse {
  items: Incident[];
  total: number;
  demo_data_present: boolean;
}

export interface DuplicateCandidate {
  complaint_id: string;
  title: string;
  area: string;
  locality?: string | null;
  category: string;
  status: string;
  distance_meters: number;
  text_similarity: number;
  combined_score: number;
  reason: string;
}

export interface TankerRequest {
  id: number;
  request_id: string;
  requester_name: string;
  phone_masked: string;
  phone?: string | null;
  area: string;
  locality?: string | null;
  location_details: string;
  latitude?: number | null;
  longitude?: number | null;
  quantity_gallons: number;
  household_count: number;
  priority_reason?: string | null;
  priority_flag: boolean;
  status: TankerStatus;
  queue_position?: number | null;
  estimated_wait_hours?: number | null;
  assigned_tanker_code?: string | null;
  admin_notes?: string | null;
  estimated_delivery_at?: string | null;
  delivered_at?: string | null;
  is_demo_data: boolean;
  created_at: string;
  updated_at: string;
}

export interface TankerQueueResponse {
  items: TankerRequest[];
  total_active_in_queue: number;
  total_delivered: number;
  total_gallons_pending: number;
  demo_data_present: boolean;
}

export interface IncidentSummary {
  ai_source: string;
  provider_label?: string;
  model_name: string;
  incident_count_analyzed: number;
  summary_text: string;
  hotspots: Array<{ area: string; total: number; new: number; in_progress: number; fixed: number }>;
  key_recommendations: string[];
  generated_at: string;
  disclaimer: string;
}

export interface ToolTraceItem {
  tool_name: string;
  arguments: Record<string, unknown>;
  summary: string;
}

export interface AssistantResponse {
  reply: string;
  detected_language: string;
  ai_source: string;
  provider_label?: string;
  model_name: string;
  intent: string;
  tools_used: ToolTraceItem[];
  suggested_draft_report?: { category: string; area: string; description: string } | null;
  quick_actions: Array<{ label: string; to: string }>;
  error_detail?: string | null;
  disclaimer: string;
}

export interface AnalyticsData {
  totals: Record<string, number>;
  by_area: Array<{ area: string; total: number; new: number; in_progress: number; fixed: number; avg_priority: number }>;
  by_locality?: Array<{ locality: string; area: string; total: number; new: number; in_progress: number; fixed: number; avg_priority: number }>;
  by_category: Array<{ label: string; count: number }>;
  by_status: Array<{ label: string; count: number }>;
  by_urgency: Array<{ label: string; count: number }>;
  daily_trend: Array<{ date: string; reported: number; resolved: number }>;
  tanker_demand_by_area: Array<{ area: string; requests: number; gallons: number }>;
  avg_resolution_hours: number;
  demo_data_count: number;
  data_note: string;
}

export interface AuditLog {
  id: number;
  entity_type: string;
  entity_ref: string;
  actor_email: string;
  action: string;
  details: string;
  created_at: string;
}

export interface HealthInfo {
  status: string;
  app: string;
  version: string;
  database_dialect: string;
  postgis_enabled: boolean;
  gemini_configured: boolean;
  gemini_live?: boolean;
  gemini_status?: string;
  gemini_label?: string;
  gemini_error_code?: string | null;
  gemini_error?: string | null;
  gemini_model: string;
  groq_configured?: boolean;
  groq_live?: boolean;
  groq_status?: string;
  groq_label?: string;
  groq_model?: string;
  groq_error?: string | null;
  groq_vision_capable?: boolean;
  active_analysis_mode?: 'Gemini Vision' | 'Groq Text Fallback' | 'Heuristic Fallback' | string;
  demo_seeding_enabled: boolean;
}

export const CATEGORY_LABELS: Record<string, string> = {
  water_leakage: 'Water Leakage',
  flooded_street: 'Flooded Street',
  water_accumulation: 'Water Accumulation',
  broken_pipeline: 'Broken Pipeline',
  other_water_issue: 'Other Water Issue',
};

export const STATUS_LABELS: Record<string, string> = {
  new: 'New',
  in_progress: 'In Progress',
  fixed: 'Fixed',
};

export const TANKER_STATUS_LABELS: Record<string, string> = {
  queued: 'Queued',
  approved: 'Approved',
  dispatched: 'Dispatched',
  delivered: 'Delivered',
  cancelled: 'Cancelled',
};
