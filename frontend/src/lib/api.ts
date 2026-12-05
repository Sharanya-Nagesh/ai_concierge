const BASE = (import.meta.env.VITE_API_BASE_URL ?? 'http://localhost:8000').replace(/\/$/, '');

export type Conversation = {
  id?: string;
  conversation_id?: string;
  user_id?: string;
  title?: string;
};

export type ChatResponse = {
  conversation_id: string;
  user_message: string;
  assistant_message: string;
};

function getAccessToken(): string | null {
  return sessionStorage.getItem('access_token');
}

function decodeJwtPayload(token: string): Record<string, unknown> | null {
  try {
    const payload = token.split('.')[1];
    if (!payload) return null;
    const normalized = payload.replace(/-/g, '+').replace(/_/g, '/');
    const decoded = atob(normalized.padEnd(Math.ceil(normalized.length / 4) * 4, '='));
    return JSON.parse(decoded) as Record<string, unknown>;
  } catch {
    return null;
  }
}

/** Finds the user ID in common JWT claim names. */
export function getUserIdFromAccessToken(): string | null {
  // For local development, use the user ID obtained from GET /users/me.
  const storedUserId = sessionStorage.getItem('user_id');
  if (storedUserId?.trim()) {
    return storedUserId.trim();
  }

  // Otherwise, try to read it from the JWT.
  const token = getAccessToken();
  if (!token) return null;

  const payload = decodeJwtPayload(token);
  if (!payload) return null;

  const candidates = [payload.user_id, payload.id, payload.sub];
  const value = candidates.find(
    (candidate) => typeof candidate === 'string' && candidate.trim()
  );

  return typeof value === 'string' ? value : null;
}

export async function apiRequest<T>(path: string, options: RequestInit = {}): Promise<T> {
  const token = getAccessToken();
  const headers = new Headers(options.headers);
  if (options.body && !headers.has('Content-Type')) headers.set('Content-Type', 'application/json');
  headers.set('Accept', 'application/json');
  if (token) headers.set('Authorization', `Bearer ${token}`);

  const response = await fetch(`${BASE}${path}`, { ...options, headers });
  if (!response.ok) {
    const body = await response.text();
    let detail = body || `HTTP ${response.status}`;
    try {
      const parsed = JSON.parse(body) as { detail?: unknown; message?: unknown };
      if (typeof parsed.detail === 'string') detail = parsed.detail;
      else if (typeof parsed.message === 'string') detail = parsed.message;
    } catch {
      // Keep the raw response text for non-JSON errors.
    }
    throw new Error(`${response.status}: ${detail}`);
  }
  if (response.status === 204) return undefined as T;
  return response.json() as Promise<T>;
}

export async function createConversation(title: string): Promise<string> {
  const userId = getUserIdFromAccessToken();
  if (!userId) {
    throw new Error('Could not find your user ID in the access token. Please sign in again or provide the user ID from your login/profile response.');
  }
  const result = await apiRequest<Conversation>('/conversations/', {
    method: 'POST',
    body: JSON.stringify({ user_id: userId, title }),
  });
  const id = result.id ?? result.conversation_id;
  if (!id) throw new Error('Conversation was created, but the response did not include an id. Check the POST /conversations/ response schema.');
  return id;
}

export function sendChatMessage(conversationId: string, message: string): Promise<ChatResponse> {
  return apiRequest<ChatResponse>('/chat/', {
    method: 'POST',
    body: JSON.stringify({ conversation_id: conversationId, message }),
  });
}

export async function checkHealth(): Promise<boolean> {
  try {
    const response = await fetch(`${BASE}/health`);
    return response.ok;
  } catch {
    return false;
  }
}
