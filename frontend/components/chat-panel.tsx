"use client";

import { useEffect, useRef, useState } from "react";
import { BookOpen, FileText, LoaderCircle, LockKeyhole, MessageSquare, Plus, RefreshCw, Send, Sparkles } from "lucide-react";
import { useChat } from "@/hooks/use-chat";
import type { Analysis, ChatMessage } from "@/lib/api/client";

function Message({ message }: { message: ChatMessage }) {
  const assistant = message.role === "assistant";
  return (
    <article aria-label={assistant ? "Respuesta del asistente" : "Tu pregunta"} className={`max-w-[94%] rounded-2xl px-4 py-4 sm:max-w-[88%] sm:px-5 ${assistant ? "border border-slate-200 bg-white" : "ml-auto bg-[#f0ecfc]"}`}>
      <p className="mb-2 flex items-center gap-2 text-xs font-semibold text-[#7764a9]">{assistant && <Sparkles size={14} />}{assistant ? "RAG sobre PDFs" : "Tú"}</p>
      <p className="whitespace-pre-wrap break-words text-sm leading-7 text-slate-700">{message.content}</p>
      {message.sources.length > 0 && <div className="mt-4 border-t border-slate-100 pt-3"><p className="mb-2 flex items-center gap-1.5 text-xs font-semibold text-slate-500"><BookOpen size={13} />Fuentes de esta respuesta</p><div className="space-y-2">{message.sources.map((source, index) => <details key={source.id} className="rounded-lg border border-[#e7e1f3] bg-[#faf8ff] text-sm"><summary className="cursor-pointer rounded-lg px-3 py-2 text-[#70608d]"><span className="font-medium">{index + 1}. {source.file_name}</span><span className="ml-2 text-xs">Página {source.page_number}{source.page_label !== String(source.page_number) ? ` · Etiqueta ${source.page_label}` : ""}</span></summary><div className="border-t border-[#e7e1f3] px-3 py-3"><p className="mb-2 break-all text-xs text-slate-400">{source.relative_path}</p><p className="whitespace-pre-wrap break-words text-sm leading-6 text-slate-600">{source.excerpt}</p></div></details>)}</div></div>}
    </article>
  );
}

export function ChatPanel({ analysis, openaiConfigured, disabled, onInvalidated }: {
  analysis: Analysis | null; openaiConfigured: boolean; disabled: boolean; onInvalidated: () => void;
}) {
  const chat = useChat(analysis?.id ?? null, onInvalidated);
  const [draft, setDraft] = useState("");
  const end = useRef<HTMLDivElement | null>(null);
  const ready = analysis?.status === "ready" && openaiConfigured && !disabled && !chat.loading && !!chat.history;
  const sending = chat.pending === "sending";
  const latest = chat.history?.items.at(-1)?.id;

  useEffect(() => {
    if (latest || sending) end.current?.scrollIntoView({ block: "nearest", behavior: "smooth" });
  }, [latest, sending]);

  async function submit() {
    if (!ready || chat.pending || !draft.trim()) return;
    if (await chat.send(draft)) setDraft("");
  }

  const placeholder = !analysis ? "Primero elige una carpeta y revisa sus PDFs…"
    : analysis.status !== "ready" ? "Crea el índice para empezar a conversar…"
    : !openaiConfigured ? "Configura OpenAI para conversar…" : "Pregunta sobre tus documentos…";

  return (
    <section aria-label="Conversación sobre los PDFs" className="mt-6 flex min-h-120 flex-1 flex-col overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-[0_3px_12px_#25284103]">
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-100 px-5 py-4 sm:px-6"><div className="flex items-center gap-2 text-sm font-semibold text-slate-600"><MessageSquare size={17} className="text-[#8c80ba]" />Tu conversación</div><button onClick={async () => { if (await chat.reset()) setDraft(""); }} disabled={!chat.history || (!chat.history.total && !sending) || chat.pending === "resetting" || disabled} className="flex items-center gap-1.5 text-sm font-medium text-[#7160d8] disabled:text-slate-400">{chat.pending === "resetting" ? <LoaderCircle size={16} className="animate-spin" /> : <Plus size={16} />}Nueva conversación</button></div>

      <div role="log" aria-label="Mensajes de la conversación" aria-live="polite" aria-relevant="additions" className="chat-canvas max-h-[65dvh] min-h-80 flex-1 overflow-y-auto px-4 py-6 sm:px-6">
        {chat.loading ? <p role="status" className="flex items-center justify-center gap-2 py-12 text-sm text-slate-500"><LoaderCircle size={18} className="animate-spin" />Recuperando conversación…</p> : !chat.history?.items.length && !sending ? <div className="mx-auto max-w-lg py-8 text-center sm:py-12"><div className="document-sheet mx-auto grid size-20 place-items-center rounded-2xl border border-[#e7e2f4] bg-white"><FileText size={38} strokeWidth={1.25} className="text-[#a093ca]" /></div><h2 className="mt-5 text-2xl font-semibold tracking-tight text-[#303249]">Las respuestas están en tus documentos.</h2><p className="mx-auto mt-3 max-w-sm text-sm leading-7 text-slate-500">{ready ? "Haz tu primera pregunta. Puedes continuar con preguntas de seguimiento y consultar los fragmentos utilizados en cada respuesta." : "Elige una carpeta, revisa sus PDFs y crea el índice para comenzar."}</p>{ready && <button onClick={() => setDraft("¿Cuáles son los temas principales de estos documentos?")} className="mt-5 rounded-xl border border-[#e5dff2] bg-white px-4 py-2.5 text-sm text-[#7863a4] hover:bg-violet-50">¿Cuáles son los temas principales?</button>}</div> : null}
        {chat.history && chat.history.items.length < chat.history.total && <button onClick={() => void chat.older()} disabled={!!chat.pending} className="mx-auto mb-5 block text-sm font-medium text-[#7160d8] disabled:opacity-50">{chat.pending === "older" ? "Cargando…" : "Cargar mensajes anteriores"}</button>}
        <div className="space-y-5">{chat.history?.items.map((message) => <Message key={message.id} message={message} />)}{sending && <><article aria-label="Pregunta en curso" className="ml-auto max-w-[88%] rounded-2xl bg-[#f0ecfc] px-5 py-4"><p className="mb-2 text-xs font-semibold text-[#7764a9]">Tú</p><p className="whitespace-pre-wrap break-words text-sm leading-7 text-slate-700">{chat.question}</p></article><p role="status" className="flex items-center gap-2 px-2 text-sm text-slate-500"><LoaderCircle size={17} className="animate-spin text-[#7160d8]" />Consultando tus PDFs y preparando la respuesta…</p></>}</div><div ref={end} />
      </div>

      {chat.error && <div role="alert" className="mx-5 mb-3 rounded-xl border border-amber-200 bg-amber-50 px-4 py-3 text-sm text-amber-900"><p>{chat.error}</p><button onClick={chat.refresh} disabled={!!chat.pending} className="mt-2 flex items-center gap-1.5 font-semibold"><RefreshCw size={13} />Actualizar conversación</button></div>}
      <form onSubmit={(event) => { event.preventDefault(); void submit(); }} className="border-t border-slate-100 bg-white px-5 pt-4 pb-3 sm:px-6"><label htmlFor="question" className="sr-only">Pregunta sobre tus documentos</label><div className="flex items-end gap-3 rounded-xl border border-slate-200 bg-[#fafbfe] p-3 focus-within:border-violet-400"><textarea id="question" disabled={!ready || !!chat.pending} value={draft} onChange={(event) => setDraft(event.target.value)} onKeyDown={(event) => { if (event.key === "Enter" && !event.shiftKey && !event.nativeEvent.isComposing) { event.preventDefault(); void submit(); } }} maxLength={2000} rows={2} placeholder={placeholder} className="max-h-40 min-h-10 flex-1 resize-y bg-transparent pt-1 text-sm leading-6 placeholder:text-slate-400 disabled:opacity-70" /><button disabled={!ready || !!chat.pending || !draft.trim()} aria-label="Enviar pregunta" className="grid size-10 shrink-0 place-items-center rounded-lg bg-[#7160d8] text-white hover:bg-[#6351c6] disabled:bg-[#e9e5f6] disabled:text-[#b4a9cf]">{sending ? <LoaderCircle size={17} className="animate-spin" /> : <Send size={17} />}</button></div><p className="mt-2 text-right text-xs text-slate-400">Enter para enviar · Mayús + Enter para nueva línea · {draft.length}/2000</p><p className="mt-2 flex items-center justify-center gap-1.5 text-center text-xs text-slate-400"><LockKeyhole size={12} />Solo los PDFs de la carpeta activa. Comprueba las fuentes de cada respuesta.</p></form>
    </section>
  );
}
