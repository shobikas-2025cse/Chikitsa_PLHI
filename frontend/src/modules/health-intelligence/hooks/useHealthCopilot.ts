import { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import {
  createCopilotSession,
  deleteCopilotSession,
  getCopilotSessionHistory,
  listCopilotSessions,
  sendCopilotChat,
  type AssistantChatResponse,
} from '../services/healthIntelligenceService';

const SESSIONS_QUERY_KEY = ['health-intelligence', 'assistant-sessions'] as const;
const sessionHistoryKey = (sessionId: string | null) =>
  ['health-intelligence', 'assistant-session', sessionId] as const;

export function useHealthCopilot(profileId?: string) {
  const queryClient = useQueryClient();
  const [activeSessionId, setActiveSessionId] = useState<string | null>(null);
  const [lastChatResponse, setLastChatResponse] =
    useState<AssistantChatResponse | null>(null);

  const sessionsQuery = useQuery({
    queryKey: SESSIONS_QUERY_KEY,
    queryFn: () => listCopilotSessions(20, 0),
  });

  const historyQuery = useQuery({
    queryKey: sessionHistoryKey(activeSessionId),
    queryFn: () => getCopilotSessionHistory(activeSessionId!, 50, 0),
    enabled: Boolean(activeSessionId),
  });

  const createSessionMutation = useMutation({
    mutationFn: () => createCopilotSession(),
    onSuccess: async (data) => {
      setActiveSessionId(data.session.id);
      setLastChatResponse(null);
      await queryClient.invalidateQueries({ queryKey: SESSIONS_QUERY_KEY });
    },
  });

  const deleteSessionMutation = useMutation({
    mutationFn: (sessionId: string) => deleteCopilotSession(sessionId),
    onSuccess: async (_data, deletedSessionId) => {
      if (activeSessionId === deletedSessionId) {
        setActiveSessionId(null);
        setLastChatResponse(null);
      }
      queryClient.removeQueries({
        queryKey: sessionHistoryKey(deletedSessionId),
      });
      await queryClient.invalidateQueries({ queryKey: SESSIONS_QUERY_KEY });
    },
  });

  const sendMutation = useMutation({
    mutationFn: ({
      question,
      sessionId,
    }: {
      question: string;
      sessionId: string | null;
    }) => sendCopilotChat(question, sessionId, profileId),
    onSuccess: async (response) => {
      setActiveSessionId(response.session_id);
      setLastChatResponse(response);
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: SESSIONS_QUERY_KEY }),
        queryClient.invalidateQueries({
          queryKey: sessionHistoryKey(response.session_id),
        }),
      ]);
    },
  });

  const openSession = (sessionId: string) => {
    setActiveSessionId(sessionId);
    setLastChatResponse(null);
  };

  return {
    activeSessionId,
    lastChatResponse,
    sessionsQuery,
    historyQuery,
    createSessionMutation,
    deleteSessionMutation,
    sendMutation,
    openSession,
  };
}
