export class ApiError extends Error {
  constructor(
    public status: number,
    message: string,
    public payload?: unknown,
  ) {
    super(message);
  }
}

let onUnauthorized: () => void = () => {};

export function setUnauthorizedHandler(handler: () => void): void {
  onUnauthorized = handler;
}

async function errorFrom(response: Response): Promise<ApiError> {
  const data: unknown = await response.json().catch(() => null);
  const detail =
    data !== null && typeof data === "object" && "detail" in data && typeof data.detail === "string"
      ? data.detail
      : `Ошибка ${response.status}`;
  return new ApiError(response.status, detail, data);
}

async function request(path: string, init: RequestInit): Promise<Response> {
  const response = await fetch(`/api${path}`, { credentials: "same-origin", ...init });
  if (response.status === 401) {
    onUnauthorized();
    throw new ApiError(401, "Сессия истекла");
  }
  if (!response.ok) {
    throw await errorFrom(response);
  }
  return response;
}

export async function api<T>(path: string, init: RequestInit & { json?: unknown } = {}): Promise<T> {
  const { json, headers, ...rest } = init;
  const response = await request(path, {
    headers: json !== undefined ? { "Content-Type": "application/json", ...headers } : headers,
    body: json !== undefined ? JSON.stringify(json) : rest.body,
    ...rest,
  });
  if (response.status === 204) {
    return undefined as T;
  }
  return (await response.json()) as T;
}

export async function apiUpload<T>(path: string, form: FormData): Promise<T> {
  const response = await request(path, { method: "POST", body: form });
  return (await response.json()) as T;
}

export async function apiBlob(path: string): Promise<Blob> {
  const response = await request(path, {});
  return response.blob();
}
