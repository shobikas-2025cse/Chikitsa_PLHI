import type { AxiosRequestConfig } from 'axios';
import { apiClient } from '../../../services/apiClient';
import {
  createDocumentWorkflow,
  type LabReviewCorrectionPayload,
  type StructuredDocumentExtraction,
} from './documentWorkflow';
import type {
  DocumentDetailResponse,
  DocumentListResponse,
  DocumentRecoveryResponse,
  UpdateDocumentDisplayNameResponse,
} from '../types/health.types';

export const documentWorkflow = createDocumentWorkflow({
  post: async (url, data, config) => apiClient.post(url, data, config as AxiosRequestConfig),
});

export async function listMedicalDocuments(
  profileId?: string
): Promise<DocumentListResponse> {
  const { data } = await apiClient.get<DocumentListResponse>('/documents', {
    params: profileId ? { profile_id: profileId } : undefined,
  });
  return data;
}

export async function getMedicalDocumentDetail(
  documentId: string
): Promise<DocumentDetailResponse> {
  const { data } = await apiClient.get<DocumentDetailResponse>(
    `/documents/${encodeURIComponent(documentId)}`
  );
  return data;
}

export async function fetchMedicalDocumentFileBlob(
  documentId: string
): Promise<{ blob: Blob; contentType: string }> {
  const response = await apiClient.get<Blob>(
    `/documents/${encodeURIComponent(documentId)}/file`,
    { responseType: 'blob' }
  );
  const contentType =
    (typeof response.headers?.['content-type'] === 'string' &&
      response.headers['content-type']) ||
    response.data.type ||
    'application/octet-stream';
  return { blob: response.data, contentType };
}

export async function recoverMedicalDocument(
  documentId: string
): Promise<DocumentRecoveryResponse> {
  const { data } = await apiClient.post<DocumentRecoveryResponse>(
    `/documents/${encodeURIComponent(documentId)}/recover`
  );
  return data;
}

export async function updateMedicalDocumentDisplayName(
  documentId: string,
  displayName: string
): Promise<UpdateDocumentDisplayNameResponse> {
  const trimmed = displayName.trim();
  if (!trimmed) {
    throw new Error('Record display name cannot be empty.');
  }
  const { data } = await apiClient.patch<UpdateDocumentDisplayNameResponse>(
    `/documents/${encodeURIComponent(documentId)}/display-name`,
    { display_name: trimmed }
  );
  return data;
}

export async function saveLabReviewCorrections(
  documentId: string,
  results: LabReviewCorrectionPayload[]
): Promise<{ success: boolean; document_id: string; extraction: StructuredDocumentExtraction }> {
  const { data } = await apiClient.patch<{
    success: boolean;
    document_id: string;
    extraction: StructuredDocumentExtraction;
  }>(`/documents/${encodeURIComponent(documentId)}/lab-results`, { results });
  return data;
}
