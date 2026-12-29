import { Sparkles } from 'lucide-react';

interface CopilotPromptSuggestionsProps {
  questions: string[];
  disabled?: boolean;
  onSelectQuestion: (question: string) => void;
}

export function CopilotPromptSuggestions({
  questions,
  disabled = false,
  onSelectQuestion,
}: CopilotPromptSuggestionsProps) {
  return (
    <div className="space-y-2">
      <div className="flex items-center gap-1.5 text-xs font-medium text-[#78847E]">
        <Sparkles className="h-3.5 w-3.5 text-[#3F806F]" aria-hidden="true" />
        <span>Suggested questions</span>
      </div>
      <div className="flex flex-wrap gap-2">
        {questions.map((question) => (
          <button
            key={question}
            type="button"
            disabled={disabled}
            onClick={() => onSelectQuestion(question)}
            className="rounded-lg border border-[#E5E9E5] bg-[#F7F8F4] px-3 py-1.5 text-left text-xs font-medium text-[#283A35] transition-colors hover:border-[#D4E4DC] hover:bg-[#E5EEE7] disabled:cursor-not-allowed disabled:opacity-50"
          >
            {question}
          </button>
        ))}
      </div>
    </div>
  );
}
