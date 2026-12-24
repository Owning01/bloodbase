import subprocess, time, socket, os, shutil, statistics, json, glob

EXE = r'G:\Proyectos\00-backend\target\release\rustbase.exe'
DATA = r'E:\Temp\opencode\bench_rustdata'

ENV = os.environ.copy()
ENV.update({
    'PG_ADMIN_URL': 'postgres://postgres:postgres@127.0.0.1:5432/postgres',
    'RUSTBASE_ADMIN_TOKEN': 'e2e-admin-token-0123456789abcdef0123456789',
    'RUSTBASE_DATA_DIR': DATA,
    'RUSTBASE_BIND': '127.0.0.1:8081',
    'RUSTBASE_PUBLIC_URL': 'http://127.0.0.1:8081',
})

def kill():
    subprocess.run(['powershell.exe', '-NoProfile', '-Command', 'Get-Process rustbase -ErrorAction SilentlyContinue | Stop-Process -Force'], capture_output=True)
    time.sleep(0.3)

def health_ok(port=8081):
    try:
        s = socket.create_connection(('127.0.0.1', port), timeout=0.2)
        s.sendall(b'GET /healthz HTTP/1.1\r\nHost: x\r\nConnection: close\r\n\r\n')
        d = s.recv(200)
        s.close()
        return b' 200 ' in d.split(b'\r\n', 1)[0]
    except Exception:
        return False

def rss_mb():
    o = subprocess.run(['powershell.exe', '-NoProfile', '-Command', "$p=Get-Process rustbase -ErrorAction SilentlyContinue | Select-Object -First 1; if($p){ $p.WorkingSet64 }"], capture_output=True, text=True).stdout.strip()
    return round(int(o)/1048576.0, 1) if o else None

def run_once(fresh):
    kill()
    if fresh and os.path.exists(DATA):
        shutil.rmtree(DATA)
    t0 = time.perf_counter()
    p = subprocess.Popen([EXE, 'serve'], env=ENV, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    while True:
        if health_ok():
            break
        if time.perf_counter() - t0 > 15:
            raise RuntimeError('startup timeout')
        time.sleep(0.002)
    dt = (time.perf_counter() - t0) * 1000.0
    return dt

fresh = []; warm = []; idle = []
for i in range(3):
    fresh.append(round(run_once(True), 1))
    if i == 0:
        time.sleep(0.6); idle.append(rss_mb())
for i in range(3):
    warm.append(round(run_once(False), 1))
    if i == 0:
        time.sleep(0.6); idle.append(rss_mb())
kill()
print(json.dumps({'startup_fresh_ms': fresh, 'startup_warm_ms': warm, 'idle_rss_mb': idle}))
