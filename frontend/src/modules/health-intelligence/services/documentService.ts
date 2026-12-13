import type { AxiosRequestConfig } from 'axios';
import { apiClient } from '../../../services/apiClient';
import { createDocumentWorkflow } from './documentWorkflow';

export const documentWorkflow = createDocumentWorkflow({
  post: async (url, data, config) => apiClient.post(url, data, config as AxiosRequestConfig),
});
