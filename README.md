# RAG sobre PDFs

Aplicación local con Next.js App Router, React, TypeScript y Tailwind en `frontend/`, y FastAPI, Pydantic y LlamaIndex en `backend/`.

## Estado actual

**Cuarto hito: chat RAG funcional con historial persistente y fuentes por página.**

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
- Fragmentación por página con `SentenceSplitter`, embeddings por lotes y `VectorStoreIndex` persistido por UUID.
- Publicación atómica del índice, manifiesto con configuración y huellas, validación de integridad y limpieza de índices sustituidos.
- Búsqueda de fragmentos y chat RAG con archivo, página física, etiqueta y extracto de las fuentes utilizadas.
- Historial por análisis en SQLite, preguntas de seguimiento, reintentos idempotentes y reinicio de conversación sin recrear el índice.
- Rechazo de preguntas simultáneas y descarte de respuestas pendientes tras cambiar de carpeta o reiniciar la conversación.
- Scripts de arranque, comprobaciones y pruebas iniciales.

`prepared` significa texto extraído y guardado; `indexing`, fragmentación/embeddings/persistencia en curso; `ready`, índice completo y compatible. Se construye desde las páginas guardadas, sin volver a leer los originales. Las búsquedas reutilizan los embeddings de documentos y solo generan el embedding de la consulta.

El 1 de diciembre de 2026 se ha restaurado el índice real de `pdfs_2`: 3 PDFs legibles, 60 páginas con texto y 60 fragmentos. La indexación y la búsqueda reales ya funcionan; el error de cuota observado el 30 de noviembre no se ha repetido. Se ha comprobado el chat desde el navegador con OpenAI: pregunta sobre Codex con fuentes, seguimiento sobre su uso desde el terminal, negativa ante una pregunta sin evidencia y recuperación de los seis mensajes al recargar.

La carpeta de ejemplo proporcionada por el usuario permitió verificar 6 PDFs en subcarpetas: 5 legibles, 62 páginas con texto y 1 PDF sin texto extraíble, señalado como candidato a OCR. Con la recursividad desactivada, el recuento de esa carpeta es 0.

Las 59 pruebas actuales cubren archivos mixtos, recursividad, PDFs protegidos/dañados/vacíos, límites, persistencia, sustitución durante lectura/indexación/búsqueda/generación, integridad del índice, errores del proveedor, idempotencia, paginación del historial, presupuestos de tokens y reinicio de conversación. Las pruebas automatizadas usan modelos simulados y no llaman a OpenAI. La comprobación real del navegador se registra por separado.

## Revisar documentos

1. Abrir **Carpeta de documentos** si se utiliza una ventana estrecha.
2. Pulsar **Elegir carpeta**, navegar y seleccionar la ubicación, o pegar una ruta.
3. Ajustar **Incluir subcarpetas**. El contador se actualiza antes de iniciar la revisión.
4. Pulsar **Revisar PDFs**. Los estados y contadores se consultan sin bloquear el servidor.
5. Desplegar cada PDF para ver una muestra del texto y consultar los avisos. Un PDF sin texto extraíble se omite con aviso; no se considera leído.
6. Para cambiar de conjunto, seleccionar otra carpeta y pulsar **Revisar esta carpeta**. Para vaciar el estado, pulsar **Borrar revisión**.

Los límites iniciales son 100 PDFs, 50 MiB por PDF, 2000 páginas y 50000 entradas de carpetas. Se configuran en `backend/.env`. Superar el límite de documentos/páginas/recorrido produce un fallo visible; superar el tamaño individual omite ese archivo con aviso. Se procesa una revisión a la vez; las operaciones antiguas pueden terminar de leer un archivo, pero sus resultados no se guardan tras un cambio de conjunto.

Endpoints añadidos: `GET /api/v1/folders/preview`, `GET /api/v1/analyses/current`, `POST /api/v1/analyses`, `GET /api/v1/analyses/{id}`, `GET /api/v1/analyses/{id}/documents` y `DELETE /api/v1/analyses/{id}`. Los documentos se paginan; la pantalla muestra hasta los primeros 100 y lo indica si hay más.

## Crear el índice y buscar

1. Con la revisión terminada, pulsar **Crear índice con OpenAI**. El texto extraído se enviará al proveedor para generar embeddings.
2. Esperar el estado **Índice preparado**. La app muestra los fragmentos procesados y guarda el índice bajo `data/indexes/<analysis_id>/`.
3. Usar **Buscar en los documentos** para recuperar fragmentos con archivo y página. La consulta se envía a OpenAI para generar su embedding; el resultado se recupera localmente.
4. Cambiar de carpeta mediante una nueva revisión invalida el índice anterior. Los resultados pendientes del conjunto anterior se descartan.

Endpoints: `POST /api/v1/analyses/{id}/index` (202) y `POST /api/v1/analyses/{id}/search` (`query`, `top_k` opcional). Volver a solicitar un índice ya listo reutiliza el existente sin generar nuevos embeddings. Una petición de indexación concurrente recibe 409.

Configuración inicial: 800 tokens por fragmento, 120 de solapamiento, lotes de 16, máximo 10000 fragmentos, modelo `text-embedding-3-small` y 1536 dimensiones. Se puede ajustar mediante las variables de `backend/.env.example`. Cambiar modelo, dimensiones, parámetros de fragmentación o versión de LlamaIndex invalida la compatibilidad y requiere recrear el índice. El tokenizador se guarda en `data/cache/tokenizers/`; no se descargan pesos de un LLM local.

Los fallos de indexación conservan el texto leído y permiten reintentar. Los errores transitorios se reintentan como máximo dos veces, con espera progresiva; las credenciales incorrectas y el saldo agotado no se reintentan automáticamente. Una interrupción vuelve a `prepared`, sin servir un índice parcial.

## Conversar con los PDFs

1. Con el índice preparado, escribir en **Pregunta sobre tus documentos** y pulsar **Enviar pregunta** o Enter. Mayús + Enter añade una línea.
2. Formular preguntas de seguimiento. El backend reformula la consulta utilizando el historial reciente y recupera hasta cinco fragmentos del índice activo.
3. Desplegar las **Fuentes de esta respuesta** para ver el extracto, el archivo, la página física y su etiqueta. Se muestran únicamente identificadores recuperados y citados por el modelo; se rechazan identificadores inventados. La vinculación es estructural: conviene contrastar la afirmación con el extracto.
4. **Nueva conversación** elimina el historial del análisis activo y cambia el UUID de conversación, conservando el índice. Las respuestas antiguas en curso se descartan; una llamada de red ya iniciada puede terminar antes de permitir otra pregunta.
5. Al revisar otra carpeta se borran el historial, los documentos extraídos y el índice anteriores. Recargar restaura solo la conversación del análisis activo.

El historial completo se guarda localmente. Para cada pregunta se envían como máximo los últimos 20 turnos completos dentro de 3000 tokens, 6000 tokens de fragmentos, la pregunta (máximo 2000 caracteres y 1000 tokens), los metadatos de fuente y las instrucciones. Se solicitan hasta 1200 tokens de respuesta. Los límites son configurables en `backend/.env.example`; los presupuestos excluyen las instrucciones fijas y la sobrecarga del protocolo. El contador emplea el tokenizador de LlamaIndex y es una aproximación para el modelo de chat. No hay streaming en este hito.

La aplicación usa `OpenAI.chat` de LlamaIndex y el recuperador del `VectorStoreIndex` existente. La secuencia reformular → recuperar → responder se orquesta explícitamente para controlar la persistencia, los UUID y la validación de fuentes, siguiendo el patrón de `condense_plus_context`. La respuesta estructurada se valida con Pydantic. Si el proveedor indica que no hay evidencia, se devuelve una negativa fija, sin fuentes ni respuesta basada en conocimiento general.

Contratos de chat bajo `/api/v1`:

| Método y ruta | Contrato |
| --- | --- |
| `GET /analyses/{id}/messages` | Devuelve `analysis_id`, `conversation_id`, mensajes, total, offset y límite. `offset` cuenta desde el más reciente; cada página está en orden cronológico. Límite máximo 100. |
| `POST /analyses/{id}/messages` | Recibe `message`, `client_message_id` y `conversation_id` (UUID). Devuelve ambos mensajes y sus fuentes solo cuando el turno termina y sigue vigente. |
| `DELETE /analyses/{id}/messages` | Recibe `conversation_id`; vacía el historial y devuelve el nuevo UUID de conversación. |

Reintentar una pregunta con el mismo `client_message_id`, texto y conversación recupera el resultado guardado sin volver a llamar al modelo. Reutilizar el identificador con otro texto, enviar durante otra respuesta o usar una conversación sustituida recibe 409. Los turnos fallidos no se guardan parcialmente y pueden reintentarse con el mismo UUID. Al reiniciar el backend, las solicitudes interrumpidas quedan disponibles para reintento.

El chat y las búsquedas requieren acceso tanto al modelo de embeddings como al modelo de generación configurados. Los errores se presentan sin exponer claves ni mensajes internos del proveedor. El frontend aborta solicitudes y descarta resultados obsoletos al cambiar de análisis; la comprobación definitiva ocurre también en la transacción del backend.

### Diagnóstico de OpenAI

La clave se lee únicamente de `backend/.env` o del entorno del backend. `backend/.env.example` debe contener `OPENAI_API_KEY=` vacío, ya que es un ejemplo versionable. Al cambiar la configuración se debe reiniciar el backend.

Para el error observado `credit_balance_exhausted`, comparar la organización y el proyecto de la clave con los que se consultan en la plataforma. La lista de modelos accesible con HTTP 200 confirma aceptación de la clave, pero no valida que una solicitud de embeddings pueda ejecutarse. Consultar la [guía oficial de cuotas y créditos](https://help.openai.com/en/articles/6614457-troubleshooting-api-usage-and-spend-limits) y la [referencia de códigos de error](https://developers.openai.com/api/docs/guides/error-codes).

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

No se necesita ninguna clave para revisar PDFs localmente o ejecutar las pruebas automatizadas. La indexación, las búsquedas y el chat reales requieren acceso a la API de OpenAI.

Cuando se vaya a habilitar RAG, copiar `backend/.env.example` a `backend/.env` y configurar `OPENAI_API_KEY` **solo en el backend**. `frontend/.env.local.example` contiene únicamente la URL interna de FastAPI y una opción de telemetría; la configuración predeterminada funciona sin copiarlo.

El explorador muestra carpetas del Mac donde corre FastAPI, sin subir archivos ni leer su contenido. `DOCUMENT_ROOTS` es una lista JSON de rutas permitidas; vacía, permite la carpeta personal. Para otra ubicación, añadirla en `backend/.env` y reiniciar el backend. Las carpetas ocultas, los enlaces simbólicos y `data/` se excluyen. El conteo de PDFs del explorador corresponde solo al nivel actual; la casilla de subcarpetas se aplicará al análisis.

Las rutas se resuelven desde la raíz del proyecto. Los índices, temporales, futuros modelos y cachés se alojan en `data/`. La caché de pip se configura en `.venv/pip.conf`, y la de npm en `.npmrc`. `HF_HOME` y `TIKTOKEN_CACHE_DIR` se fijan dentro del proyecto antes de inicializar bibliotecas de modelos o tokenizadores. Los documentos originales permanecerán en la carpeta que se seleccione en el futuro.

`.gitignore` excluye entornos, dependencias, secretos, PDFs, datos derivados, modelos y cachés. Los ejemplos `.env.example` y `.env.local.example` sí se pueden versionar. El repositorio debe contener solo código, documentación y contratos, sin datos derivados ni credenciales.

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
- [LlamaIndex: chat con OpenAI](https://developers.llamaindex.ai/python/examples/llm/openai/).
- [LlamaIndex: patrón condense plus context](https://developers.llamaindex.ai/python/examples/chat_engine/chat_engine_condense_plus_context/).
- [OpenAI: respuestas estructuradas](https://developers.openai.com/api/docs/guides/structured-outputs).
- [FastAPI: ciclo de vida de la aplicación](https://fastapi.tiangolo.com/advanced/events/).

