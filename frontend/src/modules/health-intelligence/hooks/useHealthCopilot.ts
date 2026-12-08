import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import {
  fetchCopilotHistory,
  resetMockCopilotSession,
  sendCopilotQuestion,
} from '../services/healthIntelligenceService';

const COPILOT_HISTORY_KEY = ['health-intelligence', 'copilot-history'] as const;

export function useHealthCopilot() {
  const queryClient = useQueryClient();

  const historyQuery = useQuery({
    queryKey: COPILOT_HISTORY_KEY,
    queryFn: fetchCopilotHistory,
  });

  const sendMutation = useMutation({
    mutationFn: (question: string) => sendCopilotQuestion(question),
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: COPILOT_HISTORY_KEY });
    },
  });

  const resetSession = async () => {
    resetMockCopilotSession();
    await queryClient.invalidateQueries({ queryKey: COPILOT_HISTORY_KEY });
  };

  return {
    historyQuery,
    sendMutation,
    resetSession,
  };
}
