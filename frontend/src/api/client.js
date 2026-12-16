import axios from "axios";

const API_BASE_URL = import.meta.env.VITE_API_BASE_URL || "/api/v1";

export const apiClient = axios.create({
  baseURL: API_BASE_URL,
  headers: { "Content-Type": "application/json" },
});

apiClient.interceptors.request.use((config) => {
  const token = sessionStorage.getItem("intellidq_access");
  if (token) {
    config.headers.Authorization = `Bearer ${token}`;
  }
  return config;
});

let isRefreshing = false;
let pendingQueue = [];

const flushQueue = (error, token = null) => {
  pendingQueue.forEach((p) => (error ? p.reject(error) : p.resolve(token)));
  pendingQueue = [];
};

apiClient.interceptors.response.use(
  (response) => response,
  async (error) => {
    const original = error.config;
    if (error.response?.status === 401 && !original._retry && !original.url?.includes("/auth/login/")) {
      const refresh = sessionStorage.getItem("intellidq_refresh");
      if (!refresh) {
        sessionStorage.removeItem("intellidq_access");
        return Promise.reject(error);
      }

      if (isRefreshing) {
        return new Promise((resolve, reject) => {
          pendingQueue.push({ resolve, reject });
        }).then((token) => {
          original.headers.Authorization = `Bearer ${token}`;
          return apiClient(original);
        });
      }

      original._retry = true;
      isRefreshing = true;
      try {
        const res = await axios.post(`${API_BASE_URL}/auth/token/refresh/`, { refresh });
        const newAccess = res.data.access;
        sessionStorage.setItem("intellidq_access", newAccess);
        if (res.data.refresh) {
          sessionStorage.setItem("intellidq_refresh", res.data.refresh);
        }
        flushQueue(null, newAccess);
        original.headers.Authorization = `Bearer ${newAccess}`;
        return apiClient(original);
      } catch (refreshErr) {
        flushQueue(refreshErr, null);
        sessionStorage.removeItem("intellidq_access");
        sessionStorage.removeItem("intellidq_refresh");
        return Promise.reject(refreshErr);
      } finally {
        isRefreshing = false;
      }
    }
    return Promise.reject(error);
  }
);

export function extractApiError(err, fallback = "Operation failed.") {
  const data = err?.response?.data;
  if (!data) return err?.message || fallback;
  if (typeof data.message === "string" && data.message !== "Request failed.") {
    return data.message;
  }
  if (typeof data.detail === "string") return data.detail;
  if (typeof data.details === "object" && data.details !== null) {
    if (Array.isArray(data.details.non_field_errors) && data.details.non_field_errors[0]) {
      return String(data.details.non_field_errors[0]);
    }
    const firstKey = Object.keys(data.details)[0];
    if (firstKey) {
      const val = data.details[firstKey];
      return `${firstKey}: ${Array.isArray(val) ? val[0] : JSON.stringify(val)}`;
    }
  }
  if (typeof data.message === "string") return data.message;
  return fallback;
}

export const authApi = {
  register: (payload) => apiClient.post("/auth/register/", payload),
  login: (payload) => apiClient.post("/auth/login/", payload),
  logout: (refresh) => apiClient.post("/auth/logout/", { refresh }),
  getProfile: () => apiClient.get("/auth/profile/"),
  updateProfile: (payload) => apiClient.patch("/auth/profile/", payload),
  changePassword: (payload) => apiClient.post("/auth/change-password/", payload),
  listUsers: () => apiClient.get("/auth/users/"),
  updateUserRole: (id, payload) => apiClient.patch(`/auth/users/${id}/`, payload),
};

export const datasetsApi = {
  list: (params) => apiClient.get("/datasets/", { params }),
  get: (id) => apiClient.get(`/datasets/${id}/`),
  update: (id, payload) => apiClient.patch(`/datasets/${id}/`, payload),
  remove: (id) => apiClient.delete(`/datasets/${id}/`),
  upload: (formData) =>
    apiClient.post("/datasets/upload/", formData, {
      headers: { "Content-Type": "multipart/form-data" },
    }),
  uploadNewVersion: (datasetId, formData) =>
    apiClient.post(`/datasets/${datasetId}/versions/upload/`, formData, {
      headers: { "Content-Type": "multipart/form-data" },
    }),
  listVersions: (datasetId) => apiClient.get(`/datasets/${datasetId}/versions/`),
  previewVersion: (versionId, params) =>
    apiClient.get(`/datasets/versions/${versionId}/preview/`, { params }),
  downloadVersion: (versionId, format) =>
    apiClient.get(`/datasets/versions/${versionId}/download/`, {
      params: { format },
      responseType: "blob",
    }),
};

export const profilingApi = {
  get: (versionId) => apiClient.get(`/profiling/versions/${versionId}/`),
  run: (versionId, force = true) => apiClient.post(`/profiling/versions/${versionId}/`, { force }),
};

export const qualityApi = {
  get: (versionId) => apiClient.get(`/quality/versions/${versionId}/`),
  run: (versionId, payload = {}) => apiClient.post(`/quality/versions/${versionId}/`, payload),
  getScoringInfo: () => apiClient.get("/quality/scoring-info/"),
};

export const anomaliesApi = {
  get: (versionId, params) => apiClient.get(`/anomalies/versions/${versionId}/`, { params }),
  run: (versionId, payload = {}) => apiClient.post(`/anomalies/versions/${versionId}/`, payload),
  review: (anomalyId, payload) => apiClient.patch(`/anomalies/${anomalyId}/review/`, payload),
};

export const cleaningApi = {
  list: (versionId, scope = "dataset") =>
    apiClient.get(`/cleaning/versions/${versionId}/`, { params: { scope } }),
  recommend: (versionId) => apiClient.post(`/cleaning/versions/${versionId}/`, {}),
  preview: (versionId, payload) => apiClient.post(`/cleaning/versions/${versionId}/preview/`, payload),
  decide: (operationId, decision, parameters) =>
    apiClient.post(`/cleaning/operations/${operationId}/${decision}/`, parameters ? { parameters } : {}),
  apply: (versionId, payload) => apiClient.post(`/cleaning/versions/${versionId}/apply/`, payload),
};

export const driftApi = {
  list: () => apiClient.get("/drift/"),
  compare: (payload) => apiClient.post("/drift/", payload),
  get: (id) => apiClient.get(`/drift/${id}/`),
};

export const reportsApi = {
  list: () => apiClient.get("/reports/"),
  generate: (payload) => apiClient.post("/reports/", payload),
  download: (reportId) =>
    apiClient.get(`/reports/${reportId}/download/`, { responseType: "blob" }),
  remove: (reportId) => apiClient.delete(`/reports/${reportId}/`),
};

export const dashboardApi = {
  summary: (params) => apiClient.get("/dashboard/summary/", { params }),
  auditLogs: () => apiClient.get("/audit/logs/"),
};
