# RAG sobre PDFs

Aplicación local con Next.js App Router, React, TypeScript y Tailwind en `frontend/`, y FastAPI, Pydantic y LlamaIndex en `backend/`.

## Estado actual

**Segundo hito: recuento, revisión local de PDFs y persistencia del análisis activo.**

Implementado y comprobado:

- Único entorno Python `.venv/` en la raíz y dependencias npm mediante workspaces.
- Dependencias Python de ejecución y desarrollo fijadas con hashes; `package-lock.json` raíz.
- Configuración del backend, rutas locales de datos y cachés, y separación de secretos.
- Endpoint real `GET /api/v1/health`, sin llamadas a OpenAI, y errores HTTP estructurados.
- Exportación de OpenAPI y generación/comprobación de tipos TypeScript.
- Pantalla inicial adaptable, con comprobación real de conexión a FastAPI y reintento.
- Botón **Elegir carpeta** y explorador dentro de la app: navegación local, subida de nivel, ruta directa y selección de carpeta. Comienza en la carpeta personal y respeta `DOCUMENT_ROOTS`.
- Recuento previo de PDFs que respeta **Incluir subcarpetas**, sin crear un análisis ni leer el contenido.
- Revisión en segundo plano con `PDFReader` de LlamaIndex: texto y etiqueta por página, huella del archivo, muestras y avisos de documentos omitidos.
- Persistencia SQLite de una única revisión activa, sus documentos y páginas. Sustituirla invalida el UUID anterior y elimina sus datos derivados; nunca modifica los originales.
- Restauración al recargar o reiniciar; los trabajos interrumpidos se marcan como fallidos para poder reintentarlos.
- Scripts de arranque, comprobaciones y pruebas iniciales.

**Ya se pueden revisar PDFs y comprobar sus textos.** La indexación vectorial y el chat siguen pendientes del siguiente hito del [plan](Plan.md). El estado `prepared` significa texto extraído y guardado, todavía sin índice de búsqueda. No se ha realizado ninguna llamada a OpenAI.

La carpeta de ejemplo proporcionada por el usuario permitió verificar 6 PDFs en subcarpetas: 5 legibles, 62 páginas con texto y 1 PDF sin texto extraíble, señalado como candidato a OCR. Con la recursividad desactivada, el recuento de esa carpeta es 0.

Las 32 pruebas actuales cubren archivos mixtos, recursividad, PDFs protegidos/dañados/vacíos, límites, persistencia, sustitución durante la lectura, rechazo de resultados obsoletos, borrado y conservación de originales. También se comprobaron contratos, tipado, lint, compilación y el flujo real en el navegador.

## Revisar documentos

1. Abrir **Carpeta de documentos** si se utiliza una ventana estrecha.
2. Pulsar **Elegir carpeta**, navegar y seleccionar la ubicación, o pegar una ruta.
3. Ajustar **Incluir subcarpetas**. El contador se actualiza antes de iniciar la revisión.
4. Pulsar **Revisar PDFs**. Los estados y contadores se consultan sin bloquear el servidor.
5. Desplegar cada PDF para ver una muestra del texto y consultar los avisos. Un PDF sin texto extraíble se omite con aviso; no se considera leído.
6. Para cambiar de conjunto, seleccionar otra carpeta y pulsar **Revisar esta carpeta**. Para vaciar el estado, pulsar **Borrar revisión**.

Los límites iniciales son 100 PDFs, 50 MiB por PDF, 2000 páginas y 50000 entradas de carpetas. Se configuran en `backend/.env`. Superar el límite de documentos/páginas/recorrido produce un fallo visible; superar el tamaño individual omite ese archivo con aviso. Se procesa una revisión a la vez; las operaciones antiguas pueden terminar de leer un archivo, pero sus resultados no se guardan tras un cambio de conjunto.

Endpoints añadidos: `GET /api/v1/folders/preview`, `GET /api/v1/analyses/current`, `POST /api/v1/analyses`, `GET /api/v1/analyses/{id}`, `GET /api/v1/analyses/{id}/documents` y `DELETE /api/v1/analyses/{id}`. Los documentos se paginan; la pantalla muestra hasta los primeros 100 y lo indica si hay más.

## Herramientas verificadas

- macOS arm64; Python 3.13.11.
- Node.js 24.21.0; npm 11.19.0.
- Next.js 16.4.6; React 19.3.1; TypeScript 6.0.3; Tailwind 4.3.5.
- FastAPI 0.165.0; LlamaIndex core 0.14.26.

Las versiones completas están en los archivos de bloqueo. No se utilizan instalaciones globales ni gestores del sistema.

## Preparación

Ejecutar desde la raíz del proyecto. Si `.venv/` ya existe, reutilizarla; no crear otra dentro de `backend/`.

Solo si todavía no existe el entorno, crearlo **antes de instalar cualquier dependencia**:

```bash
python3 -m venv .venv
```

Instalar a partir de los archivos de bloqueo:

```bash
.venv/bin/python -m pip --cache-dir data/cache/pip config --site set global.cache-dir "$PWD/data/cache/pip"
.venv/bin/python -m pip install --require-hashes -r backend/requirements-dev.lock.txt
npm ci
```

Para instalar únicamente las dependencias Python de ejecución, utilizar `backend/requirements.lock.txt`. El lock de desarrollo incluye las herramientas fijadas en `backend/requirements-tools.txt`. No es necesario activar el entorno: los comandos llaman explícitamente a su intérprete.

No ejecutar instalaciones desde `frontend/` ni crear otro `package-lock.json`. `.npmrc` configura versiones exactas y la caché npm local.

## Arranque

```bash
npm run dev
```

- Aplicación: [http://127.0.0.1:3000](http://127.0.0.1:3000).
- Estado a través de Next.js: [http://127.0.0.1:3000/api/v1/health](http://127.0.0.1:3000/api/v1/health).
- FastAPI: [http://127.0.0.1:8000/api/v1/health](http://127.0.0.1:8000/api/v1/health).
- Documentación REST: [http://127.0.0.1:8000/docs](http://127.0.0.1:8000/docs).

El comando raíz arranca ambos procesos y `Ctrl+C` detiene los dos. También se pueden arrancar por separado con `npm run dev:backend` y `npm run dev:frontend`. Ambos escuchan únicamente en `127.0.0.1`; si los puertos están ocupados, el comando termina con error en lugar de abrir otra aplicación en un puerto distinto.

## Configuración

No se necesita ninguna clave para arrancar esta primera vista o ejecutar las pruebas.

Cuando se vaya a habilitar RAG, copiar `backend/.env.example` a `backend/.env` y configurar `OPENAI_API_KEY` **solo en el backend**. `frontend/.env.local.example` contiene únicamente la URL interna de FastAPI y una opción de telemetría; la configuración predeterminada funciona sin copiarlo.

El explorador muestra carpetas del Mac donde corre FastAPI, sin subir archivos ni leer su contenido. `DOCUMENT_ROOTS` es una lista JSON de rutas permitidas; vacía, permite la carpeta personal. Para otra ubicación, añadirla en `backend/.env` y reiniciar el backend. Las carpetas ocultas, los enlaces simbólicos y `data/` se excluyen. El conteo de PDFs del explorador corresponde solo al nivel actual; la casilla de subcarpetas se aplicará al análisis.

Las rutas se resuelven desde la raíz del proyecto. Los índices, temporales, futuros modelos y cachés se alojan en `data/`. La caché de pip se configura en `.venv/pip.conf`, y la de npm en `.npmrc`. `HF_HOME` y `TIKTOKEN_CACHE_DIR` se fijan dentro del proyecto antes de inicializar bibliotecas de modelos o tokenizadores. Los documentos originales permanecerán en la carpeta que se seleccione en el futuro.

`.gitignore` excluye entornos, dependencias, secretos, PDFs, datos derivados, modelos y cachés. Los ejemplos `.env.example` y `.env.local.example` sí se pueden versionar. Actualmente el proyecto no tiene un repositorio Git inicializado.

## Verificación

```bash
npm run test:backend
npm run contracts:check
npm run typecheck
npm run lint
npm run build
.venv/bin/python -m pip check
```

`build` no necesita que FastAPI esté arrancado ni una clave de OpenAI. En un entorno con sandbox, Turbopack puede requerir permiso para abrir un puerto local durante el procesamiento de CSS.

Al cambiar contratos Pydantic:

```bash
npm run contracts:generate
npm run contracts:check
```

Se generan `contracts/openapi.json` y `frontend/types/api.generated.ts` sin iniciar recursos ni llamar al proveedor. No editar esos archivos manualmente.

## Actualización controlada de dependencias

Los archivos `.in` declaran las dependencias directas; los locks fijan también las transitivas. El lock de desarrollo está restringido por el lock de ejecución. Para regenerarlos con las herramientas ya instaladas:

```bash
PIP_CACHE_DIR="$PWD/data/cache/pip" .venv/bin/python -m piptools compile --index-url https://pypi.org/simple --generate-hashes --allow-unsafe --strip-extras --cache-dir data/cache/pip-tools --output-file backend/requirements.lock.txt backend/requirements.in
PIP_CACHE_DIR="$PWD/data/cache/pip" .venv/bin/python -m piptools compile --index-url https://pypi.org/simple --generate-hashes --allow-unsafe --strip-extras --cache-dir data/cache/pip-tools --output-file backend/requirements-dev.lock.txt backend/requirements-dev.in
```

Revisar los cambios antes de instalar. Las actualizaciones npm se realizarán desde la raíz, usando `--workspace frontend` para paquetes de la interfaz y actualizando siempre el lock raíz.

## Referencias de implementación

- [Plan de ejecución](Plan.md).
- [Next.js: instalación y App Router](https://nextjs.org/docs/app/getting-started/installation).
- [Next.js: reenvío mediante rewrites](https://nextjs.org/docs/app/api-reference/config/next-config-js/rewrites).
- [Tailwind: integración con PostCSS](https://tailwindcss.com/docs/installation/using-postcss).
- [FastAPI: ciclo de vida de la aplicación](https://fastapi.tiangolo.com/advanced/events/).

