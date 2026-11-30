"use client";

import { useEffect, useState } from "react";
import { ApiError, getFolderPreview, type FolderPreview } from "@/lib/api/client";

export function useFolderPreview(directory: string, recursive: boolean) {
  const path = directory.trim();
  const key = JSON.stringify([path, recursive]);
  const [result, setResult] = useState<{
    key: string; data: FolderPreview | null; error: string | null;
  } | null>(null);

  useEffect(() => {
    if (!path) return;
    const controller = new AbortController();
    const timer = setTimeout(() => {
      getFolderPreview(path, recursive, controller.signal).then((data) => {
        if (!controller.signal.aborted) setResult({ key, data, error: null });
      }).catch((failure: unknown) => {
        if (!controller.signal.aborted) setResult({ key, data: null, error:
          failure instanceof ApiError ? failure.message : "No se pudo contar los PDFs. Comprueba la conexión." });
      });
    }, 300);
    return () => { clearTimeout(timer); controller.abort(); };
  }, [key, path, recursive]);

  return {
    data: result?.key === key ? result.data : null,
    error: result?.key === key ? result.error : null,
    loading: !!path && result?.key !== key,
  };
}
