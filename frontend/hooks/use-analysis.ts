"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import {
  ApiError, createAnalysis, createIndex, deleteAnalysis, getCurrentAnalysis, getDocuments,
  type Analysis, type DocumentList,
} from "@/lib/api/client";

export function useAnalysis() {
  const [analysis, setAnalysis] = useState<Analysis | null>(null);
  const [documents, setDocuments] = useState<DocumentList | null>(null);
  const [loading, setLoading] = useState(true);
  const [pending, setPending] = useState<"starting" | "deleting" | "indexing" | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [revision, setRevision] = useState(0);
  const generation = useRef(0);
  const mutating = useRef(false);
  const mounted = useRef(false);
  const mutationController = useRef<AbortController | null>(null);

  useEffect(() => {
    mounted.current = true;
    return () => { mounted.current = false; mutationController.current?.abort(); };
  }, []);

  useEffect(() => {
    const ownGeneration = ++generation.current;
    const controller = new AbortController();
    let timer: ReturnType<typeof setTimeout> | undefined;
    let running = false;
    const current = () => !controller.signal.aborted && generation.current === ownGeneration;

    async function synchronize() {
      if (running || mutating.current || !current()) return;
      running = true;
      clearTimeout(timer);
      try {
        const state = await getCurrentAnalysis(controller.signal);
        const docs = state.analysis ? await getDocuments(state.analysis.id, controller.signal) : null;
        if (!current()) return;
        setAnalysis(state.analysis);
        setDocuments(docs);
        setLoading(false);
        if (state.analysis && ["queued", "extracting", "indexing"].includes(state.analysis.status)) {
          timer = setTimeout(() => void synchronize(), 700);
        }
      } catch (failure: unknown) {
        if (!current()) return;
        if (failure instanceof ApiError && failure.status === 410) {
          timer = setTimeout(() => void synchronize(), 0);
        } else {
          setError(failure instanceof ApiError ? failure.message : "No se pudo recuperar la revisión. Comprueba la conexión.");
          setLoading(false);
        }
      } finally { running = false; }
    }
    const onFocus = () => void synchronize();
    void synchronize();
    window.addEventListener("focus", onFocus);
    return () => {
      controller.abort(); clearTimeout(timer); window.removeEventListener("focus", onFocus);
    };
  }, [revision]);

  async function mutate<T>(operation: (signal: AbortSignal) => Promise<T>, apply: (value: T) => void) {
    if (mutating.current) return false;
    mutating.current = true;
    generation.current += 1;
    setError(null);
    const controller = new AbortController();
    mutationController.current = controller;
    const timeout = setTimeout(() => controller.abort(), 20000);
    try {
      const value = await operation(controller.signal);
      if (mounted.current) apply(value);
      return true;
    } catch (failure: unknown) {
      if (mounted.current) setError(failure instanceof ApiError ? failure.message : "No se pudo confirmar la operación. Actualiza el estado antes de reintentar.");
      return false;
    } finally {
      clearTimeout(timeout);
      mutating.current = false;
      if (mounted.current) { setPending(null); setRevision((value) => value + 1); }
    }
  }

  async function start(directory: string, recursive: boolean) {
    if (mutating.current) return false;
    setPending("starting");
    return mutate((signal) => createAnalysis(directory, recursive, signal), (value) => {
      setAnalysis(value); setDocuments(null);
    });
  }

  async function remove() {
    if (!analysis || mutating.current) return false;
    setPending("deleting");
    return mutate((signal) => deleteAnalysis(analysis.id, signal), () => {
      setAnalysis(null); setDocuments(null);
    });
  }

  async function index() {
    if (!analysis || mutating.current) return false;
    setPending("indexing");
    return mutate((signal) => createIndex(analysis.id, signal), (value) => setAnalysis(value));
  }

  const refresh = useCallback(() => { setError(null); setRevision((value) => value + 1); }, []);

  return { analysis, documents, loading, pending, error, start, remove, index, refresh };
}
