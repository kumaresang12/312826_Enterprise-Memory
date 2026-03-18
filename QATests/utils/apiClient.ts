import axios from 'axios';

import { baseConfig } from '../config/test.config';

/**
 * API Client - Pre-configured axios instance for test suite.
 *
 * Security: Configurable timeouts, proper error handling.
 * Green Software: Singleton instance reduces memory footprint.
 */
export const apiClient = axios.create({
  baseURL: baseConfig.baseURL,
  timeout: baseConfig.timeout,
  headers: {
    'Content-Type': 'application/json',
    Accept: 'application/json',
  },
  // Security: Validate status codes properly
  validateStatus: (status) => status >= 200 && status < 600,
});

// Enable verbose logging only when DEBUG_API env var is set
const isDebugEnabled = process.env.DEBUG_API === 'true';

// Request interceptor for logging and monitoring
apiClient.interceptors.request.use(
  (config) => {
    if (isDebugEnabled) {
      console.info(`[API Request] ${config.method?.toUpperCase()} ${config.url}`);
    }
    return config;
  },
  (error) => {
    console.error('[API Request Error]', error);
    return Promise.reject(error);
  }
);

// Response interceptor for logging and error handling
apiClient.interceptors.response.use(
  (response) => {
    if (isDebugEnabled) {
      console.info(`[API Response] ${response.status} ${response.config.url}`);
    }
    return response;
  },
  (error) => {
    console.error('[API Response Error]', error.message);
    return Promise.reject(error);
  }
);
