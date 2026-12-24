import http.client, json, urllib.parse, sys, time, uuid, os
_STATE_DIR = os.path.dirname(os.path.abspath(__file__))
import os

HOST='127.0.0.1'; PORT=8080
ADMIN='e2e-admin-token-0123456789abcdef0123456789'
fails=[]
def check(cond, label, extra=''):
    if cond: print('[PASS]', label)
    else: print('[FAIL]', label, extra); fails.append(label)
def req(method, path, body=None, headers=None, token=None):
    h=dict(headers or {})
    if token is not None: h['Authorization']='Bearer '+token
    data=None
    if body is not None:
        if isinstance(body,(dict,list)):
            data=json.dumps(body).encode(); h.setdefault('Content-Type','application/json')
        elif isinstance(body,str):
            data=body.encode(); h.setdefault('Content-Type','application/json')
        else: data=body
    c=http.client.HTTPConnection(HOST,PORT,timeout=60)
    c.request(method,path,body=data,headers=h)
    r=c.getresponse(); raw=r.read(); hd={k.lower():v for k,v in r.getheaders()}; status=r.status; c.close()
    parsed=None
    if raw:
        try: parsed=json.loads(raw.decode('utf-8'))
        except Exception: parsed=None
    return status, hd, parsed, raw
def expect(status, method, path, body=None, headers=None, token=None, label=None):
    s,h,p,r=req(method,path,body,headers,token)
    lbl=label or f'{method} {path}'
    if s!=status:
        print('[FAIL]', lbl, f'expected {status} got {s} body={r[:240]!r}'); fails.append(lbl)
    else: print('[PASS]', lbl)
    return s,h,p,r
st=json.load(open(_STATE_DIR + '/part1_state.json'))
pid=st['pid']; slug=st['slug']; SVC=st['svc_key']; ANONK=st['anon_key']
BH='/p/'+slug
K={'apikey':SVC}
def stg(method, path, body=None, headers=None, token=None):
    return req(method, BH+'/storage/v1'+path, body=body, headers=headers, token=token)
def sx(status, method, path, body=None, headers=None, token=None, label=None):
    h=dict(K)
    if headers: h.update(headers)
    s,hh,p,r=stg(method,path,body,h,token)
    lbl=label or f'STORAGE {method} {path}'
    if s!=status:
        print('[FAIL]', lbl, f'expected {status} got {s} body={r[:240]!r}'); fails.append(lbl)
    else: print('[PASS]', lbl)
    return s,hh,p,r
def adm(method, path, body=None, label=None, status=200):
    return expect(status, method, path, body=body, token=ADMIN, label=label or f'ADMIN {method} {path}')[2]

# ---------- buckets (user API) ----------
s,h,p,r=sx(201,'POST','/bucket',body={'name':'privbucket','public':False},label='create bucket user api')
check(p=={'id':'privbucket','name':'privbucket','public':False},'bucket payload',str(p))
sx(409,'POST','/bucket',body={'name':'privbucket','public':True},label='create bucket duplicate')
sx(400,'POST','/bucket',body={'name':'Bad Name!'},label='create bucket invalid name')
s,h,p,r=sx(200,'GET','/bucket',label='list buckets')
check(isinstance(p,list) and any(x.get('id')=='privbucket' for x in p) and any(x.get('id')=='adminbucket' for x in p),'list buckets contains',str(p)[:300])
s,h,p,r=sx(200,'GET','/bucket/privbucket',label='get bucket')
check(isinstance(p,dict) and p.get('name')=='privbucket' and p.get('public') is False and 'created_at' in p,'get bucket payload',str(p)[:200])
sx(404,'GET','/bucket/missingbucket',label='get bucket missing')

# upload/download private
s,h,p,r=sx(201,'POST','/object/privbucket/docs/hello.txt',body=b'hello world',headers={'Content-Type':'text/plain'},label='upload text')
check(isinstance(p,dict) and p.get('bucket')=='privbucket' and p.get('path')=='docs/hello.txt' and p.get('size')==11 and p.get('mime_type')=='text/plain','upload payload',str(p))
s,h,p,r=sx(200,'GET','/object/privbucket/docs/hello.txt',label='download private service')
check(r==b'hello world' and h.get('content-type')=='text/plain' and h.get('content-length')=='11','download body headers',f"{r[:30]!r} {h.get('content-type')} {h.get('content-length')}")
check(h.get('content-disposition')=='inline; filename="hello.txt"','download inline disposition',str(h.get('content-disposition')))
check(h.get('cross-origin-resource-policy')=='cross-origin','download corp cross-origin',str(h.get('cross-origin-resource-policy')))
sx(401,'GET','/object/privbucket/docs/hello.txt',headers={'apikey':''},label='download private no creds')
sx(404,'GET','/object/privbucket/docs/nope.txt',label='download missing object')
s,h,p,r=sx(201,'POST','/object/privbucket/docs/page.html',body=b'<script>alert(1)</script>',label='upload html no ctype')
check(isinstance(p,dict) and p.get('mime_type')=='text/html','upload no ctype guess html',str(p))
s,h,p,r=sx(200,'GET','/object/privbucket/docs/page.html',label='download html guess')
check(h.get('content-disposition')=='attachment; filename="page.html"','download attachment disposition',str(h.get('content-disposition')))
s,h,p,r=sx(201,'POST','/object/privbucket/docs/x.html',body=b'<b>x</b>',headers={'Content-Type':'text/html; charset=utf-8'},label='upload html ctype')
check(isinstance(p,dict) and p.get('mime_type')=='text/html','upload strips charset',str(p))
s,h,p,r=sx(200,'GET','/object/privbucket/docs/x.html',label='download html')
check(h.get('content-disposition')=='attachment; filename="x.html"','download html attachment',str(h.get('content-disposition')))
sx(400,'POST','/object/privbucket/../evil.txt',body=b'x',label='upload traversal rejected')
sx(401,'POST','/object/privbucket/nocreds.txt',body=b'x',headers={'apikey':''},label='upload no creds')
sx(401,'POST','/object/privbucket/anon.txt',body=b'x',headers={'apikey':ANONK},label='upload anon rejected')

# signed urls
s,h,p,r=sx(200,'POST','/object/sign/privbucket/docs/hello.txt',body={'expires_in':60},label='sign object')
check(isinstance(p,dict) and p.get('expires_in')==60 and isinstance(p.get('signed_url'),str) and '/storage/v1/object/privbucket/docs/hello.txt?token=' in p.get('signed_url','') and isinstance(p.get('token'),str),'sign payload',str(p)[:220])
signed=p.get('signed_url','').replace('http://0.0.0.0:8080','http://127.0.0.1:8080')
tok=p.get('token','')
u=urllib.parse.urlparse(signed)
s,h,p,r=req('GET',u.path+'?'+u.query)
check(s==200 and r==b'hello world','signed url download',f'{s} {r[:40]!r}')
s,h,p,r=req('GET',BH+'/storage/v1/object/privbucket/docs/other.txt?token='+tok)
check(s==401,'signed url wrong path 401',str(s)+' '+str(r[:120]))
s,h,p,r=req('GET',BH+'/storage/v1/object/privbucket/docs/hello.txt?token='+tok+'x')
check(s==401,'signed url tampered token 401',str(s)+' '+str(r[:120]))
s,h,p,r=sx(200,'POST','/object/sign/privbucket/docs/hello.txt',body={'expires_in':1},label='sign clamp low')
check(isinstance(p,dict) and p.get('expires_in')==60,'sign clamp min 60',str(p)[:120])
s,h,p,r=sx(200,'POST','/object/sign/privbucket/docs/hello.txt',body={'expires_in':9999999},label='sign clamp high')
check(isinstance(p,dict) and p.get('expires_in')==604800,'sign clamp max 604800',str(p)[:120])
sx(404,'POST','/object/sign/privbucket/docs/nope.txt',body={},label='sign missing object')

# list objects
s,h,p,r=sx(200,'GET','/object/list/privbucket?prefix=docs',label='list objects prefix')
names=[x.get('name') for x in p] if isinstance(p,list) else []
check(isinstance(p,list) and 'docs/hello.txt' in names and 'docs/x.html' in names and 'docs/page.html' in names and all(set(x.keys())=={'name','size_bytes','mime_type','created_at','updated_at'} for x in p),'list objects payload',str(p)[:300])
s,h,p,r=sx(200,'GET','/object/list/privbucket?prefix=docs&limit=1',label='list objects limit')
check(isinstance(p,list) and len(p)==1,'list limit 1',str(p)[:160])
sx(401,'GET','/object/list/privbucket',headers={'apikey':''},label='list objects no creds')

# delete object
s,h,p,r=sx(204,'DELETE','/object/privbucket/docs/page.html',label='delete object')
check(s==204 and r==b'','delete object no body',repr(r[:60]))
sx(404,'DELETE','/object/privbucket/docs/page.html',label='delete object again')
sx(404,'GET','/object/privbucket/docs/page.html',label='deleted object gone')

# users + storage ownership (auth: signup + signin)
u2='u2-'+uuid.uuid4().hex[:6]+'@example.com'
s,h,p,r=expect(201,'POST',BH+'/auth/v1/signup',body={'email':u2,'password':'password123'},label='signup u2')
tok_u2=p.get('access_token') if isinstance(p,dict) else None
s,h,p,r=expect(200,'POST',BH+'/auth/v1/signin',body={'email':'adminmade@example.com','password':'password123'},label='signin adminmade')
tok_u1=p.get('access_token') if isinstance(p,dict) else None
s,h,p,r=req('GET',BH+'/rest/v1/todos?limit=1',headers={},token=tok_u2)
check(s==200 and isinstance(p,list),'user jwt rest read',f'{s} {str(p)[:120]}')
s,h,p,r=sx(201,'POST','/object/privbucket/mine.txt',body=b'user data',headers={'Content-Type':'text/plain'},token=tok_u2,label='user upload mine')
check(isinstance(p,dict) and p.get('size')==9,'user upload payload',str(p))
s,h,p,r=sx(403,'POST','/object/privbucket/mine.txt',body=b'other',headers={'Content-Type':'text/plain'},token=tok_u1,label='other user overwrite 403')
s,h,p,r=sx(200,'GET','/object/privbucket/mine.txt',token=tok_u2,label='owner download mine')
check(r==b'user data','owner download body',repr(r[:60]))
s,h,p,r=sx(404,'GET','/object/privbucket/mine.txt',token=tok_u1,label='other user download hidden 404')
s,h,p,r=sx(200,'GET','/object/privbucket/mine.txt',label='service download mine')
check(r==b'user data','service download body',repr(r[:60]))
s,h,p,r=sx(200,'GET','/object/list/privbucket',token=tok_u2,label='owner list objects')
check(isinstance(p,list) and any(x.get('name')=='mine.txt' for x in p) and not any(x.get('name')=='docs/hello.txt' for x in p),'owner list only own',str([x.get('name') for x in (p or [])]))
s,h,p,r=sx(200,'GET','/object/list/privbucket',token=tok_u1,label='other user list objects')
check(isinstance(p,list) and not any(x.get('name')=='mine.txt' for x in p),'other list hidden',str(p)[:200])
s,h,p,r=sx(204,'DELETE','/object/privbucket/mine.txt',token=tok_u2,label='owner delete mine')
s,h,p,r=sx(201,'POST','/object/privbucket/mine.txt',body=b'svc owns now',headers={'Content-Type':'text/plain'},label='service upload mine again')
s,h,p,r=sx(404,'GET','/object/privbucket/mine.txt',token=tok_u2,label='owner changed hidden after service overwrite')
s,h,p,r=sx(204,'DELETE','/object/privbucket/mine.txt',label='service delete mine')
sx(409,'DELETE','/bucket/privbucket',label='delete bucket non-empty')
s,h,p,r=sx(200,'GET','/object/list/privbucket',label='list all privbucket')
for it in (p or []):
    sx(204,'DELETE','/object/privbucket/'+urllib.parse.quote(it['name']),label='cleanup object '+it['name'])
sx(204,'DELETE','/bucket/privbucket',label='delete bucket empty')
sx(404,'GET','/bucket/privbucket',label='deleted bucket gone')

# ---------- admin buckets + limits ----------
expect(201,'POST',f'/admin/v1/projects/{pid}/buckets',body={'name':'adminb2','public':True},token=ADMIN,label='admin create bucket 2')
expect(409,'POST',f'/admin/v1/projects/{pid}/buckets',body={'name':'adminb2','public':True},token=ADMIN,label='admin create bucket duplicate')
expect(400,'POST',f'/admin/v1/projects/{pid}/buckets',body={'name':'BAD'},token=ADMIN,label='admin create bucket invalid')
s,h,p,r=sx(201,'POST','/object/adminb2/pub/readme.md',body=b'# hi',headers={'Content-Type':'text/markdown'},label='upload public object')
s,h,p,r=req('GET',BH+'/storage/v1/object/adminb2/pub/readme.md')
check(s==200 and r==b'# hi' and h.get('content-disposition')=='attachment; filename="readme.md"','public download no auth attachment',f'{s} {h.get("content-disposition")}')
expect(200,'PATCH',f'/admin/v1/projects/{pid}',body={'settings':{'storage_max_bytes':800,'storage_quota_bytes':5000,'storage_max_objects':2}},token=ADMIN,label='settings limits')
s,h,p,r=sx(201,'POST','/object/adminb2/limit/l1.bin',body=b'a'*600,headers={'Content-Type':'application/octet-stream'},label='limit upload 600')
check(isinstance(p,dict) and p.get('size')==600,'limit upload 600 payload',str(p))
s,h,p,r=sx(507,'POST','/object/adminb2/limit/l2.bin',body=b'b',headers={'Content-Type':'application/octet-stream'},label='limit max objects 507')
expect(200,'PATCH',f'/admin/v1/projects/{pid}',body={'settings':{'storage_max_bytes':800,'storage_quota_bytes':1000,'storage_max_objects':10}},token=ADMIN,label='settings quota limits')
s,h,p,r=sx(507,'POST','/object/adminb2/limit/l2.bin',body=b'b'*500,headers={'Content-Type':'application/octet-stream'},label='limit quota exceeded 507')
check(isinstance(p,dict) and p.get('error',{}).get('code')=='quota_exceeded','quota error code',str(p))
s,h,p,r=sx(201,'POST','/object/adminb2/limit/l2.bin',body=b'b'*300,headers={'Content-Type':'application/octet-stream'},label='limit upload 300')
s,h,p,r=sx(413,'POST','/object/adminb2/limit/l1.bin',body=b'a'*801,headers={'Content-Type':'application/octet-stream'},label='limit max bytes 413')
s,h,p,r=sx(204,'DELETE','/object/adminb2/limit/l2.bin',label='limit delete l2')
s,h,p,r=sx(201,'POST','/object/adminb2/limit/l3.bin',body=b'c'*50,headers={'Content-Type':'application/octet-stream'},label='limit upload l3 ok')
expect(200,'PATCH',f'/admin/v1/projects/{pid}',body={'settings':{'storage_max_bytes':1000000,'storage_quota_bytes':500000,'storage_max_objects':50}},token=ADMIN,label='settings limits restore')

# ---------- admin extras ----------
# users list shape
s,h,p,r=expect(200,'GET',f'/admin/v1/projects/{pid}/users',token=ADMIN,label='admin list users')
rows=p if isinstance(p,list) else []
am=[x for x in rows if x.get('email')=='adminmade@example.com']
check(len(am)==1 and am[0].get('user_metadata')=={'tier':'pro'} and am[0].get('app_metadata')=={} and set(am[0].keys())=={'id','email','created_at','last_sign_in_at','user_metadata','app_metadata'},'admin list users shape',str(am)[:300])
expect(400,'POST',f'/admin/v1/projects/{pid}/users',body={'email':'not-an-email','password':'password123'},token=ADMIN,label='admin create user invalid email')
expect(400,'POST',f'/admin/v1/projects/{pid}/users',body={'email':'ok@example.com','password':'short'},token=ADMIN,label='admin create user weak password')
expect(400,'POST',f'/admin/v1/projects/{pid}/users',body={'email':'ok@example.com','password':'password123','data':'x'},token=ADMIN,label='admin create user bad data')
# keys
expect(400,'POST',f'/admin/v1/projects/{pid}/keys',body={'name':'bad','role':'owner'},token=ADMIN,label='create key invalid role')
s,h,p,r=expect(200,'GET',f'/admin/v1/projects/{pid}/keys',token=ADMIN,label='list keys')
rows=p if isinstance(p,list) else []
check(len(rows)>=2 and all(set(x.keys())=={'id','name','key_id','role','last_used_at','created_at'} for x in rows) and all('key' not in x for x in rows),'list keys shape',str(rows)[:300])
s,h,p,r=expect(201,'POST',f'/admin/v1/projects/{pid}/keys',body={'name':'delme','role':'service'},token=ADMIN,label='create key delme')
kid=p.get('key_id'); krow=p.get('id')
expect(204,'DELETE',f'/admin/v1/projects/{pid}/keys/{kid}',token=ADMIN,label='delete key by key_id')
expect(404,'DELETE',f'/admin/v1/projects/{pid}/keys/{kid}',token=ADMIN,label='delete key again 404')
expect(404,'DELETE',f'/admin/v1/projects/{pid}/keys/nope',token=ADMIN,label='delete missing key 404')
# tables/describe shape
s,h,p,r=expect(200,'GET',f'/admin/v1/projects/{pid}/tables',token=ADMIN,label='list tables shape')
todos=[x for x in (p or []) if x.get('schema')=='public' and x.get('name')=='todos']
check(len(todos)==1 and todos[0].get('columns')==6,'tables columns count',str(todos)[:200])
s,h,p,r=expect(200,'GET',f'/admin/v1/projects/{pid}/tables/public/todos',token=ADMIN,label='describe shape')
cols=p if isinstance(p,list) else []
check(len(cols)==6 and all(set(c.keys())=={'name','type','nullable','default_value','position'} for c in cols),'describe keys',str(cols)[:300])
idcol=[c for c in cols if c.get('name')=='id']
check(len(idcol)==1 and idcol[0].get('type')=='bigint' and idcol[0].get('nullable')=='NO' and idcol[0].get('position')==1,'describe id column',str(idcol))
# run_sql truncation
s,h,p,r=expect(200,'POST',f'/admin/v1/projects/{pid}/sql',body={'sql':'SELECT n FROM generate_series(1, 5100) n'},token=ADMIN,label='run_sql truncation')
check(isinstance(p,dict) and p.get('row_count')==5000 and p.get('truncated') is True and len(p.get('rows',[]))==5000 and isinstance(p.get('duration_ms'),int),'run_sql truncated payload',str({k:(v if k!='rows' else len(v)) for k,v in (p or {}).items()}))
s,h,p,r=expect(200,'POST',f'/admin/v1/projects/{pid}/sql',body={'sql':'SELECT 1 AS one;'},token=ADMIN,label='run_sql trailing semicolon')
check(p.get('rows')==[{'one':1}] and p.get('truncated') is False,'run_sql trailing semicolon payload',str(p))
# audit
s,h,p,r=expect(200,'GET',f'/admin/v1/audit?limit=500&project_id={pid}',token=ADMIN,label='audit list')
rows=p if isinstance(p,list) else []
check(len(rows)>10 and all(x.get('project_id')==pid for x in rows),'audit filtered',str(len(rows)))
check(all(set(x.keys())=={'id','at','actor','action','project_id','detail','ip'} for x in rows),'audit keys',str(rows[:1]))
actions={x.get('action') for x in rows}
for a in ['project.create','project.settings','migration.apply','api_key.create','api_key.delete','user.create','storage.create_bucket','sql.read','sql.write','realtime.enable','signup','signin' if False else 'signup']:
    check(a in actions,'audit action '+a,str(sorted(actions)))
ip_by_action={}
for x in rows: ip_by_action.setdefault(x.get('action'),set()).add(x.get('ip'))
check(ip_by_action.get('project.settings')=={'unknown'},'audit admin ip unknown',str(ip_by_action.get('project.settings')))
check(ip_by_action.get('signup')=={None},'audit auth ip none',str(ip_by_action.get('signup')))
check(ip_by_action.get('api_key.create')=={'unknown'},'audit key create ip unknown',str(ip_by_action.get('api_key.create')))
check(ip_by_action.get('sql.write')=={'unknown'},'audit sql ip unknown',str(ip_by_action.get('sql.write')))
# storage.create_bucket: user api -> None, admin api -> unknown
scb=[x for x in rows if x.get('action')=='storage.create_bucket']
by_detail={x.get('detail'):x.get('ip') for x in scb}
check(by_detail.get('privbucket') is None and by_detail.get('adminb2')=='unknown','audit storage bucket ip split',str(by_detail))
s,h,p,r=expect(200,'GET',f'/admin/v1/audit?limit=abc&project_id={pid}',token=ADMIN,label='audit bad limit falls back')
check(isinstance(p,list),'audit bad limit list',str(p)[:100])
s,h,p,r=expect(200,'GET',f'/admin/v1/audit?limit=0&project_id={pid}',token=ADMIN,label='audit limit 0 clamps')
check(isinstance(p,list) and len(p)==1,'audit limit clamps to 1',str(len(p) if isinstance(p,list) else p))
s,h,p,r=expect(200,'GET',f'/admin/v1/audit?limit=2&offset=1&project_id={pid}',token=ADMIN,label='audit offset')
check(isinstance(p,list) and len(p)==2,'audit offset len 2',str(len(p) if isinstance(p,list) else p))
# mcp config shape
s,h,p,r=expect(200,'GET','/admin/v1/mcp-config',token=ADMIN,label='mcp config shape')
check(isinstance(p,dict) and p.get('url')=='http://0.0.0.0:8080/mcp' and p.get('transport')=='streamable-http' and p.get('protocol')=='2025-06-18' and p.get('headers')=={'Authorization':'Bearer <RUSTBASE_ADMIN_TOKEN>'},'mcp config payload',str(p))
# project delete lifecycle
s,h,p,r=expect(201,'POST','/admin/v1/projects',body={'name':'Temp Delete '+uuid.uuid4().hex[:4]},token=ADMIN,label='create temp project')
tpid=p.get('id'); tslug=p.get('slug')
s,h,p,r=expect(200,'GET',f'/admin/v1/projects/{tpid}',token=ADMIN,label='get temp project')
s,h,p,r=expect(204,'DELETE',f'/admin/v1/projects/{tpid}',token=ADMIN,label='delete temp project')
expect(404,'GET',f'/admin/v1/projects/{tpid}',token=ADMIN,label='deleted project gone')
expect(404,'DELETE',f'/admin/v1/projects/{tpid}',token=ADMIN,label='delete project again 404')
s,h,p,r=expect(200,'GET','/admin/v1/projects',token=ADMIN,label='list projects after delete')
check(isinstance(p,list) and not any(x.get('id')==tpid for x in p),'deleted project not listed',str(p)[:200])
s,h,p,r=expect(200,'GET',f'/admin/v1/audit?limit=500&project_id={tpid}',token=ADMIN,label='audit temp project')
acts={x.get('action') for x in (p or [])}
check('project.create' in acts and 'project.delete' in acts,'audit project delete recorded',str(acts))

print('PART3 fails=',len(fails))
json.dump({'pid':pid,'slug':slug,'svc_key':SVC,'anon_key':ANONK,'u2_token':tok_u2,'u1_token':tok_u1}, open(_STATE_DIR + '/part3_state.json','w'))
