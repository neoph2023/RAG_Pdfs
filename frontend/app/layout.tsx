import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "RAG sobre PDFs — Conversa con tus documentos",
  description: "Un espacio para preguntar, conectar ideas y encontrar respuestas en tus documentos PDF.",
};

export default function RootLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  return <html lang="es"><body>{children}</body></html>;
}
