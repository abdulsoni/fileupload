/** Base URL for the authentication endpoints and the API token header. */
const RAW_API_BASE_URL =
  process.env.NEXT_PUBLIC_API_URL || "http://127.0.0.1:8000";

export const AUTH_API_BASE_URL = RAW_API_BASE_URL.replace(/\/$/, "");
