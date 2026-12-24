from cmp_core import *

def run(svr):
    def R(step, method, path, body=None, headers=None, token=None, hdrs=(), sha=False):
        return rec(svr, step, svr.req(method, path, body=body, headers=headers, token=token), hdrs=hdrs, raw_sha=sha)
    B = '/p/' + svr.slug
    def MCP(step, body, token=ADMIN, headers=None):
        return R(step, 'POST', '/mcp', body=body, token=token, headers=headers)
    def adm(step, method, suffix, body=None):
        return R(step, method, '/admin/v1' + suffix, body=body, token=ADMIN)
    def tool(step, name, args=None, token=ADMIN, hdrs=()):
        return R(step, 'POST', '/mcp', body={'jsonrpc': '2.0', 'id': 1, 'method': 'tools/call', 'params': {'name': name, 'arguments': args or {}}}, token=token, hdrs=hdrs)

    # ---------- MCP ----------
    R('mcp no auth', 'POST', '/mcp', body={'jsonrpc': '2.0', 'id': 1, 'method': 'ping'}, hdrs=('content-type',))
    R('mcp bad auth', 'POST', '/mcp', body={'jsonrpc': '2.0', 'id': 1, 'method': 'ping'}, token='nope', hdrs=('content-type',))
    R('mcp bad json', 'POST', '/mcp', body='{bad', token=ADMIN, hdrs=('content-type',))
    MCP('mcp initialize', {'jsonrpc': '2.0', 'id': 1, 'method': 'initialize', 'params': {'protocolVersion': '2025-06-18', 'capabilities': {}, 'clientInfo': {'name': 'cmp', 'version': '1'}}})
    MCP('mcp notification initialized', {'jsonrpc': '2.0', 'method': 'notifications/initialized'})
    MCP('mcp ping', {'jsonrpc': '2.0', 'id': 'p1', 'method': 'ping'})
    MCP('mcp no id', {'jsonrpc': '2.0', 'method': 'ping'})
    MCP('mcp missing method', {'jsonrpc': '2.0', 'id': 2})
    MCP('mcp unknown method', {'jsonrpc': '2.0', 'id': 3, 'method': 'resources/list'})
    MCP('mcp tools list', {'jsonrpc': '2.0', 'id': 4, 'method': 'tools/list'})
    MCP('mcp batch mixed', [
        {'jsonrpc': '2.0', 'id': 10, 'method': 'ping'},
        {'jsonrpc': '2.0', 'method': 'notifications/initialized'},
        {'jsonrpc': '2.0', 'id': 11, 'method': 'tools/call', 'params': {'name': 'list_projects', 'arguments': {}}},
    ])
    MCP('mcp batch notif only', [{'jsonrpc': '2.0', 'method': 'notifications/initialized'}])
    MCP('mcp batch too large', [{'jsonrpc': '2.0', 'id': i, 'method': 'ping'} for i in range(51)])
    MCP('mcp batch 50 ok', [{'jsonrpc': '2.0', 'id': i, 'method': 'ping'} for i in range(2)])
    R('mcp get no auth', 'GET', '/mcp')
    tool('mcp tool unknown', 'nope_tool')
    tool('mcp tool list_projects', 'list_projects')
    tool('mcp tool project_info slug', 'project_info', {'project': svr.slug})
    tool('mcp tool project_info id', 'project_info', {'project_id': svr.pid})
    tool('mcp tool project_info missing', 'project_info', {'project': 'nope-nope'})
    tool('mcp tool project_info no arg', 'project_info', {})
    tool('mcp tool connection_info', 'connection_info', {'project': svr.slug})
    tool('mcp tool list_tables', 'list_tables', {'project': svr.slug})
    tool('mcp tool describe_table', 'describe_table', {'project': svr.slug, 'table': 'public.todos'})
    tool('mcp tool describe_table short', 'describe_table', {'project': svr.slug, 'table': 'todos'})
    tool('mcp tool describe_table bad', 'describe_table', {'project': svr.slug, 'table': 'public.bad-name'})
    tool('mcp tool describe_table missing', 'describe_table', {'project': svr.slug})
    tool('mcp tool run_sql read', 'run_sql', {'project': svr.slug, 'sql': 'SELECT count(*)::int AS n FROM todos'})
    tool('mcp tool run_sql write rejected', 'run_sql', {'project': svr.slug, 'sql': "INSERT INTO todos(title) VALUES ('mcp no')"})
    tool('mcp tool run_sql write', 'run_sql', {'project': svr.slug, 'sql': "INSERT INTO todos(title, score) VALUES ('mcp row', 7)", 'read_only': False})
    tool('mcp tool run_sql select after', 'run_sql', {'project': svr.slug, 'sql': "SELECT title, score FROM todos WHERE title = 'mcp row'"})
    tool('mcp tool run_sql blocked', 'run_sql', {'project': svr.slug, 'sql': "SELECT pg_read_file('/etc/passwd')"})
    tool('mcp tool run_sql missing', 'run_sql', {'project': svr.slug})
    tool('mcp tool list_migrations', 'list_migrations', {'project': svr.slug})
    tool('mcp tool apply_migration', 'apply_migration', {'project': svr.slug, 'name': 'mcp_mig', 'sql': 'CREATE TABLE mcp_things (id bigserial primary key, name text not null);'})
    tool('mcp tool apply_migration idem', 'apply_migration', {'project': svr.slug, 'name': 'mcp_mig', 'sql': 'CREATE TABLE mcp_things (id bigserial primary key, name text not null);'})
    tool('mcp tool list_migrations after', 'list_migrations', {'project': svr.slug})
    res = tool('mcp tool create_api_key', 'create_api_key', {'project': svr.slug, 'name': 'mcp key', 'role': 'service'})
    try:
        txt = res[2]['result']['content'][0]['text']; kj = json.loads(txt)
        svr.reg(kj.get('key'), '<MCPKEY>'); svr.reg(kj.get('key_id'), '<MCPKID>')
        svr.obs.pop(); rec(svr, 'mcp tool create_api_key', res)
    except Exception:
        pass
    tool('mcp tool list_api_keys', 'list_api_keys', {'project': svr.slug})
    tool('mcp tool list_buckets', 'list_buckets', {'project': svr.slug})
    tool('mcp tool create_bucket', 'create_bucket', {'project': svr.slug, 'name': 'mcpbucket', 'public': False})
    tool('mcp tool create_bucket dup', 'create_bucket', {'project': svr.slug, 'name': 'mcpbucket', 'public': False})
    tool('mcp tool list_users', 'list_users', {'project': svr.slug})
    tool('mcp tool create_user', 'create_user', {'project': svr.slug, 'email': 'mcpuser@example.com', 'password': 'password123', 'data': {'via': 'mcp'}})
    tool('mcp tool create_user dup', 'create_user', {'project': svr.slug, 'email': 'mcpuser@example.com', 'password': 'password123'})
    tool('mcp tool create_user weak', 'create_user', {'project': svr.slug, 'email': 'mcpuser2@example.com', 'password': 'short'})
    tool('mcp tool enable_realtime', 'enable_realtime', {'project': svr.slug, 'table': 'public.mcp_things'})
    tool('mcp tool enable_realtime missing', 'enable_realtime', {'project': svr.slug, 'table': 'public.nope'})
    tool('mcp tool get_audit_log project', 'get_audit_log', {'project_id': svr.pid, 'limit': 5})
    tool('mcp tool get_audit_log scope', 'get_audit_log', {'project': svr.slug, 'limit': 3})
    # in-migration + rls table
    adm('mcp rls sql', 'POST', '/projects/' + svr.pid + '/sql', body={'sql': 'CREATE TABLE rls_docs (id bigserial primary key, body text, owner text)', 'read_only': False})
    adm('mcp rls enable', 'POST', '/projects/' + svr.pid + '/sql', body={'sql': 'ALTER TABLE rls_docs ENABLE ROW LEVEL SECURITY', 'read_only': False})
    adm('mcp rls realtime', 'POST', '/projects/' + svr.pid + '/realtime/public.rls_docs')
    # create + delete project via MCP
    name3 = 'MCP Blood' if svr.label == 'blood' else 'MCP Rust'
    svr.reg(name3, '<MCPNAME>')
    res = tool('mcp tool create_project', 'create_project', {'name': name3})
    try:
        nj = json.loads(res[2]['result']['content'][0]['text'])
        svr.reg(nj.get('id'), '<MCPPID>'); svr.reg(nj.get('slug'), '<MCPSLUG>')
        svr.mcp_pid = nj.get('id'); svr.obs.pop(); rec(svr, 'mcp tool create_project', res)
    except Exception:
        svr.mcp_pid = None
    if svr.mcp_pid:
        tool('mcp tool delete_project confirm', 'delete_project', {'project_id': svr.mcp_pid, 'confirm': True})
        tool('mcp tool delete_project again', 'delete_project', {'project_id': svr.mcp_pid, 'confirm': True})
    # fix the 'no confirm' step: it used placeholder slug -> 404 project not found instead of confirm error. Re-record properly below:
    # (handled by appending a correct call)
    tool('mcp tool delete_project no confirm real', 'delete_project', {'project': svr.slug, 'confirm': False})

    # ---------- Realtime WS ----------
    body = None
    def WS_up(step, path, headers=None):
        s, status, hdrtxt, rest = ws_connect(svr, path, headers=headers)
        if s is None:
            hh = {}
            for ln in hdrtxt.split('\r\n'):
                if ':' in ln:
                    k, v = ln.split(':', 1)
                    k = k.strip().lower()
                    if k == 'date': continue
                    hh[k] = norm(svr, v.strip())
            svr.obs.append({'step': step, 'status': status, 'raw': norm(svr, rest[:300].decode('utf-8', 'replace')), 'headers': hh})
            return None, rest
        svr.obs.append({'step': step, 'status': status})
        return s, rest
    def close(sock):
        try: ws_send(sock, 8, b'')
        except Exception: pass
        try: sock.close()
        except Exception: pass
    # errors
    WS_up('ws no apikey', B + '/realtime/v1/websocket')
    WS_up('ws bad apikey', B + '/realtime/v1/websocket?apikey=rb_bogus')
    WS_up('ws missing project', '/p/nope-nope/realtime/v1/websocket?apikey=' + svr.svc)
    WS_up('ws origin denied', B + '/realtime/v1/websocket?apikey=' + svr.svc, headers={'Origin': 'https://evil.com'})
    WS_up('ws origin allowed', B + '/realtime/v1/websocket?apikey=' + svr.svc, headers={'Origin': 'https://app.example.com'})
    # service flow
    sock, rest = WS_up('ws service connect', B + '/realtime/v1/websocket?apikey=' + svr.svc)
    if sock:
        if rest:
            try: svr.obs[-1]['first'] = norm(svr, json.loads(rest.decode('utf-8')))
            except Exception: svr.obs[-1]['first_raw'] = norm(svr, rest.decode('utf-8', 'replace')[:200])
        ws_msg(svr, 'ws connected msg', sock)
        ws_send_json(sock, {'type': 'ping'})
        ws_msg(svr, 'ws pong', sock)
        ws_send(sock, 9, b'hi')
        op, data = ws_recv(sock, 3.0)
        svr.obs.append({'step': 'ws ping frame', 'op': op if isinstance(op, int) else op, 'data': data.decode('utf-8', 'replace')[:60]})
        ws_send_json(sock, {'type': 'subscribe', 'table': 'todos'})
        ws_msg(svr, 'ws subscribed short', sock)
        ws_send_json(sock, {'type': 'subscribe', 'table': 'public.todos'})
        ws_msg(svr, 'ws subscribed again', sock)
        ws_send_json(sock, {'type': 'subscribe'})
        ws_msg(svr, 'ws subscribe no table', sock)
        ws_send_json(sock, {'type': 'subscribe', 'table': 'public.nope'})
        ws_msg(svr, 'ws subscribe unknown table', sock)
        ws_send_json(sock, {'type': 'subscribe', 'table': 'public.bad-name'})
        ws_msg(svr, 'ws subscribe bad ident', sock)
        ws_send_json(sock, {'type': 'subscribe', 'table': 'public.rls_docs'})
        ws_msg(svr, 'ws subscribe rls as service', sock)
        ws_send(sock, 1, b'not json')
        ws_msg(svr, 'ws invalid json', sock)
        ws_send_json(sock, {'type': 'nope'})
        ws_msg(svr, 'ws unknown type', sock)
        ws_send_json(sock, {'table': 'todos'})
        ws_msg(svr, 'ws missing type', sock)
        ws_send_json(sock, {'type': 'unsubscribe', 'table': 'public.rls_docs'})
        ws_msg(svr, 'ws unsubscribed rls', sock)
        # change event
        R('ws insert row', 'POST', B + '/rest/v1/todos', body={'title': 'ws row', 'score': 3}, headers={'apikey': svr.svc})
        op, data = ws_recv(sock, 5.0)
        try: val = json.loads(data.decode('utf-8'))
        except Exception: val = data.decode('utf-8', 'replace')
        svr.obs.append({'step': 'ws change event', 'ws': norm(svr, val)})
        ws_send_json(sock, {'type': 'unsubscribe', 'table': 'todos'})
        ws_msg(svr, 'ws unsubscribed todos', sock)
        R('ws insert row 2', 'POST', B + '/rest/v1/todos', body={'title': 'ws row 2', 'score': 4}, headers={'apikey': svr.svc})
        op, data = ws_recv(sock, 1.2)
        svr.obs.append({'step': 'ws no event after unsubscribe', 'op': op if isinstance(op, int) else op, 'data': norm(svr, data.decode('utf-8', 'replace')[:80])})
        close(sock)
    # anon flow
    sock, rest = WS_up('ws anon connect', B + '/realtime/v1/websocket?apikey=' + svr.anon)
    if sock:
        if rest:
            try: svr.obs[-1]['first'] = norm(svr, json.loads(rest.decode('utf-8')))
            except Exception: svr.obs[-1]['first_raw'] = norm(svr, rest.decode('utf-8', 'replace')[:200])
        ws_msg(svr, 'ws anon connected msg', sock)
        ws_send_json(sock, {'type': 'subscribe', 'table': 'public.todos'})
        ws_msg(svr, 'ws anon subscribe denied', sock)
        close(sock)
    # user flow (jwt from phase2)
    sock, rest = WS_up('ws user connect', B + '/realtime/v1/websocket?token=' + svr.user_tok)
    if sock:
        if rest:
            try: svr.obs[-1]['first'] = norm(svr, json.loads(rest.decode('utf-8')))
            except Exception: svr.obs[-1]['first_raw'] = norm(svr, rest.decode('utf-8', 'replace')[:200])
        ws_msg(svr, 'ws user connected msg', sock)
        ws_send_json(sock, {'type': 'subscribe', 'table': 'public.rls_docs'})
        ws_msg(svr, 'ws user rls denied', sock)
        ws_send_json(sock, {'type': 'subscribe', 'table': 'public.todos'})
        ws_msg(svr, 'ws user subscribed todos', sock)
        close(sock)
    # disabled realtime project
    name4 = 'NoRT Blood' if svr.label == 'blood' else 'NoRT Rust'
    svr.reg(name4, '<NORTNAME>')
    res = adm('create nort project', 'POST', '/projects', body={'name': name4})
    pj = res[2]; svr.reg(pj['id'], '<NORTPID>'); svr.reg(pj['slug'], '<NORTSLUG>'); svr.obs.pop(); rec(svr, 'create nort project', res)
    res = adm('nort patch settings', 'PATCH', '/projects/' + pj['id'], body={'settings': {'realtime_enabled': False}})
    try:
        res = svr.req('POST', '/admin/v1/projects/' + pj['id'] + '/keys', body={'name': 'svc', 'role': 'service'}, token=ADMIN)
        k = res[2]['key']; svr.reg(k, '<NORTKEY>'); svr.reg(res[2]['key_id'], '<NORTKID>'); svr.obs.pop(); rec(svr, 'nort create key', res)
        WS_up('ws realtime disabled', '/p/' + pj['slug'] + '/realtime/v1/websocket?apikey=' + k)
    except Exception as e:
        svr.obs.append({'step': 'nort setup failed', 'err': str(e)[:200]})
    adm('nort delete project', 'DELETE', '/projects/' + pj['id'])
    # audit last for mcp
    adm('audit after mcp', 'GET', '/audit?limit=500&project_id=' + svr.pid)
