import axios from "axios";

// Empty on the Pi build: the admin page and the API are served from the same origin.
export const BASE = process.env.REACT_APP_BACKEND_URL ?? "";
export const api = axios.create({ baseURL: `${BASE}/api` });

const TOKEN_KEY = "ms_token";
export const getToken = () => localStorage.getItem(TOKEN_KEY);
export const setToken = (t) => (t ? localStorage.setItem(TOKEN_KEY, t) : localStorage.removeItem(TOKEN_KEY));

api.interceptors.request.use((config) => {
  const t = getToken();
  if (t) config.headers.Authorization = `Bearer ${t}`;
  return config;
});

api.interceptors.response.use(
  (r) => r,
  (err) => {
    if (err?.response?.status === 401 && !err.config.url.includes("/auth/login")) {
      setToken(null);
      window.dispatchEvent(new Event("ms-logout"));
    }
    return Promise.reject(err);
  }
);

export const mediaSrc = (url) => (url ? `${BASE}${url}` : null);

export const errMsg = (e, fallback = "Något gick fel") => {
  const d = e?.response?.data?.detail;
  if (typeof d === "string") return d;
  if (Array.isArray(d) && d[0]?.msg) return d[0].msg;
  return fallback;
};

export const formatSize = (b) => {
  if (b == null) return "";
  if (b > 1e9) return `${(b / 1e9).toFixed(1)} GB`;
  if (b > 1e6) return `${(b / 1e6).toFixed(1)} MB`;
  return `${Math.max(1, Math.round(b / 1e3))} kB`;
};

export const EFFECTS = [
  { value: "random", label: "Slumpad" },
  { value: "zoom_in", label: "Zooma in" },
  { value: "zoom_out", label: "Zooma ut" },
  { value: "pan_left", label: "Panorera vänster" },
  { value: "pan_right", label: "Panorera höger" },
  { value: "pan_up", label: "Panorera upp" },
  { value: "pan_down", label: "Panorera ner" },
  { value: "drift", label: "Mjuk drift" },
  { value: "none", label: "Ingen rörelse" },
];
