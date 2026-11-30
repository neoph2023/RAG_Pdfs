"use client";

export default function ErrorPage({ reset }: { error: Error & { digest?: string }; reset: () => void }) {
  return (
    <main className="grid min-h-dvh place-items-center p-6">
      <div className="max-w-md text-center">
        <h1 className="text-2xl font-semibold">No pudimos abrir tu espacio</h1>
        <p className="my-4 text-slate-600">Vuelve a intentarlo para recuperar la pantalla.</p>
        <button className="rounded-xl bg-violet-700 px-5 py-3 text-white" onClick={reset}>Volver a intentar</button>
      </div>
    </main>
  );
}
