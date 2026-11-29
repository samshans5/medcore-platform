import axios from "axios";
import type { JwtClaims } from "../types/medcore";

const ACCESS_KEY = "medcore_access_token";
const REFRESH_KEY = "medcore_refresh_token";

export function decodeJwtClaims(token: string): JwtClaims | null {
  try {
    const base64Url = token.split(".")[1];
    const base64 = base64Url.replace(/-/g, "+").replace(/_/g, "/");
    const jsonPayload = decodeURIComponent(
      atob(base64)
        .split("")
        .map((c) => "%" + ("00" + c.charCodeAt(0).toString(16)).slice(-2))
        .join("")
    );
    return JSON.parse(jsonPayload) as JwtClaims;
  } catch {
    return null;
  }
}

export const tokenStore = {
  getAccess: () => sessionStorage.getItem(ACCESS_KEY),
  getRefresh: () => sessionStorage.getItem(REFRESH_KEY),
  setTokens: (access: string, refresh: string) => {
    sessionStorage.setItem(ACCESS_KEY, access);
    sessionStorage.setItem(REFRESH_KEY, refresh);
  },
  clear: () => {
    sessionStorage.removeItem(ACCESS_KEY);
    sessionStorage.removeItem(REFRESH_KEY);
  },
};

export const api = axios.create({
  baseURL: "/api/v1",
  headers: { "Content-Type": "application/json" },
});

api.interceptors.request.use((config) => {
  const token = tokenStore.getAccess();
  if (token) {
    config.headers.Authorization = `Bearer ${token}`;
  }
  return config;
});

api.interceptors.response.use(
  (response) => response,
  async (error) => {
    const original = error.config;
    if (error.response?.status === 401 && !original._retry && tokenStore.getRefresh()) {
      original._retry = true;
      try {
        const res = await axios.post("/api/v1/iam/token/refresh/", {
          refresh: tokenStore.getRefresh(),
        });
        tokenStore.setTokens(res.data.access, res.data.refresh ?? tokenStore.getRefresh()!);
        original.headers.Authorization = `Bearer ${res.data.access}`;
        return api(original);
      } catch {
        tokenStore.clear();
        window.location.reload();
      }
    }
    return Promise.reject(error);
  }
);