# BloodBase

Reimplementación 1:1 de [RustBase](https://github.com/Owning01/rustbase) escrita en
[Blood](https://github.com/anomalyco/blood) (v0.0.19).

El contrato HTTP es el mismo: API REST auto-generada sobre PostgreSQL (un proyecto = una
base), auth con email/contraseña + JWT por proyecto y refresh rotativo, storage local con
URLs firmadas, realtime WebSocket por `LISTEN/NOTIFY`, migraciones SQL con checksum,
panel de administración web embebido, servidor MCP (JSON-RPC 2.0), métricas Prometheus,
health/readiness y auditoría.

## Paridad verificada

| Suite | Pasos / casos | Resultado |
| --- | --- | --- |
| Diferencial Rust vs Blood (4 fases) | 327 | **0 diferencias** |
| Funcional Blood (`tests/test_part1..3.py`) | 383 | **0 fallos** |
| `scripts/e2e.ps1` original contra Blood | 37 | **37 PASS** |

Los resultados crudos están en [`compare/`](compare/README.md) y
[`tests/results/`](tests/results/).

## Estructura

```
package.blood / package.lock   paquete Blood y dependencias fijadas
src/*.blood                    22 módulos, ~11.400 líneas
scripts/sync_build.sh          copia src/ al directorio de build en WSL y compila
compare/                       suite diferencial Rust vs Blood + resultados
tests/                         suite funcional + e2e + resultados
```

| Módulo | Responsabilidad |
| --- | --- |
| `app.blood` | Router, pipeline HTTP, CORS/CSP, rate limit, fallback de dot-segments, extractor WS |
| `admin.blood` | API `/admin/v1` (proyectos, keys, migraciones, auditoría, MCP, settings) |
| `auth.blood` | signup/signin/refresh/signout, refresh rotativo y revocación de familia |
| `rest.blood` | REST auto-generado, filtros, orden, paginación, RPC |
| `storage.blood` | buckets, objetos, cuotas, URLs firmadas, descarga |
| `realtime.blood` | WebSocket, suscripciones, grants, `LISTEN/NOTIFY` |
| `mcp.blood` | JSON-RPC 2.0: tools/list, tools/call |
| `provision.blood` | crea bases y roles PostgreSQL por proyecto |
| `meta.blood` | metadatos en SQLite embebido, auditoría, migraciones internas |
| `db.blood` / `sql.blood` | acceso PostgreSQL y armado de consultas parametrizadas |
| `crypto.blood` | Argon2id, JWT HS256, HMAC para URLs firmadas |
| `config.blood` | variables de entorno y archivo TOML |
| `jsonx.blood` | helpers JSON y parser con mensajes de error estilo `serde_json` |
| `metrics.blood` / `state.blood` / `models.blood` / `project.blood` / `error.blood` / `util.blood` / `main.blood` / `ui.blood` | métricas, estado, modelos, errores, utilidades, CLI y panel web embebido |

## Compilar y correr

Requisitos: WSL (archlinux) con `blood` 0.0.19, PostgreSQL escuchando en
`127.0.0.1:5432` y un directorio de build (por defecto `/root/port/bloodbase`, con los
deps ya resueltos en `.blood/`).

```bash
# sincroniza src/ del repo al directorio de build y corre blood check + blood build
BLOOD_BUILD_DIR=/root/port/bloodbase bash scripts/sync_build.sh

cd /root/port/bloodbase
PG_ADMIN_URL=postgres://postgres:postgres@localhost:5432/postgres \
RUSTBASE_ADMIN_TOKEN=<token> \
RUSTBASE_DATA_DIR=/root/port/bloodbase/data \
RUSTBASE_BIND=0.0.0.0:8080 \
./bloodbase serve
```

Variables de entorno soportadas (mismas que RustBase): `RUSTBASE_BIND`,
`RUSTBASE_DATA_DIR`, `RUSTBASE_ADMIN_TOKEN`, `RUSTBASE_PUBLIC_URL`, `RUSTBASE_CONFIG`,
`RUSTBASE_CORS_ORIGINS`, `RUSTBASE_TRUST_PROXY`, `RUSTBASE_MAX_BODY_BYTES`,
`RUSTBASE_MAX_PROJECTS`, `RUSTBASE_MAX_ROWS`, `RUSTBASE_STORAGE_ENCRYPT`,
`RUSTBASE_STORAGE_MAX_CONCURRENT`, `RUSTBASE_AUTH_LOCKOUT_FAILURES`,
`RUSTBASE_AUTH_LOCKOUT_SECS`, `RUSTBASE_REQUEST_TIMEOUT_SECS`, `RUSTBASE_MCP_TOKEN`,
`RUSTBASE_MCP_PROJECTS`, `RUSTBASE_MCP_SCOPES`, `RUSTBASE_MCP_ALLOW_WRITE`,
`RUSTBASE_MASTER_KEY`, `RUSTBASE_LOG_JSON`, `RUSTBASE_ALLOW_LOCAL_DSN`,
`RUSTBASE_META_PATH`, `RUSTBASE_META_URL`, `PG_ADMIN_URL`.

## Quirks replicados (bug-for-bug)

La paridad se verificó contra el binario Rust real, incluyendo sus comportamientos
cuestionables:

- REST `PATCH`/`DELETE` sobre tabla inexistente → 404
  `{"error":{"code":"not_found","message":"table not found"}}` (el original arma el alias
  `_rb` sin `FROM`).
- RPC desconocido → 400 `{"error":{"code":"bad_request","message":"invalid SQL syntax"}}`.
- REST anónimo sin permiso → 403 `permission denied`.
- 405 con `Allow` compacto (sin espacios, orden de registro; `/mcp` = `POST,GET,HEAD`) y
  sin `Content-Type`.
- Rechazos del extractor WS con los textos exactos de axum:
  `Request method must be \`GET\`` (405), `Connection header did not include 'upgrade'`,
  `\`Upgrade\` header did not include 'websocket'`, `\`Sec-WebSocket-Key\` header missing`,
  `\`Sec-WebSocket-Version\` header did not include '13'` (400, `text/plain; charset=utf-8`).
- Cuerpo JSON inválido → 400 `text/plain; charset=utf-8` con
  `Failed to parse the request body as JSON: <mensaje serde_json> at line L column C`
  (se emula el parser de serde: `key must be a string`, `trailing comma`, `EOF while
  parsing …`, `expected value`, paths `a.b` / `a[0].b` / `a.?`, etc.).
- Falta de `Content-Type: application/json` (o `*+json`) → 415
  `Expected request with \`Content-Type: application/json\``.
- Dot-segments que el router de Blood rechaza (`..`, `%2e%2e`, `%5c..`, `a/./b`) se
  re-emparejan a mano igual que hace axum/matchit.
- Auditoría de IP: `"unknown"` o `null` según el origen de la petición y `trust_proxy`.
- Rate limit por IP+grupo con token bucket en memoria (admin 300/min, mcp 120/min, auth
  20/min, storage 60/min, realtime 20/min, rest/default 600/min; email 5/min) y lockout
  10 fallos / 900 s.

## Diferencias conocidas (runtime Blood, contrato idéntico)

- **Offload acotado**: las rutas con I/O o base de datos corren en un pool de hasta 8
  workers HTTP (\`BodyPlan.Worker\`); \`/healthz\`, \`/readyz\`, \`/metrics\`, la UI y el
  listado de proyectos se atienden inline en el reactor. Un upload grande ya no bloquea
  las demás conexiones; la concurrencia efectiva la fija el pool de workers (~33 MB RSS
  tras carga, ~12,5 MB en reposo).
- **Sin peer IP real**: el runtime no expone la IP del cliente al handler; la auditoría cae
  a `"unknown"`/`null`.
- **Sin timeout de petición real**: `RUSTBASE_REQUEST_TIMEOUT_SECS` se valida pero no hay
  mecanismo para abortar una conexión en curso.
- `X-Request-Id` y `Date` los genera el runtime; la comparación los normaliza/ignora.
- El mensaje de error de JSON inválido emula a `serde_json` en sintaxis (no valida UTF-8
  de escapes de forma idéntica en casos exóticos).

## Rendimiento vs Rust (resumen)

Medido en la misma máquina; Rust release con LTO, Blood 0.0.19. Detalle en
[`compare/bench/BENCHMARK.md`](compare/bench/BENCHMARK.md).

| Métrica | Rust | Blood | Mejor |
| --- | ---: | ---: | --- |
| Líneas de código | 8.742 (20 archivos) | 12.247 (23 archivos) | Rust (−28,6 % líneas) |
| Dependencias | 323 crates | 10 paquetes | Blood (32× menos) |
| Build limpio | 101 s debug / 646 s release | 28 s | Blood (3,6× / 23×) |
| Rebuild incremental | 2,5–6,5 s debug / 73–216 s release | 0,25 s | Blood (~10× / ~300–880×) |
| Binario | 13,2 MB release | 9,7 MB | Blood (26 % menos) |
| Arranque (frío / caliente) | 217 ms / 217 ms | 19,8 ms / 6,1 ms | Blood (11× / 36×) |
| Memoria en reposo | 12,5 MB | 12,5 MB | ≈ empate |
| Memoria tras benchmark | 17,6 MB (pico 20,7) | 32,9 MB | Rust (1,87× menos) |
| REST SELECT 200 filas | 2,4 ms | 1,8 ms | Blood (1,32×) |
| REST INSERT | 2,7 ms | 2,2 ms | Blood (1,22×) |
| REST SELECT con filtro | 2,3 ms | 1,6 ms | Blood (1,43×) |
| MCP run_sql | 1,0 ms | 1,5 ms | Rust (1,50×) |
| REST paralelo (8 hilos) | 1.397 req/s | 2.660 req/s | Blood (1,90×) |
| 8 consultas lentas en paralelo | 0,38 s | 0,31 s | Blood (1,23×) |
| Storage upload / download 1 MB | 23,9 / 16,6 ms | 11,6 / 5,1 ms | Blood (2,06× / 3,25×) |

Optimizaciones aplicadas en Blood: pool de PostgreSQL persistente por proyecto, pool de
workers HTTP con rutas livianas inline, SQLite de metadatos abierto una sola vez (\`MetaDb\`),
contexto de transacción en un único pipeline (\`run_batch\`), salto de la consulta a
\`pg_catalog\` en REST SELECT sin filtros, cachés en \`AppState\` (proyectos, API keys con
debounce de \`last_used_at\`, tipos de columna), passthrough del JSON de PostgreSQL en REST
y \`stmt_id\` estable para el cache de prepared statements.

Ver [\`compare/README.md\`](compare/README.md) para la metodología completa.
