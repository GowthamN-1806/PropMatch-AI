import axios, { AxiosError } from "axios";

export const API_BASE_URL =
  import.meta.env.VITE_API_BASE_URL?.trim() || "http://localhost:8000";

export const apiClient = axios.create({
  baseURL: API_BASE_URL,
  timeout: 45000,
  headers: {
    Accept: "application/json",
    "Content-Type": "application/json",
  },
});

export function extractApiErrorMessage(error: unknown): string {
  if (error instanceof AxiosError) {
    const apiError = error.response?.data as
      | { error?: { message?: string }; detail?: string }
      | undefined;

    if (apiError?.error?.message) {
      return apiError.error.message;
    }
    if (apiError?.detail) {
      return apiError.detail;
    }
    if (error.code === "ERR_NETWORK") {
      return "Unable to reach backend API server.";
    }
    return error.message;
  }

  if (error instanceof Error) {
    return error.message;
  }

  return "An unexpected error occurred.";
}
