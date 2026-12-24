import http.client, json, urllib.parse, sys, time, uuid, base64, socket, struct, hashlib, os
_STATE_DIR = os.path.dirname(os.path.abspath(__file__))
import os

HOST='127.0.0.1'; PORT=8080
ADMIN='e2e-admin-token-0123456789abcdef0123456789'
fails=[]

def req(method, path, body=None, headers=None, token=None):
    h=dict(headers or {})
    if token is not None:
        h['Authorization']='Bearer '+token
    data=None
    if body is not None:
        if isinstance(body,(dict,list)):
            data=json.dumps(body).encode()
            h.setdefault('Content-Type','application/json')
        elif isinstance(body,str):
            data=body.encode()
            h.setdefault('Content-Type','application/json')
        else:
            data=body
    c=http.client.HTTPConnection(HOST,PORT,timeout=40)
    c.request(method,path,body=data,headers=h)
    r=c.getresponse(); raw=r.read(); hd={k.lower():v for k,v in r.getheaders()}; status=r.status; c.close()
    parsed=None
    if raw:
        try: parsed=json.loads(raw.decode('utf-8'))
        except Exception: parsed=None
    return status, hd, parsed, raw

def check(cond, label, extra=''):
    if cond:
        print('[PASS]', label)
    else:
        print('[FAIL]', label, extra)
        fails.append(label)

def expect(status, method, path, body=None, headers=None, token=None, label=None):
    s,h,p,r=req(method,path,body,headers,token)
    lbl=label or f'{method} {path}'
    if s!=status:
        print('[FAIL]', lbl, f'expected {status} got {s} body={r[:300]!r}')
        fails.append(lbl)
    else:
        print('[PASS]', lbl)
    return s,h,p,r

def post_json(path,obj,token=None,headers=None):
    return req('POST',path,body=obj,token=token,headers=headers)

# ---- public endpoints ----
s,h,p,r=expect(200,'GET','/healthz',label='healthz')
check(p=={'status':'ok'},'healthz payload',str(p))
s,h,p,r=expect(200,'GET','/readyz',label='readyz')
check(p and p.get('status')=='ready' and p.get('meta') is True,'readyz payload',str(p))
s,h,p,r=expect(401,'GET','/metrics',label='metrics requires admin')
s,h,p,r=expect(200,'GET','/metrics',token=ADMIN,label='metrics admin')
check('text/plain' in h.get('content-type','') and 'rustbase_' in r.decode('utf-8','ignore'),'metrics content',h.get('content-type',''))
s,h,p,r=expect(200,'GET','/mcp',label='mcp info')
check(p and p.get('name')=='rustbase' and p.get('protocol')=='2025-06-18' and p.get('endpoint')=='/mcp','mcp info payload',str(p))
s,h,p,r=expect(200,'GET','/healthz',headers={'X-Request-Id':'my-req-id-123'},label='healthz reqid')
check(h.get('x-request-id')=='my-req-id-123','X-Request-Id echo',str(h.get('x-request-id')))
check(h.get('x-content-type-options')=='nosniff' and h.get('x-frame-options')=='DENY' and h.get('referrer-policy')=='no-referrer','security headers present',str({k:h.get(k) for k in ['x-content-type-options','x-frame-options','referrer-policy']}))
check(h.get('cross-origin-opener-policy')=='same-origin' and h.get('cross-origin-resource-policy')=='same-origin','COOP/CORP present',str({k:h.get(k) for k in ['cross-origin-opener-policy','cross-origin-resource-policy']}))
csp=h.get('content-security-policy','')
check("default-src 'self'" in csp and "frame-ancestors 'none'" in csp,'CSP present')
check(h.get('permissions-policy')=='camera=(), microphone=(), geolocation=()','permissions policy')
s,h,p,r=expect(200,'GET','/healthz',label='healthz generated reqid')
check(bool(h.get('x-request-id')) and len(h.get('x-request-id',''))>=36,'X-Request-Id generated',str(h.get('x-request-id')))
s,h,p,r=expect(404,'GET','/no-such-route',label='404 unknown route')
check(p and p.get('error',{}).get('code')=='not_found','404 error shape',str(p))
s,h,p,r=expect(405,'PUT','/healthz',label='405 method not allowed')
check('allow' in h and 'GET' in h.get('allow',''),'405 Allow header',str(h.get('allow')))
s,h,p,r=expect(200,'GET','/',label='ui index')
check(b'<!doctype html>' in r.lower() or b'<html' in r.lower(),'ui index html')
s,h,p,r=expect(200,'GET','/app.js',label='ui app.js')
check(len(r)>1000,'ui app.js size')
s,h,p,r=expect(200,'GET','/styles.css',label='ui styles.css')
check(len(r)>1000,'ui styles.css size')

# ---- admin project + settings + sql + migrations ----
s,h,p,r=expect(200,'GET','/admin/v1/health',token=ADMIN,label='admin health')
check(p and p.get('status')=='ok' and p.get('meta')=='ok' and p.get('version')=='0.1.0','admin health payload',str(p))
proj_name='Blood Suite '+uuid.uuid4().hex[:6]
s,h,p,r=expect(201,'POST','/admin/v1/projects',body={'name':proj_name},token=ADMIN,label='create project')
proj=p; pid=proj.get('id'); slug=proj.get('slug')
check(bool(pid) and proj.get('status')=='active' and slug.startswith('blood_suite_'),'project create payload',str(proj)[:200])
s,h,p,r=expect(200,'GET','/admin/v1/projects/'+pid,token=ADMIN,label='get project')
check(p and p.get('id')==pid,'get project payload')
s,h,p,r=expect(200,'GET','/admin/v1/projects',token=ADMIN,label='list projects')
check(isinstance(p,list) and any(x.get('id')==pid for x in p),'list projects contains')
settings_obj={
 'cors_origins':['https://app.example.com:443'],
 'max_rows':50,
 'jwt_expiry_secs':300,
 'refresh_expiry_secs':600,
 'storage_max_bytes':1000000,
 'storage_quota_bytes':500000,
 'storage_max_objects':50,
 'realtime_enabled':True,
 'signup_enabled':True,
 'anon_role_enabled':False,
}
s,h,p,r=expect(200,'PATCH','/admin/v1/projects/'+pid,body={'settings':settings_obj},token=ADMIN,label='patch project settings')
st=p.get('settings',{}) if p else {}
check(st.get('cors_origins')==['https://app.example.com'] and st.get('max_rows')==50 and st.get('jwt_expiry_secs')==300 and st.get('storage_max_bytes')==1000000 and st.get('realtime_enabled') is True,'settings normalized',str(st))
for bad,lbl in [
    ({'cors_origins':'x'},'cors not array'),
    ({'cors_origins':['https://a.com/path']},'cors with path'),
    ({'cors_origins':['ftp://a.com']},'cors bad scheme'),
    ({'max_rows':0},'max_rows out of range'),
    ({'max_rows':'x'},'max_rows not int'),
    ({'realtime_enabled':'yes'},'realtime not bool'),
]:
    expect(400,'PATCH','/admin/v1/projects/'+pid,body={'settings':bad},token=ADMIN,label='settings reject '+lbl)
# migration
mig_sql="CREATE TABLE todos (id bigserial primary key, title text not null, done boolean not null default false, score integer, meta jsonb, created_at timestamptz not null default now()); CREATE OR REPLACE FUNCTION public.add_nums(a integer, b integer) RETURNS integer LANGUAGE sql AS $fn$ SELECT a + b $fn$;"
s,h,p,r=expect(201,'POST',f'/admin/v1/projects/{pid}/migrations',body={'name':'init','sql':mig_sql},token=ADMIN,label='apply migration')
check(bool(p and p.get('name')=='init' and p.get('history_mirror') is True and p.get('id') and 'already_applied' not in p),'migration payload',str(p)[:200])
s,h,p,r=expect(201,'POST',f'/admin/v1/projects/{pid}/migrations',body={'name':'init','sql':mig_sql},token=ADMIN,label='migration idempotent')
check(p and p.get('already_applied') is True,'migration idempotent flag',str(p)[:200])
expect(409,'POST',f'/admin/v1/projects/{pid}/migrations',body={'name':'init','sql':mig_sql+' SELECT 1;'},token=ADMIN,label='migration checksum conflict')
expect(400,'POST',f'/admin/v1/projects/{pid}/migrations',body={'name':'badtx','sql':'CREATE TABLE z(id int); COMMIT;'},token=ADMIN,label='migration rejects tx control')
expect(400,'POST',f'/admin/v1/projects/{pid}/migrations',body={'name':'baddo','sql':'DO $$ BEGIN END $$;'},token=ADMIN,label='migration rejects DO')
expect(400,'POST',f'/admin/v1/projects/{pid}/migrations',body={'name':'','sql':'SELECT 1'},token=ADMIN,label='migration empty name')
expect(400,'POST',f'/admin/v1/projects/{pid}/migrations',body={'name':'empty','sql':'   '},token=ADMIN,label='migration empty sql')
s,h,p,r=expect(200,'GET',f'/admin/v1/projects/{pid}/migrations',token=ADMIN,label='list migrations')
check(isinstance(p,list) and any(x.get('name')=='init' for x in p),'migrations list contains init',str(p)[:200])
s,h,p,r=expect(200,'GET',f'/admin/v1/projects/{pid}/tables',token=ADMIN,label='list tables')
check(isinstance(p,list) and any(x.get('schema')=='public' and x.get('name')=='todos' for x in p),'tables contain todos',str(p)[:200])
s,h,p,r=expect(200,'GET',f'/admin/v1/projects/{pid}/tables/public/todos',token=ADMIN,label='describe table')
cols=[c.get('name') for c in p] if isinstance(p,list) else []
check(all(x in cols for x in ['id','title','done','score','meta','created_at']),'describe columns',str(cols))
expect(400,'GET',f'/admin/v1/projects/{pid}/tables/public/bad-name',token=ADMIN,label='describe invalid ident')
s,h,p,r=expect(200,'POST',f'/admin/v1/projects/{pid}/sql',body={'sql':'SELECT count(*)::int AS n FROM todos'},token=ADMIN,label='run_sql read')
check(p and p.get('row_count')==1 and p.get('rows')==[{'n':0}] and p.get('truncated') is False and isinstance(p.get('duration_ms'),int),'run_sql read payload',str(p)[:200])
s,h,p,r=expect(200,'POST',f'/admin/v1/projects/{pid}/sql',body={'sql':"INSERT INTO todos(title,score) VALUES ('admin sql', 5)",'read_only':False},token=ADMIN,label='run_sql write')
check(p and p.get('row_count')==1 and p.get('rows')==[],'run_sql write payload',str(p)[:200])
expect(400,'POST',f'/admin/v1/projects/{pid}/sql',body={'sql':"INSERT INTO todos(title) VALUES ('no')"},token=ADMIN,label='run_sql write rejected read_only default')
expect(403,'POST',f'/admin/v1/projects/{pid}/sql',body={'sql':"SELECT pg_read_file('/etc/passwd')"},token=ADMIN,label='run_sql blocked feature')
expect(400,'POST',f'/admin/v1/projects/{pid}/sql',body={'sql':'SELECT 1; SELECT 2'},token=ADMIN,label='run_sql multi statement')
expect(400,'POST',f'/admin/v1/projects/{pid}/sql',body={'sql':'   '},token=ADMIN,label='run_sql empty')

# keys
s,h,p,r=expect(201,'POST',f'/admin/v1/projects/{pid}/keys',body={'name':'svc','role':'service'},token=ADMIN,label='create service key')
svc=p; svc_key=svc.get('key')
check(bool(svc_key and svc_key.startswith('rb_') and svc.get('role')=='service' and 'warning' in svc),'service key payload')
s,h,p,r=expect(201,'POST',f'/admin/v1/projects/{pid}/keys',body={'name':'anon','role':'anon'},token=ADMIN,label='create anon key')
anon_key=p.get('key')
expect(400,'POST',f'/admin/v1/projects/{pid}/keys',body={'name':'bad','role':'owner'},token=ADMIN,label='create invalid role key')
s,h,p,r=expect(200,'GET',f'/admin/v1/projects/{pid}/keys',token=ADMIN,label='list keys')
check(isinstance(p,list) and len(p)>=2 and all('key' not in x or x.get('name')!='svc' for x in p) and any(x.get('key_id')==svc.get('key_id') for x in p),'list keys shape')
s,h,p,r=expect(201,'POST',f'/admin/v1/projects/{pid}/keys',body={'name':'tempkey','role':'service'},token=ADMIN,label='create temp key')
tid=p.get('key_id')
s,h,p,r=expect(204,'DELETE',f'/admin/v1/projects/{pid}/keys/{tid}',token=ADMIN,label='delete key')
expect(404,'DELETE',f'/admin/v1/projects/{pid}/keys/{tid}',token=ADMIN,label='delete key again 404')

# admin users
s,h,p,r=expect(201,'POST',f'/admin/v1/projects/{pid}/users',body={'email':'AdminMade@Example.com','password':'password123','data':{'tier':'pro'}},token=ADMIN,label='admin create user')
check(p and p.get('email')=='adminmade@example.com' and p.get('raw_user_meta_data')=={'tier':'pro'} and isinstance(p.get('raw_app_meta_data'),dict),'admin create user payload',str(p)[:200])
s,h,p,r=expect(200,'GET',f'/admin/v1/projects/{pid}/users',token=ADMIN,label='admin list users')
check(isinstance(p,list) and any(x.get('email')=='adminmade@example.com' for x in p),'admin list users contains')
expect(409,'POST',f'/admin/v1/projects/{pid}/users',body={'email':'adminmade@example.com','password':'password123'},token=ADMIN,label='admin create duplicate user')

# admin buckets
s,h,p,r=expect(201,'POST',f'/admin/v1/projects/{pid}/buckets',body={'name':'adminbucket','public':True},token=ADMIN,label='admin create bucket')
check(p=={'id':'adminbucket','name':'adminbucket','public':True},'admin create bucket payload',str(p))
s,h,p,r=expect(200,'GET',f'/admin/v1/projects/{pid}/buckets',token=ADMIN,label='admin list buckets')
check(isinstance(p,list) and any(x.get('id')=='adminbucket' for x in p),'admin list buckets contains')
expect(409,'POST',f'/admin/v1/projects/{pid}/keys',body={'name':'x','role':'anon'},token=ADMIN,label='create extra key ok') if False else None
expect(200,'DELETE',f'/admin/v1/projects/{pid}/buckets' if False else f'/admin/v1/projects/{pid}/realtime/public.todos',token=ADMIN,label='admin enable realtime') if False else None
s,h,p,r=expect(200,'POST',f'/admin/v1/projects/{pid}/realtime/public.todos',token=ADMIN,label='admin enable realtime')
check(p and p.get('table')=='public.todos' and p.get('realtime') is True and p.get('channel')=='rustbase_'+slug,'enable realtime payload',str(p))
expect(404,'POST',f'/admin/v1/projects/{pid}/realtime/public.nope',token=ADMIN,label='enable realtime missing table')
s,h,p,r=expect(200,'GET','/admin/v1/audit?limit=50&project_id='+pid,token=ADMIN,label='admin audit')
check(isinstance(p,list) and len(p)>=5 and all(x.get('project_id')==pid for x in p),'audit filtered list',str(p)[:160])
actions={x.get('action') for x in p} if isinstance(p,list) else set()
check('project.create' in actions and 'migration.apply' in actions and 'sql.write' in actions and 'api_key.create' in actions,'audit actions present',str(actions))
s,h,p,r=expect(200,'GET','/admin/v1/mcp-config',token=ADMIN,label='mcp config')
check(p and p.get('url','').endswith('/mcp') and p.get('transport')=='streamable-http' and p.get('protocol')=='2025-06-18','mcp config payload',str(p))

# ---- auth flows (budget: 19 /auth/ requests) ----
u_email='user1-'+uuid.uuid4().hex[:6]+'@example.com'
s,h,p,r=expect(201,'POST',f'/p/{slug}/auth/v1/signup',body={'email':u_email.upper(),'password':'password123','data':{'name':'Ana'}},label='signup')
tokens=p; access1=tokens.get('access_token'); refresh1=tokens.get('refresh_token'); user_id=tokens.get('user',{}).get('id')
check(bool(access1) and bool(refresh1) and tokens.get('token_type')=='bearer' and tokens.get('expires_in')==300 and tokens.get('user',{}).get('email')==u_email,'signup payload')
expect(409,'POST',f'/p/{slug}/auth/v1/signup',body={'email':u_email,'password':'password123'},label='signup duplicate')
s,h,p,r=expect(200,'POST',f'/p/{slug}/auth/v1/signin',body={'email':u_email.upper(),'password':'password123'},label='signin')
access2=p.get('access_token'); refresh2=p.get('refresh_token')
check(bool(access2) and bool(refresh2),'signin tokens')
expect(401,'POST',f'/p/{slug}/auth/v1/signin',body={'email':u_email,'password':'wrongpass1'},label='signin wrong password')
s,h,p,r=expect(200,'GET',f'/p/{slug}/auth/v1/user',token=access2,label='get user')
check(p and p.get('email')==u_email and p.get('user_metadata')=={'name':'Ana'},'get user payload',str(p)[:200])
s,h,p,r=expect(200,'PATCH',f'/p/{slug}/auth/v1/user',body={'data':{'bio':'hi'}},token=access2,label='patch user data')
check(p and p.get('user_metadata')=={'name':'Ana','bio':'hi'},'patch data merge',str(p.get('user_metadata') if p else None))
expect(401,'PATCH',f'/p/{slug}/auth/v1/user',body={'password':'newpassword123','current_password':'wrongpass'},token=access2,label='patch password wrong current')
s,h,p,r=expect(200,'PATCH',f'/p/{slug}/auth/v1/user',body={'password':'newpassword123','current_password':'password123'},token=access2,label='patch password ok')
check(p and p.get('email')==u_email,'patch password payload',str(p)[:160])
expect(401,'GET',f'/p/{slug}/auth/v1/user',token=access2,label='old access token revoked after password change')
s,h,p,r=expect(200,'POST',f'/p/{slug}/auth/v1/signin',body={'email':u_email,'password':'newpassword123'},label='signin new password')
access3=p.get('access_token'); refresh3=p.get('refresh_token')
s,h,p,r=expect(200,'POST',f'/p/{slug}/auth/v1/refresh',body={'refresh_token':refresh3},label='refresh ok')
access4=p.get('access_token'); refresh4=p.get('refresh_token')
check(bool(access4) and bool(refresh4) and refresh4!=refresh3,'refresh rotated token')
expect(401,'POST',f'/p/{slug}/auth/v1/refresh',body={'refresh_token':refresh3},label='refresh reuse rejected')
expect(401,'POST',f'/p/{slug}/auth/v1/refresh',body={'refresh_token':refresh4},label='refresh family revoked after reuse')
s,h,p,r=expect(200,'POST',f'/p/{slug}/auth/v1/signin',body={'email':u_email,'password':'newpassword123'},label='signin for rest')
access_user=p.get('access_token'); refresh_user=p.get('refresh_token')
s,h,p,r=expect(200,'GET',f'/p/{slug}/auth/v1/health',label='auth health')
check(p=={'status':'ok','service':'auth'},'auth health payload',str(p))
s,h,p,r=expect(204,'POST',f'/p/{slug}/auth/v1/signout',body={'refresh_token':refresh_user},label='signout refresh token')
expect(401,'POST',f'/p/{slug}/auth/v1/refresh',body={'refresh_token':refresh_user},label='refresh after signout')
s,h,p,r=expect(200,'POST',f'/p/{slug}/auth/v1/signin',body={'email':u_email,'password':'newpassword123'},label='signin for all_sessions')
access_user2=p.get('access_token'); refresh_user2=p.get('refresh_token')
s,h,p,r=expect(204,'POST',f'/p/{slug}/auth/v1/signout',body={'all_sessions':True},token=access_user2,label='signout all sessions')
expect(401,'GET',f'/p/{slug}/auth/v1/user',token=access_user2,label='access revoked after all sessions')
print('AUTH_PHASE_DONE fails=',len(fails))
import json as _json
open(_STATE_DIR + '/part1_state.json','w').write(_json.dumps({'pid':pid,'slug':slug,'svc_key':svc_key,'anon_key':anon_key,'admin_user_token':access_user if False else None}))

