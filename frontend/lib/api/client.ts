import type { components } from "@/types/api.generated";

export type Health = components["schemas"]["HealthResponse"];
export type FolderListing = components["schemas"]["FolderListing"];
export type FolderPreview = components["schemas"]["FolderPreview"];
export type Analysis = components["schemas"]["AnalysisResponse"];
export type DocumentList = components["schemas"]["DocumentListResponse"];
export type ReviewDocument = components["schemas"]["DocumentResponse"];
export type SearchResult = components["schemas"]["SearchResponse"];
type ErrorEnvelope = components["schemas"]["ErrorResponse"];
type CurrentAnalysis = components["schemas"]["CurrentAnalysisResponse"];

export class ApiError extends Error {
  constructor(public status: number, public code: string, message: string) {
    super(message);
  }
}

async function request<T>(path: string, options: RequestInit = {}): Promise<T> {
  const response = await fetch(`/api/v1${path}`, { ...options, cache: "no-store" });
  if (!response.ok) {
    const body = await response.json().catch(() => null) as ErrorEnvelope | null;
    throw new ApiError(response.status, body?.error?.code ?? "request_failed",
      body?.error?.message ?? "No se pudo completar la solicitud.");
  }
  return response.json() as Promise<T>;
}

export async function getHealth(signal?: AbortSignal): Promise<Health> {
  return request<Health>("/health", { signal });
}

export async function getFolders(path: string | null, signal?: AbortSignal): Promise<FolderListing> {
  const query = path ? `?${new URLSearchParams({ path })}` : "";
  return request<FolderListing>(`/folders${query}`, { signal });
}

export function getFolderPreview(path: string, recursive: boolean, signal?: AbortSignal): Promise<FolderPreview> {
  const query = new URLSearchParams({ path, recursive: String(recursive) });
  return request<FolderPreview>(`/folders/preview?${query}`, { signal });
}

export function getCurrentAnalysis(signal?: AbortSignal): Promise<CurrentAnalysis> {
  return request<CurrentAnalysis>("/analyses/current", { signal });
}

export function getDocuments(id: string, signal?: AbortSignal): Promise<DocumentList> {
  return request<DocumentList>(`/analyses/${id}/documents`, { signal });
}

export function createAnalysis(directory: string, recursive: boolean, signal?: AbortSignal): Promise<Analysis> {
  return request<Analysis>("/analyses", {
    method: "POST", headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ directory_path: directory, recursive }), signal,
  });
}

export function deleteAnalysis(id: string, signal?: AbortSignal): Promise<CurrentAnalysis> {
  return request<CurrentAnalysis>(`/analyses/${id}`, { method: "DELETE", signal });
}

export function createIndex(id: string, signal?: AbortSignal): Promise<Analysis> {
  return request<Analysis>(`/analyses/${id}/index`, { method: "POST", signal });
}

export function searchDocuments(id: string, query: string, signal?: AbortSignal): Promise<SearchResult> {
  return request<SearchResult>(`/analyses/${id}/search`, {
    method: "POST", headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ query, top_k: 5 }), signal,
  });
}
