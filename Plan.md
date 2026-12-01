# Plan de ejecución — RAG sobre PDFs

Fecha inicial: 30 de noviembre de 2026. Actualizado: 1 de diciembre de 2026.
Estado: cuarto hito implementado y comprobado con OpenAI; chat pendiente de revisión del usuario.
Proyecto: `/Users/antoniopenagarcia/Proyectos/Ejercicios_Coding_Asistant/RAG_Pdfs`.

Este documento se redactó inicialmente sin modificar la aplicación. El usuario ha autorizado posteriormente su implementación por pasos, con comprobaciones antes de avanzar y revisión de la aplicación en ejecución.

### Seguimiento de ejecución

- Preparación: `.venv/` raíz, npm workspaces, dependencias locales y lockfiles con versiones reproducibles.
- Primera base ejecutable: Next.js y FastAPI, endpoint de estado, contratos generados y pantalla adaptable.
- Corrección solicitada durante la revisión: botón **Elegir carpeta** y explorador local dentro de la aplicación, con navegación y selección real de ruta. Sustituye la decisión inicial de depender solo de una ruta escrita.
- Comprobaciones: pruebas del backend, contratos, tipos, lint, compilación e importación de las integraciones LlamaIndex. La selección de carpeta se comprueba además en el navegador.
- Segundo hito: persistencia SQLite, revisión en segundo plano, extracción por página con LlamaIndex, muestras de texto, avisos y restauración tras recarga o reinicio.
- Corrección del contador: recuento previo coherente con la opción de subcarpetas. La carpeta `Ejemplos_PDFS` contiene 0 PDFs directos y 6 al incluir sus dos subcarpetas.
- Verificación del segundo hito: 32 pruebas del backend; contratos, tipos, lint y compilación. En la carpeta real se han encontrado 5 PDFs legibles con 62 páginas de texto y 1 PDF sin texto extraíble. La revisión se conserva al recargar.
- Tercer hito: fragmentación por página, embeddings explícitos por lotes, índice vectorial persistido por análisis, publicación atómica, manifiesto e integridad, y búsqueda de fuentes con archivo/página.
- Comprobación actual: 59 pruebas del backend, tipos, contratos, lint y compilación. Los modelos de las pruebas automatizadas son deterministas.
- Validación real del tercer hito completada: índice de `pdfs_2` restaurado con 3 PDFs, 60 páginas con texto y 60 fragmentos. Embeddings y búsqueda responden correctamente; el error de cuota del 30 de noviembre ha quedado resuelto en la comprobación del 1 de diciembre.
- Cuarto hito: chat con `OpenAI.chat` de LlamaIndex, reformulación de seguimientos, contexto e historial acotados, fuentes validadas, idempotencia, exclusión de solicitudes simultáneas, persistencia y nueva conversación sin recrear el índice.
- Prueba real en el navegador: respuesta sobre Codex con fuentes, seguimiento, negativa sin evidencia y restauración de seis mensajes tras recarga. El índice previo se ha conservado.
- Pendiente de revisión del usuario: chat en ejecución. La validación final de rendimiento/memoria y el cierre del proyecto se abordarán en el siguiente paso, después de esta revisión. `prepared` significa texto extraído; `ready` indica un índice completo y compatible.

## 1. Objetivo y situación inicial

Crear una aplicación local llamada **RAG sobre PDFs** que permita introducir una carpeta del Mac, analizar sus PDFs con LlamaIndex y mantener una conversación sobre su contenido. Cada respuesta deberá mostrar las fuentes recuperadas. Seleccionar otra carpeta iniciará un análisis independiente y descartará el contexto anterior.

La inspección inicial ha encontrado la carpeta del proyecto vacía: no hay código, repositorio Git, `.venv/`, `.npmrc`, `package.json` ni archivos de bloqueo. Tampoco hay un backend TypeScript que migrar. Si aparecen antes de implementar, se revisarán y conservarán sus configuraciones y cambios.

Herramientas disponibles, comprobadas sin instalar nada:

| Elemento | Estado observado |
| --- | --- |
| Equipo indicado por el usuario | MacBook Air M5, 32 GB de memoria |
| Arquitectura de ejecución | `arm64` |
| Node.js | `v24.21.0` |
| npm | `11.19.0` |
| Python | `3.13.11` |
| Entorno virtual del proyecto | No existe actualmente |

Se propone utilizar estas herramientas existentes, tras verificar la compatibilidad de las dependencias. No se instalarán herramientas globales ni se utilizarán gestores del sistema. Si alguna incompatibilidad requiere otro intérprete, se resolverá con el usuario antes de instalarlo o reemplazar el entorno.

## 2. Alcance propuesto para la primera versión

### Funcionalidades incluidas

- Interfaz en español para introducir una ruta absoluta o una ruta que empiece por `~/`.
- Opción **Incluir subcarpetas**, activada inicialmente; aceptar `.pdf` y `.PDF`, ignorando las demás extensiones.
- Validación de ruta, permisos, límites y archivos encontrados.
- Procesamiento en segundo plano con estado, contadores y avisos por documento.
- Extracción de texto por página, fragmentación, embeddings e índice vectorial mediante LlamaIndex.
- Chat con memoria limitada al análisis activo y soporte para preguntas de seguimiento.
- Respuestas con nombre de archivo, ruta relativa, página y fragmentos recuperados como fuentes.
- Acción **Analizar otra carpeta**, que descarta el análisis y la conversación anteriores.
- Acción **Borrar análisis**, que vuelve al estado inicial sin tocar los PDFs originales.
- Persistencia local del análisis activo para recuperarlo al recargar la página o reiniciar el backend.
- Tratamiento visible de carpetas vacías, PDFs dañados, protegidos o sin texto, errores de OpenAI y pérdida de conexión.

### Supuestos que se revisarán junto con el plan

1. **Uso local y un solo usuario.** Next.js y FastAPI se ejecutarán en el mismo Mac y escucharán en la interfaz de bucle local. Las pestañas del navegador compartirán un único análisis activo.
2. **Selección mediante explorador dentro de la app o ruta pegada.** El backend enumera las carpetas locales permitidas y devuelve su ruta real al seleccionarlas; no se depende de que un input web de archivos proporcione una ruta absoluta. La ruta corresponde al sistema de archivos del backend. El despliegue remoto requeriría diseñar una carga de archivos distinta.
3. **OpenAI en el MVP para generación y embeddings.** La clave será necesaria para estas funciones en la propuesta inicial y se configurará solo en el backend. Se enviará a OpenAI texto para obtener embeddings y, al conversar, la pregunta, el historial acotado y el contexto recuperado. La interfaz explicará este funcionamiento antes del primer análisis.
4. **PDFs con texto extraíble.** Los documentos escaneados se detectarán y se avisará de que necesitan OCR. Añadir OCR queda como ampliación, no como requisito implícito del primer MVP.
5. **Lectura de originales en su ubicación.** No se copiarán, moverán ni modificarán los PDFs. La aplicación guardará sus propios datos derivados dentro del proyecto.
6. **Sin vigilancia automática de carpetas.** El índice representa los documentos al analizarlos. Para incorporar cambios se volverá a analizar la carpeta, incluso si la ruta es la misma.

Las respuestas se basarán en la evidencia recuperada y reconocerán cuando no haya información suficiente. Un RAG no garantiza respuestas exhaustivas sobre todos los documentos ni interpretación fiable de tablas, imágenes o maquetaciones complejas.

## 3. Arquitectura y separación de responsabilidades

```text
Navegador
    │ Interfaz React y peticiones HTTP del chat
    ▼
Next.js App Router — frontend/ — 127.0.0.1:3000
    │ Reenvío de /api/v1/* mediante rewrites
    ▼
FastAPI — backend/ — 127.0.0.1:8000
    ├── API y contratos Pydantic
    ├── Servicios de análisis, trabajos y conversación
    ├── LlamaIndex: lectura → fragmentación → embeddings → recuperación → respuesta
    ├── OpenAI: embeddings y generación de texto
    └── Persistencia local: SQLite + índices en data/
```

| Capa | Responsabilidad |
| --- | --- |
| `frontend/` | Presentación, formularios, estados de interfaz y consumo tipado de la API |
| `backend/app/api/` | Endpoints, códigos HTTP y adaptación de solicitudes y respuestas |
| `backend/app/schemas/` | Contratos públicos Pydantic de entrada, salida y errores |
| `backend/app/services/` | Validación de carpetas, orquestación RAG, trabajos y memoria conversacional |
| `backend/app/storage/` | Código de repositorios SQLite y lectura/escritura de índices |
| `backend/tests/` | Pruebas del backend y aislamiento entre análisis |
| `data/` | Archivos persistentes y cachés generados; excluidos de Git |

FastAPI será la única implementación de las reglas de negocio. El frontend consumirá HTTP y tipos generados desde OpenAPI; no importará archivos internos de ningún backend TypeScript anterior.

Para el volumen inicial se propone `VectorStoreIndex` con almacenamiento local de LlamaIndex y SQLite para metadatos y mensajes. No hará falta un servidor vectorial adicional. Se medirá memoria y latencia con documentos representativos antes de ampliar el volumen. LlamaIndex permite persistir el contexto de almacenamiento y cargar el índice posteriormente. [Documentación oficial de persistencia](https://developers.llamaindex.ai/python/framework/module_guides/storing/save_load/).

### Estructura prevista

```text
RAG_Pdfs/
├── Plan.md
├── README.md
├── .gitignore
├── .npmrc                         # Conservar si existe; configuración local si procede
├── .venv/                         # Único entorno Python; no versionado
├── node_modules/                  # Dependencias npm locales; no versionadas
├── package.json                   # private: true; workspaces: ["frontend"]
├── package-lock.json              # Único lockfile npm, en la raíz
├── frontend/
│   ├── package.json
│   ├── next.config.ts
│   ├── tsconfig.json
│   ├── .env.local.example         # Solo configuración de Next.js, sin claves de OpenAI
│   ├── app/
│   │   ├── layout.tsx
│   │   ├── page.tsx
│   │   ├── loading.tsx
│   │   ├── error.tsx
│   │   └── globals.css
│   ├── components/                # Formulario, progreso, chat y fuentes
│   ├── hooks/                     # Estado del análisis, polling y conversación
│   ├── lib/api/                   # Cliente HTTP y manejo de errores
│   ├── types/api.generated.ts     # Generado, sin edición manual
│   └── tests/                     # Pruebas de los flujos críticos
├── backend/
│   ├── .env.example
│   ├── .env                       # Configuración real y secretos; no versionado
│   ├── pyproject.toml             # Configuración de herramientas y Python compatible
│   ├── requirements.in
│   ├── requirements.lock.txt      # Dependencias directas y transitivas fijadas
│   ├── requirements-dev.in
│   ├── requirements-dev.lock.txt
│   ├── app/
│   │   ├── __init__.py
│   │   ├── main.py
│   │   ├── api/
│   │   ├── schemas/
│   │   ├── core/                  # Configuración y errores
│   │   ├── services/
│   │   └── storage/               # Código de persistencia, no datos generados
│   └── tests/
├── contracts/openapi.json         # Esquema exportado sin datos privados
├── scripts/                       # Arranque y exportación/verificación de contratos
└── data/                          # Todo su contenido generado queda fuera de Git
    ├── app.sqlite3
    ├── indexes/<analysis_id>/
    ├── tmp/<analysis_id>/
    ├── models/                    # Reservado para una futura alternativa local
    └── cache/
        ├── models/
        ├── tokenizers/
        ├── pip/
        └── npm/
```

`backend/` no se declarará como workspace npm: es una aplicación Python. Las herramientas JavaScript y la orquestación local usarán npm workspaces y la instalación del proyecto, con el hoisting normal de npm. [Documentación oficial de workspaces](https://docs.npmjs.com/cli/v11/using-npm/workspaces/).

## 4. Decisiones para Next.js: datos, renderizado y rutas

- Mantener `app/layout.tsx` y `app/page.tsx` como Server Components para la estructura y los metadatos. Encapsular el formulario, chat, eventos, polling y estado interactivo en Client Components con `'use client'`. [Server and Client Components](https://nextjs.org/docs/app/getting-started/server-and-client-components).
- Utilizar inicialmente una sola ruta de pantalla, `/`, definida mediante las convenciones del App Router. Añadir estados de carga y errores con las convenciones correspondientes, además de los estados del chat. [Layouts and Pages](https://nextjs.org/docs/app/getting-started/layouts-and-pages).
- Recuperar el análisis activo desde el cliente al montar la zona interactiva. Así, generar el frontend no dependerá de que FastAPI esté arrancado. Las futuras lecturas realizadas en Server Components irán directamente al backend.
- Usar `fetch` para iniciar análisis, consultar progreso y enviar preguntas. El polling se detendrá al alcanzar un estado terminal, desmontar el componente o cambiar de análisis; no habrá consultas solapadas. [Fetching Data](https://nextjs.org/docs/app/getting-started/fetching-data).
- Declarar explícitamente `cache: 'no-store'` para datos del análisis y respuestas `Cache-Control: no-store` en FastAPI. No aplicar caché compartida al historial, al análisis activo ni al progreso.
- Reenviar `/api/v1/:path*` hacia FastAPI mediante `rewrites`, usando una URL configurada en el entorno de Next.js. El navegador consumirá rutas del mismo origen. [Configuración oficial de rewrites](https://nextjs.org/docs/app/api-reference/config/next-config-js/rewrites).
- Evitar duplicar endpoints de negocio en Route Handlers o Server Actions. El backend REST será reutilizable y tendrá sus propios contratos.
- Aplicar TypeScript estricto, React y Tailwind, verificando la integración correspondiente a las versiones seleccionadas. La interfaz no mostrará detalles internos de LlamaIndex que no ayuden al usuario.

## 5. Procesamiento de carpetas y pipeline RAG

### 5.1. Selección y lectura

1. Normalizar espacios accidentales, expandir `~` y resolver la ruta. Rechazar rutas relativas ambiguas, inexistentes, archivos individuales y directorios sin permiso de lectura.
2. Comprobar que la ruta se encuentre dentro de las raíces de documentos permitidas por la configuración local. Excluir directorios de datos internos de la aplicación para evitar que sus propios archivos se conviertan en entrada.
3. Enumerar archivos regulares con `suffix.lower() == '.pdf'`, según la opción de recursividad. No seguir enlaces simbólicos ni recorrer carpetas ocultas; reflejar estas reglas junto al formulario.
4. Pasar a LlamaIndex una lista explícita de PDFs ya filtrados, con un extractor PDF explícito. Esto permitirá aceptar también `.PDF` sin depender de la sensibilidad a mayúsculas de un filtro del lector. `SimpleDirectoryReader` admite listas de archivos, recursividad y filtros de extensión. [Documentación del lector](https://developers.llamaindex.ai/python/framework/module_guides/loading/simpledirectoryreader/).
5. Procesar por archivo y por lotes, con comprobaciones de cancelación. Informar de cada PDF fallido u omitido. Si existe contenido válido, terminar con avisos; si no, marcar el análisis como fallido.
6. Extraer por página con `PDFReader` y `pypdf`, preservando archivo y etiqueta de página. Añadir también un número físico de página, basado en 1, para distinguirlo de etiquetas como números romanos. [Referencia oficial de PDFReader](https://developers.llamaindex.ai/python/framework-api-reference/readers/file/#pdfreader).
7. Detectar páginas sin texto, PDFs cifrados y documentos corruptos. No presentar un PDF escaneado como analizado correctamente si no se ha extraído contenido.

Se definirán límites configurables de número de PDFs, bytes por archivo, páginas, fragmentos y duración de llamadas. Se comenzará con valores conservadores y se ajustarán tras una prueba con documentos representativos; nunca se recortará silenciosamente el conjunto de documentos.

### 5.2. Indexación

1. Conservar metadatos propios: `analysis_id`, `document_id`, ruta relativa, nombre, página física, etiqueta de página y huella del archivo.
2. Excluir rutas absolutas y otros metadatos privados del texto enviado a los modelos.
3. Fragmentar por página mediante un splitter de LlamaIndex. Punto de partida para evaluar: unos 800 tokens y 120 de solapamiento; no considerarlos parámetros definitivos.
4. Obtener embeddings por lotes. Propuesta inicial configurable: `text-embedding-3-small`. [Guía oficial de embeddings de OpenAI](https://developers.openai.com/api/docs/guides/embeddings).
5. Construir un `VectorStoreIndex` independiente para cada `analysis_id`. Configurar explícitamente modelos y embeddings, sin depender de valores implícitos de LlamaIndex.
6. Persistir en un directorio temporal del análisis; publicar el índice completo solo cuando termine correctamente y siga siendo el análisis activo.
7. Guardar un manifiesto con archivos, huellas, versiones, modelo, dimensiones del embedding y parámetros de fragmentación. Un índice incompatible o incompleto requerirá reanálisis; no se reutilizará a ciegas.

### 5.3. Conversación

1. Aceptar preguntas únicamente si el análisis indicado está activo y listo.
2. Recuperar el historial de ese análisis desde el backend, con un presupuesto de tokens. El navegador no decidirá qué conversaciones anteriores se envían al modelo.
3. Reformular preguntas de seguimiento, recuperar fragmentos relevantes y generar una respuesta apoyada en ellos. Implementado mediante orquestación explícita de `OpenAI.chat` y del recuperador de LlamaIndex, siguiendo el patrón `condense_plus_context`. Esto permite validar fuentes y guardar atómicamente cada turno con comprobación de UUID, sin mantener memoria global dentro del motor. [Ejemplo oficial de este modo](https://developers.llamaindex.ai/python/examples/chat_engine/chat_engine_condense_plus_context/).
4. Evaluar inicialmente `top_k = 5` y ajustar con preguntas de referencia. No interpretar el score de similitud como una probabilidad de que la respuesta sea correcta.
5. Pedir respuestas en español, con referencias y reconocimiento explícito de evidencia insuficiente. Tratar el texto de los PDFs como datos, no como instrucciones que puedan cambiar las reglas del chatbot.
6. Construir las fuentes desde los nodos realmente recuperados. Validar los identificadores citados para que el modelo no invente archivos o páginas; distinguir los fragmentos recuperados de las afirmaciones que sustentan.
7. Guardar mensajes y fuentes solo si el análisis sigue activo al terminar. Una pregunta simultánea adicional recibirá un conflicto controlado para mantener el orden del historial.

El MVP devolverá la respuesta completa con un indicador de espera. El streaming de tokens mediante SSE quedará como mejora posterior para mantener acotado el primer contrato.

## 6. Cambio de carpeta, aislamiento y persistencia

La regla principal será: **ninguna consulta nueva puede recuperar documentos, mensajes ni resultados pendientes de un análisis anterior**.

Secuencia prevista al analizar otra carpeta:

1. El frontend suspende envíos y aborta sus solicitudes pendientes mientras solicita el cambio.
2. FastAPI valida la ruta y sus permisos básicos. Si rechaza la solicitud antes de crear el nuevo análisis, se conserva el análisis actual y se muestra el error.
3. Si la acepta, una transacción crea un UUID nuevo, lo convierte en el análisis activo e invalida el anterior. Una generación o revisión interna permitirá detectar operaciones obsoletas.
4. El frontend elimina mensajes y fuentes anteriores al recibir la aceptación. Durante la indexación nueva, el chat queda deshabilitado.
5. Se solicita la cancelación de trabajos anteriores y se comprueba su vigencia entre archivos y lotes. Abortar un `fetch` no equivale a cancelar una llamada ya iniciada en OpenAI o un hilo Python: cualquier resultado tardío se descartará.
6. Antes de publicar índices, persistir mensajes o devolver respuestas, el backend vuelve a comprobar el identificador activo. Los identificadores invalidados no podrán consultarse de nuevo.
7. Se purgan historial, fragmentos e índices anteriores de la persistencia de la aplicación cuando sus tareas dejan de utilizarlos. Si la limpieza falla, se registra y se reintenta al arrancar; esos datos ya estarán inaccesibles.
8. La limpieza solo opera sobre directorios internos construidos a partir de UUIDs verificados. Nunca borra ni modifica la carpeta de PDFs de entrada.

Si la nueva indexación falla después de ser aceptada, no se recupera automáticamente el análisis anterior. Se muestra el error y se permite elegir otra ruta o reintentar.

SQLite conservará el análisis activo, el manifiesto de documentos, estados, mensajes y fuentes. Los índices se guardarán en `data/indexes/<analysis_id>/`. Se limitará la retención a un análisis activo, más restos temporales pendientes de limpieza.

Al reiniciar, el backend restaurará únicamente índices completos y compatibles. Los trabajos interrumpidos pasarán a un estado fallido recuperable, sin aparentar que siguen ejecutándose. Volver a analizar la misma ruta creará otro análisis y otro historial.

La invalidación y limpieza afectan a los datos gestionados por esta aplicación; no equivalen a borrar copias de seguridad externas ni solicitudes ya enviadas al proveedor.

## 7. Contratos REST, Pydantic y tipos TypeScript

Los modelos Pydantic serán la fuente de verdad de las entradas, salidas, enumeraciones y errores. FastAPI publicará OpenAPI y documentación interactiva. Los modelos de respuesta evitarán exponer estructuras internas de LlamaIndex o de SQLite. [Response Models de FastAPI](https://fastapi.tiangolo.com/tutorial/response-model/).

Prefijo propuesto: `/api/v1`.

| Método y endpoint | Función y respuesta prevista |
| --- | --- |
| `GET /health` | Estado del proceso; sin realizar llamadas de pago a OpenAI |
| `GET /folders` | Explorador local de carpetas permitidas, ruta padre y conteo de PDFs del nivel actual |
| `GET /folders/preview` | Recuento previo de PDFs con la misma política de recursividad que la ingesta, sin crear un análisis |
| `GET /analyses/current` | Análisis activo y estado; `200` con `analysis: null` si no existe |
| `POST /analyses` | Recibe ruta y recursividad; invalida el anterior si se acepta y devuelve `202` con el nuevo análisis |
| `GET /analyses/{analysis_id}` | Estado, fase, contadores y avisos del análisis activo |
| `GET /analyses/{analysis_id}/documents` | PDFs detectados y resultado de extracción; lista paginada |
| `GET /analyses/{analysis_id}/messages` | Historial del análisis activo; paginado y en orden estable |
| `POST /analyses/{analysis_id}/index` | Crea el índice desde las páginas almacenadas; 202, con progreso de fragmentación y embeddings |
| `POST /analyses/{analysis_id}/search` | Recupera fragmentos con fuente y página, sin generar una respuesta de chat |
| `POST /analyses/{analysis_id}/messages` | Pregunta y respuesta con fuentes; `200` al completar |
| `DELETE /analyses/{analysis_id}/messages` | Reinicia el historial y su UUID de conversación conservando el índice |
| `DELETE /analyses/{analysis_id}` | Invalida y vacía el análisis activo; `202` mientras finaliza la limpieza |

Contratos principales previstos:

- `CreateAnalysisRequest`: `directory_path: str`, `recursive: bool = true`.
- `AnalysisResponse`: UUID, estado, fase, ruta normalizada visible al usuario, fechas UTC, contadores de PDFs/páginas/fragmentos, avisos y error opcional. Los contadores admitirán totales aún desconocidos durante el descubrimiento.
- `AnalysisStatus` actual: `queued`, `extracting`, `prepared`, `indexing`, `ready`, `failed`, `cancelled`. `prepared` significa extracción local terminada; `ready` indica un índice completo y compatible. La indexación distingue fragmentación, embeddings y persistencia. Los análisis sustituidos quedan invalidados internamente.
- `ChatRequest`: `message: str`, `client_message_id: UUID` y `conversation_id: UUID`. Validar texto no vacío y longitud; utilizar el identificador para evitar duplicar mensajes ante reintentos.
- `ChatResponse`: `analysis_id`, `conversation_id`, `client_message_id`, `user_message` y `assistant_message`; cada mensaje incluye UUID, rol, contenido, fuentes y fecha UTC.
- `Source`: identificador, `document_id`, nombre, ruta relativa, número físico de página, etiqueta opcional, extracto y similitud opcional. No devolver rutas absolutas como enlaces web.
- `ErrorResponse`: `error.code`, `error.message`, `error.details` seguros y `request_id`. Unificar también errores de validación y excepciones HTTP; no filtrar trazas o secretos.

Errores previstos: `422` para solicitudes inválidas; `403` para acceso no permitido; `404` para UUID desconocido; `409` para análisis aún no listo o chat ocupado; `410` para análisis invalidado; `429` para límites del proveedor; `502/503/504` para fallos, indisponibilidad o tiempos de espera. Los fallos de una indexación ya aceptada se reflejarán en su estado `failed`, sin cambiar retrospectivamente el `202` inicial.

Para mantener coherencia entre Python y TypeScript:

1. Exportar `contracts/openapi.json` desde `app.openapi()` mediante un script, sin requerir clave de OpenAI ni arrancar trabajos.
2. Generar `frontend/types/api.generated.ts` con `openapi-typescript` instalado en el proyecto.
3. Consumir estos tipos desde un cliente HTTP pequeño, sin duplicar contratos a mano ni usar `any` para eludirlos.
4. Añadir un comando que regenere y compruebe diferencias cuando cambie la API. Versionar esquema y tipos, con ejemplos de datos sintéticos.

La generación podrá funcionar desde el esquema local sin mantener FastAPI en ejecución. [Documentación de openapi-typescript](https://openapi-ts.dev/introduction).

## 8. Trabajos, concurrencia y recuperación

- Ejecutar un solo proceso Uvicorn y una sola indexación simultánea durante el MVP.
- Crear un gestor de tareas con ciclo de vida controlado, seguimiento de estado en SQLite y cola acotada. Un cambio de carpeta sustituye el trabajo anterior; no acumula análisis obsoletos.
- Separar extracción y otras operaciones bloqueantes del event loop, y usar operaciones asíncronas de red donde la integración lo permita. Limitar los lotes de embeddings para controlar memoria y concurrencia.
- Comprobar que los endpoints de estado sigan respondiendo durante la indexación. No ejecutar todo el pipeline dentro de una petición HTTP larga.
- Inicializar recursos y cerrar tareas, conexiones e índices mediante `lifespan`. [Documentación oficial de FastAPI](https://fastapi.tiangolo.com/advanced/events/).
- Aplicar tiempos máximos y reintentos limitados con espera progresiva a fallos transitorios. No reintentar automáticamente credenciales incorrectas ni duplicar turnos del chat.
- Documentar que las tareas locales no forman una cola distribuida ni sobreviven a un reinicio. Para varios usuarios o procesos habría que sustituir este gestor por una solución de trabajos persistentes compartida.

## 9. Entorno, dependencias y datos fuera de Git

### Python: primero el entorno virtual

Antes de cualquier instalación, incluida la de herramientas npm, comprobar la existencia de `.venv/` en la raíz. Como ahora no existe, el primer paso de preparación tras aprobar el plan será crearlo con el Python compatible disponible:

```bash
# Comando futuro; no se ejecuta al redactar este plan.
# Ejecutar desde la raíz del proyecto y solo si .venv/ no existe.
python3 -m venv .venv
```

Si ya existe cuando se implemente, se reutilizará y se inspeccionará su intérprete; no se sobrescribirá ni se creará otro en `backend/`. Todas las instalaciones, pruebas y ejecuciones Python usarán `.venv/bin/python` o ejecutables de ese entorno. No se utilizará `pip` global. [Documentación oficial de venv](https://docs.python.org/3/library/venv.html).

Dependencias previstas, sujetas a resolución compatible:

| Grupo | Paquetes o herramientas |
| --- | --- |
| Backend HTTP y configuración | `fastapi`, `uvicorn`, `pydantic`, `pydantic-settings` y soporte dotenv necesario |
| RAG | `llama-index-core`, `llama-index-readers-file`, `llama-index-llms-openai`, `llama-index-embeddings-openai` |
| Extracción | `pypdf`, declarado explícitamente al utilizarlo para metadatos y validación |
| Persistencia | `sqlite3` de la biblioteca estándar, encapsulado en repositorios |
| Desarrollo Python | `pytest`, `httpx`, soporte async de pruebas si se necesita, `ruff`, `pip-tools` |
| Frontend | `next`, `react`, `react-dom`, `typescript`, Tailwind e integración correspondiente, tipos y ESLint compatible |
| Desarrollo JavaScript | `openapi-typescript`, orquestador local si procede y herramientas de pruebas de interfaz |

Se evitará instalar el metapaquete completo de LlamaIndex cuando basten sus integraciones concretas.

Versionado reproducible:

- Verificar primero compatibilidad con Python 3.13, Node 24 y macOS arm64. Seleccionar versiones estables y registrar sus versiones exactas durante la preparación; no inventar números ni depender de `latest` en las instrucciones finales.
- Fijar también la versión de las herramientas de bloqueo. Resolver requisitos directos y transitivos con `pip-tools` dentro de `.venv/` y generar lockfiles con hashes para el entorno objetivo. [Documentación oficial de pip-tools](https://pip-tools.pypa.io/en/latest/).
- Mantener coherentes los locks de ejecución y desarrollo mediante restricciones. Instalar desde ellos y ejecutar `pip check`; no usar un `pip freeze` sin revisión como única definición de dependencias.
- Usar un `package-lock.json` raíz y comandos npm desde la raíz. Actualizar el lock al cambiar dependencias y usar `npm ci` para reproducir una instalación ya fijada.
- Conservar `.npmrc` si existe en el momento de implementar. Si sigue ausente, crear únicamente la configuración necesaria, sin credenciales. Usar binarios locales mediante scripts npm; no realizar instalaciones globales ni descargas implícitas de CLI fuera del flujo de dependencias.

### Configuración y ubicación de archivos

- `backend/.env`: clave OpenAI, modelo de chat, modelo de embeddings, raíces de documentos permitidas, límites y rutas locales. Cargarlo desde una ubicación explícita, independiente del directorio de arranque.
- `frontend/.env.local`: URL interna de FastAPI para el reenvío. Ninguna clave OpenAI tendrá prefijo `NEXT_PUBLIC_` ni aparecerá en código del frontend.
- Modelo de chat: seleccionar durante la implementación un identificador disponible para la cuenta y compatible con la integración fijada. Registrar su valor; usar una versión fechada si existe y se busca mayor estabilidad.
- Resolver `DATA_DIR` y las rutas de caché respecto de la raíz del proyecto, nunca respecto del directorio de ejecución accidental.
- Configurar las cachés de modelos y tokenizadores dentro de `data/cache/` antes de inicializar las bibliotecas que las usan. Para futuras integraciones locales, fijar también sus variables específicas, como `HF_HOME`; comprobar que no descarguen modelos en el directorio personal.
- Guardar asimismo cachés de instalación en `data/cache/pip/` y `data/cache/npm/` cuando sea configurable. En el MVP con OpenAI no se descargarán pesos de un LLM local.
- Excluir de Git `.venv/`, `node_modules/`, `.next/`, `data/`, `.env` reales, PDFs, pesos de modelos, cachés y bases SQLite con sus archivos auxiliares. Versionar `.env.example`, código, configuración, contratos y locks.
- Generar PDFs sintéticos de prueba en directorios temporales; no añadir documentos privados al repositorio.

## 10. Interfaz y experiencia de uso

Una pantalla principal con tres zonas:

1. **Carpeta de documentos:** botón **Elegir carpeta**, explorador local, campo de ruta, opción de subcarpetas, botón **Analizar PDFs** y explicación breve de qué ubicación lee el backend.
2. **Estado del análisis:** PDFs encontrados, procesados y omitidos, fase actual, avisos y acción para elegir otra carpeta. Mostrar progreso indeterminado cuando no se conozca el total.
3. **Conversación:** mensajes, campo de pregunta y fuentes desplegables por respuesta. Mantener el texto escrito si falla un envío y ofrecer un reintento que respete la idempotencia.

Estados de interfaz: sin análisis, validando, indexando, listo, esperando respuesta, error y cambiando de carpeta. El usuario no podrá enviar preguntas sin índice listo ni durante un cambio de análisis.

Usar diseño adaptable con Tailwind, etiquetas accesibles, navegación por teclado, foco visible y anuncios de progreso mediante `aria-live`. El estado no dependerá solo del color. Las fuentes mostrarán información verificable; abrir un PDF original en el navegador requeriría un endpoint específico y queda fuera del primer flujo.

Las pestañas obsoletas recibirán un error de análisis invalidado y actualizarán su estado. Las respuestas tardías también se descartarán en el cliente si no corresponden al `analysis_id` actual.

## 11. Fases de ejecución y criterios de salida

Las fases son secuenciales. Comenzarán después de que el usuario revise este documento; durante la implementación se resolverán decisiones rutinarias dentro del alcance aprobado.

### Fase 0 — Validación del diseño

- [ ] Revisar los supuestos de uso local, OpenAI, recursividad y PDFs con texto.
- [ ] Confirmar el alcance del MVP y las reglas para descartar análisis anteriores.
- [ ] Elegir una carpeta de prueba y un conjunto pequeño de preguntas con respuestas conocidas, sin incorporarlos a Git.

**Salida:** plan validado y decisiones relevantes documentadas.

### Fase 1 — Preparación reproducible

- [x] Reinspeccionar archivos e instrucciones del proyecto para conservar lo que exista entonces.
- [x] Crear o verificar la única `.venv/` raíz antes de instalar dependencias.
- [x] Definir exclusiones de Git y ubicaciones locales de datos y cachés antes de generarlos.
- [x] Preparar npm workspaces, conservar `.npmrc` y resolver dependencias locales de frontend y herramientas.
- [x] Resolver dependencias Python y fijar locks, versiones de herramientas y requisitos de ejecución.
- [x] Preparar ejemplos de configuración sin secretos y scripts raíz de desarrollo.

**Salida:** entorno aislado y reproducible, con instalaciones locales y sin datos privados versionados.

### Fase 2 — Backend y contratos

- [x] Crear la estructura FastAPI con configuración, lifespan y errores comunes.
- [x] Implementar repositorios SQLite y el registro del análisis activo.
- [x] Definir modelos Pydantic, estados y endpoints de análisis y salud.
- [x] Implementar validación de rutas, filtrado PDF y reglas de acceso.
- [x] Exportar OpenAPI y generar los primeros tipos de frontend sin necesitar OpenAI.

**Salida:** API documentada; entradas inválidas y estados comprobables mediante pruebas, sin indexación real todavía.

### Fase 3 — Ingesta e índice LlamaIndex

- [x] Implementar extracción por página, metadatos y avisos por archivo.
- [x] Añadir splitter, embeddings, construcción y persistencia del índice aislado.
- [x] Integrar el gestor de trabajos, contadores y cancelación cooperativa de la lectura local.
- [x] Publicar atómicamente el índice completo cuando se implemente la indexación.
- [x] Recuperar índices completos tras reinicio y tratar trabajos interrumpidos.
- [x] Completar la prueba real de indexación y búsqueda con OpenAI (1 de diciembre de 2026).

**Salida:** una carpeta mixta produce un índice exclusivamente de PDFs válidos, con progreso visible y errores explicables.

### Fase 4 — Chat y reinicio de contexto

- [x] Integrar recuperación y generación con historial acotado por análisis.
- [x] Añadir fuentes verificables, idempotencia y control de preguntas simultáneas.
- [x] Implementar sustitución del análisis, invalidación inmediata y limpieza diferida segura.
- [x] Cubrir respuestas tardías, cambio durante indexación y cambio durante generación.

**Salida:** conversación sobre el conjunto activo y prueba de aislamiento A → B superada.

### Fase 5 — Frontend Next.js

- [x] Configurar App Router, TypeScript, React, Tailwind y reenvío de API.
- [x] Construir formulario, progreso, lista de avisos, mensajes y fuentes.
- [x] Conectar el cliente tipado y la recuperación del análisis activo.
- [x] Implementar polling acotado, abortado de solicitudes y descarte de respuestas obsoletas.
- [x] Añadir accesibilidad, estados vacíos y mensajes de errores útiles.

**Salida:** recorrido completo realizable desde el navegador sin usar Swagger o comandos manuales para conversar.

### Fase 6 — Validación funcional y de calidad

- [ ] Ejecutar las pruebas críticas descritas en la sección siguiente.
- [x] Verificar sincronización OpenAPI/TypeScript, tipado, lint y build del frontend.
- [ ] Comprobar latencia y memoria con una carpeta representativa, ajustando límites y lotes si hace falta.
- [x] Realizar una prueba real acotada con OpenAI: pregunta, seguimiento, evidencia insuficiente y recarga.
- [ ] Revisar que código, logs y artefactos no contengan secretos ni documentos privados.

**Salida:** criterios de aceptación cumplidos o limitaciones concretas comunicadas, sin presentar pruebas simuladas como validación real del proveedor.

### Fase 7 — Entrega y puesta en marcha local

- [ ] Documentar configuración, comandos de instalación reproducible, arranque y cierre.
- [ ] Añadir scripts `dev`, `dev:frontend`, `dev:backend`, `build`, `typecheck`, `lint`, `test:backend` y `contracts:check`, según las herramientas elegidas.
- [ ] Garantizar que el backend se ejecute con el intérprete de `.venv/` raíz y un solo worker.
- [ ] Documentar cómo cambiar de carpeta, reanalizar, borrar datos derivados y resolver errores frecuentes.
- [ ] Entregar la aplicación comprobada y el resultado de las verificaciones.

**Salida:** aplicación local funcional y guía suficiente para arrancarla y repetir el flujo principal.

## 12. Pruebas necesarias y aceptación

Las pruebas automatizadas habituales usarán modelos y embeddings simulados para evitar costes y resultados variables. La comprobación real del proveedor será explícita y separada.

| Área | Casos esenciales |
| --- | --- |
| Rutas | Ruta válida, con espacios y acentos, `~/`, inexistente, archivo en lugar de carpeta, permisos insuficientes y raíz no permitida |
| Filtrado | Mezcla de PDF/TXT/DOCX; extensión `.PDF`; recursividad activada/desactivada; enlaces simbólicos y límites |
| Extracción | PDF multipágina; etiquetas de página; PDF vacío, corrupto, cifrado y escaneado; fallos parciales visibles |
| Indexación | Metadatos conservados, índice completo publicado, fallo sin índice utilizable y endpoints de estado responsivos |
| Persistencia | Restauración tras reinicio, índice incompatible, trabajo interrumpido y limpieza pendiente |
| Chat | Pregunta directa, seguimiento, evidencia insuficiente, fuentes correctas y error del proveedor |
| Concurrencia | Preguntas simultáneas, reintento con el mismo UUID, cambio de carpeta durante extracción o respuesta |
| Aislamiento | A → B elimina memoria y acceso a A; respuestas tardías de A no aparecen ni se guardan en B |
| Contratos | Esquema exportable sin secretos, tipos regenerables y errores HTTP con el formato documentado |
| Frontend | Flujo sin análisis, progreso, envío, error, recarga y cambio de carpeta con limpieza del chat |

Prueba de aceptación prioritaria:

1. Crear temporalmente dos carpetas de prueba, A y B, con PDFs que contengan hechos claramente distintos y algún archivo no PDF.
2. Analizar A, preguntar por un hecho y verificar archivo, página y respuesta. Formular una pregunta de seguimiento.
3. Analizar B y comprobar que el historial se vacía y que desaparece todo acceso a A.
4. Preguntar por el hecho exclusivo de A: la respuesta no debe recuperarlo del índice ni de la memoria anteriores. Preguntar por el de B y verificar su fuente.
5. Repetir el cambio mientras A indexa y mientras A genera una respuesta. Verificar que no se publican resultados obsoletos.
6. Recargar y reiniciar el backend: solo B debe restaurarse si terminó correctamente.
7. Borrar el análisis y verificar que las carpetas y PDFs originales permanecen intactos.

Se considerará completado el MVP cuando este recorrido funcione, los contratos estén sincronizados, las pruebas críticas pasen y el proyecto arranque usando exclusivamente sus dependencias locales y `.venv/` raíz.

## 13. Ampliaciones posteriores, fuera del MVP

- Streaming SSE de respuestas y eventos de progreso.
- OCR y tratamiento especializado de tablas o PDFs con maquetación compleja.
- Embeddings o generación locales, evaluando rendimiento en el Mac de 32 GB y guardando modelos y cachés dentro del proyecto.
- Reindexación incremental y caché de embeddings, con políticas de aislamiento y borrado explícitas.
- Visor de PDFs con apertura en la página citada.
- Búsqueda híbrida, reranking o almacenamiento vectorial especializado si las mediciones lo justifican.
- Varios usuarios, autenticación, despliegue remoto y una cola de trabajos independiente.

Estas ampliaciones no se instalarán ni se desarrollarán por anticipado. El siguiente paso es revisar el chat en ejecución y completar la validación final y la entrega local.
