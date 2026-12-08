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
      <div className="flex items-center gap-1.5 text-xs font-medium text-slate-500">
        <Sparkles className="h-3.5 w-3.5 text-teal-600" aria-hidden="true" />
        <span>Suggested questions grounded in your records</span>
      </div>
      <div className="flex flex-wrap gap-2">
        {questions.map((question) => (
          <button
            key={question}
            type="button"
            disabled={disabled}
            onClick={() => onSelectQuestion(question)}
            className="rounded-lg border border-slate-200 bg-white px-3 py-1.5 text-left text-xs font-medium text-slate-700 transition-colors hover:border-teal-300 hover:bg-teal-50/50 hover:text-teal-800 disabled:cursor-not-allowed disabled:opacity-50"
          >
            {question}
          </button>
        ))}
      </div>
    </div>
  );
}
