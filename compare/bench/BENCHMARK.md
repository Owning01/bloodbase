# Rendimiento y desarrollo: RustBase (Rust) vs BloodBase (Blood)

Medición empírica en la misma máquina (Windows 11 + WSL2 archlinux, Intel i5-13400F,
16 hilos, PostgreSQL 18 local). Cliente de benchmark: Python 3.11, contra
`127.0.0.1:8080` (Blood, en WSL) y `127.0.0.1:8081` (Rust release).
La sobrecarga del límite WSL medida con `http.server` de referencia es ≤ 0,7 ms p50
(ver `baseline.json`), despreciable frente a las diferencias de API.

- Rust: `cargo build --release` (lto=thin, codegen-units=1, strip), rustc 1.100.
  Los valores de Rust son el baseline medido con los mismos scripts en la misma máquina
  y se conservan en `bench_result.json["rust"]`.
- Blood: blood 0.0.19, `blood build`. Valores remedidos tras las optimizaciones de
  `bench_result.json["blood"]`.
- Ambos con `data/` limpio y base de prueba nueva; 5 requests de warmup por fase.
- Datos crudos: `build.json`, `startup.json`, `bench_result.json`, `baseline.json`.
- Scripts: `bench_both.py`, `startup_blood.py`, `startup_rust.py`, `baseline.py`.

## 1. Código, build y binario

| Métrica | Rust | Blood | Blood vs Rust |
| --- | ---: | ---: | --- |
| Líneas de código (src) | 8.742 (20 archivos) | 12.247 (23 archivos) | **+40,1 %** (peor) |
| Dependencias | 323 crates | 10 paquetes | **32× menos** (mejor) |
| Build limpio (sin caché deps) | 101 s debug / 645,6 s release | 28,0 s | **3,6× más rápido** (vs debug) / **23×** (vs release) |
| Rebuild incremental (cambio real, 1 archivo) | 2,5–6,5 s debug / 72,8–215,7 s release | 0,25 s (mediana) | **≈10× más rápido** (vs debug) / **≈300–880×** (vs release) |
| Binario | 13,2 MB release (22,3 MB debug) | 9,7 MB | **26 % más chico** (56 % vs debug) |

## 2. Arranque y memoria

| Métrica | Rust | Blood | Blood vs Rust |
| --- | ---: | ---: | --- |
| Arranque con `data/` nuevo (mediana de 3) | 217,2 ms | 19,8 ms | **11,0× más rápido** |
| Arranque en caliente (mediana de 3) | 217,4 ms | 6,1 ms | **35,6× más rápido** |
| RSS en reposo | 12,45 MB | 12,5 MB | ≈ empate (+0,4 %) |
| RSS tras benchmark (pico) | 17,6 MB (20,7 MB) | 32,9 MB (32,9 MB) | **1,87× más** (1,59× pico, por el pool de 8 workers) |

(Memoria: `WorkingSet64` en Windows vs `VmRSS` en Linux; métricas equivalentes pero no idénticas.)

## 3. Latencia secuencial (conexión keep-alive, ms)

| Endpoint | Rust p50 / p95 / media | Blood p50 / p95 / media | Blood vs Rust (media) |
| --- | --- | --- | --- |
| `GET /healthz` | 0,119 / 0,195 / 0,133 | 0,329 / 0,444 / 0,338 | 2,54× más lento (0,21 ms abs.) |
| `GET /admin/v1/projects` | 0,233 / 0,325 / 0,238 | 0,393 / 0,503 / 0,400 | 1,68× más lento (0,16 ms abs.) |
| REST `SELECT` 200 filas | 2,362 / 2,776 / 2,368 | 1,731 / 2,283 / 1,792 | **1,32× más rápido** (Blood) |
| REST `INSERT` 1 fila | 2,659 / 3,265 / 2,658 | 2,142 / 2,580 / 2,186 | **1,22× más rápido** (Blood) |
| REST `SELECT` con filtro | 2,211 / 2,663 / 2,254 | 1,524 / 1,876 / 1,576 | **1,43× más rápido** (Blood) |
| MCP `run_sql` (`SELECT 1`) | 0,999 / 1,170 / 1,010 | 1,489 / 1,847 / 1,519 | 1,50× más lento (0,51 ms abs.) |
| Storage upload 1 MB | — / — / 23,9 | — / — / 11,6 | **2,06× más rápido** (Blood) |
| Storage download 1 MB | — / — / 16,6 | — / — / 5,1 | **3,25× más rápido** (Blood) |

Antes de optimizar, Blood estaba 4,7×–8,1× más lento en latencia secuencial con base
de datos; ahora las tres rutas REST medidas son 1,22×–1,43× más rápidas que Rust y la
brecha restante es 1,50×–2,54× (0,16–0,51 ms absolutos) en las rutas sin PostgreSQL
(`/healthz`, `/admin/v1/projects`) y en el parseo JSON-RPC de MCP.

## 4. Concurrencia (resuelta con el pool de workers)

| Prueba | Rust | Blood | Blood vs Rust |
| --- | --- | --- | --- |
| 8 hilos × 20 REST `SELECT` (160 req) | 0,115 s → **1.397 req/s** | 0,060 s → **2.660 req/s** | **1,90× más throughput** (Blood) |
| Latencia por request en esa prueba (media / p95) | 4,43 / 14,43 ms | 2,82 / 4,10 ms | Blood mejor (p99 12,3 vs 29,6 ms) |
| 8 × MCP `pg_sleep(0.3)` en paralelo | 0,379 s (p50 314,6 ms) | 0,308 s (media 304,7 ms) | **1,23× más rápido** (Blood) |
| 1 × MCP `pg_sleep(0.3)` | 303 ms | 303 ms | ≈ igual |

Antes, Blood serializaba todo (71 req/s y 2,48 s para los 8 sleeps); ahora las consultas
corren en paralelo en workers y el reactor sigue atendiendo conexiones.

## 5. Optimizaciones aplicadas en Blood

1. **Pool de PostgreSQL persistente por proyecto** en `AppState` (modelo tomar/devolver):
   elimina abrir/cerrar conexiones por request (~10 ms). Si un error deja una transacción
   abierta (`in_use > 0`), el pool se cierra en vez de cachearse.
2. **Offload HTTP a workers**: las rutas con I/O o base de datos usan
   `BodyPlan.Worker` con un `http.WorkerPool` de hasta 8 workers. Las rutas livianas
   (`/healthz`, `/readyz`, `/metrics`, UI y listado de proyectos) corren inline en el
   reactor.
3. **SQLite de metadatos persistente** (`MetaDb`): una única conexión abierta al arrancar,
   serializada con un `Channel` de capacidad 1; se elimina el `Open` + `PRAGMA WAL` por
   operación y los errores `database busy` bajo concurrencia.
4. **Contexto de transacción en un solo round trip**: `tx_set_context` envía los 7
   `SET LOCAL` / `set_config` con `sql.Db.run_batch` (pipeline de PostgreSQL).
5. **REST SELECT sin filtros** omite la consulta a `pg_catalog` para tipos de columna
   (solo hace falta para filtros); si la tabla/schema no existe, el error se traduce al
   mismo 404 de siempre.
6. **Cachés en `AppState`** con invalidación en create/update/delete: contexto de
   proyecto por id y por slug, API keys por hash (con debounce de 60 s en
   `last_used_at`: primera escritura inmediata, luego como mucho una por minuto) y tipos
   de columna por `(proyecto, schema, tabla)` (invalidados al aplicar migraciones o
   escribir con SQL crudo).
7. **Passthrough JSON de PostgreSQL en REST**: `json_minify` compacta la respuesta sin
   parsearla a `std.json.Value` (salvo `vnd.pgrst.object`); `count(*)` y `total` viajan
   en la misma consulta; INSERT multi-fila concatena los arrays; un solo
   `sha256_hex(email)` en signin.
8. **Pipeline de transacción único**: los `SET LOCAL` + `set_config` se fusionan en
   `tx_context_ops` y se envían junto a la consulta principal en un solo `run_batch`; los
   statements usan un `stmt_id` estable (FNV-1a) que activa el cache de prepared
   statements del cliente PostgreSQL. Refresh tokens: `DELETE`+`INSERT` en un batch.
9. **Parseo JSON liviano**: el cuerpo JSON se valida con `std.json.Value.parse_bytes` y
   solo se llama al emulador de errores `serde_json` cuando falla; `/healthz`,
   `/admin/v1/auth health` y `/mcp info` sirven literales; `ReqInfo` se retira del mapa
   con `remove` una sola vez por request.

## 6. Resumen: dónde gana cada uno

**Gana Blood (mejor)**
- Compilación: 3,6× más rápido limpio que Rust debug y 23× que Rust release; rebuild
  incremental 0,25 s vs 2,5–6,5 s (debug) y 73–216 s (release).
- Dependencias: 10 paquetes vs 323 crates.
- Binario: 26 % más chico que el release de Rust (56 % vs debug).
- Arranque: 11× más rápido en frío y 35,6× en caliente.
- Rutas con PostgreSQL: REST `SELECT` 200 filas 1,32×, `INSERT` 1,22× y `SELECT` con
  filtro 1,43× más rápidos que Rust.
- Concurrencia: 1,90× más throughput en REST paralelo y 1,23× más rápido con 8 consultas
  lentas simultáneas.
- Storage: upload 1 MB 2,06× y descarga 3,25× más rápidos.
- `GET /healthz`, `/admin/v1/projects` y MCP `run_sql` quedan 1,50×–2,54× más lentos,
  con diferencias absolutas de 0,16–0,51 ms (overhead base del runtime: routing, locks
  internos, parseo JSON-RPC).

**Gana Rust (mejor)**
- Memoria tras benchmark: 17,6 MB (pico 20,7) vs 32,9 MB de Blood por el pool de 8
  workers; en reposo están empatados (~12,5 MB).
- Aún no hay peer IP real ni timeout de petición real en el runtime (contrato idéntico,
  ver README).
- La paridad funcional es total (327 pasos diferenciales sin diferencias, 383 tests
  funcionales y 37/37 e2e); las diferencias restantes son de overhead, no de contrato.

## Cómo reproducir

```powershell
# 1. compilar Blood y Rust release
wsl -d archlinux -- bash scripts/sync_build.sh
cd G:\Proyectos\00-backend ; cargo build --release

# 2. arrancar ambos con estado limpio (Blood en :8080, Rust release en :8081)
powershell -File G:\Proyectos\bloodbase\compare\restart_rust.ps1 -Fresh -RustExe G:\Proyectos\00-backend\target\release\rustbase.exe
wsl -d archlinux -- bash G:\Proyectos\bloodbase\compare\restart_cmp.sh fresh   # ruta WSL: /mnt/g/...

# 3. benchmarks
python compare\bench\bench_both.py
wsl -d archlinux -- python3 /mnt/g/Proyectos/bloodbase/compare/bench/startup_blood.py
python compare\bench\startup_rust.py
python compare\bench\baseline.py
```

Notas: los rate limits por IP+grupo (rest 600/min, admin 300/min, mcp 120/min) están
calibrados en el script para no dispararse; los buckets viven en memoria y se resetean al
reiniciar ambos servidores. El binario Rust no está versionado; si no está compilado,
`bench_both.py blood` mide solo Blood y conserva el baseline de Rust en el JSON.
