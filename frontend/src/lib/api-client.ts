import axios, { type AxiosError } from "axios";

import { API_URL } from "@/lib/constants";

export class ApiError extends Error {
  status?: number;

  constructor(message: string, status?: number) {
    super(message);
    this.name = "ApiError";
    this.status = status;
  }
}

export const apiClient = axios.create({
  baseURL: API_URL,
  timeout: 15_000,
  headers: { "Content-Type": "application/json" },
});

// Request: tempat menambah token auth nanti
apiClient.interceptors.request.use((config) => config);

// Response: ubah semua error jadi ApiError dengan pesan yang jelas
apiClient.interceptors.response.use(
  (response) => response,
  (error: AxiosError<{ message?: string }>) => {
    const status = error.response?.status;
    const message =
      error.response?.data?.message ??
      (error.code === "ECONNABORTED" ? "Permintaan timeout" : error.message);

    return Promise.reject(new ApiError(message, status));
  },
);
