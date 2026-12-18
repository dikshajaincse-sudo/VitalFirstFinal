import axios from "axios";

const base = (import.meta.env.VITE_API_URL || "http://localhost:8000").replace(
  /\/$/,
  "",
);
export const api = axios.create({ baseURL: base + "/api/v1", timeout: 12000 });
export const liveUrl =
  (import.meta.env.VITE_WS_URL || base.replace(/^http/, "ws")).replace(
    /\/$/,
    "",
  ) + "/api/v1/live";

let token = null;
export function setToken(value) {
  token = value;
}

api.interceptors.request.use((config) => {
  if (token) config.headers.Authorization = "Bearer " + token;
  return config;
});

api.interceptors.response.use(
  (response) => response.data,
  (error) => {
    if (
      error.response?.data?.error?.code === "INVALID_SESSION" &&
      token &&
      error.config?.headers?.Authorization === "Bearer " + token
    ) {
      window.dispatchEvent(new Event("vital:expired"));
    }
    return Promise.reject(error);
  },
);

export function errorText(error) {
  const data = error?.response?.data?.error;
  const fields = Object.entries(data?.field_errors || {}).map(
    ([key, value]) => key + " — " + value,
  );
  if (fields.length) return data.message + " " + fields.join(" ");
  return (
    data?.message ||
    (error?.code === "ECONNABORTED"
      ? "The request timed out. Try again."
      : "Could not reach the service. Check your connection and try again.")
  );
}
