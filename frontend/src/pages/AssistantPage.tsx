import React, { useState } from 'react';
import { Link } from 'react-router-dom';
import { Bot, Loader2, Send, Wrench } from 'lucide-react';
import { api } from '../api/client';
import type { AssistantResponse } from '../types';
import { AISourceBadge } from '../components/StatusBadge';

interface Message {
  role: 'user' | 'assistant';
  content: string;
  meta?: AssistantResponse;
}

const SUGGESTIONS = [
  'Yahan pani ki pipe leak ho rahi hai.',
  'North Nazimabad mein pani jama hai.',
  'PA-2026-1001 ka status kya hai?',
  'میری شکایت PA-2026-1002 کا اسٹیٹس کیا ہے؟',
  'How many water tankers are currently in the queue?',
];

function renderFormattedText(text: string, isUser: boolean): React.ReactNode {
  const parts = text.split(/(\*\*[^*]+\*\*|`[^`]+`|\*[^*]+\*)/g);
  return parts.map((part, i) => {
    if (part.startsWith('**') && part.endsWith('**')) {
      const inner = part.slice(2, -2);
      if (inner.startsWith('`') && inner.endsWith('`')) {
        return (
          <code
            key={i}
            className={`rounded px-1.5 py-0.5 text-xs font-bold ${
              isUser ? 'bg-white/20 text-white' : 'bg-sky-100 text-civic-900'
            }`}
          >
            {inner.slice(1, -1)}
          </code>
        );
      }
      return <strong key={i} className="font-bold">{inner}</strong>;
    }
    if (part.startsWith('`') && part.endsWith('`')) {
      return (
        <code
          key={i}
          className={`rounded px-1.5 py-0.5 text-xs font-semibold ${
            isUser ? 'bg-white/20 text-white' : 'bg-sky-100 text-civic-900'
          }`}
        >
          {part.slice(1, -1)}
        </code>
      );
    }
    if (part.startsWith('*') && part.endsWith('*') && part.length > 2) {
      return <em key={i}>{part.slice(1, -1)}</em>;
    }
    return <React.Fragment key={i}>{part}</React.Fragment>;
  });
}

export const AssistantPage: React.FC = () => {
  const [messages, setMessages] = useState<Message[]>([
    {
      role: 'assistant',
      content:
        'Assalam-o-Alaikum! I am the PAANI ALERT multilingual assistant (English, Urdu & Roman Urdu). Ask me to check a real complaint ID, search incidents by Karachi area, inspect the tanker queue, or help structure a new water report.',
    },
  ]);
  const [input, setInput] = useState('');
  const [lang, setLang] = useState<'auto' | 'en' | 'ur' | 'roman_ur'>('auto');
  const [loading, setLoading] = useState(false);

  const sendMessage = async (text: string) => {
    const trimmed = text.trim();
    if (!trimmed || loading) return;
    const historyPayload = messages.slice(-8).map((m) => ({ role: m.role, content: m.content }));
    setMessages((prev) => [...prev, { role: 'user', content: trimmed }]);
    setInput('');
    setLoading(true);
    try {
      const res = await api.chatAssistant({
        message: trimmed,
        history: historyPayload,
        preferred_language: lang,
      });
      setMessages((prev) => [...prev, { role: 'assistant', content: res.reply, meta: res }]);
    } catch (err) {
      setMessages((prev) => [
        ...prev,
        {
          role: 'assistant',
          content: `Sorry, I could not reach the backend service: ${
            err instanceof Error ? err.message : 'Unknown error'
          }`,
        },
      ]);
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="mx-auto max-w-4xl space-y-5">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="text-2xl font-extrabold text-civic-900">Multilingual Gemini Assistant</h1>
          <p className="mt-0.5 text-sm text-slate-600">
            English, اردو, and Roman Urdu — grounded in read-only database tools (never invents records or mutates statuses).
          </p>
        </div>
        <select
          value={lang}
          onChange={(e) => setLang(e.target.value as 'auto' | 'en' | 'ur' | 'roman_ur')}
          className="rounded-xl border border-slate-300 bg-white px-3 py-2 text-xs font-semibold text-slate-700"
        >
          <option value="auto">Auto-detect Language</option>
          <option value="en">English</option>
          <option value="roman_ur">Roman Urdu</option>
          <option value="ur">اردو (Urdu)</option>
        </select>
      </div>

      {/* Suggestion Chips */}
      <div className="flex flex-wrap gap-2">
        {SUGGESTIONS.map((s) => (
          <button
            key={s}
            type="button"
            onClick={() => sendMessage(s)}
            className="rounded-full border border-sky-200 bg-sky-50 px-3 py-1.5 text-xs font-medium text-civic-900 transition hover:bg-sky-100"
          >
            {s}
          </button>
        ))}
      </div>

      {/* Chat Container */}
      <div className="flex h-[520px] flex-col overflow-hidden rounded-3xl border border-slate-200 bg-white shadow-xs">
        <div className="flex-1 space-y-4 overflow-y-auto p-5">
          {messages.map((m, idx) => (
            <div
              key={idx}
              className={`flex gap-3 ${m.role === 'user' ? 'justify-end' : 'justify-start'}`}
            >
              {m.role === 'assistant' && (
                <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-xl bg-civic-900 text-white">
                  <Bot className="h-4 w-4" />
                </div>
              )}
              <div
                className={`max-w-[82%] space-y-2 rounded-2xl px-4 py-3 text-sm leading-relaxed ${
                  m.role === 'user'
                    ? 'bg-civic-900 text-white'
                    : 'border border-slate-200 bg-slate-50 text-slate-800'
                }`}
              >
                <div className="whitespace-pre-wrap">{renderFormattedText(m.content, m.role === 'user')}</div>

                {m.meta && (
                  <div className="space-y-2 border-t border-slate-200 pt-2">
                    <div className="flex flex-wrap items-center gap-2 text-[10px]">
                      <AISourceBadge
                        source={m.meta.ai_source}
                        model={m.meta.model_name}
                        label={m.meta.provider_label}
                      />
                      <span className="rounded-full bg-white px-2 py-0.5 font-semibold uppercase text-slate-600">
                        Lang: {m.meta.detected_language}
                      </span>
                      <span className="rounded-full bg-white px-2 py-0.5 font-semibold text-slate-600">
                        Intent: {m.meta.intent}
                      </span>
                    </div>

                    {m.meta.tools_used.length > 0 && (
                      <div className="space-y-1">
                        {m.meta.tools_used.map((t, ti) => (
                          <div
                            key={ti}
                            className="flex items-center gap-1.5 rounded-lg bg-white px-2.5 py-1 text-[11px] text-slate-600"
                          >
                            <Wrench className="h-3 w-3 text-sky-600" />
                            <code className="font-semibold text-civic-900">{t.tool_name}</code>
                            <span>→ {t.summary}</span>
                          </div>
                        ))}
                      </div>
                    )}

                    {m.meta.quick_actions.length > 0 && (
                      <div className="flex flex-wrap gap-1.5 pt-1">
                        {m.meta.quick_actions.map((qa) => (
                          <Link
                            key={qa.to + qa.label}
                            to={qa.to}
                            className="rounded-lg bg-sky-100 px-2.5 py-1 text-[11px] font-bold text-civic-900 hover:bg-sky-200"
                          >
                            {qa.label} →
                          </Link>
                        ))}
                      </div>
                    )}
                  </div>
                )}
              </div>
            </div>
          ))}
          {loading && (
            <div className="flex items-center gap-2 text-xs text-slate-500">
              <Loader2 className="h-4 w-4 animate-spin text-sky-600" />
              Checking database tools and drafting reply…
            </div>
          )}
        </div>

        <form
          onSubmit={(e) => {
            e.preventDefault();
            sendMessage(input);
          }}
          className="flex items-center gap-2 border-t border-slate-200 bg-slate-50 p-3"
        >
          <input
            value={input}
            onChange={(e) => setInput(e.target.value)}
            placeholder="Message in English, اردو, or Roman Urdu..."
            className="flex-1 rounded-xl border border-slate-300 bg-white px-4 py-2.5 text-sm focus:border-sky-500 focus:outline-none"
          />
          <button
            type="submit"
            disabled={loading || !input.trim()}
            className="inline-flex items-center gap-1.5 rounded-xl bg-civic-900 px-4 py-2.5 text-sm font-bold text-white hover:bg-civic-800 disabled:opacity-50"
          >
            <Send className="h-4 w-4" />
            Send
          </button>
        </form>
      </div>
    </div>
  );
};
