import { useEffect, useState } from 'react';
import { ExternalLink, FileText, LoaderCircle, X } from 'lucide-react';
import { fetchMedicalDocumentFileBlob } from '../services/documentService';
import { extractApiErrorMessage } from '../services/healthIntelligenceService';

interface DocumentPreviewModalProps {
  documentId: string | null;
  fileName: string;
  displayName?: string;
  fileFormat?: string;
  onClose: () => void;
}

export function DocumentPreviewModal({
  documentId,
  fileName,
  displayName,
  fileFormat,
  onClose,
}: DocumentPreviewModalProps) {
  const [objectUrl, setObjectUrl] = useState<string | null>(null);
  const [contentType, setContentType] = useState<string>('');
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');

  useEffect(() => {
    if (!documentId) {
      setObjectUrl(null);
      setContentType('');
      setError('');
      return;
    }

    let cancelled = false;
    let createdUrl: string | null = null;
    setLoading(true);
    setError('');
    setObjectUrl(null);

    void fetchMedicalDocumentFileBlob(documentId)
      .then(({ blob, contentType: detectedType }) => {
        if (cancelled) return;
        createdUrl = URL.createObjectURL(blob);
        setContentType(detectedType);
        setObjectUrl(createdUrl);
      })
      .catch((err: unknown) => {
        if (cancelled) return;
        setError(
          extractApiErrorMessage(
            err,
            'Could not load the original document from private storage.'
          )
        );
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });

    return () => {
      cancelled = true;
      if (createdUrl) {
        URL.revokeObjectURL(createdUrl);
      }
    };
  }, [documentId]);

  if (!documentId) return null;

  const isImage =
    contentType.startsWith('image/') ||
    ['JPG', 'JPEG', 'PNG'].includes((fileFormat ?? '').toUpperCase());

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-[#283A35]/50 p-4"
      role="dialog"
      aria-modal="true"
      aria-label={`Document preview: ${fileName}`}
    >
      <div className="flex max-h-[90vh] w-full max-w-4xl flex-col overflow-hidden rounded-xl border border-[#E5E9E5] bg-[#FFFFFF] shadow-xl">
        <div className="flex items-center justify-between gap-3 border-b border-[#E5E9E5] px-5 py-3.5">
          <div className="flex min-w-0 items-center gap-2.5">
            <FileText className="h-5 w-5 shrink-0 text-[#3F806F]" aria-hidden="true" />
            <div className="min-w-0">
              <h2 className="truncate text-sm font-semibold text-[#283A35]">
                {displayName || fileName}
              </h2>
              <p className="truncate text-xs text-[#78847E]">
                Original file: {fileName}
                {fileFormat ? ` · ${fileFormat}` : ''}
              </p>
            </div>
          </div>
          <div className="flex items-center gap-2">
            {objectUrl ? (
              <a
                href={objectUrl}
                target="_blank"
                rel="noopener noreferrer"
                className="inline-flex items-center gap-1.5 rounded-lg border border-[#E5E9E5] bg-[#F7F8F4] px-3 py-1.5 text-xs font-medium text-[#283A35] hover:bg-[#E5EEE7]"
              >
                <ExternalLink className="h-3.5 w-3.5 text-[#3F806F]" aria-hidden="true" />
                Open in tab
              </a>
            ) : null}
            <button
              type="button"
              onClick={onClose}
              aria-label="Close document preview"
              className="rounded-lg p-1.5 text-[#78847E] hover:bg-[#F7F8F4] hover:text-[#283A35]"
            >
              <X className="h-5 w-5" aria-hidden="true" />
            </button>
          </div>
        </div>

        <div className="flex-1 overflow-auto bg-[#F7F8F4] p-4">
          {loading ? (
            <div className="flex h-64 items-center justify-center gap-2 text-sm text-[#52645C]">
              <LoaderCircle className="h-5 w-5 animate-spin text-[#3F806F]" />
              Loading encrypted document securely…
            </div>
          ) : error ? (
            <div className="rounded-lg border border-red-200 bg-red-50 p-4 text-sm text-red-800">
              {error}
            </div>
          ) : objectUrl ? (
            isImage ? (
              <div className="flex justify-center">
                <img
                  src={objectUrl}
                  alt={fileName}
                  className="max-h-[72vh] w-auto rounded-lg border border-[#E5E9E5] bg-white object-contain"
                />
              </div>
            ) : (
              <iframe
                src={objectUrl}
                title={fileName}
                className="h-[72vh] w-full rounded-lg border border-[#E5E9E5] bg-white"
              />
            )
          ) : null}
        </div>
      </div>
    </div>
  );
}
