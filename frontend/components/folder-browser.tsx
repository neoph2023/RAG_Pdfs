"use client";

import { useEffect, useRef, useState } from "react";
import { Folder, FolderOpen, House, LoaderCircle, Search, X } from "lucide-react";
import { getFolders, type FolderListing } from "@/lib/api/client";

export function FolderBrowser({ initialPath, onSelect, onClose }: {
  initialPath: string;
  onSelect: (path: string) => void;
  onClose: () => void;
}) {
  const dialogRef = useRef<HTMLDialogElement>(null);
  const [target, setTarget] = useState({ path: initialPath.trim() || null, revision: 0 });
  const [location, setLocation] = useState(initialPath);
  const [listing, setListing] = useState<FolderListing | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    const dialog = dialogRef.current;
    dialog?.showModal();
    return () => dialog?.close();
  }, []);

  useEffect(() => {
    let active = true;
    const controller = new AbortController();
    const timeout = setTimeout(() => controller.abort(), 12000);
    getFolders(target.path, controller.signal).then((data) => {
      if (active) { setListing(data); setLocation(data.path); }
    }).catch((failure: unknown) => {
      if (active) setError(failure instanceof Error && failure.name !== "AbortError"
        ? failure.message : "No se pudo conectar. Vuelve a abrir el explorador.");
    }).finally(() => {
      clearTimeout(timeout);
      if (active) setLoading(false);
    });
    return () => { active = false; clearTimeout(timeout); controller.abort(); };
  }, [target]);

  function navigate(path: string | null) {
    setError(null);
    setLoading(true);
    setTarget((previous) => ({ path, revision: previous.revision + 1 }));
  }

  return (
    <dialog ref={dialogRef} aria-labelledby="folder-picker-title" aria-describedby="folder-picker-description" onCancel={onClose} className="fixed inset-0 m-auto max-h-[90dvh] w-[calc(100%-2rem)] max-w-2xl overflow-y-auto rounded-2xl border border-slate-200 bg-white p-0 text-slate-700 shadow-2xl backdrop:bg-slate-950/35">
      <div className="flex items-start justify-between gap-4 border-b border-slate-100 px-6 py-5">
        <div className="flex items-center gap-3"><span className="grid size-11 shrink-0 place-items-center rounded-xl bg-violet-50 text-[#7160d8]"><FolderOpen size={23} /></span><div><h2 id="folder-picker-title" className="text-lg font-semibold text-slate-800">Elegir carpeta</h2><p id="folder-picker-description" className="mt-1 text-sm text-slate-500">Navega hasta la carpeta donde guardas tus PDFs.</p></div></div>
        <button onClick={onClose} aria-label="Cerrar explorador" className="rounded-lg p-2 text-slate-400 hover:bg-slate-100 hover:text-slate-700"><X size={20} /></button>
      </div>

      <div className="px-6 pt-5">
        <div className="mb-3 flex flex-wrap gap-2"><button onClick={() => navigate(null)} disabled={loading} className="flex items-center gap-2 rounded-lg border border-slate-200 px-3 py-2 text-sm hover:bg-slate-50 disabled:opacity-50"><House size={15} />Inicio</button><button onClick={() => navigate(listing?.parent_path ?? null)} disabled={loading || !listing?.parent_path} className="rounded-lg border border-slate-200 px-3 py-2 text-sm hover:bg-slate-50 disabled:opacity-40">Carpeta superior</button></div>
        <form onSubmit={(event) => { event.preventDefault(); navigate(location.trim() || null); }} className="flex gap-2"><label htmlFor="folder-location" className="sr-only">Ruta del explorador</label><input id="folder-location" value={location} onChange={(event) => setLocation(event.target.value)} spellCheck={false} className="min-w-0 flex-1 rounded-lg border border-slate-200 bg-slate-50 px-3 py-2.5 text-sm" placeholder="Ruta de una carpeta" /><button type="submit" disabled={loading} className="rounded-lg bg-slate-100 px-4 py-2 text-sm font-semibold hover:bg-slate-200 disabled:opacity-50">Ir</button></form>

        <div className="mt-4 min-h-48 overflow-hidden rounded-xl border border-slate-200" aria-busy={loading}>
          {loading ? <p role="status" className="flex items-center justify-center gap-2 px-4 py-18 text-sm text-slate-500"><LoaderCircle size={18} className="animate-spin" />Abriendo carpeta…</p>
            : error ? <p role="alert" className="px-5 py-12 text-sm leading-relaxed text-rose-700">{error}</p>
            : listing?.folders.length ? <ul className="max-h-68 overflow-y-auto divide-y divide-slate-100">{listing.folders.map((folder) => <li key={folder.path}><button onClick={() => navigate(folder.path)} className="flex w-full items-center gap-3 px-4 py-3.5 text-left text-sm hover:bg-violet-50"><Folder size={21} strokeWidth={1.6} className="shrink-0 text-[#9b8dc4]" /><span className="break-all">{folder.name}</span></button></li>)}</ul>
            : <div className="px-5 py-10 text-center"><Search size={26} className="mx-auto mb-3 text-slate-300" /><p className="text-sm text-slate-500">Esta carpeta no tiene subcarpetas visibles.</p><p className="mt-2 text-sm text-slate-400">Puedes seleccionarla si es la que quieres revisar.</p></div>}
        </div>
        {!loading && !error && listing && <p className="mt-3 text-sm text-slate-500">{listing.pdf_count.toLocaleString("es-ES")} {listing.pdf_count === 1 ? "PDF encontrado" : "PDFs encontrados"} en esta carpeta, sin contar subcarpetas.</p>}
        {!loading && !error && listing?.truncated && <p className="mt-2 text-sm text-amber-700">Se muestran las primeras 1000 subcarpetas. Puedes escribir una ruta para abrir otra.</p>}
        <p className="mt-3 mb-5 text-sm leading-relaxed text-slate-400">No se muestran carpetas ocultas ni enlaces simbólicos. Los documentos no se envían al navegar.</p>
      </div>

      <div className="flex flex-wrap justify-end gap-3 border-t border-slate-100 bg-slate-50 px-6 py-4"><button onClick={onClose} className="rounded-xl border border-slate-200 bg-white px-4 py-2.5 text-sm font-medium hover:bg-slate-100">Cancelar</button><button disabled={loading || !!error || !listing} onClick={() => { if (listing) onSelect(listing.path); }} className="rounded-xl bg-[#7160d8] px-4 py-2.5 text-sm font-semibold text-white hover:bg-[#6351c6] disabled:opacity-40">Seleccionar esta carpeta</button></div>
    </dialog>
  );
}
