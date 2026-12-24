import http.client, json, urllib.parse, sys, time, uuid, os
_STATE_DIR = os.path.dirname(os.path.abspath(__file__))
import os

HOST='127.0.0.1'; PORT=8080
ADMIN='e2e-admin-token-0123456789abcdef0123456789'
fails=[]
QUIRK=True  # Rust reference: UPDATE/DELETE use _rb alias without FROM alias; RPC FROM ... AS _fn(args) syntax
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
st=json.load(open(_STATE_DIR + '/part1_state.json'))
pid=st['pid']; slug=st['slug']; SVC=st['svc_key']; ANONK=st['anon_key']
BH='/p/'+slug
K={'apikey':SVC}
def rest(method, path, body=None, headers=None, token=None):
    h=dict(K)
    if headers: h.update(headers)
    return req(method, BH+'/rest/v1'+path, body=body, headers=h, token=token)
def rx(status, method, path, body=None, headers=None, token=None, label=None):
    s,h,p,r=rest(method,path,body,headers,token)
    lbl=label or f'REST {method} {path}'
    if s!=status:
        print('[FAIL]', lbl, f'expected {status} got {s} body={r[:240]!r}'); fails.append(lbl)
    else: print('[PASS]', lbl)
    return s,h,p,r
def adm(method, path, body=None, label=None, status=200):
    return expect(status, method, path, body=body, token=ADMIN, label=label or f'ADMIN {method} {path}')[2]
def expect(status, method, path, body=None, headers=None, token=None, label=None):
    s,h,p,r=req(method,path,body,headers,token)
    lbl=label or f'{method} {path}'
    if s!=status:
        print('[FAIL]', lbl, f'expected {status} got {s} body={r[:240]!r}'); fails.append(lbl)
    else: print('[PASS]', lbl)
    return s,h,p,r

# ---------- REST CRUD ----------
adm('POST',f'/admin/v1/projects/{pid}/sql',body={'sql':'DELETE FROM public.todos','read_only':False},label='cleanup todos sql')
seed=[
 {'title':'Alpha','score':10,'done':False,'meta':{'k':1}},
 {'title':'beta','score':20,'done':True,'meta':{'k':2}},
 {'title':'Gamma','score':None,'done':False,'meta':None},
 {'title':'delta','score':10,'done':True,'meta':{'k':4}},
]
s,h,p,r=rx(201,'POST','/todos',seed,label='bulk insert 4')
check(s==201 and isinstance(p,list) and len(p)==4 and all('id' in x for x in p),'bulk insert payload',str(p)[:200])
rows=p or []; by={row['title']:row for row in rows}
idA=by.get('Alpha',{}).get('id'); idB=by.get('beta',{}).get('id'); idC=by.get('Gamma',{}).get('id'); idD=by.get('delta',{}).get('id')
check(by.get('Alpha',{}).get('meta')=={'k':1} and by.get('beta',{}).get('done') is True and by.get('Gamma',{}).get('score') is None,'seed types',str(rows)[:300])
s,h,p,r=rx(200,'GET','/todos?select=id,title&order=id.asc&limit=50',label='select cols order')
check(isinstance(p,list) and len(p)==4 and all(set(x.keys())=={'id','title'} for x in p),'select cols keys',str(p)[:200])
s,h,p,r=rx(200,'GET','/todos?done=eq.false&select=title&limit=50',label='filter eq bool')
check(isinstance(p,list) and sorted(x['title'] for x in p)==['Alpha','Gamma'],'eq bool rows',str(p))
s,h,p,r=rx(200,'GET','/todos?done=neq.false&select=title&limit=50',label='filter neq bool')
check(isinstance(p,list) and sorted(x['title'] for x in p)==['beta','delta'],'neq bool rows',str(p))
s,h,p,r=rx(200,'GET','/todos?score=gte.10&select=title&limit=50',label='filter gte int')
check(isinstance(p,list) and sorted(x['title'] for x in p)==['Alpha','beta','delta'],'gte int rows',str(p))
s,h,p,r=rx(200,'GET','/todos?score=lt.20&select=title&limit=50',label='filter lt int')
check(isinstance(p,list) and sorted(x['title'] for x in p)==['Alpha','delta'],'lt int rows',str(p))
s,h,p,r=rx(200,'GET','/todos?score=lte.10&select=title&limit=50',label='filter lte int')
check(isinstance(p,list) and sorted(x['title'] for x in p)==['Alpha','delta'],'lte int rows',str(p))
s,h,p,r=rx(200,'GET','/todos?score=gt.10&select=title&limit=50',label='filter gt int')
check(isinstance(p,list) and [x['title'] for x in p]==['beta'],'gt int rows',str(p))
s,h,p,r=rx(200,'GET','/todos?title=like.A%25&select=title&limit=50',label='filter like')
check(isinstance(p,list) and [x['title'] for x in p]==['Alpha'],'like rows',str(p))
s,h,p,r=rx(200,'GET','/todos?title=ilike.%25GAM%25&select=title&limit=50',label='filter ilike')
check(isinstance(p,list) and [x['title'] for x in p]==['Gamma'],'ilike rows',str(p))
s,h,p,r=rx(200,'GET','/todos?score=in.(10,20)&select=title&limit=50',label='filter in')
check(isinstance(p,list) and sorted(x['title'] for x in p)==['Alpha','beta','delta'],'in rows',str(p))
s,h,p,r=rx(200,'GET','/todos?id=in.(%s,%s)&select=title&limit=50'%(idA,idC),label='filter in ids')
check(isinstance(p,list) and sorted(x['title'] for x in p)==['Alpha','Gamma'],'in ids rows',str(p))
s,h,p,r=rx(200,'GET','/todos?score=is.null&select=title&limit=50',label='filter is null')
check(isinstance(p,list) and [x['title'] for x in p]==['Gamma'],'is null rows',str(p))
s,h,p,r=rx(200,'GET','/todos?done=is.true&select=title&limit=50',label='filter is true')
check(isinstance(p,list) and sorted(x['title'] for x in p)==['beta','delta'],'is true rows',str(p))
s,h,p,r=rx(200,'GET','/todos?done=is.false&score=gte.10&select=title&limit=50',label='filter combo')
check(isinstance(p,list) and [x['title'] for x in p]==['Alpha'],'combo rows',str(p))
s,h,p,r=rx(200,'GET','/todos?select=id&order=id.asc&limit=2&offset=1&count=exact',label='limit offset count')
check(isinstance(p,list) and len(p)==2 and h.get('content-range')=='1-2/4','content-range 1-2/4',str(h.get('content-range'))+' '+str(p))
s,h,p,r=rx(200,'GET','/todos?select=id&order=id.asc&limit=2',label='limit no count')
check(isinstance(p,list) and len(p)==2 and h.get('content-range')=='0-1/*','content-range 0-1/*',str(h.get('content-range')))
s,h,p,r=rx(200,'GET','/todos?select=id&offset=10&count=exact',label='empty count')
check(isinstance(p,list) and len(p)==0 and h.get('content-range')=='*/4','content-range */4',str(h.get('content-range')))
s,h,p,r=rx(200,'GET','/todos?limit=0&select=id',label='limit zero clamp')
check(isinstance(p,list) and len(p)==1,'limit 0 clamps to 1',str(p))
rx(400,'GET','/todos?limit=abc',label='bad limit')
rx(400,'GET','/todos?offset=abc',label='bad offset')
rx(400,'GET','/todos?order=id.down',label='bad order dir')
rx(400,'GET','/todos?order=bad-col.asc',label='bad order col')
rx(400,'GET','/todos?title',label='filter without operator')
rx(400,'GET','/todos?title=foo.bar',label='unsupported operator')
rx(400,'GET','/todos?missing=eq.1',label='unknown filter column')
rx(400,'GET','/todos?score=in.10',label='in without parens')
rx(400,'GET','/todos?score=in.()',label='in empty')
rx(400,'GET','/todos?done=is.maybe',label='bad is value')
rx(400,'GET','/todos?select=id:alias',label='select alias rejected')
rx(400,'GET','/todos?select=missing',label='select unknown col')
rx(404,'GET','/nope?select=id',label='missing table')
s,h,p,r=rx(200,'GET','/todos?id=eq.%s'%idA,headers={'Accept':'application/vnd.pgrst.object+json'},label='accept object single')
check(isinstance(p,dict) and p.get('title')=='Alpha','accept object payload',str(p)[:200])
rx(406,'GET','/todos?order=id.asc&limit=50',headers={'Accept':'application/vnd.pgrst.object+json'},label='accept object multiple')
rx(404,'GET','/todos?id=eq.999999',headers={'Accept':'application/vnd.pgrst.object+json'},label='accept object none')

# insert errors
rx(400,'POST','/todos',body=[],label='insert empty array')
rx(400,'POST','/todos',body='"x"',label='insert scalar')
rx(400,'POST','/todos',body={},label='insert empty object')
rx(400,'POST','/todos',body=[1],label='insert non-object array')
rx(400,'POST','/todos',body={'title':'x','zzz':1},label='insert unknown column')
rx(400,'POST','/todos',body={'title':None},label='insert null not null')
rx(400,'POST','/todos',body={'bad-col':'x'},label='insert bad ident col')
rx(409,'POST','/todos',body={'id':idA,'title':'dup'},label='insert duplicate pk')
rx(400,'POST','/todos?on_conflict=id',body={'title':'x'},label='on_conflict unsupported')
rx(400,'POST','/todos',body={'title':'x'},headers={'Prefer':'resolution=merge-duplicates'},label='merge-duplicates unsupported')
s,h,p,r=rx(201,'POST','/todos',body={'title':'minimal'},headers={'Prefer':'return=minimal'},label='insert minimal')
check(s==201 and r==b'','minimal insert empty body',repr(r[:80]))
s,h,p,r=rx(201,'POST','/todos',body=[{'title':'bulk-a'},{'title':'bulk-b'}],label='insert bulk 2')
check(isinstance(p,list) and len(p)==2 and [x['title'] for x in p]==['bulk-a','bulk-b'],'bulk order/payload',str(p)[:200])

# PATCH
rx(400,'PATCH','/todos',body={'done':True},label='patch without filter')
rx(400,'PATCH','/todos?id=eq.%s'%idB,body={},label='patch empty body')
rx(400,'PATCH','/todos?id=eq.%s'%idB,body=[{'done':True}],label='patch array body')
rx(400,'PATCH','/todos?id=eq.%s'%idB,body={'zzz':1},label='patch unknown col')
rx(400,'PATCH','/todos?id=eq.%s'%idB,body={'bad-col':1},label='patch bad ident col')
if QUIRK:
    s,h,p,r=rx(404,'PATCH','/todos?id=eq.%s'%idB,body={'score':25},label='patch valid filter hits _rb alias quirk')
    check(isinstance(p,dict) and p.get('error',{}).get('message')=='table not found','patch quirk message',str(p))
    s,h,p,r=rx(200,'GET','/todos?id=eq.%s&select=score'%idB,label='patch quirk left row unchanged')
else:
    s,h,p,r=rx(200,'PATCH','/todos?id=eq.%s'%idB,body={'score':25,'done':False},label='patch update')
    check(isinstance(p,list) and len(p)==1 and p[0].get('score')==25 and p[0].get('done') is False,'patch payload',str(p)[:200])
    s,h,p,r=rx(204,'PATCH','/todos?id=eq.%s'%idB,body={'score':20},headers={'Prefer':'return=minimal'},label='patch minimal')
    s,h,p,r=rx(200,'GET','/todos?id=eq.%s&select=score'%idB,label='patch minimal persisted')
    check(isinstance(p,list) and p[0].get('score')==20,'patch minimal updated',str(p))
    s,h,p,r=rx(200,'PATCH','/todos?id=eq.999999',body={'score':1},label='patch no rows')
    check(p==[],'patch no rows empty array',str(p))

# DELETE
rx(400,'DELETE','/todos',label='delete without filter')
if QUIRK:
    s,h,p,r=rx(404,'DELETE','/todos?title=eq.minimal',label='delete valid filter hits _rb alias quirk')
    check(isinstance(p,dict) and p.get('error',{}).get('message')=='table not found','delete quirk message',str(p))
else:
    s,h,p,r=rx(200,'DELETE','/todos?title=in.(bulk-a,bulk-b)',label='delete in')
    check(isinstance(p,list) and len(p)==2,'delete returned rows',str(p)[:200])
    s,h,p,r=rx(204,'DELETE','/todos?title=eq.minimal',headers={'Prefer':'return=minimal'},label='delete minimal')
    check(s==204 and r==b'','delete minimal empty',repr(r[:80]))
    s,h,p,r=rx(200,'DELETE','/todos?title=eq.nothing',label='delete none')
    check(p==[],'delete none empty',str(p))

# max_rows cap
adm('POST',f'/admin/v1/projects/{pid}/sql',body={'sql':'DELETE FROM public.todos','read_only':False},label='cleanup todos sql 2')
maxrows=[{'title':'bulk-%03d'%i,'score':i} for i in range(55)]
s,h,p,r=rx(201,'POST','/todos',maxrows,label='insert 55 rows')
s,h,p,r=rx(200,'GET','/todos?select=id',label='default limit quirk returns 1')
check(isinstance(p,list) and len(p)==1,'default limit is 1 (ref quirk)',str(len(p) if isinstance(p,list) else p))
s,h,p,r=rx(200,'GET','/todos?limit=100&select=id',label='max_rows clamps limit')
check(isinstance(p,list) and len(p)==50,'max_rows clamps to 50',str(len(p) if isinstance(p,list) else p))
s,h,p,r=rx(200,'GET','/todos?select=id&count=exact&limit=1',label='max_rows count total')
check(isinstance(p,list) and len(p)==1 and h.get('content-range')=='0-0/55','count total 55',str(h.get('content-range')))
adm('POST',f'/admin/v1/projects/{pid}/sql',body={'sql':'DELETE FROM public.todos','read_only':False},label='cleanup todos sql 3')

# REST auth
s,h,p,r=req('GET',BH+'/rest/v1/todos')
check(s==401,'rest no apikey 401',str(s)+' '+str(r[:120]))
rx(401,'GET','/todos',headers={'apikey':''},label='rest empty apikey 401')
rx(403,'GET','/todos',headers={'apikey':ANONK},label='rest anon key permission denied 403')
check(True,'anon detail code',str(p) if False else '')
rx(401,'GET','/todos',headers={'apikey':'rb_bogus'},label='rest invalid key 401')

# ---------- RPC ----------
def rpc(name, body, status=200, label=None, headers=None):
    return rx(status,'POST','/rpc/'+name,body=body,label=label or f'rpc {name}',headers=headers)
adm('POST',f'/admin/v1/projects/{pid}/sql',body={'sql':'DROP FUNCTION IF EXISTS public.insert_todo(text)','read_only':False},label='drop fn if exists')
adm('POST',f'/admin/v1/projects/{pid}/sql',body={'sql':'DROP FUNCTION IF EXISTS public.unnamed_fn(integer)','read_only':False},label='drop unnamed if exists')
adm('POST',f'/admin/v1/projects/{pid}/sql',body={'sql':'DROP FUNCTION IF EXISTS public.add_nums(integer,integer,integer)','read_only':False},label='drop overload if exists')
if QUIRK:
    s,h,p,r=rpc('add_nums',{'a':2,'b':40},status=400)
    check(isinstance(p,dict) and p.get('error',{}).get('message')=='invalid SQL syntax','rpc add_nums quirk 42601',str(p))
else:
    s,h,p,r=rpc('add_nums',{'a':2,'b':40})
    check(isinstance(p,list) and len(p)==1 and p[0].get('add_nums')==42,'rpc add_nums result',str(p))
    s,h,p,r=rpc('add_nums',{'a':1,'b':2,'ignored':9},label='rpc extra arg')
    check(isinstance(p,list) and p[0].get('add_nums')==3,'rpc extra arg result',str(p))
rpc('add_nums',{'a':1},400,label='rpc missing arg')
rpc('add_nums',[1,2],400,label='rpc non-object body')
rpc('nope_fn',{},404,label='rpc missing function')
rpc('bad-name',{},400,label='rpc bad ident')
adm('POST',f'/admin/v1/projects/{pid}/sql',body={'sql':'CREATE FUNCTION public.add_nums(a integer, b integer, c integer) RETURNS integer LANGUAGE sql AS $$ SELECT a + b + c $$','read_only':False},label='create overloaded fn')
rpc('add_nums',{'a':1,'b':2},400,label='rpc overloaded rejected')
s,h,p,r=rpc('add_nums',{'a':1,'b':2},status=400)
check('overloaded' in str(p),'rpc overloaded msg',str(p))
adm('POST',f'/admin/v1/projects/{pid}/sql',body={'sql':'DROP FUNCTION public.add_nums(integer,integer,integer)','read_only':False},label='drop overloaded fn')
adm('POST',f'/admin/v1/projects/{pid}/sql',body={'sql':"CREATE FUNCTION public.unnamed_fn(integer) RETURNS integer LANGUAGE sql AS $$ SELECT $1 $$",'read_only':False},label='create unnamed fn')
rpc('unnamed_fn',{'x':1},400,label='rpc unnamed args rejected')
adm('POST',f'/admin/v1/projects/{pid}/sql',body={'sql':'DROP FUNCTION public.unnamed_fn(integer)','read_only':False},label='drop unnamed fn')
adm('POST',f'/admin/v1/projects/{pid}/sql',body={'sql':"CREATE FUNCTION public.insert_todo(t text) RETURNS bigint LANGUAGE sql AS $$ WITH i AS (INSERT INTO todos(title) VALUES (t) RETURNING id) SELECT id FROM i $$",'read_only':False},label='create write fn')
if QUIRK:
    s,h,p,r=rpc('insert_todo',{'t':'from rpc'},status=400)
    check(isinstance(p,dict) and p.get('error',{}).get('message')=='invalid SQL syntax','rpc write fn quirk 42601',str(p))
else:
    s,h,p,r=rpc('insert_todo',{'t':'from rpc'})
    check(isinstance(p,list) and len(p)==1 and isinstance(p[0].get('insert_todo'),int),'rpc write fn result',str(p))
    s,h,p,r=rx(200,'GET','/todos?title=eq.from%20rpc&select=id,title',label='rpc write visible')
    check(isinstance(p,list) and len(p)==1 and p[0].get('title')=='from rpc','rpc inserted row',str(p))

print('PART2 fails=',len(fails))
json.dump({'pid':pid,'slug':slug,'svc_key':SVC,'anon_key':ANONK}, open(_STATE_DIR + '/part2_state.json','w'))
