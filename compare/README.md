# Comparación RustBase (Rust) vs BloodBase (Blood)

Suite diferencial que corre **la misma secuencia de peticiones** contra los dos servidores
y compara status, JSON normalizado y headers seleccionados.

Resultados de rendimiento y build (Rust vs Blood): [`bench/BENCHMARK.md`](bench/BENCHMARK.md).

## Cómo correr

Requisitos:

1. Blood compilado y `.state` de build en WSL (`BLOOD_BUILD_DIR`, por defecto
   `/root/port/bloodbase`).
2. Binario de referencia Rust: `G:\Proyectos\00-backend\target\debug\rustbase.exe`
   (`cargo build` en ese repo). Se puede pasar otra ruta con `-RustExe`.
3. PostgreSQL accesible desde Windows por `127.0.0.1:5432` (usuario `postgres`,
   contraseña `postgres`), y desde WSL por `localhost:5432`.

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File compare\run_cmp.ps1 -Phase s1   # fresh
powershell -NoProfile -ExecutionPolicy Bypass -File compare\run_cmp.ps1 -Phase s2a  # keep
powershell -NoProfile -ExecutionPolicy Bypass -File compare\run_cmp.ps1 -Phase s2b  # keep
powershell -NoProfile -ExecutionPolicy Bypass -File compare\run_cmp.ps1 -Phase s3   # keep
```

- `s1` reinicia ambos servidores con estado limpio (data dir y bases `rb_compare%`,
  `rb_mcp%`, `rb_nort%`, `rb_temp%`).
- `s2a`, `s2b` y `s3` conservan los datos (proyecto/keys) y solo reinician procesos.
- Rust corre en `127.0.0.1:8081` y Blood en `127.0.0.1:8080`.
- Cada fase imprime `PHASE <fase> steps N diffs M` y guarda
  `cmp_result_<fase>.json` con las observaciones normalizadas de ambos servidores.

## Fases

| Fase | Qué cubre | Pasos | Difs |
| --- | --- | --- | --- |
| `s1` | health/ready/metrics, auth admin, proyectos, keys, migraciones, settings, auditoría | 85 | 0 |
| `s2a` | signup/signin/refresh/me/signout, errores de auth, rate limit | 20 | 0 |
| `s2b` | REST (CRUD, filtros, orden, paginación, errores, ownership), RPC, storage (upload, download, sign, traversal, cuotas), signout, auditoría | 129 | 0 |
| `s3` | MCP (tools/list, tools/call, scopes, errores, JSON inválido), WebSocket (handshake, auth, subscribe, broadcast, errores), realtime deshabilitado | 93 | 0 |
| **Total** | | **327** | **0** |

## Normalización

En `cmp_core.py`:

- Placeholders para UUID, timestamps ISO, JWT, API keys (`rb_…`), key ids, slugs, pid,
  project id, base URL, `duration_ms`, cabeceras y valores propios de cada servidor
  (nombre del proyecto, id de suscripción, IP de auditoría).
- Secciones `headers`: solo se comparan los headers listados en `HDRS` (o los pedidos por
  paso); `date` y `x-request-id` no se comparan.
- Los JSON de resultado guardan la observación ya normalizada, útil para diffear.

## Divergencias encontradas y resueltas

- `mcp`: una tool desconocida se validaba después de resolver el proyecto; ahora se
  responde `unknown tool: <name>` como el original.
- `realtime`: el error de suscripción a tabla inexistente ahora devuelve el mensaje de
  PostgreSQL (`error returned from database: relation "public.nope" does not exist`).
- JSON inválido: se emulan los mensajes `serde_json` y el `text/plain; charset=utf-8`
  (ver `README.md` raíz).
- 415 por falta de `Content-Type: application/json`.
- Rechazos WS de axum (textos y status), 405 con `Allow` compacto, dot-segments.

## Limitaciones de la comparación

- El limitador de auth es un token bucket de 20/min por IP en memoria: la fase `s2a` está
  calibrada para no agotarlo; si se repite una fase sin reiniciar el servidor puede dar 429.
- No se comparan cuerpos de respuestas binarias de storage más allá de hash/longitud
  cuando aplica, ni headers volátiles (`date`, `x-request-id`).
- El servidor Blood atiende las rutas con I/O en un pool de workers (hasta 8); las pruebas de concurrencia ya son comparables (ver `bench/BENCHMARK.md`).
- La emulación de errores `serde_json` cubre sintaxis; diferencias de validación UTF-8
  exótica pueden aparecer en entradas malformadas raras.
