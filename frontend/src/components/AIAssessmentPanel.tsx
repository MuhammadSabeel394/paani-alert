import React from 'react';
import { AlertTriangle, CheckCircle2, EyeOff, ShieldAlert, UserCheck } from 'lucide-react';
import { AIAnalysis, CATEGORY_LABELS } from '../types';
import { AISourceBadge, UrgencyBadge } from './StatusBadge';

interface AIAssessmentPanelProps {
  analysis: AIAnalysis;
  citizenDescription?: string;
  citizenCategory?: string;
  humanVerificationStatus?: string;
  compact?: boolean;
  className?: string;
}

function getModeLabel(mode?: string, frames?: number | null): string {
  switch (mode) {
    case 'video_frames':
      return `Video Analysis (${frames || 'sampled'} frames)`;
    case 'mixed':
      return `Photo + Video Analysis (${frames || 'sampled'} frames)`;
    case 'text_only':
      return 'Text-Only Triage';
    default:
      return 'Image Analysis';
  }
}

export const AIAssessmentPanel: React.FC<AIAssessmentPanelProps> = ({
  analysis,
  citizenDescription,
  citizenCategory,
  humanVerificationStatus,
  compact = false,
  className = '',
}) => {
  const isGeminiVision = analysis.ai_source === 'gemini' && Boolean(analysis.vision_available);
  const isGroqText = analysis.ai_source === 'groq_text';
  const isTextOnly = !isGeminiVision;
  const visualInspectionText = isGeminiVision
    ? analysis.visual_inspection_status || 'Completed (admin confirmation required)'
    : 'Not performed';

  const containerTone = isGeminiVision
    ? 'border-blue-200 bg-blue-50/60'
    : isGroqText
    ? 'border-violet-200 bg-violet-50/60'
    : 'border-amber-200 bg-amber-50/60';

  const providerTitle =
    analysis.provider_label ||
    (isGeminiVision
      ? 'Gemini Vision'
      : isGroqText
      ? 'Groq Text Fallback'
      : analysis.ai_source === 'gemini'
      ? 'Gemini Text'
      : 'Heuristic Fallback');

  const citizenFacts = (analysis.user_reported_context || citizenDescription || '').trim();
  const observedItems = isGeminiVision
    ? analysis.observed_evidence || analysis.visible_observations || []
    : [];

  const origCitCat = (citizenCategory || analysis.citizen_category || '').trim().toLowerCase();
  const aiCat = (analysis.detected_category || '').trim().toLowerCase();
  const mismatchStatus = analysis.category_mismatch_status || (
    isGeminiVision && origCitCat && aiCat && origCitCat !== aiCat
      ? 'mismatch_pending'
      : isGeminiVision && origCitCat
      ? 'matched'
      : 'not_evaluated'
  );
  const isMismatchPending = mismatchStatus === 'mismatch_pending';

  const confidenceHeading = isTextOnly
    ? analysis.confidence_is_validated
      ? 'Confidence: Text-model confidence, not visual confidence'
      : 'Confidence: Not validated (heuristic)'
    : 'Visual Confidence (AI Estimate)';

  const confidenceValue =
    analysis.confidence_is_validated && analysis.confidence_estimate !== null
      ? `${Math.round(analysis.confidence_estimate * 100)}%`
      : 'Not Validated (Heuristic)';

  const humanStatusLabel = humanVerificationStatus || 'Pending Review';
  const isHumanVerified = humanStatusLabel === 'Verified';

  return (
    <div className={`space-y-3 rounded-2xl border ${compact ? 'p-3.5 text-[11px]' : 'p-5 text-xs'} ${containerTone} ${className}`}>
      {/* Header */}
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div>
          <h3 className={`font-bold text-civic-900 ${compact ? 'text-xs' : 'text-sm'}`}>
            {providerTitle}
          </h3>
          <div className="mt-1 flex flex-wrap items-center gap-1.5 text-[10px] font-semibold">
            <span className="rounded border border-slate-200 bg-white px-2 py-0.5 text-civic-900">
              {getModeLabel(analysis.analysis_mode, analysis.frames_analyzed)}
            </span>
            <span
              className={`inline-flex items-center gap-1 rounded px-2 py-0.5 ${
                isGeminiVision
                  ? 'bg-emerald-100 text-emerald-800'
                  : 'bg-slate-200 text-slate-800'
              }`}
            >
              {!isGeminiVision && <EyeOff className="h-3 w-3" />}
              Visual inspection: {visualInspectionText}
            </span>
            {analysis.vision_status === 'unavailable' && (
              <span className="rounded bg-rose-100 px-2 py-0.5 text-rose-800">
                Vision Unavailable
              </span>
            )}
            {isTextOnly && (
              <span className="rounded bg-amber-100 px-2 py-0.5 text-amber-900">
                Not Visually Verified
              </span>
            )}
          </div>
        </div>
        <AISourceBadge
          source={analysis.ai_source}
          model={analysis.model_name}
          label={analysis.provider_label}
        />
      </div>

      {/* Category Mismatch Alert */}
      {isMismatchPending && (
        <div className="rounded-xl border border-amber-400 bg-amber-50 px-3 py-2.5 text-[11px] text-amber-950">
          <div className="flex items-center gap-1.5 font-extrabold text-amber-900">
            <AlertTriangle className="h-4 w-4 shrink-0 text-amber-600" />
            Category Mismatch — Human Verification Required
          </div>
          <div className="mt-1 grid gap-1 sm:grid-cols-2">
            <div>
              Citizen category:{' '}
              <strong>{CATEGORY_LABELS[origCitCat] || origCitCat || 'Unspecified'}</strong>
            </div>
            <div>
              AI visual category:{' '}
              <strong>{CATEGORY_LABELS[aiCat] || aiCat || 'Unspecified'}</strong>
            </div>
          </div>
        </div>
      )}

      {mismatchStatus === 'ai_confirmed' && (
        <div className="flex items-center gap-1.5 rounded-lg border border-emerald-200 bg-emerald-50 px-3 py-1.5 text-[11px] font-semibold text-emerald-900">
          <CheckCircle2 className="h-3.5 w-3.5 shrink-0 text-emerald-600" />
          Admin confirmed AI category ({CATEGORY_LABELS[aiCat] || aiCat}); original citizen category ({CATEGORY_LABELS[origCitCat] || origCitCat}) and AI assessment preserved for audit.
        </div>
      )}

      {mismatchStatus === 'ai_rejected' && (
        <div className="flex items-center gap-1.5 rounded-lg border border-slate-300 bg-slate-100 px-3 py-1.5 text-[11px] font-semibold text-slate-800">
          Admin rejected AI category ({CATEGORY_LABELS[aiCat] || aiCat}) — original citizen category ({CATEGORY_LABELS[origCitCat] || origCitCat}) kept. Original AI assessment preserved for audit.
        </div>
      )}

      {/* Gemini failure notice when fallback ran */}
      {analysis.ai_source !== 'gemini' && analysis.error_detail && (
        <div className="rounded-lg border border-rose-200 bg-rose-50 px-3 py-2 text-[11px] font-medium text-rose-800">
          <strong>Gemini Vision Failure Reason:</strong> {analysis.error_detail}
        </div>
      )}

      {/* Separate Urgency vs Visual Confidence vs Human Verification Status */}
      <div className="grid gap-2 sm:grid-cols-3">
        <div className="rounded-xl border border-slate-200 bg-white px-3 py-2">
          <div className="text-[10px] font-bold uppercase text-slate-500">
            AI Urgency (Est., Unverified)
          </div>
          <div className="mt-1 flex items-center gap-2">
            <UrgencyBadge level={analysis.severity_category} score={analysis.urgency_score} />
          </div>
        </div>
        <div className="rounded-xl border border-slate-200 bg-white px-3 py-2">
          <div className="text-[10px] font-bold uppercase text-slate-500">
            {confidenceHeading}
          </div>
          <div className="mt-1 text-xs font-bold text-slate-800">{confidenceValue}</div>
          {analysis.confidence_note && (
            <div className="mt-0.5 text-[10px] text-slate-500">{analysis.confidence_note}</div>
          )}
        </div>
        <div className="rounded-xl border border-slate-200 bg-white px-3 py-2">
          <div className="text-[10px] font-bold uppercase text-slate-500">
            Human Verification Status
          </div>
          <div className="mt-1">
            <span
              className={`inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-[11px] font-bold ${
                isHumanVerified
                  ? 'bg-emerald-100 text-emerald-800'
                  : 'bg-amber-100 text-amber-900'
              }`}
            >
              {isHumanVerified ? 'Verified' : 'Pending Review'}
            </span>
          </div>
        </div>
      </div>

      {/* Category Comparison Row */}
      <div className="flex flex-wrap items-center gap-2 rounded-md bg-white px-2.5 py-1.5 font-semibold text-civic-900">
        {origCitCat && (
          <span>
            Citizen Category:{' '}
            <strong className="text-slate-900">{CATEGORY_LABELS[origCitCat] || origCitCat}</strong>
            <span className="mx-1.5 text-slate-300">|</span>
          </span>
        )}
        <span>
          {isGeminiVision ? 'AI Visual Category:' : 'AI Text Suggestion:'}{' '}
          <strong>{CATEGORY_LABELS[analysis.detected_category] || analysis.detected_category}</strong>
          {analysis.subcategory ? ` · ${analysis.subcategory.replace(/_/g, ' ')}` : ''}
        </span>
        <span className="rounded bg-slate-100 px-1.5 py-0.5 text-[10px] font-bold uppercase text-slate-600">
          {isTextOnly ? 'Unverified Text Classification' : 'AI Visual Suggestion'}
        </span>
      </div>

      {/* Strictly separated evidence vs citizen description vs interpretations */}
      <div className="space-y-2 rounded-xl border border-slate-200 bg-white/90 p-3">
        {/* 1. Citizen-reported facts */}
        <div>
          <div className="text-[10px] font-bold uppercase text-slate-600">
            Citizen-Reported Description (Original, Unverified)
          </div>
          <p className="mt-0.5 leading-relaxed text-slate-800">
            {citizenFacts || 'No written description provided.'}
          </p>
        </div>

        {/* 2. AI Visual Observations OR Unavailable notice */}
        <div className="border-t border-slate-100 pt-2">
          {isTextOnly ? (
            <div className="rounded-lg border border-amber-300 bg-amber-50 px-2.5 py-1.5 text-[11px] text-amber-950">
              <strong>Visual Evidence: Unavailable — no vision model inspected the media.</strong>
            </div>
          ) : (
            <>
              <div className="text-[10px] font-bold uppercase text-blue-800">
                AI Visual Observations (From Media — Does Not Prove Cause, Depth, or Location)
              </div>
              {observedItems.length > 0 ? (
                <ul className="mt-1 list-inside list-disc space-y-0.5 text-slate-700">
                  {observedItems.map((obs, idx) => (
                    <li key={idx}>{obs}</li>
                  ))}
                </ul>
              ) : (
                <p className="mt-0.5 italic text-slate-500">
                  No specific water-issue observations returned from the inspected media.
                </p>
              )}
            </>
          )}
        </div>

        {/* 3. AI-generated interpretations */}
        <div className="border-t border-slate-100 pt-2">
          <div className="text-[10px] font-bold uppercase text-violet-800">
            {isTextOnly
              ? 'AI-Generated Text Interpretations (No Visual Inspection)'
              : 'AI-Generated Assessment (Estimate Only)'}
          </div>
          <p className="mt-0.5 leading-relaxed text-slate-700">{analysis.explanation}</p>
          {!compact && analysis.ai_inferences && analysis.ai_inferences.length > 0 && (
            <ul className="mt-1 list-inside list-disc space-y-0.5 text-slate-600">
              {analysis.ai_inferences.map((inf, idx) => (
                <li key={idx}>{inf}</li>
              ))}
            </ul>
          )}
        </div>

        {/* 4. Unverified safety concerns */}
        <div className="border-t border-slate-100 pt-2">
          <div className="flex items-center gap-1 text-[10px] font-bold uppercase text-rose-700">
            <ShieldAlert className="h-3.5 w-3.5" />
            Unverified Safety Concerns
          </div>
          {analysis.safety_concerns && analysis.safety_concerns.length > 0 ? (
            <ul className="mt-1 list-inside list-disc space-y-0.5 text-slate-700">
              {analysis.safety_concerns.map((s, idx) => (
                <li key={idx}>{s}</li>
              ))}
            </ul>
          ) : (
            <p className="mt-0.5 text-slate-500">
              No specific hazards can be confirmed without on-site inspection.
            </p>
          )}
        </div>

        {/* 5. Recommended human inspection */}
        <div className="border-t border-slate-100 pt-2">
          <div className="flex items-center gap-1 text-[10px] font-bold uppercase text-sky-900">
            <UserCheck className="h-3.5 w-3.5" />
            Recommended Human Inspection
          </div>
          <p className="mt-0.5 leading-relaxed text-slate-700">{analysis.recommended_action}</p>
        </div>
      </div>

      {/* Mandatory no-auto-dispatch footer */}
      <div className="rounded-lg border border-sky-200 bg-sky-50 px-3 py-1.5 text-[10.5px] font-semibold text-civic-900">
        {isTextOnly
          ? 'No automatic dispatch — not visually verified. Admin or field inspection is required before confirming category, severity, or municipal response.'
          : 'No automatic dispatch — visual analysis cannot prove flooding cause, exact water depth, or precise location. Admin confirmation is required.'}
      </div>

      {!compact && analysis.limitations_note && (
        <div className="text-[10px] leading-relaxed text-slate-500">
          <strong>Limitations:</strong> {analysis.limitations_note}
        </div>
      )}
    </div>
  );
};
