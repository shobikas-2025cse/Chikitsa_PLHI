import { FormEvent, useState } from 'react';
import { Loader2, RotateCcw, Send, ShieldAlert } from 'lucide-react';
import {
  Card,
  DemoDataBanner,
  ErrorState,
  LoadingState,
  PageHeader,
} from '../../../components';
import { useDocumentTitle } from '../../../hooks/useDocumentTitle';
import { CopilotMessageBubble } from '../components/CopilotMessageBubble';
import { CopilotPromptSuggestions } from '../components/CopilotPromptSuggestions';
import { useHealthCopilot } from '../hooks/useHealthCopilot';
import { SUGGESTED_COPILOT_QUESTIONS } from '../services/healthMockData';

export function HealthCopilotPage() {
  useDocumentTitle('Personal Copilot');
  const [inputValue, setInputValue] = useState('');
  const { historyQuery, sendMutation, resetSession } = useHealthCopilot();

  const submitQuestion = async (question: string) => {
    const trimmed = question.trim();
    if (!trimmed || sendMutation.isPending) return;
    setInputValue('');
    try {
      await sendMutation.mutateAsync(trimmed);
    } catch {
      // Handled via sendMutation.isError state
    }
  };

  const handleSubmit = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    void submitQuestion(inputValue);
  };

  const messages = historyQuery.data ?? [];

  return (
    <div className="space-y-5">
      <PageHeader
        title="Personal Health Copilot"
        subtitle="Ask factual questions grounded in your confirmed longitudinal health records."
        actions={
          <button
            type="button"
            onClick={() => void resetSession()}
            disabled={sendMutation.isPending}
            className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 bg-white px-3 py-2 text-xs font-medium text-slate-700 hover:bg-slate-50 disabled:opacity-50"
          >
            <RotateCcw className="h-3.5 w-3.5" aria-hidden="true" />
            Reset Session
          </button>
        }
      />

      <DemoDataBanner context="Mock Copilot UI active. Gemini and FastAPI are not yet connected; responses are generated locally from labelled DEMO DATA without medical diagnosis or treatment advice." />

      {/* Healthcare boundary disclaimer */}
      <div className="flex items-start gap-2.5 rounded-xl border border-slate-200 bg-white px-4 py-3 text-xs text-slate-600">
        <ShieldAlert className="mt-0.5 h-4 w-4 shrink-0 text-teal-600" aria-hidden="true" />
        <p>
          Chikitsa Copilot only summarizes verified record entries and cites
          their source document and date. It does not diagnose conditions,
          prescribe medications, or recommend treatment changes.
        </p>
      </div>

      {/* Chat Workspace */}
      <Card padding="none" className="flex flex-col overflow-hidden">
        {/* Message History */}
        <div
          aria-live="polite"
          className="min-h-[380px] max-h-[540px] space-y-4 overflow-y-auto bg-slate-50/70 p-4 sm:p-5"
        >
          {historyQuery.isLoading ? (
            <LoadingState label="Loading conversation history..." />
          ) : historyQuery.isError ? (
            <ErrorState
              message={
                historyQuery.error instanceof Error
                  ? historyQuery.error.message
                  : 'Unable to load chat history.'
              }
              onRetry={() => historyQuery.refetch()}
            />
          ) : (
            <>
              {messages.map((msg) => (
                <CopilotMessageBubble key={msg.id} message={msg} />
              ))}

              {sendMutation.isPending ? (
                <div className="flex items-center gap-2.5 text-xs font-medium text-slate-500">
                  <Loader2
                    className="h-4 w-4 animate-spin text-teal-600"
                    aria-hidden="true"
                  />
                  <span>Reviewing confirmed demo records...</span>
                </div>
              ) : null}

              {sendMutation.isError ? (
                <ErrorState
                  title="Could not process question"
                  message={
                    sendMutation.error instanceof Error
                      ? sendMutation.error.message
                      : 'An unexpected error occurred while querying Copilot.'
                  }
                />
              ) : null}
            </>
          )}
        </div>

        {/* Suggested Questions + Input Composer */}
        <div className="space-y-3 border-t border-slate-200 bg-white p-4">
          <CopilotPromptSuggestions
            questions={SUGGESTED_COPILOT_QUESTIONS}
            disabled={sendMutation.isPending}
            onSelectQuestion={(q) => void submitQuestion(q)}
          />

          <form onSubmit={handleSubmit} className="flex flex-col gap-2 sm:flex-row">
            <label htmlFor="copilot-question-input" className="sr-only">
              Ask a question about your health records
            </label>
            <input
              id="copilot-question-input"
              type="text"
              value={inputValue}
              onChange={(e) => setInputValue(e.target.value)}
              disabled={sendMutation.isPending}
              placeholder="Ask about your latest blood test, report comparison, or recorded changes..."
              className="flex-1 rounded-lg border border-slate-300 bg-white px-3.5 py-2.5 text-sm text-slate-900 placeholder:text-slate-400 focus:border-teal-500 focus:outline-none focus:ring-2 focus:ring-teal-500/20 disabled:bg-slate-50"
            />
            <button
              type="submit"
              disabled={sendMutation.isPending || !inputValue.trim()}
              className="inline-flex items-center justify-center gap-2 rounded-lg bg-teal-600 px-4 py-2.5 text-sm font-medium text-white hover:bg-teal-700 focus:outline-none focus:ring-2 focus:ring-teal-500/30 disabled:cursor-not-allowed disabled:opacity-50"
            >
              <Send className="h-4 w-4" aria-hidden="true" />
              Send
            </button>
          </form>
        </div>
      </Card>
    </div>
  );
}
