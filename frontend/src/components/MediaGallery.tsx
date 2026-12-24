import React from 'react';
import { Film, Image as ImageIcon } from 'lucide-react';
import type { IncidentAttachment } from '../types';

function formatBytes(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

export const MediaGallery: React.FC<{
  attachments?: IncidentAttachment[];
  fallbackPhotoUrl?: string | null;
  compact?: boolean;
}> = ({ attachments, fallbackPhotoUrl, compact = false }) => {
  const list = attachments && attachments.length > 0 ? attachments : [];
  const images = list.filter((a) => a.attachment_type === 'image');
  const videos = list.filter((a) => a.attachment_type === 'video');

  if (list.length === 0) {
    if (!fallbackPhotoUrl) {
      return (
        <div
          className={`flex items-center justify-center rounded-xl bg-slate-100 text-xs text-slate-400 ${
            compact ? 'h-28' : 'h-44'
          }`}
        >
          No media attached
        </div>
      );
    }
    return (
      <img
        src={fallbackPhotoUrl}
        alt="Incident evidence"
        className={`w-full rounded-xl object-cover ${compact ? 'h-32' : 'h-56'}`}
      />
    );
  }

  return (
    <div className="space-y-2.5">
      {images.length > 0 && (
        <div
          className={`grid gap-2 ${
            images.length === 1 ? 'grid-cols-1' : compact ? 'grid-cols-2' : 'grid-cols-2 sm:grid-cols-3'
          }`}
        >
          {images.map((img) => (
            <a
              key={img.id}
              href={img.url}
              target="_blank"
              rel="noreferrer"
              className="group relative overflow-hidden rounded-xl border border-slate-200 bg-slate-100"
              title={`Open ${img.original_filename} (${formatBytes(img.file_size_bytes)})`}
            >
              <img
                src={img.url}
                alt={img.original_filename}
                className={`w-full object-cover transition group-hover:scale-105 ${
                  compact ? 'h-28' : images.length === 1 ? 'h-56' : 'h-36'
                }`}
              />
              <span className="absolute bottom-1.5 left-1.5 inline-flex items-center gap-1 rounded bg-slate-900/70 px-1.5 py-0.5 text-[10px] font-medium text-white">
                <ImageIcon className="h-2.5 w-2.5" />
                {formatBytes(img.file_size_bytes)}
              </span>
            </a>
          ))}
        </div>
      )}

      {videos.map((vid) => (
        <div key={vid.id} className="overflow-hidden rounded-xl border border-slate-200 bg-slate-950">
          <video
            controls
            preload="metadata"
            poster={vid.thumbnail_url || undefined}
            className={`w-full bg-black ${compact ? 'max-h-48' : 'max-h-72'}`}
          >
            <source src={vid.url} type={vid.mime_type || 'video/mp4'} />
            Your browser does not support video playback.
          </video>
          <div className="flex flex-wrap items-center justify-between gap-2 bg-slate-900 px-3 py-1.5 text-[10px] text-slate-200">
            <span className="inline-flex items-center gap-1.5 truncate font-semibold">
              <Film className="h-3 w-3 text-sky-400" />
              {vid.original_filename}
            </span>
            <span className="shrink-0 text-slate-300">
              {vid.duration_seconds ? `${vid.duration_seconds.toFixed(1)}s · ` : ''}
              {formatBytes(vid.file_size_bytes)}
            </span>
          </div>
        </div>
      ))}
    </div>
  );
};
