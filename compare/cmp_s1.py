from cmp_core import *

def run(svr):
    def R(step, method, path, body=None, headers=None, token=None, hdrs=(), sha=False):
        return rec(svr, step, svr.req(method, path, body=body, headers=headers, token=token), hdrs=hdrs, raw_sha=sha)
    def adm(step, method, suffix, body=None, token=ADMIN, hdrs=()):
        return rec(svr, step, svr.req(method, '/admin/v1' + suffix, body=body, token=token), hdrs=hdrs)
    # ---- public ----
    R('healthz', 'GET', '/healthz', hdrs=('content-type',))
    R('readyz', 'GET', '/readyz', hdrs=('content-type',))
    R('metrics no auth', 'GET', '/metrics')
    st, h, parsed, rawb = svr.req('GET', '/metrics', token=ADMIN)
    names = sorted(set(re.findall(r'^# (?:HELP|TYPE) (\S+)', rawb.decode('utf-8', 'replace'), re.M)))
    svr.obs.append({'step': 'metrics admin', 'status': st, 'content-type': h.get('content-type', ''), 'metric_names': names})
    R('mcp info', 'GET', '/mcp')
    R('404 route', 'GET', '/no-such-route')
    R('405 method', 'PUT', '/healthz', hdrs=('allow',))
    R('request id echo', 'GET', '/healthz', headers={'X-Request-Id': 'req-echo-123'}, hdrs=HDRS + ('x-request-id',))
    R('request id generated', 'GET', '/healthz', hdrs=('x-request-id',))
    R('ui index', 'GET', '/', hdrs=('content-type',), sha=True)
    R('ui app.js', 'GET', '/app.js', hdrs=('content-type',), sha=True)
    R('ui styles.css', 'GET', '/styles.css', hdrs=('content-type',), sha=True)
    R('cors preflight global denied', 'OPTIONS', '/admin/v1/health', headers={'Origin': 'https://evil.com', 'Access-Control-Request-Method': 'GET'}, hdrs=('access-control-allow-origin', 'access-control-allow-methods', 'access-control-allow-headers', 'access-control-max-age'))
    R('cors simple dangling origin', 'GET', '/healthz', headers={'Origin': 'https://evil.com'}, hdrs=('access-control-allow-origin', 'vary'))
    # ---- admin / project ----
    adm('admin missing token', 'GET', '/health', token=None)
    adm('admin invalid token', 'GET', '/health', token='bad-token')
    adm('admin health', 'GET', '/health')
    name = 'Compare Blood' if svr.label == 'blood' else 'Compare Rust'
    svr.pname = name
    svr.reg(name, '<NAME>')
    res = adm('create project', 'POST', '/projects', body={'name': name})
    p = res[2]; svr.pid = p['id']; svr.slug = p['slug']
    svr.reg(svr.pid, '<PID>'); svr.reg(svr.slug, '<SLUG>')
    # re-record create project with substitutions applied
    svr.obs.pop(); rec(svr, 'create project', res)
    adm('get project', 'GET', '/projects/' + svr.pid)
    adm('list projects', 'GET', '/projects')
    adm('get missing project', 'GET', '/projects/00000000-0000-4000-8000-000000000000')
    settings = {'cors_origins': ['https://app.example.com:443'], 'max_rows': 50, 'jwt_expiry_secs': 300, 'refresh_expiry_secs': 600,
                'storage_max_bytes': 1000000, 'storage_quota_bytes': 500000, 'storage_max_objects': 50,
                'realtime_enabled': True, 'signup_enabled': True, 'anon_role_enabled': False}
    adm('patch settings', 'PATCH', '/projects/' + svr.pid, body={'settings': settings})
    for bad, lbl in [({'cors_origins': 'x'}, 'settings reject cors not array'),
                     ({'cors_origins': ['https://a.com/path']}, 'settings reject cors path'),
                     ({'cors_origins': ['ftp://a.com']}, 'settings reject cors scheme'),
                     ({'max_rows': 0}, 'settings reject max_rows range'),
                     ({'max_rows': 'x'}, 'settings reject max_rows type'),
                     ({'realtime_enabled': 'yes'}, 'settings reject realtime type')]:
        adm(lbl, 'PATCH', '/projects/' + svr.pid, body={'settings': bad})
    mig_sql = "CREATE TABLE todos (id bigserial primary key, title text not null, done boolean not null default false, score integer, meta jsonb, created_at timestamptz not null default now()); CREATE OR REPLACE FUNCTION public.add_nums(a integer, b integer) RETURNS integer LANGUAGE sql AS $fn$ SELECT a + b $fn$;"
    adm('migration apply', 'POST', '/projects/' + svr.pid + '/migrations', body={'name': 'init', 'sql': mig_sql})
    adm('migration idempotent', 'POST', '/projects/' + svr.pid + '/migrations', body={'name': 'init', 'sql': mig_sql})
    adm('migration conflict', 'POST', '/projects/' + svr.pid + '/migrations', body={'name': 'init', 'sql': mig_sql + ' SELECT 1;'})
    adm('migration tx control', 'POST', '/projects/' + svr.pid + '/migrations', body={'name': 'badtx', 'sql': 'CREATE TABLE z(id int); COMMIT;'})
    adm('migration DO rejected', 'POST', '/projects/' + svr.pid + '/migrations', body={'name': 'baddo', 'sql': 'DO $$ BEGIN END $$;'})
    adm('migration empty name', 'POST', '/projects/' + svr.pid + '/migrations', body={'name': '', 'sql': 'SELECT 1'})
    adm('migration empty sql', 'POST', '/projects/' + svr.pid + '/migrations', body={'name': 'empty', 'sql': '   '})
    adm('migration blocked feature', 'POST', '/projects/' + svr.pid + '/migrations', body={'name': 'blocked', 'sql': "SELECT pg_read_file('/etc/passwd');"})
    adm('migration missing body name', 'POST', '/projects/' + svr.pid + '/migrations', body={'sql': 'SELECT 1'})
    adm('migration missing body sql', 'POST', '/projects/' + svr.pid + '/migrations', body={'name': 'nosql'})
    adm('list migrations', 'GET', '/projects/' + svr.pid + '/migrations')
    res = adm('list tables', 'GET', '/projects/' + svr.pid + '/tables')
    if isinstance(res[2], list):
        svr.obs[-1]['json'] = sorted(svr.obs[-1]['json'], key=lambda x: (x.get('schema', ''), x.get('name', '')))
    adm('describe table', 'GET', '/projects/' + svr.pid + '/tables/public/todos')
    adm('describe invalid ident', 'GET', '/projects/' + svr.pid + '/tables/public/bad-name')
    adm('run_sql read', 'POST', '/projects/' + svr.pid + '/sql', body={'sql': 'SELECT count(*)::int AS n FROM todos'})
    adm('run_sql write', 'POST', '/projects/' + svr.pid + '/sql', body={'sql': "INSERT INTO todos(title,score) VALUES ('admin sql', 5)", 'read_only': False})
    adm('run_sql write rejected', 'POST', '/projects/' + svr.pid + '/sql', body={'sql': "INSERT INTO todos(title) VALUES ('no')"})
    adm('run_sql blocked', 'POST', '/projects/' + svr.pid + '/sql', body={'sql': "SELECT pg_read_file('/etc/passwd')"})
    adm('run_sql multi', 'POST', '/projects/' + svr.pid + '/sql', body={'sql': 'SELECT 1; SELECT 2'})
    adm('run_sql empty', 'POST', '/projects/' + svr.pid + '/sql', body={'sql': '   '})
    adm('run_sql trailing semicolon', 'POST', '/projects/' + svr.pid + '/sql', body={'sql': 'SELECT 1 AS one;'})
    adm('run_sql unknown table', 'POST', '/projects/' + svr.pid + '/sql', body={'sql': 'SELECT * FROM nope_table'})
    adm('run_sql truncated', 'POST', '/projects/' + svr.pid + '/sql', body={'sql': 'SELECT n FROM generate_series(1, 5100) n'})
    # keys
    res = adm('create service key', 'POST', '/projects/' + svr.pid + '/keys', body={'name': 'svc', 'role': 'service'})
    svck = res[2]; svr.svc = svck['key']; svr.svc_kid = svck['key_id']; svr.reg(svck['key'], '<SVCKEY>'); svr.reg(svck['key_id'], '<SVCKID>')
    svr.obs.pop(); rec(svr, 'create service key', res)
    res = adm('create anon key', 'POST', '/projects/' + svr.pid + '/keys', body={'name': 'anon', 'role': 'anon'})
    anonk = res[2]; svr.anon = anonk['key']; svr.anon_kid = anonk['key_id']; svr.reg(anonk['key'], '<ANONKEY>'); svr.reg(anonk['key_id'], '<ANONKID>')
    svr.obs.pop(); rec(svr, 'create anon key', res)
    adm('create key invalid role', 'POST', '/projects/' + svr.pid + '/keys', body={'name': 'bad', 'role': 'owner'})
    adm('list keys', 'GET', '/projects/' + svr.pid + '/keys')
    res = adm('create temp key', 'POST', '/projects/' + svr.pid + '/keys', body={'name': 'tempkey', 'role': 'service'})
    tkey = res[2]; svr.reg(tkey['key'], '<TMPKEY>'); svr.reg(tkey['key_id'], '<TMPKID>'); svr.obs.pop(); rec(svr, 'create temp key', res)
    adm('delete key', 'DELETE', '/projects/' + svr.pid + '/keys/' + tkey['key_id'])
    adm('delete key again', 'DELETE', '/projects/' + svr.pid + '/keys/' + tkey['key_id'])
    adm('delete missing key', 'DELETE', '/projects/' + svr.pid + '/keys/doesnotexist')
    # users
    adm('admin create user', 'POST', '/projects/' + svr.pid + '/users', body={'email': 'AdminMade@Example.com', 'password': 'password123', 'data': {'tier': 'pro'}})
    adm('admin list users', 'GET', '/projects/' + svr.pid + '/users')
    adm('admin create duplicate user', 'POST', '/projects/' + svr.pid + '/users', body={'email': 'adminmade@example.com', 'password': 'password123'})
    adm('admin create user invalid email', 'POST', '/projects/' + svr.pid + '/users', body={'email': 'not-an-email', 'password': 'password123'})
    adm('admin create user weak pw', 'POST', '/projects/' + svr.pid + '/users', body={'email': 'ok@example.com', 'password': 'short'})
    adm('admin create user bad data', 'POST', '/projects/' + svr.pid + '/users', body={'email': 'ok@example.com', 'password': 'password123', 'data': 'x'})
    # buckets admin
    adm('admin create bucket', 'POST', '/projects/' + svr.pid + '/buckets', body={'name': 'adminbucket', 'public': True})
    adm('admin create bucket dup', 'POST', '/projects/' + svr.pid + '/buckets', body={'name': 'adminbucket', 'public': True})
    adm('admin create bucket invalid', 'POST', '/projects/' + svr.pid + '/buckets', body={'name': 'BAD'})
    adm('admin list buckets', 'GET', '/projects/' + svr.pid + '/buckets')
    # realtime enable
    adm('enable realtime', 'POST', '/projects/' + svr.pid + '/realtime/public.todos')
    adm('enable realtime missing', 'POST', '/projects/' + svr.pid + '/realtime/public.nope')
    adm('enable realtime invalid', 'POST', '/projects/' + svr.pid + '/realtime/public.bad-name')
    # audit
    adm('audit list', 'GET', '/audit?limit=500&project_id=' + svr.pid)
    adm('audit bad limit', 'GET', '/audit?limit=abc&project_id=' + svr.pid)
    adm('audit limit zero', 'GET', '/audit?limit=0&project_id=' + svr.pid)
    adm('audit offset', 'GET', '/audit?limit=2&offset=1&project_id=' + svr.pid)
    adm('mcp config', 'GET', '/mcp-config')
    # temp project lifecycle
    name2 = 'Temp Blood' if svr.label == 'blood' else 'Temp Rust'
    svr.reg(name2, '<NAME2>')
    res = adm('create temp project', 'POST', '/projects', body={'name': name2})
    p2 = res[2]; svr.reg(p2['id'], '<PID2>'); svr.reg(p2['slug'], '<SLUG2>'); svr.obs.pop(); rec(svr, 'create temp project', res)
    adm('get temp project', 'GET', '/projects/' + p2['id'])
    adm('delete temp project', 'DELETE', '/projects/' + p2['id'])
    adm('get temp project gone', 'GET', '/projects/' + p2['id'])
    adm('delete temp project again', 'DELETE', '/projects/' + p2['id'])
    # project CORS
    B = '/p/' + svr.slug
    allowed_origin = 'https://app.example.com'
    R('cors preflight project allowed', 'OPTIONS', B + '/rest/v1/todos', headers={'Origin': allowed_origin, 'Access-Control-Request-Method': 'GET', 'Access-Control-Request-Headers': 'authorization, apikey'}, hdrs=('access-control-allow-origin', 'access-control-allow-methods', 'access-control-allow-headers', 'access-control-max-age', 'vary'))
    R('cors preflight project denied', 'OPTIONS', B + '/rest/v1/todos', headers={'Origin': 'https://evil.com', 'Access-Control-Request-Method': 'GET'}, hdrs=('access-control-allow-origin',))
    R('cors simple project allowed', 'GET', B + '/rest/v1/todos', headers={'Origin': allowed_origin, 'apikey': svr.svc}, hdrs=('access-control-allow-origin', 'vary', 'cache-control'))
