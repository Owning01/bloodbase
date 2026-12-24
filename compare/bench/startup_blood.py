import subprocess, time, socket, os, shutil, statistics, json

ENV = os.environ.copy()
ENV.update({
    'PG_ADMIN_URL': 'postgres://postgres:postgres@localhost:5432/postgres',
    'RUSTBASE_ADMIN_TOKEN': 'e2e-admin-token-0123456789abcdef0123456789',
    'RUSTBASE_DATA_DIR': '/root/port/bloodbase/data',
    'RUSTBASE_BIND': '0.0.0.0:8080',
})

def health_ok(port=8080):
    try:
        s = socket.create_connection(('127.0.0.1', port), timeout=0.2)
        s.sendall(b'GET /healthz HTTP/1.1\r\nHost: x\r\nConnection: close\r\n\r\n')
        d = s.recv(200)
        s.close()
        return b' 200 ' in d.split(b'\r\n', 1)[0]
    except Exception:
        return False

def rss_mb():
    try:
        out = subprocess.run(['bash', '-c', 'pid=$(pgrep -x bloodbase | head -1); grep VmRSS /proc/$pid/status'], capture_output=True, text=True).stdout
        return round(int(out.split()[1]) / 1024.0, 1)
    except Exception:
        return None

def run_once(fresh):
    subprocess.run(['pkill', '-x', 'bloodbase'], capture_output=True)
    time.sleep(0.4)
    if fresh and os.path.exists('/root/port/bloodbase/data'):
        shutil.rmtree('/root/port/bloodbase/data')
    t0 = time.perf_counter()
    p = subprocess.Popen(['./bloodbase', 'serve'], cwd='/root/port/bloodbase', env=ENV, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    while True:
        if health_ok():
            break
        if time.perf_counter() - t0 > 15:
            raise RuntimeError('startup timeout')
        time.sleep(0.002)
    dt = (time.perf_counter() - t0) * 1000.0
    return p, dt

fresh = []; warm = []; idle = []
for i in range(3):
    p, dt = run_once(True)
    fresh.append(round(dt, 1))
    if i == 0:
        time.sleep(0.6); idle.append(rss_mb())
for i in range(3):
    p, dt = run_once(False)
    warm.append(round(dt, 1))
    if i == 0:
        time.sleep(0.6); idle.append(rss_mb())
subprocess.run(['pkill', '-x', 'bloodbase'], capture_output=True)
print(json.dumps({'startup_fresh_ms': fresh, 'startup_warm_ms': warm, 'idle_rss_mb': idle}))
