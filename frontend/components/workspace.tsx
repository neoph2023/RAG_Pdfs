"use client";

import { useEffect, useState } from "react";
import {
  BookOpen, Check, ChevronRight, CircleHelp, FileCheck2, FileText, Folder,
  FolderOpen, Info, Layers3, LoaderCircle, LockKeyhole, MessageSquare,
  Plus, RefreshCw, Search, Send, ShieldCheck, Sparkles, X,
} from "lucide-react";
import { getHealth, type Health } from "@/lib/api/client";
import { FolderBrowser } from "@/components/folder-browser";
import { DocumentReview } from "@/components/document-review";
import { SemanticSearch } from "@/components/semantic-search";
import { useAnalysis } from "@/hooks/use-analysis";
import { useFolderPreview } from "@/hooks/use-folder-preview";

type Connection = "checking" | "connected" | "disconnected";

export function Workspace() {
  const review = useAnalysis();
  const [directoryDraft, setDirectory] = useState<string | null>(null);
  const [recursiveDraft, setRecursive] = useState<boolean | null>(null);
  const directory = directoryDraft ?? review.analysis?.directory_path ?? "";
  const recursive = recursiveDraft ?? review.analysis?.recursive ?? true;
  const preview = useFolderPreview(directory, recursive);
  const [libraryOpen, setLibraryOpen] = useState(false);
  const [pickerOpen, setPickerOpen] = useState(false);
  const [connection, setConnection] = useState<Connection>("checking");
  const [health, setHealth] = useState<Health | null>(null);
  const [retry, setRetry] = useState(0);

  useEffect(() => {
    const controller = new AbortController();
    const timeout = setTimeout(() => controller.abort(), 8000);
    let active = true;
    getHealth(controller.signal).then((data) => {
      if (active) { setHealth(data); setConnection("connected"); }
    }).catch(() => {
      if (active) { setHealth(null); setConnection("disconnected"); }
    }).finally(() => clearTimeout(timeout));
    return () => { active = false; clearTimeout(timeout); controller.abort(); };
  }, [retry]);

  const connectionText = connection === "connected" ? "Servicio conectado"
    : connection === "checking" ? "Conectando…" : "Sin conexión";
  const blocked = !!review.pending || review.loading;
  const count = !directory.trim() ? 0 : preview.loading ? "…" : preview.data?.pdf_count ?? "—";

  async function startReview() {
    if (await review.start(directory, recursive)) { setDirectory(null); setRecursive(null); }
  }

  async function removeReview() {
    if (await review.remove()) { setDirectory(""); setRecursive(true); }
  }

  return (
    <div className="min-h-dvh lg:flex">
      <a href="#conversation" className="sr-only focus:not-sr-only focus:fixed focus:z-50 focus:bg-white focus:p-4">Ir a la conversación</a>

      <aside className="flex w-full shrink-0 flex-col border-b border-slate-200 bg-white lg:min-h-dvh lg:w-80 lg:border-r lg:border-b-0">
        <div className="flex items-center gap-3 px-6 py-5 lg:pt-7 lg:pb-8">
          <div className="grid size-11 place-items-center rounded-2xl bg-[#7160d8] text-white shadow-sm"><BookOpen size={23} strokeWidth={1.7} /></div>
          <div><p className="text-lg font-bold tracking-tight">RAG sobre PDFs<span className="text-violet-600">.</span></p><p className="mt-0.5 text-sm text-slate-500">Tu conocimiento, más cerca.</p></div>
        </div>

        <nav aria-label="Navegación principal" className="hidden px-4 lg:block">
          <a href="#conversation" aria-current="page" className="flex items-center gap-3 rounded-xl bg-[#f0edfc] px-4 py-3 text-sm font-semibold text-[#6853bd]"><MessageSquare size={18} />Conversación<ChevronRight size={16} className="ml-auto" /></a>
        </nav>

        <button onClick={() => setLibraryOpen((value) => !value)} aria-expanded={libraryOpen} aria-controls="document-panel" className="mx-5 mb-4 flex items-center gap-2 rounded-xl border border-slate-200 px-4 py-3 text-sm font-semibold text-slate-600 lg:hidden"><FolderOpen size={17} />Carpeta de documentos<ChevronRight size={16} className={`ml-auto transition-transform ${libraryOpen ? "rotate-90" : ""}`} /></button>

        <section id="document-panel" className={`${libraryOpen ? "block" : "hidden"} px-6 pt-4 pb-6 lg:block lg:pt-8`} aria-labelledby="documents-title">
          <div className="mb-5 flex items-center justify-between"><h2 id="documents-title" className="text-xs font-bold tracking-[0.14em] text-slate-500 uppercase">Tus documentos</h2><span aria-label="PDFs en la carpeta seleccionada" aria-live="polite" className="rounded-md bg-slate-100 px-2 py-0.5 text-sm text-slate-500">{count}</span></div>
          <label htmlFor="directory" className="mb-2 block text-sm font-semibold">Carpeta de PDFs</label>
          <button disabled={blocked} onClick={() => setPickerOpen(true)} aria-haspopup="dialog" className="mb-3 flex h-11 w-full items-center justify-center gap-2 rounded-xl border border-[#dcd5ef] bg-[#f7f4ff] text-sm font-semibold text-[#7160d8] hover:bg-[#eee8fc] disabled:opacity-50"><FolderOpen size={17} />Elegir carpeta</button>
          <div className="relative">
            <FolderOpen size={17} className="pointer-events-none absolute top-3.5 left-3 text-slate-400" />
            <input id="directory" disabled={blocked} value={directory} onChange={(event) => setDirectory(event.target.value)} autoComplete="off" spellCheck={false} placeholder="~/Documentos/mis-pdfs" aria-describedby="directory-help" className="h-12 w-full rounded-xl border border-slate-200 bg-[#fafbfe] pr-9 pl-10 text-sm placeholder:text-slate-400 focus:border-violet-400 focus:bg-white disabled:opacity-60" />
            {directory && <button disabled={blocked} onClick={() => setDirectory("")} aria-label="Vaciar ruta" className="absolute top-3.5 right-3 text-slate-400 hover:text-slate-700"><X size={17} /></button>}
          </div>
          <p id="directory-help" className="mt-2 text-sm leading-relaxed text-slate-500">Selecciona una carpeta o pega su ruta.</p>
          <label className="mt-5 flex cursor-pointer items-center gap-2.5 text-sm text-slate-600"><input disabled={blocked} type="checkbox" checked={recursive} onChange={(event) => setRecursive(event.target.checked)} className="size-4 accent-[#7160d8]" />Incluir subcarpetas</label>
          <p aria-live="polite" className="mt-3 text-sm leading-relaxed text-slate-500">{!directory.trim() ? "Elige una carpeta para contar sus PDFs." : preview.loading ? "Contando PDFs…" : preview.data ? `${preview.data.pdf_count} PDFs encontrados${recursive ? " incluyendo subcarpetas" : " en esta carpeta"}.` : "No se pudo contar esta carpeta."}</p>
          {preview.error && <p role="alert" className="mt-2 text-sm text-rose-700">{preview.error}</p>}
          {!!preview.data?.warnings.length && <p className="mt-2 text-sm text-amber-700">Hay subcarpetas que no se han podido revisar. Consulta los avisos al iniciar la revisión.</p>}
          <button onClick={() => void startReview()} disabled={blocked || !directory.trim() || preview.loading || !!preview.error} aria-describedby="preview-note" className="mt-5 flex h-11 w-full items-center justify-center gap-2 rounded-xl bg-[#7160d8] text-sm font-semibold text-white hover:bg-[#6351c6] disabled:opacity-55">{review.pending === "starting" ? <LoaderCircle size={17} className="animate-spin" /> : <Sparkles size={17} />}{review.pending === "starting" ? "Iniciando revisión…" : review.analysis ? "Revisar esta carpeta" : "Revisar PDFs"}</button>

          <div className="mt-7 rounded-xl border border-dashed border-slate-200 px-4 py-7 text-center">
            <Folder size={25} strokeWidth={1.4} className="mx-auto text-slate-300" />
            <p className="mt-3 text-sm font-medium text-slate-600">{review.analysis ? `${review.analysis.readable_count} PDFs con texto` : "Sin revisión activa"}</p>
            <p className="mt-1 text-sm leading-relaxed text-slate-400">{review.analysis ? "El detalle y las muestras de texto están en el panel principal." : "Elige una carpeta y pulsa Revisar PDFs para leer sus documentos."}</p>
          </div>
        </section>

        <div className="mt-auto hidden px-6 pb-6 lg:block">
          <div className="rounded-xl bg-[#f7f8fc] p-4"><ShieldCheck size={19} className="mb-2 text-[#7b70a9]" /><p className="text-sm font-semibold text-slate-600">Tus archivos se quedan en tu Mac</p><p className="mt-1 text-sm leading-relaxed text-slate-500">Solo se enviará texto a OpenAI para analizarlo y responder.</p></div>
          <details className="mt-5 text-sm text-slate-500"><summary className="flex items-center gap-2"><CircleHelp size={16} />¿Cómo funciona?</summary><p className="mt-3 leading-relaxed">Elige una carpeta, analiza sus PDFs y haz preguntas. Las respuestas incluirán fuentes. Al cambiar de carpeta comenzará una conversación nueva.</p></details>
        </div>
      </aside>

      <div className="flex min-w-0 flex-1 flex-col">
        <header className="flex min-h-21 flex-wrap items-center justify-between gap-3 border-b border-slate-200 bg-white px-6 py-4 lg:px-9">
          <div className="flex items-center gap-2 text-sm"><span className="text-slate-400">Espacio de trabajo</span><ChevronRight size={14} className="text-slate-300" /><span className="font-medium text-slate-700">Conversación</span></div>
          <div className="flex items-center gap-4"><span className="rounded-full border border-[#e7e1f6] bg-[#f7f4ff] px-3 py-1.5 text-xs font-medium text-[#7863b0]">Revisión de documentos</span><span role="status" className="flex items-center gap-2 text-xs text-slate-500">{connection === "checking" ? <LoaderCircle size={13} className="animate-spin" /> : <span className={`size-1.5 rounded-full ${connection === "connected" ? "bg-emerald-500" : "bg-amber-500"}`} />}{connectionText}</span></div>
        </header>

        <main id="conversation" className="flex flex-1 flex-col px-5 pt-8 pb-5 sm:px-8 lg:px-10">
          <div className="mx-auto flex w-full max-w-5xl flex-1 flex-col">
            <div className="flex items-start justify-between gap-4"><div><h1 className="text-2xl font-semibold tracking-tight sm:text-[1.8rem]">Conversa con tus documentos</h1><p className="mt-2 text-sm leading-relaxed text-slate-500">Encuentra respuestas. Conecta ideas. Ve directo a la fuente.</p></div><div className="hidden items-center gap-2 rounded-lg border border-slate-200 bg-white px-3 py-2 text-xs text-slate-500 sm:flex"><Layers3 size={14} />{review.analysis ? "Revisión guardada" : "Sin análisis activo"}</div></div>

            <div id="preview-note" className="mt-6 flex items-start gap-2.5 rounded-xl border border-[#e7e3f3] bg-[#f3f0fb] px-4 py-3 text-sm leading-relaxed text-[#70618e]"><Info size={17} className="mt-0.5 shrink-0" /><p>La revisión de PDFs es local. Al crear el índice se envía el texto a OpenAI; al buscar, se envía la consulta. Ya puedes comprobar los fragmentos y sus fuentes. El chat se activará en el siguiente paso.</p></div>
            {review.error && <div role="alert" className="mt-3 flex flex-wrap items-center justify-between gap-3 rounded-xl border border-amber-200 bg-amber-50 px-4 py-3 text-sm text-amber-900"><p>{review.error}</p><button onClick={review.refresh} className="flex items-center gap-2 font-semibold"><RefreshCw size={14} />Actualizar estado</button></div>}
            {review.analysis && <DocumentReview analysis={review.analysis} documents={review.documents} disabled={blocked} onRemove={() => void removeReview()} onIndex={() => void review.index()} openaiConfigured={health?.openai_configured ?? false} />}
            {review.analysis?.status === "ready" && <SemanticSearch key={review.analysis.id} analysisId={review.analysis.id} onInvalidated={review.refresh} />}

            {connection === "disconnected" && <div role="alert" className="mt-3 flex flex-wrap items-center justify-between gap-3 rounded-xl border border-amber-200 bg-amber-50 px-4 py-3 text-sm text-amber-900"><p>No hemos podido conectar con el servicio local.</p><button onClick={() => { setConnection("checking"); setRetry((value) => value + 1); }} className="flex items-center gap-2 font-semibold"><RefreshCw size={14} />Reintentar conexión</button></div>}

            <section aria-label="Conversación sobre los PDFs" className="mt-6 flex min-h-120 flex-1 flex-col overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-[0_3px_12px_#25284103] lg:min-h-135">
              <div className="flex items-center justify-between border-b border-slate-100 px-6 py-4"><div className="flex items-center gap-2 text-sm font-semibold text-slate-600"><MessageSquare size={17} className="text-[#8c80ba]" />Tu conversación</div><button disabled className="flex items-center gap-1.5 text-sm text-slate-400"><Plus size={16} />Nueva conversación</button></div>

              <div className="chat-canvas grid flex-1 place-items-center px-5 py-10 sm:py-14">
                <div className="max-w-lg text-center">
                  <div className="relative mx-auto mb-8 h-27 w-29" aria-hidden="true"><div className="absolute top-1 left-6 h-24 w-18 rotate-12 rounded-xl border border-[#e3ddf2] bg-[#f0ebfa]" /><div className="document-sheet absolute top-0 left-2 grid h-24 w-19 -rotate-6 place-items-center rounded-xl border border-[#e7e2f4] bg-white"><FileText size={40} strokeWidth={1.25} className="text-[#a093ca]" /></div><span className="absolute right-0 bottom-0 grid size-10 place-items-center rounded-2xl border-4 border-white bg-[#7160d8] text-white"><Sparkles size={20} /></span></div>
                  <span className="text-xs font-semibold tracking-[0.14em] text-[#9788bc] uppercase">Menos buscar. Más comprender.</span>
                  <h2 className="mt-3 text-[1.8rem] leading-tight font-semibold tracking-tight text-[#303249] sm:text-[2rem]">Las respuestas están<br />en tus documentos.</h2>
                  <p className="mx-auto mt-4 max-w-sm text-base leading-7 text-slate-500">Reúne tus PDFs en una carpeta y conviértelos en una conversación. Cada respuesta, con su fuente.</p>
                  <div className="mt-7 flex flex-wrap justify-center gap-2"><span className="flex items-center gap-1.5 rounded-full border border-[#e5e1ef] bg-white px-3 py-1.5 text-xs text-slate-500"><Search size={13} />Preguntas en lenguaje natural</span><span className="flex items-center gap-1.5 rounded-full border border-[#e5e1ef] bg-white px-3 py-1.5 text-xs text-slate-500"><FileCheck2 size={13} />Fuentes por página</span></div>
                </div>
              </div>

              <div className="border-t border-slate-100 bg-white px-5 pt-4 pb-3 sm:px-6"><label htmlFor="question" className="sr-only">Pregunta sobre tus documentos</label><div className="flex items-end gap-3 rounded-xl border border-slate-200 bg-[#fafbfe] p-3"><textarea id="question" disabled rows={1} placeholder="El chat estará disponible en el siguiente paso…" className="min-h-8 flex-1 resize-none bg-transparent pt-1 text-sm placeholder:text-slate-400 disabled:opacity-100" /><button disabled aria-label="Enviar pregunta" className="grid size-9 shrink-0 place-items-center rounded-lg bg-[#e9e5f6] text-[#b4a9cf]"><Send size={16} /></button></div><p className="mt-3 flex items-center justify-center gap-1.5 text-center text-xs text-slate-400"><LockKeyhole size={12} />Solo los PDFs de la carpeta activa se usarán en esta conversación.</p></div>
            </section>

            <footer className="mt-4 flex flex-wrap items-center justify-between gap-2 text-xs text-slate-400"><p>Hecho para explorar lo que ya sabes.</p><p className="flex items-center gap-1.5">{health?.openai_configured ? <><Check size={12} />OpenAI configurado</> : "OpenAI pendiente de configurar"}<span className="mx-1 text-slate-300">·</span>Solo archivos PDF</p></footer>
          </div>
        </main>
      </div>
      {pickerOpen && <FolderBrowser initialPath={directory} onSelect={(path) => { setDirectory(path); setPickerOpen(false); }} onClose={() => setPickerOpen(false)} />}
    </div>
  );
}
