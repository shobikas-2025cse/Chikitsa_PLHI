import axios, { AxiosError, AxiosInstance } from 'axios';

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

/**
 * Central response interceptor normalizing API errors.
 * Note: Authentication headers or HttpOnly session credentials should be attached
 * by the shared project auth provider when integrated; never persist sensitive
 * health data in browser localStorage.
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
