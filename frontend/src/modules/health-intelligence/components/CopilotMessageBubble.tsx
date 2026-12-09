import { AlertCircle, Bot, CalendarDays, FileText, User } from 'lucide-react';
import type { AssistantChatMessage } from '../types/health.types';
import { formatDateTime, formatReportDate } from './recordDisplayUtils';

interface CopilotMessageBubbleProps {
  message: AssistantChatMessage;
  insufficientInformation?: boolean;
}

export function CopilotMessageBubble({
  message,
  insufficientInformation = false,
}: CopilotMessageBubbleProps) {
  const isUser = message.role === 'user';

  return (
    <div className={`flex gap-3 ${isUser ? 'justify-end' : 'justify-start'}`}>
      {!isUser ? (
        <div className="mt-0.5 flex h-8 w-8 shrink-0 items-center justify-center rounded-full border border-[#D4E4DC] bg-[#E5EEE7] text-[#3F806F]">
          <Bot className="h-4 w-4" aria-hidden="true" />
        </div>
      ) : null}

      <div
        className={`max-w-2xl space-y-2.5 rounded-xl px-4 py-3 text-sm ${
          isUser
            ? 'bg-[#3F806F] text-white'
            : 'border border-[#E5E9E5] bg-[#FFFFFF] text-[#283A35]'
        }`}
      >
        {!isUser && insufficientInformation ? (
          <div
            role="status"
            className="flex items-start gap-2 rounded-lg border border-amber-200 bg-amber-50 px-3 py-2 text-xs text-amber-900"
          >
            <AlertCircle
              className="mt-0.5 h-4 w-4 shrink-0 text-amber-700"
              aria-hidden="true"
            />
            <div>
              <span className="font-semibold">
                Insufficient verified information:
              </span>{' '}
              Your verified health records do not contain enough evidence to
              answer this completely.
            </div>
          </div>
        ) : null}

        <div className="whitespace-pre-line leading-relaxed">
          {message.content}
        </div>

        {/* Source References */}
        {!isUser && message.sources.length > 0 ? (
          <div className="border-t border-[#E5E9E5] pt-2.5">
            <p className="mb-1.5 text-[11px] font-semibold tracking-wide text-[#78847E] uppercase">
              Source References
            </p>
            <ul className="space-y-1.5">
              {message.sources.map((src) => (
                <li
                  key={`${src.record_id}-${src.test_name ?? 'test'}`}
                  className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-[#E5E9E5] bg-[#F7F8F4] px-2.5 py-1.5 text-xs text-[#283A35]"
                >
                  <span className="inline-flex items-center gap-1.5 font-medium">
                    <FileText
                      className="h-3.5 w-3.5 text-[#3F806F]"
                      aria-hidden="true"
                    />
                    <span>{src.report_name || 'Source document'}</span>
                    {src.test_name ? (
                      <span className="text-[#78847E]">· {src.test_name}</span>
                    ) : null}
                  </span>
                  <span className="inline-flex items-center gap-1 text-[#78847E]">
                    <CalendarDays className="h-3 w-3" aria-hidden="true" />
                    {formatReportDate(src.report_date)}
                  </span>
                </li>
              ))}
            </ul>
          </div>
        ) : null}

        <div
          className={`text-right text-[11px] ${
            isUser ? 'text-[#E5EEE7]' : 'text-[#78847E]'
          }`}
        >
          {formatDateTime(message.created_at)}
        </div>
      </div>

      {isUser ? (
        <div className="mt-0.5 flex h-8 w-8 shrink-0 items-center justify-center rounded-full bg-[#D4E4DC] text-[#283A35]">
          <User className="h-4 w-4" aria-hidden="true" />
        </div>
      ) : null}
    </div>
  );
}
