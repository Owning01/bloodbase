import subprocess, time, socket, http.client, json, statistics, os, tempfile

def pct(s, p): return sorted(s)[min(len(s)-1, int(p*(len(s)-1)))]

def ping(port, n=200, path='/'):
    lat = []
    for _ in range(n):
        t0 = time.perf_counter()
        c = http.client.HTTPConnection('127.0.0.1', port, timeout=5)
        c.request('GET', path)
        r = c.getresponse(); r.read(); c.close()
        lat.append((time.perf_counter()-t0)*1000.0)
    return {'n': n, 'p50_ms': round(pct(lat,0.5),3), 'p95_ms': round(pct(lat,0.95),3), 'mean_ms': round(statistics.fmean(lat),3)}

def wait_port(port):
    for _ in range(100):
        try:
            s = socket.create_connection(('127.0.0.1', port), timeout=0.3); s.close(); return True
        except Exception:
            time.sleep(0.05)
    return False

tmp = tempfile.mkdtemp(prefix='base_')
with open(os.path.join(tmp, 'index.html'), 'w') as f: f.write('ok')

wsl = subprocess.Popen(['wsl.exe','-d','archlinux','--','bash','-c','cd /tmp && python3 -m http.server 18080 --bind 127.0.0.1'], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
win = subprocess.Popen(['python','-m','http.server','18081','--bind','127.0.0.1','--directory',tmp], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
try:
    out = {}
    if wait_port(18080): out['win_client_to_wsl_httpserver'] = ping(18080)
    if wait_port(18081): out['win_client_to_win_httpserver'] = ping(18081)
    print(json.dumps(out, indent=1))
finally:
    win.kill()
    wsl.kill()
    subprocess.run(['wsl.exe','-d','archlinux','--','bash','-c','pkill -f "http.server 18080" || true'], capture_output=True)
