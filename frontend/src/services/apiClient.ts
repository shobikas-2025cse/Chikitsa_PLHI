import axios, { AxiosError, AxiosInstance } from 'axios';
import { getAccessToken } from '../auth/accessTokenProvider';
export { setAccessTokenProvider, type AccessTokenProvider } from '../auth/accessTokenProvider';

/**
 * Base URL for the Chikitsa FastAPI backend, configured via environment variable.
 * Never hardcode secrets, API keys, or Supabase credentials in frontend code.
 */
const API_BASE_URL =
  import.meta.env.VITE_API_BASE_URL?.trim() || 'http://localhost:8000/api/v1';

export interface ApiErrorPayload {
  message: string;
  code?: string;
  status?: number;
}

export const apiClient: AxiosInstance = axios.create({
  baseURL: API_BASE_URL,
  timeout: 15000,
  headers: {
    'Content-Type': 'application/json',
    Accept: 'application/json',
  },
});

apiClient.interceptors.request.use(async (config) => {
  const accessToken = await getAccessToken();
  config.headers.Authorization = `Bearer ${accessToken}`;
  return config;
});

/**
 * Central response interceptor normalizing API errors.
 * Sensitive health data and bearer tokens are never persisted in browser storage.
 */
apiClient.interceptors.response.use(
  (response) => response,
  (error: AxiosError<{ detail?: string; message?: string }>) => {
    const normalized: ApiErrorPayload = {
      status: error.response?.status,
      code: error.code,
      message:
        error.response?.data?.detail ||
        error.response?.data?.message ||
        error.message ||
        'An unexpected network error occurred.',
    };
    return Promise.reject(normalized);
  }
);

export function isMockModeEnabled(): boolean {
  const flag = import.meta.env.VITE_USE_MOCK_DATA;
  return flag === undefined || flag === '' || flag === 'true';
}
