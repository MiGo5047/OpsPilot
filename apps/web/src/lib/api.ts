import createClient, { type Middleware } from "openapi-fetch";

import type { components, paths } from "./api-schema";

export type Schemas = components["schemas"];
export type Me = Schemas["MeOut"];
export type Product = Schemas["ProductOut"];
export type Movement = Schemas["MovementOut"];
export type InventorySummary = Schemas["InventorySummary"];
export type ImportJob = Schemas["ImportJobOut"];
export type Proposal = Schemas["ProposalOut"];
export type AuditEvent = Schemas["AuditEventOut"];
export type ChatResponse = Schemas["ChatResponse"];
export type AuthConfig = Schemas["AuthConfig"];

export class ApiError extends Error {
  constructor(
    public status: number,
    message: string,
  ) {
    super(message);
  }
}

// The CSRF token comes from /auth/me and is sent on every state-changing request.
let csrfToken = "";
export function setCsrfToken(token: string) {
  csrfToken = token;
}

const csrf: Middleware = {
  onRequest({ request }) {
    if (!["GET", "HEAD", "OPTIONS"].includes(request.method) && csrfToken) {
      request.headers.set("x-csrf-token", csrfToken);
    }
    return request;
  },
};

export const api = createClient<paths>({ baseUrl: "/api", credentials: "same-origin" });
api.use(csrf);

function detailOf(error: unknown): string {
  if (error && typeof error === "object" && "detail" in error) {
    const d = (error as { detail: unknown }).detail;
    if (typeof d === "string") return d;
    if (Array.isArray(d) && d[0]?.msg) return String(d[0].msg);
  }
  return "Something went wrong";
}

/** Unwrap an openapi-fetch result: return data or throw ApiError. */
export async function call<T>(
  p: Promise<{ data?: T; error?: unknown; response: Response }>,
): Promise<T> {
  const { data, error, response } = await p;
  if (!response.ok) throw new ApiError(response.status, detailOf(error));
  return data as T;
}

/** Multipart upload (kept outside openapi-fetch so the browser sets the boundary). */
export async function uploadImport(file: File): Promise<ImportJob> {
  const form = new FormData();
  form.append("file", file);
  const res = await fetch("/api/imports", {
    method: "POST",
    body: form,
    credentials: "same-origin",
    headers: { "x-csrf-token": csrfToken },
  });
  const body = await res.json().catch(() => ({}));
  if (!res.ok) throw new ApiError(res.status, detailOf(body));
  return body as ImportJob;
}

export const can = (me: Me | undefined, permission: string) =>
  !!me?.permissions.includes(permission);
