#!/usr/bin/env python3
"""Differential test: RustBase (Rust reference) vs BloodBase (Blood port).

Runs the same request sequence against both servers and compares status codes,
normalized JSON bodies and selected headers/messages.
Usage: python3 compare_suite.py --phase1 | --phase2 | --phase3
"""
import http.client, json, urllib.parse, sys, time, uuid, os, re, socket, struct, base64, hashlib, subprocess

BLOOD = ('blood', '127.0.0.1', 8080)
RUST  = ('rust',  '127.0.0.1', 8081)
ADMIN = 'e2e-admin-token-0123456789abcdef0123456789'
WORK  = os.path.dirname(os.path.abspath(__file__))

UUID_RE = re.compile(r'[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}')
TS_RE = re.compile(r'\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d+)?(?:Z|[+-]\d{2}:\d{2})')
APIKEY_RE = re.compile(r'rb_[0-9a-f]{12}_[0-9a-f]{20,}')
HEX12_RE = re.compile(r'\b[0-9a-f]{12}\b')
KID_RE = re.compile(r'rb_[0-9a-f]{12}')
JWT_RE = re.compile(r'eyJ[A-Za-z0-9_\-]+\.[A-Za-z0-9_\-]+\.[A-Za-z0-9_\-]*')
BASE_RE = re.compile(r'https?://(?:0\.0\.0\.0|127\.0\.0\.1|localhost):808[01]')
TOKENQ_RE = re.compile(r'token=[A-Za-z0-9_\-\.=]+')
IPS = {'127.0.0.1', '::1', 'unknown'}
HDRS = ('content-type','content-range','allow','cache-control','retry-after','access-control-allow-origin',
        'access-control-allow-methods','access-control-allow-headers','access-control-max-age','vary',
        'x-content-type-options','x-frame-options','referrer-policy','permissions-policy',
        'cross-origin-opener-policy','cross-origin-resource-policy','content-security-policy',
        'content-disposition','access-control-expose-headers')

class Server:
    def __init__(self, label, host, port):
        self.label = label; self.host = host; self.port = port
        self.ctx = []; self.obs = []
    def reg(self, val, ph):
        if val is None: return
        v = str(val)
        if v.isdigit() or len(v) < 5: return
        if v and not any(v == a for a, _ in self.ctx):
            self.ctx.append((v, ph))
    def req(self, method, path, body=None, headers=None, token=None):
        h = dict(headers or {})
        if token is not None: h['Authorization'] = 'Bearer ' + token
        data = None
        if body is not None:
            if isinstance(body, (dict, list)):
                data = json.dumps(body).encode(); h.setdefault('Content-Type', 'application/json')
            elif isinstance(body, str):
                data = body.encode(); h.setdefault('Content-Type', 'application/json')
            else: data = body
        c = http.client.HTTPConnection(self.host, self.port, timeout=60)
        c.request(method, path, body=data, headers=h)
        r = c.getresponse(); raw = r.read()
        hd = {k.lower(): v for k, v in r.getheaders()}
        st = r.status; c.close()
        parsed = None
        if raw:
            try: parsed = json.loads(raw.decode('utf-8'))
            except Exception: parsed = None
        return st, hd, parsed, raw
    def raw(self, method, path, headers=None, token=None):
        # returns raw request (path may contain ../ or // which http.client keeps intact)
        return self.req(method, path, body=b'x', headers=headers, token=token)

def norm(svr, value, key=None):
    if isinstance(value, dict):
        out = {}
        for k, v in value.items():
            if k in ('duration_ms',) and isinstance(v, (int, float)):
                out[k] = '<MS>'
            elif k == 'ip' and v in IPS:
                out[k] = '<IP>'
            elif k == 'content' and isinstance(v, list):
                out[k] = [norm_content_item(svr, it) for it in v]
            else:
                out[k] = norm(svr, v, k)
        return out
    if isinstance(value, list):
        return [norm(svr, v, key) for v in value]
    if isinstance(value, str):
        s = value
        for val, ph in sorted(svr.ctx, key=lambda x: -len(x[0])):
            if val and val in s: s = s.replace(val, ph)
        s = APIKEY_RE.sub('<APIKEY>', s)
        s = KID_RE.sub('<KID>', s)
        s = UUID_RE.sub('<UUID>', s)
        s = HEX12_RE.sub('<HEX12>', s)
        s = TS_RE.sub('<TS>', s)
        s = JWT_RE.sub('<JWT>', s)
        s = BASE_RE.sub('<BASE>', s)
        s = TOKENQ_RE.sub('token=<TOKEN>', s)
        return s
    return value

def norm_content_item(svr, it):
    if isinstance(it, dict):
        out = {}
        for k, v in it.items():
            if k == 'text' and isinstance(v, str):
                try:
                    out[k] = norm(svr, json.loads(v))
                except Exception:
                    out[k] = norm(svr, v)
            else:
                out[k] = norm(svr, v, k)
        return out
    return norm(svr, it)

def rec(svr, step, res, hdrs=(), raw_sha=False, raw_text=False):
    st, h, parsed, rawb = res
    item = {'status': st}
    if raw_sha:
        item['sha'] = hashlib.sha256(rawb).hexdigest(); item['len'] = len(rawb)
    elif parsed is not None:
        item['json'] = norm(svr, parsed)
    elif rawb:
        item['raw'] = norm(svr, rawb[:400].decode('utf-8', 'replace'))
    if hdrs:
        item['headers'] = {k: norm(svr, h.get(k, '')) for k in hdrs}
    svr.obs.append({'step': step, **item})
    return st, h, parsed, rawb

def rec_txt(svr, step, res, hdrs=()):
    st, h, parsed, rawb = res
    item = {'status': st, 'text': norm(svr, rawb.decode('utf-8', 'replace')[:600])}
    if hdrs: item['headers'] = {k: norm(svr, h.get(k, '')) for k in hdrs}
    svr.obs.append({'step': step, **item})
    return st, h, parsed, rawb

def ws_connect(svr, path, headers=None):
    s = socket.create_connection((svr.host, svr.port), timeout=10)
    key = base64.b64encode(os.urandom(16)).decode()
    req = ('GET %s HTTP/1.1\r\nHost: %s:%d\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n'
           'Sec-WebSocket-Key: %s\r\nSec-WebSocket-Version: 13\r\n') % (path, svr.host, svr.port, key)
    for k, v in (headers or {}).items(): req += '%s: %s\r\n' % (k, v)
    req += '\r\n'
    s.sendall(req.encode())
    buf = b''
    while b'\r\n\r\n' not in buf:
        c = s.recv(4096)
        if not c: break
        buf += c
    if b'\r\n\r\n' not in buf:
        return None, 0, '', buf
    head, rest = buf.split(b'\r\n\r\n', 1)
    lines = head.decode('utf-8', 'replace').split('\r\n')
    status = int(lines[0].split(' ')[1])
    if status != 101:
        hdr = {}
        for ln in lines[1:]:
            if ':' in ln:
                k, v = ln.split(':', 1); hdr[k.strip().lower()] = v.strip()
        cl = int(hdr.get('content-length', '0') or 0)
        body = rest
        while len(body) < cl:
            c = s.recv(4096)
            if not c: break
            body += c
        s.close()
        return None, status, '\r\n'.join(lines[1:]), body[:cl]
    return s, 101, '', rest

def ws_send(sock, opcode, payload=b''):
    mask = os.urandom(4)
    hdr = bytes([0x80 | opcode])
    n = len(payload)
    if n < 126: hdr += bytes([0x80 | n])
    elif n < 65536: hdr += bytes([0x80 | 126]) + struct.pack('>H', n)
    else: hdr += bytes([0x80 | 127]) + struct.pack('>Q', n)
    sock.sendall(hdr + mask + bytes(b ^ mask[i % 4] for i, b in enumerate(payload)))

def ws_recv(sock, timeout=5.0):
    sock.settimeout(timeout)
    def readn(n):
        d = b''
        while len(d) < n:
            c = sock.recv(n - len(d))
            if not c: raise EOFError('closed')
            d += c
        return d
    try:
        h = readn(2)
    except socket.timeout:
        return 'timeout', b''
    except EOFError:
        return 'closed', b''
    opcode = h[0] & 0x0f; masked = h[1] & 0x80; n = h[1] & 0x7f
    if n == 126: n = struct.unpack('>H', readn(2))[0]
    elif n == 127: n = struct.unpack('>Q', readn(8))[0]
    if masked: mk = readn(4)
    data = readn(n)
    return opcode, data

def ws_msg(svr, step, sock, parse_json=True):
    op, data = ws_recv(sock)
    if parse_json and op == 1:
        try: val = json.loads(data.decode('utf-8'))
        except Exception: val = data.decode('utf-8', 'replace')
        svr.obs.append({'step': step, 'ws': norm(svr, val)})
    else:
        svr.obs.append({'step': step, 'ws_op': op if isinstance(op, int) else op, 'ws': norm(svr, data[:120].decode('utf-8', 'replace'))})
    return op, data

def ws_send_json(sock, obj):
    ws_send(sock, 1, json.dumps(obj).encode())

def rec_ws_err(svr, step, status, body):
    svr.obs.append({'step': step, 'status': status, 'raw': norm(svr, body.decode('utf-8', 'replace')[:400])})
