import axios from 'axios';

const getBaseUrl = () => {
  return import.meta.env.VITEAPIURL?.trim() ||
    'https://intellidesk-backend-v87v.onrender.com/api/v1';
};

const api = axios.create({
  baseURL: getBaseUrl(),
  headers: {
    'Content-Type': 'application/json',
  },
  timeout: 60000,
});

api.interceptors.request.use(
  (config) => {
    const token = localStorage.getItem('intellidesk_token');
    if (token) {
      config.headers.Authorization = `Bearer ${token}`;
    }
    return config;
  },
  (error) => Promise.reject(error)
);

api.interceptors.response.use(
  (response) => response,
  (error) => {
    if (error.response?.status === 401) {
      console.warn('Unauthorized request, session may have expired.');
    }
    return Promise.reject(error);
  }
);

export default api;
