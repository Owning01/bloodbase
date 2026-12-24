# Rendimiento y desarrollo: RustBase (Rust) vs BloodBase (Blood)

Medición empírica en la misma máquina (Windows 11 + WSL2 archlinux, Intel i5-13400F,
16 hilos, PostgreSQL 18 local). Cliente de benchmark: Python 3.11 en Windows, contra
`127.0.0.1:8080` (Blood, en WSL, port forwarding) y `127.0.0.1:8081` (Rust release).
La sobrecarga del límite WSL medida con `http.server` de referencia es ≤ 0,7 ms p50
(ver `baseline.json`), despreciable frente a las diferencias de API.

- Rust: `cargo build --release` (lto=thin, codegen-units=1, strip), rustc 1.100.
- Blood: blood 0.0.19, `blood build`.
- Ambos con `data/` limpio y base de prueba nueva; 5 requests de warmup por fase.
- Datos crudos: `build.json`, `startup.json`, `bench_result.json`, `baseline.json`.
- Scripts: `bench_both.py`, `startup_blood.py`, `startup_rust.py`, `baseline.py`.

## 1. Código, build y binario

| Métrica | Rust | Blood | Blood vs Rust |
| --- | ---: | ---: | --- |
| Líneas de código (src) | 8.742 (20 archivos) | 11.435 (22 archivos) | **+30,8 %** (peor) |
| Dependencias | 323 crates | 10 paquetes | **32× menos** (mejor) |
| Build limpio (sin caché deps) | 101 s debug / 645,6 s release | 28,0 s | **3,6× más rápido** (vs debug) / **23×** (vs release) |
| Rebuild incremental (cambio real, 1 archivo) | 2,5–6,5 s debug / 72,8–215,7 s release | 0,25 s (mediana) | **≈10× más rápido** (vs debug) / **≈300–880×** (vs release) |
| Binario | 13,2 MB release (22,3 MB debug) | 9,5 MB | **28 % más chico** (57 % vs debug) |

## 2. Arranque y memoria

| Métrica | Rust | Blood | Blood vs Rust |
| --- | ---: | ---: | --- |
| Arranque con `data/` nuevo (mediana de 3) | 217,2 ms | 27,8 ms | **7,8× más rápido** |
| Arranque en caliente (mediana de 3) | 217,4 ms | 9,2 ms | **23,6× más rápido** |
| RSS en reposo | 12,45 MB | 11,35 MB | **9 % menos** |
| RSS tras benchmark (pico) | 17,6 MB (20,7 MB) | 16,0 MB (16,0 MB) | **7 % menos** (23 % menos pico) |

(Memoria: `WorkingSet64` en Windows vs `VmRSS` en Linux; métricas equivalentes pero no idénticas.)

## 3. Latencia secuencial (conexión keep-alive, ms)

| Endpoint | Rust p50 / p95 / media | Blood p50 / p95 / media | Blood vs Rust (media) |
| --- | --- | --- | --- |
| `GET /healthz` | 0,119 / 0,195 / 0,133 | 0,187 / 0,291 / 0,208 | 1,56× más lento |
| `GET /admin/v1/projects` | 0,233 / 0,325 / 0,238 | 1,068 / 1,511 / 1,119 | **4,7× más lento** |
| REST `SELECT` 200 filas | 2,362 / 2,776 / 2,368 | 13,028 / 16,455 / 13,456 | **5,7× más lento** |
| REST `INSERT` 1 fila | 2,659 / 3,265 / 2,658 | 13,160 / 16,010 / 13,373 | **5,0× más lento** |
| REST `SELECT` con filtro | 2,211 / 2,663 / 2,254 | 12,838 / 14,926 / 12,985 | **5,8× más lento** |
| MCP `run_sql` (`SELECT 1`) | 0,999 / 1,170 / 1,010 | 8,249 / 9,010 / 8,201 | **8,1× más lento** |
| Storage upload 1 MB | — / — / 23,9 | — / — / 29,4 | 1,23× más lento |
| Storage download 1 MB | — / — / 16,6 | — / — / 14,2 | **1,17× más rápido** (≈ empate) |

## 4. Concurrencia (la diferencia estructural)

| Prueba | Rust | Blood | Blood vs Rust |
| --- | --- | --- | --- |
| 8 hilos × 20 REST `SELECT` (160 req) | 0,115 s → **1.397 req/s** | 2,25 s → **71 req/s** | **19,6× menos throughput** |
| Latencia por request en esa prueba (media) | 4,4 ms | 100,5 ms | 22,7× peor |
| 8 × MCP `pg_sleep(0.3)` en paralelo | 0,379 s (p50 315 ms) | 2,48 s (p50 1.241 ms) | **6,5× más lento** |
| 1 × MCP `pg_sleep(0.3)` | 303 ms | 310 ms | ≈ igual |

## 5. Resumen: dónde gana cada uno

**Gana Blood (mejor)**
- Compilación: 3,6× más rápido limpio que Rust debug y 23× que Rust release; rebuild
  incremental 0,25 s vs 2,5–6,5 s (debug) y 73–216 s (release).
- Dependencias: 10 paquetes vs 323 crates.
- Binario: 28 % más chico que el release de Rust (57 % vs debug).
- Arranque: 7,8× más rápido en frío y 23,6× en caliente.
- Memoria: ~9 % menos en reposo y ~7 % menos tras carga (23 % menos pico).
- `GET /healthz` (1,5×) y descarga de storage (~empate / 1,2×) son lo más cercano.

**Gana Rust (mejor), por amplio margen**
- Latencia de API con base de datos: 4,7×–8,1× más rápido (REST, admin, MCP).
- Concurrencia/throughput: 19,6× más throughput en REST paralelo; atiende 8 consultas
  lentas a la vez (0,38 s) mientras Blood las serializa (2,48 s, 6,5× más lento).
- Causas principales en Blood:
  1. Servidor HTTP **single-thread** del runtime 0.0.19: atiende una petición a la vez.
  2. **Conexión nueva a PostgreSQL por request** (pool abierto/cerrado por petición) en
     lugar del pool persistente de sqlx en Rust: ~10 ms por request REST frente a ~2 ms.
- La paridad funcional es total (327 pasos diferenciales sin diferencias, 383 tests
  funcionales y 37/37 e2e), así que estas diferencias son de rendimiento, no de contrato.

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
reiniciar ambos servidores.
