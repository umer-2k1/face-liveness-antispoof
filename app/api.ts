import Constants from 'expo-constants';

// Expo tells the phone which computer it loaded the app from. The API runs on the same computer.
const host = Constants.expoConfig?.hostUri?.split(':')[0] ?? 'localhost';
export const DEFAULT_SERVER = `http://${host}:8000`;

export type Me = {
  name: string;
  enrolled: boolean;
  checked_in: boolean;
  logs: { kind: 'in' | 'out'; at: string }[];
};
export type Challenge = { id: string; action: string; instruction: string };
export type Metrics = Record<string, string | number | null>;

export class ApiError extends Error {
  constructor(message: string, public code = '', public metrics: Metrics = {}, public status = 0) {
    super(message);
  }
}

export async function api<T>(server: string, path: string, token = '', body?: object, method = body ? 'POST' : 'GET'): Promise<T> {
  const abort = new AbortController();
  const timer = setTimeout(() => abort.abort(), 60_000);
  try {
    const res = await fetch(server.trim().replace(/\/+$/, '') + path, {
      method,
      headers: { 'Content-Type': 'application/json', ...(token && { Authorization: `Bearer ${token}` }) },
      body: body && JSON.stringify(body),
      signal: abort.signal,
    }).catch(() => {
      throw new ApiError(`Cannot reach ${server}. Check the address, the Wi-Fi and the server.`);
    });
    const data = await res.json().catch(() => ({}));
    if (!res.ok) {
      const detail = Array.isArray(data.detail) ? `${data.detail[0].loc.at(-1)}: ${data.detail[0].msg}` : data.detail;
      throw new ApiError(detail ?? `Server error ${res.status}`, data.code, data.metrics, res.status);
    }
    return data;
  } finally {
    clearTimeout(timer);
  }
}
