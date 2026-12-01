"use client";

import { useEffect, useRef, useState } from "react";
import { FileText, LoaderCircle, Search } from "lucide-react";
import { ApiError, searchDocuments, type SearchResult } from "@/lib/api/client";

export function SemanticSearch({ analysisId, onInvalidated }: {
  analysisId: string;
  onInvalidated: () => void;
}) {
  const [query, setQuery] = useState("");
  const [result, setResult] = useState<SearchResult | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);
  const controller = useRef<AbortController | null>(null);
  const alive = useRef(true);

  useEffect(() => {
    alive.current = true;
    return () => { alive.current = false; controller.current?.abort(); };
  }, []);

  async function search() {
    if (loading || !query.trim()) return;
    controller.current?.abort();
    const requestController = new AbortController();
    controller.current = requestController;
    setLoading(true); setError(null); setResult(null);
    const timeout = setTimeout(() => requestController.abort(), 90000);
    try {
      const response = await searchDocuments(analysisId, query.trim(), requestController.signal);
      if (alive.current && response.analysis_id === analysisId) setResult(response);
    } catch (failure: unknown) {
      if (!alive.current) return;
      setError(failure instanceof ApiError ? failure.message : "No se pudo completar la búsqueda. Vuelve a intentarlo.");
      if (failure instanceof ApiError && [409, 410].includes(failure.status)) onInvalidated();
    } finally {
      clearTimeout(timeout);
      if (alive.current) setLoading(false);
    }
  }

  return (
    <section aria-labelledby="search-title" className="mt-6 rounded-2xl border border-slate-200 bg-white p-5 sm:p-6">
      <h2 id="search-title" className="flex items-center gap-2 text-lg font-semibold"><Search size={20} className="text-[#7160d8]" />Buscar en los documentos</h2>
      <p className="mt-2 text-sm leading-relaxed text-slate-500">Escribe un tema o una pregunta para encontrar fragmentos con su archivo y página. Esta búsqueda muestra los extractos directamente, sin generar una respuesta.</p>
      <form onSubmit={(event) => { event.preventDefault(); void search(); }} className="mt-4 flex flex-col gap-3 sm:flex-row">
        <label htmlFor="semantic-query" className="sr-only">Tema o pregunta para buscar</label>
        <input id="semantic-query" value={query} onChange={(event) => setQuery(event.target.value)} maxLength={2000} disabled={loading} placeholder="Por ejemplo: ¿Cómo se crean agentes o aplicaciones?" className="min-w-0 flex-1 rounded-xl border border-slate-200 bg-slate-50 px-4 py-3 text-sm" />
        <button disabled={loading || !query.trim()} className="flex items-center justify-center gap-2 rounded-xl bg-[#7160d8] px-4 py-3 text-sm font-semibold text-white hover:bg-[#6351c6] disabled:opacity-50">{loading ? <LoaderCircle size={16} className="animate-spin" /> : <Search size={16} />}{loading ? "Buscando…" : "Buscar fragmentos"}</button>
      </form>
      {error && <p role="alert" className="mt-4 rounded-xl bg-amber-50 p-4 text-sm text-amber-900">{error}</p>}
      {result && <div aria-live="polite" className="mt-5"><p className="mb-3 text-sm text-slate-500">{result.sources.length} fragmentos encontrados, ordenados por similitud.</p><div className="space-y-3">{result.sources.map((source, index) => <article key={source.id} className="rounded-xl border border-slate-200 p-4"><p className="flex items-start gap-2 text-sm font-semibold"><FileText size={17} className="mt-0.5 shrink-0 text-[#9b8dc4]" /><span className="break-all">{source.relative_path}</span></p><p className="mt-1 text-xs text-slate-400">Fuente {index + 1} · Página {source.page_number}{source.page_label !== String(source.page_number) ? ` · Etiqueta ${source.page_label}` : ""}</p><p className="mt-3 whitespace-pre-wrap text-sm leading-7 text-slate-600">{source.excerpt}</p></article>)}</div></div>}
    </section>
  );
}
