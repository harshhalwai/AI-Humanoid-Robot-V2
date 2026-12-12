import axios from 'axios';

const API_BASE_URL = (import.meta.env.VITE_API_BASE_URL || '').replace(/\/+$/, '');

export function getApiBaseUrl() {
  return API_BASE_URL;
}

export function getWsBaseUrl() {
  const configured = (import.meta.env.VITE_WS_BASE_URL || '').replace(/\/+$/, '');
  if (configured) return configured;
  if (API_BASE_URL) {
    return API_BASE_URL.replace(/^https:/, 'wss:').replace(/^http:/, 'ws:');
  }
  const proto = window.location.protocol === 'https:' ? 'wss:' : 'ws:';
  return `${proto}//${window.location.host}`;
}

export const apiClient = axios.create({
  baseURL: API_BASE_URL,
  timeout: 30000,
});

apiClient.interceptors.request.use((config) => {
  const token = localStorage.getItem('robot_dashboard_token');
  if (token) {
    config.headers.Authorization = `Bearer ${token}`;
  }
  return config;
});

apiClient.interceptors.response.use(
  (response) => response,
  (error) => {
    if (error?.response?.status === 401) {
      window.dispatchEvent(new Event('robot-auth-expired'));
    }
    return Promise.reject(error);
  }
);

export const api = {
  health: () => apiClient.get('/api/health').then((r) => r.data),
  login: (username, password) =>
    apiClient.post('/api/auth/login', { username, password }).then((r) => r.data),
  me: () => apiClient.get('/api/auth/me').then((r) => r.data),

  getOverview: () => apiClient.get('/api/dashboard/overview').then((r) => r.data),
  getActivity: (params = {}) =>
    apiClient.get('/api/dashboard/activity', { params }).then((r) => r.data),
  getAnalytics: () => apiClient.get('/api/dashboard/analytics').then((r) => r.data),

  getDevices: () => apiClient.get('/api/devices').then((r) => r.data),
  getDevice: (deviceId) => apiClient.get(`/api/devices/${deviceId}`).then((r) => r.data),
  registerDevice: (payload) => apiClient.post('/api/devices/register', payload).then((r) => r.data),
  disconnectDevice: (deviceId, reason = 'Disconnected from dashboard') =>
    apiClient.post(`/api/devices/${deviceId}/disconnect`, { reason }).then((r) => r.data),

  getConversations: (params = {}) =>
    apiClient.get('/api/conversations', { params }).then((r) => r.data),
  getConversation: (conversationId) =>
    apiClient.get(`/api/conversations/${conversationId}`).then((r) => r.data),

  getAudioRecords: (params = {}) =>
    apiClient.get('/api/audio', { params }).then((r) => r.data),
  getAudioDownloadUrl: (audioId) => {
    const token = localStorage.getItem('robot_dashboard_token') || '';
    return `${API_BASE_URL}/api/audio/${audioId}/download?token=${encodeURIComponent(token)}`;
  },

  getSettings: () => apiClient.get('/api/settings').then((r) => r.data),
  updateSettings: (payload) => apiClient.put('/api/settings', payload).then((r) => r.data),
  testGemini: () => apiClient.post('/api/settings/test-gemini').then((r) => r.data),
};
