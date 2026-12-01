import { AlertCircle, CheckCircle2, FileText, LoaderCircle, Trash2 } from "lucide-react";
import type { Analysis, DocumentList } from "@/lib/api/client";

const titles = {
  queued: "Buscando documentos", extracting: "Leyendo tus PDFs",
  prepared: "Revisión completada", failed: "La revisión necesita atención", cancelled: "Revisión cancelada",
  indexing: "Preparando el índice", ready: "Índice preparado",
};
const documentLabels = { pending: "Pendiente", processed: "Leído", skipped: "Omitido", failed: "No se pudo leer" };

export function DocumentReview({ analysis, documents, disabled, onRemove, onIndex, openaiConfigured }: {
  analysis: Analysis;
  documents: DocumentList | null;
  disabled: boolean;
  onRemove: () => void;
  onIndex: () => void;
  openaiConfigured: boolean;
}) {
  const busy = ["queued", "extracting", "indexing"].includes(analysis.status);
  const percent = analysis.status === "indexing" ? (analysis.chunk_count ? Math.round(100 * (analysis.embedded_count ?? 0) / analysis.chunk_count) : 0) : analysis.pdf_count ? Math.round(100 * analysis.processed_count / analysis.pdf_count) : 0;
  const indexPhases = { chunking: "Dividiendo el texto en fragmentos…", embeddings: `${analysis.embedded_count ?? 0} de ${analysis.chunk_count ?? 0} fragmentos preparados`, persistence: "Guardando el índice…" };
  const progressLabel = analysis.status === "indexing" ? indexPhases[analysis.phase as keyof typeof indexPhases] ?? "Preparando el índice…" : analysis.pdf_count === null ? "Buscando archivos PDF…" : `${analysis.processed_count} de ${analysis.pdf_count} PDFs revisados`;

  return (
    <section aria-labelledby="review-title" className="mt-6 rounded-2xl border border-slate-200 bg-white p-5 sm:p-6">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="flex items-center gap-2.5">{busy ? <LoaderCircle className="animate-spin text-violet-500" size={21} /> : ["prepared", "ready"].includes(analysis.status) ? <CheckCircle2 className="text-emerald-600" size={21} /> : <AlertCircle className="text-amber-600" size={21} />}<h2 id="review-title" className="text-lg font-semibold">{titles[analysis.status]}</h2></div>
        <button disabled={disabled} onClick={onRemove} className="flex items-center gap-1.5 rounded-lg px-2 py-1 text-sm text-slate-500 hover:bg-rose-50 hover:text-rose-700 disabled:opacity-40"><Trash2 size={15} />Borrar revisión</button>
      </div>
      <p className="mt-3 break-all text-sm text-slate-500">{analysis.directory_path}</p>
      <p className="mt-1 text-sm text-slate-400">{analysis.recursive ? "Incluye subcarpetas" : "Solo esta carpeta"}</p>
      <div className="mt-5 grid grid-cols-3 gap-3">
        {[{ label: "PDFs encontrados", value: analysis.pdf_count ?? "…" }, { label: "PDFs con texto", value: analysis.readable_count }, { label: "Páginas con texto", value: analysis.text_page_count }].map((item) => <div key={item.label} className="rounded-xl bg-slate-50 px-3 py-3"><p className="text-2xl font-semibold tracking-tight">{item.value}</p><p className="mt-1 text-sm leading-relaxed text-slate-500">{item.label}</p></div>)}
      </div>
      {busy && <div className="mt-4" role="status"><div className="h-1.5 overflow-hidden rounded-full bg-violet-100"><div className={`h-full rounded-full bg-[#7160d8] ${analysis.pdf_count === null || analysis.phase === "chunking" ? "w-1/3 animate-pulse" : ""}`} style={analysis.pdf_count === null || analysis.phase === "chunking" ? undefined : { width: `${percent}%` }} /></div><p className="mt-2 text-sm text-slate-500">{progressLabel}</p></div>}
      {analysis.error && <p role="alert" className="mt-4 rounded-xl bg-amber-50 p-4 text-sm leading-relaxed text-amber-900">{analysis.error}</p>}
      {analysis.status === "prepared" && <div className="mt-5 rounded-xl border border-violet-100 bg-violet-50 p-4"><p className="text-sm leading-relaxed text-slate-600">Crea el índice para buscar información en estos PDFs. Se enviará el texto extraído a OpenAI para generar sus embeddings.</p><button disabled={disabled || !openaiConfigured} onClick={onIndex} className="mt-3 rounded-xl bg-[#7160d8] px-4 py-2.5 text-sm font-semibold text-white hover:bg-[#6351c6] disabled:opacity-50">Crear índice con OpenAI</button>{!openaiConfigured && <p className="mt-2 text-sm text-amber-800">Falta configurar la clave de OpenAI en el servicio local.</p>}</div>}
      {analysis.status === "ready" && <p role="status" className="mt-4 rounded-xl bg-emerald-50 px-4 py-3 text-sm text-emerald-800">{analysis.chunk_count ?? 0} fragmentos indexados. Ya puedes conversar sobre los documentos sin volver a indexarlos.</p>}
      {analysis.warnings.length > 0 && <details className="mt-4 rounded-xl border border-amber-100 bg-amber-50 px-4 py-3 text-sm text-amber-900"><summary className="font-medium">Avisos de la revisión ({analysis.warnings.length})</summary><ul className="mt-3 space-y-2">{analysis.warnings.map((warning, index) => <li key={index} className="break-words leading-relaxed">{warning}</li>)}</ul></details>}

      {documents && documents.items.length > 0 && <div className="mt-5 divide-y divide-slate-100 border-t border-slate-100">{documents.items.map((document) => <details key={document.id} className="group py-3"><summary className="flex list-none items-center gap-3"><FileText size={19} className="shrink-0 text-[#9b8dc4]" /><div className="min-w-0 flex-1"><p className="break-all text-sm font-medium">{document.relative_path}</p><p className="mt-1 text-xs text-slate-400">{document.text_page_count} {document.text_page_count === 1 ? "página con texto" : "páginas con texto"} · {(document.size_bytes / 1024).toFixed(1)} KB</p></div><span className={`shrink-0 rounded-full px-2.5 py-1 text-xs ${document.status === "processed" ? "bg-emerald-50 text-emerald-700" : document.status === "pending" ? "bg-slate-100 text-slate-500" : "bg-amber-50 text-amber-800"}`}>{documentLabels[document.status]}</span></summary><div className="mt-3 rounded-xl bg-slate-50 p-4">{document.preview ? <><p className="mb-2 text-xs font-semibold tracking-wide text-slate-400 uppercase">Texto de muestra</p><p className="whitespace-pre-wrap text-sm leading-7 text-slate-600">{document.preview}</p></> : <p className="text-sm text-slate-500">{document.status === "pending" ? "La lectura de este PDF aún no ha comenzado." : document.warnings.join(" ")}</p>}</div></details>)}</div>}
      {documents && documents.total > documents.items.length && <p className="mt-3 text-sm text-slate-500">Mostrando los primeros {documents.items.length} de {documents.total} PDFs.</p>}
      {analysis.status === "prepared" && <p className="mt-3 text-sm leading-relaxed text-slate-500">La lectura se ha guardado en tu Mac. Puedes desplegar cada PDF para comprobar una muestra del texto.</p>}
    </section>
  );
}
