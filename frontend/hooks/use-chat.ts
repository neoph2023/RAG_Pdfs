"use client";

import { useEffect, useRef, useState } from "react";
import {
  ApiError, getMessages, resetConversation, sendMessage,
  type ChatInput, type MessageList,
} from "@/lib/api/client";

export function useChat(analysisId: string | null, onInvalidated: () => void) {
  const [history, setHistory] = useState<MessageList | null>(null);
  const [loading, setLoading] = useState(!!analysisId);
  const [pending, setPending] = useState<"sending" | "resetting" | "older" | null>(null);
  const [question, setQuestion] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [revision, setRevision] = useState(0);
  const alive = useRef(false);
  const generation = useRef(0);
  const busy = useRef(false);
  const controller = useRef<AbortController | null>(null);
  const retry = useRef<ChatInput | null>(null);

  useEffect(() => {
    alive.current = true;
    return () => { alive.current = false; generation.current += 1; controller.current?.abort(); };
  }, []);

  useEffect(() => {
    if (!analysisId) return;
    let active = true;
    let reading = false;
    let readController: AbortController | null = null;
    async function synchronize() {
      if (busy.current || reading) return;
      reading = true;
      const own = generation.current;
      const currentController = new AbortController();
      readController = currentController;
      const timeout = setTimeout(() => currentController.abort(), 15000);
      try {
        const result = await getMessages(analysisId!, 0, currentController.signal);
        if (active && own === generation.current) {
          setHistory(result); setLoading(false);
        }
      } catch (failure: unknown) {
        if (active && own === generation.current) {
          setLoading(false);
          setError(failure instanceof ApiError ? failure.message : "No se pudo recuperar el historial.");
          if (failure instanceof ApiError && failure.status === 410) onInvalidated();
        }
      } finally { clearTimeout(timeout); reading = false; }
    }
    void synchronize();
    window.addEventListener("focus", synchronize);
    return () => { active = false; readController?.abort(); window.removeEventListener("focus", synchronize); };
  }, [analysisId, revision, onInvalidated]);

  function begin(action: "sending" | "resetting" | "older") {
    generation.current += 1;
    controller.current?.abort();
    const requestController = new AbortController();
    controller.current = requestController;
    busy.current = true;
    setPending(action); setError(null);
    const own = generation.current;
    const timeout = setTimeout(() => requestController.abort(), action === "sending" ? 300000 : 20000);
    return {
      signal: requestController.signal,
      current: () => alive.current && own === generation.current,
      finish: () => {
        clearTimeout(timeout);
        if (alive.current && own === generation.current) {
          busy.current = false; setPending(null); setQuestion(null);
        }
      },
    };
  }

  function report(failure: unknown) {
    setError(failure instanceof ApiError ? failure.message : "No se pudo confirmar la respuesta. Reintenta la misma pregunta para recuperarla sin duplicarla.");
    if (failure instanceof ApiError && [409, 410].includes(failure.status)) {
      onInvalidated(); setRevision((value) => value + 1);
    }
  }

  async function send(text: string): Promise<boolean> {
    if (!analysisId || !history || busy.current || !text.trim()) return false;
    const message = text.trim();
    const body = retry.current?.message === message && retry.current.conversation_id === history.conversation_id
      ? retry.current : { message, client_message_id: crypto.randomUUID(), conversation_id: history.conversation_id };
    retry.current = body;
    const task = begin("sending");
    setQuestion(message);
    // Two provider stages plus retrieval, each with bounded retries.
    try {
      const result = await sendMessage(analysisId, body, task.signal);
      if (!task.current() || result.analysis_id !== analysisId || result.conversation_id !== body.conversation_id) return false;
      setHistory((previous) => previous?.conversation_id === result.conversation_id ? {
        ...previous,
        items: [...previous.items.filter((item) => ![result.user_message.id, result.assistant_message.id].includes(item.id)), result.user_message, result.assistant_message],
        total: previous.items.some((item) => item.id === result.user_message.id) ? previous.total : previous.total + 2,
      } : previous);
      retry.current = null;
      return true;
    } catch (failure: unknown) {
      if (task.current()) report(failure);
      return false;
    } finally { task.finish(); }
  }

  async function reset(): Promise<boolean> {
    if (!analysisId || !history || pending === "resetting") return false;
    const task = begin("resetting");
    setQuestion(null);
    try {
      const result = await resetConversation(analysisId, history.conversation_id, task.signal);
      if (!task.current()) return false;
      setHistory(result); retry.current = null;
      return true;
    } catch (failure: unknown) {
      if (task.current()) { report(failure); setRevision((value) => value + 1); }
      return false;
    } finally { task.finish(); }
  }

  async function older() {
    if (!analysisId || !history || busy.current || history.items.length >= history.total) return;
    const task = begin("older");
    try {
      const result = await getMessages(analysisId, history.items.length, task.signal);
      if (!task.current()) return;
      if (result.conversation_id !== history.conversation_id) {
        setRevision((value) => value + 1); return;
      }
      setHistory((previous) => previous ? {
        ...previous, total: result.total,
        items: [...result.items.filter((item) => !previous.items.some((existing) => existing.id === item.id)), ...previous.items],
      } : result);
    } catch (failure: unknown) { if (task.current()) report(failure); }
    finally { task.finish(); }
  }

  return { history, loading, pending, question, error, send, reset, older,
    refresh: () => { setError(null); setRevision((value) => value + 1); } };
}
