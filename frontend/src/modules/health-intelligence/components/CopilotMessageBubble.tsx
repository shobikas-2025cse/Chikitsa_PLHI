import { AlertCircle, Bot, Calendar, FileText, User } from 'lucide-react';
import type { CopilotMessage } from '../types/health.types';
import {
  formatDateTime,
  formatRecordDate,
  RECORD_TYPE_LABELS,
} from './recordDisplayUtils';

interface CopilotMessageBubbleProps {
  message: CopilotMessage;
}

export function CopilotMessageBubble({ message }: CopilotMessageBubbleProps) {
  const isUser = message.role === 'user';

  return (
    <div
      className={`flex gap-3 ${isUser ? 'justify-end' : 'justify-start'}`}
    >
      {!isUser ? (
        <div className="mt-0.5 flex h-8 w-8 shrink-0 items-center justify-center rounded-full border border-teal-200 bg-teal-50 text-teal-700">
          <Bot className="h-4 w-4" aria-hidden="true" />
        </div>
      ) : null}

      <div
        className={`max-w-2xl space-y-2.5 rounded-xl px-4 py-3 text-sm ${
          isUser
            ? 'bg-teal-600 text-white'
            : 'border border-slate-200 bg-white text-slate-800 shadow-xs'
        }`}
      >
        {!isUser && message.isDemoResponse ? (
          <div className="flex items-center justify-between gap-2 border-b border-slate-100 pb-2 text-[11px] font-medium text-sky-700">
            <span className="rounded bg-sky-50 px-1.5 py-0.5">
              Mock Copilot Service (Demo Data)
            </span>
            <span className="text-slate-400">
              {formatDateTime(message.createdAt)}
            </span>
          </div>
        ) : null}

        {!isUser && !message.grounded ? (
          <div
            role="status"
            className="flex items-start gap-2 rounded-lg border border-amber-200 bg-amber-50 px-3 py-2 text-xs text-amber-900"
          >
            <AlertCircle className="mt-0.5 h-4 w-4 shrink-0 text-amber-600" aria-hidden="true" />
            <div>
              <span className="font-semibold">
                Unsupported by available records:
              </span>{' '}
              {message.unsupportedNotice ??
                'The available confirmed records do not support answering this question.'}
            </div>
          </div>
        ) : null}

        <div className="whitespace-pre-line leading-relaxed">
          {message.content}
        </div>

        {/* Source references */}
        {!isUser && message.sources.length > 0 ? (
          <div className="border-t border-slate-100 pt-2.5">
            <p className="mb-1.5 text-[11px] font-semibold tracking-wide text-slate-500 uppercase">
              Source References
            </p>
            <ul className="space-y-1.5">
              {message.sources.map((src) => (
                <li
                  key={src.recordId}
                  className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-slate-200 bg-slate-50 px-2.5 py-1.5 text-xs text-slate-700"
                >
                  <span className="inline-flex items-center gap-1.5 font-medium text-slate-800">
                    <FileText className="h-3.5 w-3.5 text-teal-600" aria-hidden="true" />
                    {src.sourceDocumentName}
                  </span>
                  <span className="inline-flex items-center gap-2 text-slate-500">
                    <span>{RECORD_TYPE_LABELS[src.recordType]}</span>
                    <span className="inline-flex items-center gap-1">
                      <Calendar className="h-3 w-3" aria-hidden="true" />
                      {formatRecordDate(src.recordDate)}
                    </span>
                  </span>
                </li>
              ))}
            </ul>
          </div>
        ) : null}

        {isUser ? (
          <div className="text-right text-[11px] text-teal-100">
            {formatDateTime(message.createdAt)}
          </div>
        ) : null}
      </div>

      {isUser ? (
        <div className="mt-0.5 flex h-8 w-8 shrink-0 items-center justify-center rounded-full bg-slate-200 text-slate-700">
          <User className="h-4 w-4" aria-hidden="true" />
        </div>
      ) : null}
    </div>
  );
}
