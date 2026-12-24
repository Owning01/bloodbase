import http.client, json, time, os, sys, subprocess, threading, statistics

ADMIN = 'e2e-admin-token-0123456789abcdef0123456789'
OUT = r'E:\Temp\opencode\bench_result.json'

class Client:
    def __init__(self, host, port):
        self.host = host; self.port = port; self.conn = None
    def _mk(self):
        return http.client.HTTPConnection(self.host, self.port, timeout=60)
    def req(self, method, path, body=None, headers=None, token=None):
        h = dict(headers or {})
        if token: h['Authorization'] = 'Bearer ' + token
        data = None
        if body is not None:
            if isinstance(body, (dict, list)):
                data = json.dumps(body).encode(); h.setdefault('Content-Type', 'application/json')
            elif isinstance(body, str):
                data = body.encode(); h.setdefault('Content-Type', 'application/json')
            else:
                data = body
        for attempt in range(3):
            try:
                if self.conn is None: self.conn = self._mk()
                self.conn.request(method, path, body=data, headers=h)
                r = self.conn.getresponse(); raw = r.read()
                return r.status, r.getheaders(), raw
            except Exception:
                try:
                    if self.conn: self.conn.close()
                except Exception: pass
                self.conn = None
                if attempt == 2: raise
    def close(self):
        try:
            if self.conn: self.conn.close()
        except Exception: pass
        self.conn = None

def stats(lat):
    s = sorted(lat)
    n = len(s)
    return {
        'n': n,
        'mean_ms': round(statistics.fmean(s), 3),
        'p50_ms': round(s[int(0.50*(n-1))], 3),
        'p95_ms': round(s[min(n-1, int(0.95*(n-1))+1)], 3),
        'p99_ms': round(s[min(n-1, int(0.99*(n-1))+1)], 3),
        'min_ms': round(s[0], 3),
        'max_ms': round(s[-1], 3),
        'rps': round(1000.0 / statistics.fmean(s), 1) if statistics.fmean(s) > 0 else 0,
    }

def timed(c, method, path, body=None, headers=None, token=None, expect=(200, 201)):
    t0 = time.perf_counter()
    st, h, raw = c.req(method, path, body=body, headers=headers, token=token)
    dt = (time.perf_counter() - t0) * 1000.0
    if st not in expect:
        raise RuntimeError('%s %s -> %s %s' % (method, path, st, raw[:300]))
    return dt, st, raw

def phase_latency(c, label, method, path, n, body=None, headers=None, token=None, expect=(200, 201), warm=5):
    for _ in range(warm):
        timed(c, method, path, body=body, headers=headers, token=token, expect=expect)
    lat = []
    for _ in range(n):
        dt, _, _ = timed(c, method, path, body=body, headers=headers, token=token, expect=expect)
        lat.append(dt)
    return stats(lat)

def concurrent(c_host, c_port, n_threads, n_each, method, path, body=None, headers=None, token=None, expect=(200,201)):
    barrier = threading.Barrier(n_threads)
    results = [None] * n_threads
    def worker(i):
        c = Client(c_host, c_port)
        lat = []
        try:
            barrier.wait()
            for _ in range(n_each):
                dt, _, _ = timed(c, method, path, body=body, headers=headers, token=token, expect=expect)
                lat.append(dt)
        except Exception as e:
            results[i] = ('err', str(e))
        else:
            results[i] = ('ok', lat)
        finally:
            c.close()
    threads = [threading.Thread(target=worker, args=(i,)) for i in range(n_threads)]
    t0 = time.perf_counter()
    for t in threads: t.start()
    for t in threads: t.join()
    wall = time.perf_counter() - t0
    all_lat = []
    for r in results:
        if r[0] != 'ok': raise RuntimeError('thread failed: ' + r[1])
        all_lat += r[1]
    st = stats(all_lat)
    st['wall_s'] = round(wall, 3)
    st['total'] = n_threads * n_each
    st['throughput_rps'] = round((n_threads * n_each) / wall, 1)
    return st

def proc_rss(label):
    if label == 'rust':
        cmd = ['powershell.exe', '-NoProfile', '-Command', "$p=Get-Process rustbase -ErrorAction SilentlyContinue | Select-Object -First 1; if($p){ '{0} {1}' -f $p.WorkingSet64,$p.PeakWorkingSet64 }"]
        o = subprocess.run(cmd, capture_output=True, text=True, timeout=30).stdout.strip()
        if not o: return {}
        a, b = o.split()
        return {'rss_mb': round(int(a)/1048576.0, 1), 'peak_rss_mb': round(int(b)/1048576.0, 1)}
    else:
        cmd = ['wsl.exe', '-d', 'archlinux', '--', 'bash', '-c', 'pid=$(pgrep -x bloodbase | head -1); grep -E "VmRSS|VmHWM" /proc/$pid/status']
        o = subprocess.run(cmd, capture_output=True, text=True, timeout=30).stdout
        res = {}
        for ln in o.splitlines():
            parts = ln.split()
            if len(parts) >= 2:
                if parts[0] == 'VmRSS:': res['rss_mb'] = round(int(parts[1])/1024.0, 1)
                if parts[0] == 'VmHWM:': res['peak_rss_mb'] = round(int(parts[1])/1024.0, 1)
        return res

def setup(c, name):
    st, h, raw = c.req('GET', '/healthz')
    if st != 200: raise RuntimeError('healthz %s' % st)
    st, h, raw = c.req('POST', '/admin/v1/projects', body={'name': name}, token=ADMIN)
    if st not in (200, 201): raise RuntimeError('create project %s %s' % (st, raw[:300]))
    p = json.loads(raw); pid = p['id']; slug = p['slug']
    sql = 'CREATE TABLE bench_items (id bigserial primary key, name text not null, n integer not null);'
    st, h, raw = c.req('POST', '/admin/v1/projects/%s/migrations' % pid, body={'name': 'bench', 'sql': sql}, token=ADMIN)
    if st not in (200, 201): raise RuntimeError('migration %s %s' % (st, raw[:300]))
    st, h, raw = c.req('POST', '/admin/v1/projects/%s/keys' % pid, body={'name': 'svc', 'role': 'service'}, token=ADMIN)
    if st not in (200, 201): raise RuntimeError('key %s %s' % (st, raw[:300]))
    key = json.loads(raw)['key']
    base = '/p/' + slug
    hdr = {'apikey': key}
    rows = [{'name': 'row%d' % i, 'n': i} for i in range(200)]
    st, h, raw = c.req('POST', base + '/rest/v1/bench_items', body=rows, headers=hdr)
    if st not in (200, 201): raise RuntimeError('seed %s %s' % (st, raw[:300]))
    st, h, raw = c.req('POST', base + '/storage/v1/bucket', body={'name': 'benchbucket', 'public': False}, headers=hdr)
    if st not in (200, 201): raise RuntimeError('bucket %s %s' % (st, raw[:300]))
    return pid, slug, key, base, hdr

def run_server(label, host, port):
    c = Client(host, port)
    pid, slug, key, base, hdr = setup(c, 'Bench ' + label.capitalize() if False else ('Bench Blood' if label == 'blood' else 'Bench Rust'))
    R = {'label': label}

    def body_mcp(sql):
        return {'jsonrpc': '2.0', 'id': 1, 'method': 'tools/call', 'params': {'name': 'run_sql', 'arguments': {'project': slug, 'sql': sql}}}

    R['healthz'] = phase_latency(c, 'healthz', 'GET', '/healthz', 300)
    R['admin_list_projects'] = phase_latency(c, 'admin', 'GET', '/admin/v1/projects', 200, token=ADMIN)
    R['rest_select_200'] = phase_latency(c, 'rest_select', 'GET', base + '/rest/v1/bench_items?select=id,name,n&order=id.asc&limit=200', 150, headers=hdr)
    R['rest_insert_1'] = phase_latency(c, 'rest_insert', 'POST', base + '/rest/v1/bench_items', 80, body={'name': 'ins', 'n': 7}, headers=hdr)
    R['rest_filter'] = phase_latency(c, 'rest_filter', 'GET', base + '/rest/v1/bench_items?n=gte.50&select=id,name,n&limit=100', 80, headers=hdr)
    R['mcp_run_sql'] = phase_latency(c, 'mcp_run_sql', 'POST', '/mcp', 50, body=body_mcp('SELECT 1 AS x'), token=ADMIN)
    R['rest_concurrent_8x20'] = concurrent(host, port, 8, 20, 'GET', base + '/rest/v1/bench_items?select=id,name,n&limit=50&order=id.desc', headers=hdr)
    slp = body_mcp('SELECT pg_sleep(0.3) IS NULL AS ok')
    lat_single = []
    for _ in range(2):
        dt, _, raw = timed(c, 'POST', '/mcp', body=slp, token=ADMIN)
        lat_single.append(dt)
        jj = json.loads(raw)
        if 'error' in jj:
            raise RuntimeError('sleep mcp unexpected: ' + raw[:300].decode('utf-8', 'replace'))
    R['mcp_sleep_0.3_single'] = {'mean_ms': round(statistics.fmean(lat_single), 1)}
    R['mcp_sleep_0.3_concurrent_8'] = concurrent(host, port, 8, 1, 'POST', '/mcp', body=slp, token=ADMIN)
    blob = os.urandom(1024 * 1024)
    up_hdr = dict(hdr); up_hdr['Content-Type'] = 'application/octet-stream'
    up_lat = []
    for _ in range(3):
        dt, _, _ = timed(c, 'POST', base + '/storage/v1/object/benchbucket/blob.bin', body=blob, headers=up_hdr)
        up_lat.append(dt)
    R['storage_upload_1mb'] = {'mean_ms': round(statistics.fmean(up_lat), 1), 'n': len(up_lat)}
    time.sleep(0.2)
    dn_lat = []
    for _ in range(5):
        t0 = time.perf_counter()
        st, h, raw = c.req('GET', base + '/storage/v1/object/benchbucket/blob.bin', headers=hdr)
        dt = (time.perf_counter() - t0) * 1000.0
        if st != 200 or len(raw) != len(blob): raise RuntimeError('download %s len=%s' % (st, len(raw)))
        dn_lat.append(dt)
    R['storage_download_1mb'] = {'mean_ms': round(statistics.fmean(dn_lat), 1), 'n': len(dn_lat)}
    c.close()
    return R

if __name__ == '__main__':
    which = sys.argv[1] if len(sys.argv) > 1 else 'both'
    out = {}
    if os.path.exists(OUT):
        try: out = json.load(open(OUT))
        except Exception: out = {}
    for label, port in (('blood', 8080), ('rust', 8081)):
        if which not in ('both', label): continue
        print('running', label, flush=True)
        out[label] = run_server(label, '127.0.0.1', port)
        out[label]['mem'] = proc_rss(label)
        print(json.dumps(out[label], indent=1), flush=True)
    json.dump(out, open(OUT, 'w'), indent=1)
    print('saved', OUT)
