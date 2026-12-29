import { MessageSquare, Plus, Trash2 } from 'lucide-react';
import {
  Card,
  EmptyState,
  ErrorState,
  LoadingState,
} from '../../../components';
import {
  extractApiErrorMessage,
  type ChatSessionMetadata,
} from '../services/healthIntelligenceService';
import { formatDateTime } from './recordDisplayUtils';

interface ChatHistorySidebarProps {
  sessions: ChatSessionMetadata[];
  activeSessionId: string | null;
  isLoading: boolean;
  isError: boolean;
  error: unknown;
  isCreating: boolean;
  deletingSessionId: string | null;
  onRetry: () => void;
  onCreateSession: () => void;
  onSelectSession: (sessionId: string) => void;
  onDeleteSession: (sessionId: string) => void;
}

export function ChatHistorySidebar({
  sessions,
  activeSessionId,
  isLoading,
  isError,
  error,
  isCreating,
  deletingSessionId,
  onRetry,
  onCreateSession,
  onSelectSession,
  onDeleteSession,
}: ChatHistorySidebarProps) {
  return (
    <Card className="flex flex-col space-y-4">
      <div className="flex items-center justify-between gap-2">
        <div>
          <h2 className="text-sm font-semibold text-[#283A35]">
            Chat History
          </h2>
          <p className="text-xs text-[#78847E]">
            Saved conversations
          </p>
        </div>
        <button
          type="button"
          onClick={onCreateSession}
          disabled={isCreating}
          className="inline-flex items-center gap-1.5 rounded-lg bg-[#3F806F] px-3 py-1.5 text-xs font-semibold text-white hover:bg-[#356c5e] disabled:opacity-50"
        >
          <Plus className="h-3.5 w-3.5" aria-hidden="true" />
          New Chat
        </button>
      </div>

      {isLoading ? (
        <LoadingState label="Loading conversations..." />
      ) : isError ? (
        <ErrorState
          title="Unable to load conversations"
          message={extractApiErrorMessage(error, 'Failed to list chat sessions.')}
          onRetry={onRetry}
        />
      ) : sessions.length === 0 ? (
        <EmptyState
          icon={<MessageSquare className="h-5 w-5" aria-hidden="true" />}
          title="No previous conversations"
          description="Start a new conversation or ask a question to begin."
        />
      ) : (
        <ul className="max-h-[460px] space-y-2 overflow-y-auto pr-1">
          {sessions.map((session, index) => {
            const isActive = session.id === activeSessionId;
            const isDeleting = deletingSessionId === session.id;
            return (
              <li
                key={session.id}
                className={`flex items-center justify-between gap-2 rounded-lg border px-3 py-2.5 transition-colors ${
                  isActive
                    ? 'border-[#3F806F] bg-[#E5EEE7]'
                    : 'border-[#E5E9E5] bg-[#F7F8F4] hover:border-[#D4E4DC]'
                }`}
              >
                <button
                  type="button"
                  onClick={() => onSelectSession(session.id)}
                  className="min-w-0 flex-1 text-left"
                >
                  <div className="truncate text-xs font-semibold text-[#283A35]">
                    Conversation {sessions.length - index}
                  </div>
                  <div className="mt-0.5 truncate text-[11px] text-[#78847E]">
                    Updated {formatDateTime(session.updated_at)}
                  </div>
                </button>
                <button
                  type="button"
                  onClick={() => onDeleteSession(session.id)}
                  disabled={isDeleting}
                  aria-label={`Delete conversation updated ${formatDateTime(session.updated_at)}`}
                  title="Delete conversation"
                  className="inline-flex shrink-0 items-center gap-1 rounded-md border border-transparent px-2 py-1 text-xs font-medium text-[#78847E] hover:border-rose-200 hover:bg-rose-50 hover:text-rose-700 disabled:opacity-50"
                >
                  <Trash2 className="h-3.5 w-3.5" aria-hidden="true" />
                  <span className="sr-only sm:not-sr-only">Delete</span>
                </button>
              </li>
            );
          })}
        </ul>
      )}
    </Card>
  );
}
