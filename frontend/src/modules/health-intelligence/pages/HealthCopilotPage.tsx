import { FormEvent, useState } from 'react';
import {
  AlertCircle,
  BotMessageSquare,
  Loader2,
  Send,
  ShieldAlert,
} from 'lucide-react';
import {
  AuthRequiredState,
  Card,
  EmptyState,
  ErrorState,
  LoadingState,
  PageHeader,
} from '../../../components';
import { useDocumentTitle } from '../../../hooks/useDocumentTitle';
import {
  formatProfileDemographics,
  useActiveProfile,
} from '../context/ActiveProfileContext';
import { ChatHistorySidebar } from '../components/ChatHistorySidebar';
import { CopilotMessageBubble } from '../components/CopilotMessageBubble';
import { CopilotPromptSuggestions } from '../components/CopilotPromptSuggestions';
import { useHealthCopilot } from '../hooks/useHealthCopilot';
import {
  extractApiErrorMessage,
  isUnauthenticatedError,
} from '../services/healthIntelligenceService';

const SUGGESTED_QUESTIONS: string[] = [
  'Show my latest blood test results.',
  'Compare my previous and latest reports.',
  'What changes are visible in my recorded health history?',
];

export function HealthCopilotPage() {
  useDocumentTitle('Personal Copilot');
  const { activeProfileId, activeProfile } = useActiveProfile();
  const [inputValue, setInputValue] = useState('');
  const {
    activeSessionId,
    lastChatResponse,
    sessionsQuery,
    historyQuery,
    createSessionMutation,
    deleteSessionMutation,
    sendMutation,
    openSession,
  } = useHealthCopilot(activeProfileId || undefined);

  const submitQuestion = async (question: string) => {
    const trimmed = question.trim();
    if (!trimmed || sendMutation.isPending) return;
    setInputValue('');
    try {
      await sendMutation.mutateAsync({
        question: trimmed,
        sessionId: activeSessionId,
      });
    } catch {
      // Displayed via sendMutation.isError
    }
  };

  const handleSubmit = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    void submitQuestion(inputValue);
  };

  const sessions = sessionsQuery.data?.sessions ?? [];
  const messages = activeSessionId ? (historyQuery.data?.messages ?? []) : [];
  const lastAssistantMessageId = [...messages]
    .reverse()
    .find((msg) => msg.role === 'assistant')?.id;

  const isAuthBlocked =
    (sessionsQuery.isError && isUnauthenticatedError(sessionsQuery.error)) ||
    (historyQuery.isError && isUnauthenticatedError(historyQuery.error)) ||
    (sendMutation.isError && isUnauthenticatedError(sendMutation.error)) ||
    (createSessionMutation.isError &&
      isUnauthenticatedError(createSessionMutation.error)) ||
    (deleteSessionMutation.isError &&
      isUnauthenticatedError(deleteSessionMutation.error));

  return (
    <div className="space-y-5">
      <PageHeader
        title="Personal Health Copilot"
        subtitle={
          activeProfile
            ? `Ask questions grounded in ${activeProfile.full_name}’s verified health records (${formatProfileDemographics(activeProfile)}).`
            : 'Ask questions grounded in your verified health records and revisit saved conversations.'
        }
      />

      {/* Medical Safety Disclaimer */}
      <div
        role="note"
        className="flex items-start gap-2.5 rounded-xl border border-[#D4E4DC] bg-[#E5EEE7] px-4 py-3 text-xs text-[#283A35]"
      >
        <ShieldAlert
          className="mt-0.5 h-4 w-4 shrink-0 text-[#3F806F]"
          aria-hidden="true"
        />
        <p>
          <strong>Medical safety disclaimer:</strong> Chikitsa Personal
          Copilot summarizes only your verified health records with source
          references. It does not provide medical diagnoses, prescriptions, or
          treatment recommendations. Always consult a qualified clinician for
          medical decisions.
        </p>
      </div>

      {isAuthBlocked ? (
        <AuthRequiredState
          featureName="Personal Health Copilot and chat history"
          onRetry={() => sessionsQuery.refetch()}
        />
      ) : (
        <div className="grid gap-6 lg:grid-cols-12">
          {/* Chat History Panel */}
          <div className="lg:col-span-4">
            <ChatHistorySidebar
              sessions={sessions}
              activeSessionId={activeSessionId}
              isLoading={sessionsQuery.isLoading}
              isError={sessionsQuery.isError}
              error={sessionsQuery.error}
              isCreating={createSessionMutation.isPending}
              deletingSessionId={
                deleteSessionMutation.isPending
                  ? (deleteSessionMutation.variables ?? null)
                  : null
              }
              onRetry={() => sessionsQuery.refetch()}
              onCreateSession={() => {
                void createSessionMutation.mutateAsync();
              }}
              onSelectSession={openSession}
              onDeleteSession={(id) => {
                void deleteSessionMutation.mutateAsync(id);
              }}
            />

            {createSessionMutation.isError ? (
              <p role="alert" className="mt-2 text-xs text-rose-700">
                {extractApiErrorMessage(
                  createSessionMutation.error,
                  'Could not create a new session.'
                )}
              </p>
            ) : null}
            {deleteSessionMutation.isError ? (
              <p role="alert" className="mt-2 text-xs text-rose-700">
                {extractApiErrorMessage(
                  deleteSessionMutation.error,
                  'Could not delete conversation.'
                )}
              </p>
            ) : null}
          </div>

          {/* Active Conversation Workspace */}
          <div className="lg:col-span-8">
            <Card padding="none" className="flex flex-col overflow-hidden">
              <div
                aria-live="polite"
                className="min-h-[380px] max-h-[540px] space-y-4 overflow-y-auto bg-[#F7F8F4] p-4 sm:p-5"
              >
                {activeSessionId && historyQuery.isLoading ? (
                  <LoadingState label="Loading conversation messages..." />
                ) : activeSessionId && historyQuery.isError ? (
                  <ErrorState
                    message={extractApiErrorMessage(
                      historyQuery.error,
                      'Unable to load conversation history.'
                    )}
                    onRetry={() => historyQuery.refetch()}
                  />
                ) : messages.length === 0 ? (
                  <EmptyState
                    icon={
                      <BotMessageSquare
                        className="h-5 w-5"
                        aria-hidden="true"
                      />
                    }
                    title={
                      activeSessionId
                        ? 'Empty conversation started'
                        : 'Start a conversation'
                    }
                    description="Ask a question below or choose a suggested prompt. Responses cite the exact source report and date from your verified records."
                  />
                ) : (
                  messages.map((msg) => {
                    const isLatestReplyWithInsufficientFlag =
                      Boolean(lastChatResponse) &&
                      !lastChatResponse!.sufficient_information &&
                      msg.id === lastAssistantMessageId &&
                      lastChatResponse!.session_id === activeSessionId;

                    return (
                      <CopilotMessageBubble
                        key={msg.id}
                        message={msg}
                        insufficientInformation={isLatestReplyWithInsufficientFlag}
                      />
                    );
                  })
                )}

                {lastChatResponse &&
                !lastChatResponse.sufficient_information &&
                messages.length === 0 ? (
                  <div
                    role="status"
                    className="flex items-start gap-2 rounded-lg border border-amber-200 bg-amber-50 px-3.5 py-2.5 text-xs text-amber-900"
                  >
                    <AlertCircle
                      className="mt-0.5 h-4 w-4 shrink-0 text-amber-700"
                      aria-hidden="true"
                    />
                    <span>
                      Insufficient verified information was available to answer
                      the last question.
                    </span>
                  </div>
                ) : null}

                {sendMutation.isPending ? (
                  <div className="flex items-center gap-2.5 text-xs font-medium text-[#78847E]">
                    <Loader2
                      className="h-4 w-4 animate-spin text-[#3F806F]"
                      aria-hidden="true"
                    />
                    <span>Checking verified records and generating answer...</span>
                  </div>
                ) : null}

                {sendMutation.isError ? (
                  <ErrorState
                    title="Could not send message"
                    message={extractApiErrorMessage(
                      sendMutation.error,
                      'An unexpected error occurred while contacting Copilot.'
                    )}
                  />
                ) : null}
              </div>

              {/* Suggested Questions + Message Composer */}
              <div className="space-y-3 border-t border-[#E5E9E5] bg-[#FFFFFF] p-4">
                <CopilotPromptSuggestions
                  questions={SUGGESTED_QUESTIONS}
                  disabled={sendMutation.isPending}
                  onSelectQuestion={(q) => void submitQuestion(q)}
                />

                <form
                  onSubmit={handleSubmit}
                  className="flex flex-col gap-2 sm:flex-row"
                >
                  <label htmlFor="copilot-question-input" className="sr-only">
                    Ask a question about your verified health records
                  </label>
                  <input
                    id="copilot-question-input"
                    type="text"
                    value={inputValue}
                    onChange={(e) => setInputValue(e.target.value)}
                    disabled={sendMutation.isPending}
                    maxLength={2000}
                    placeholder="Ask about your verified lab results, comparisons, or recorded changes..."
                    className="flex-1 rounded-lg border border-[#E5E9E5] bg-[#FFFFFF] px-3.5 py-2.5 text-sm text-[#283A35] placeholder:text-[#78847E] focus:border-[#3F806F] focus:outline-none focus:ring-2 focus:ring-[#3F806F]/20 disabled:bg-[#F7F8F4]"
                  />
                  <button
                    type="submit"
                    disabled={sendMutation.isPending || !inputValue.trim()}
                    className="inline-flex items-center justify-center gap-2 rounded-lg bg-[#3F806F] px-4 py-2.5 text-sm font-semibold text-white hover:bg-[#356c5e] focus:outline-none focus:ring-2 focus:ring-[#3F806F]/30 disabled:cursor-not-allowed disabled:opacity-50"
                  >
                    <Send className="h-4 w-4" aria-hidden="true" />
                    Send
                  </button>
                </form>
              </div>
            </Card>
          </div>
        </div>
      )}
    </div>
  );
}
