from cmp_core import *

def run(svr):
    def R(step, method, path, body=None, headers=None, token=None, hdrs=(), sha=False):
        return rec(svr, step, svr.req(method, path, body=body, headers=headers, token=token), hdrs=hdrs, raw_sha=sha)
    B = '/p/' + svr.slug
    K = {'apikey': svr.svc}
    def A(step, method, sub, body=None, token=None, headers=None, hdrs=()):
        h = dict(K); h.update(headers or {})
        return R(step, method, B + '/auth/v1' + sub, body=body, headers=h, token=token, hdrs=hdrs)
    def S(step, method, sub, body=None, token=None, headers=None, hdrs=(), sha=False):
        h = dict(K); h.update(headers or {})
        return R(step, method, B + '/storage/v1' + sub, body=body, headers=h, token=token, hdrs=hdrs, sha=sha)
    def RS(step, method, sub, body=None, token=None, headers=None, hdrs=(), label_k=None):
        h = dict(K); h.update(headers or {})
        return R(step, method, B + '/rest/v1' + sub, body=body, headers=h, token=token, hdrs=hdrs)
    def RT(step, method, sub, body=None, headers=None, hdrs=()):
        return R(step, method, B + '/rest/v1' + sub, body=body, headers=headers, hdrs=hdrs)

    # ---------- auth (19 calls max in auth group) ----------
    A('auth health', 'GET', '/health')
    A('signup bad body', 'POST', '/signup', body={'email': 'x'})
    res = A('signup ok', 'POST', '/signup', body={'email': 'Cmp1@Example.com', 'password': 'password123', 'data': {'tier': 'free'}})
    t1 = res[2]; svr.tok1 = t1['access_token']; svr.ref1 = t1['refresh_token']
    svr.reg(svr.tok1, '<JWT1>'); svr.reg(svr.ref1, '<REF1>'); svr.obs.pop(); rec(svr, 'signup ok', res)
    A('signup duplicate', 'POST', '/signup', body={'email': 'cmp1@example.com', 'password': 'password123'})
    A('signin wrong password', 'POST', '/signin', body={'email': 'cmp1@example.com', 'password': 'wrongpassword'})
    A('signin unknown email', 'POST', '/signin', body={'email': 'nobody@example.com', 'password': 'password123'})
    res = A('signin ok', 'POST', '/signin', body={'email': 'cmp1@example.com', 'password': 'password123'})
    t2 = res[2]; svr.tok1 = t2['access_token']; svr.ref1 = t2['refresh_token']
    svr.reg(svr.tok1, '<JWT1>'); svr.reg(svr.ref1, '<REF1>'); svr.obs.pop(); rec(svr, 'signin ok', res)
    A('get user', 'GET', '/user', token=svr.tok1)
    A('get user no token', 'GET', '/user')
    A('patch user data', 'PATCH', '/user', token=svr.tok1, body={'data': {'tier': 'pro', 'n': 2}})
    A('patch user password missing current', 'PATCH', '/user', token=svr.tok1, body={'password': 'newpassword123'})
    A('patch user password wrong current', 'PATCH', '/user', token=svr.tok1, body={'password': 'newpassword123', 'current_password': 'wrongwrong'})
    A('patch user password weak', 'PATCH', '/user', token=svr.tok1, body={'password': 'short', 'current_password': 'password123'})
    res = A('patch user password ok', 'PATCH', '/user', token=svr.tok1, body={'password': 'newpassword123', 'current_password': 'password123'})
    svr.reg(svr.tok1, '<JWT1>'); svr.reg(svr.ref1, '<REF1>')
    A('get user old token after password change', 'GET', '/user', token=svr.tok1)
    A('refresh old after password change', 'POST', '/refresh', body={'refresh_token': svr.ref1})
    A('signin old password', 'POST', '/signin', body={'email': 'cmp1@example.com', 'password': 'password123'})
    res = A('signin new password', 'POST', '/signin', body={'email': 'cmp1@example.com', 'password': 'newpassword123'})
    tt = res[2]; svr.tok1 = tt['access_token']; svr.ref1 = tt['refresh_token']
    svr.user_tok = tt['access_token']; svr.user_ref = tt['refresh_token']
    svr.reg(svr.tok1, '<JWT1>'); svr.reg(svr.ref1, '<REF1>'); svr.obs.pop(); rec(svr, 'signin new password', res)
    res = A('refresh ok', 'POST', '/refresh', body={'refresh_token': svr.ref1})
    tr = res[2]; svr.tok1 = tr['access_token']; newref = tr['refresh_token']
    svr.reg(svr.tok1, '<JWT2>'); svr.reg(newref, '<REF2>'); svr.obs.pop(); rec(svr, 'refresh ok', res)
    A('refresh reuse', 'POST', '/refresh', body={'refresh_token': svr.ref1})
    svr.reg(newref, '<REF2>')
    svr.newref = newref
    svr.reg(svr.tok1, '<JWT2>')
    json.dump({'tok1': svr.tok1, 'newref': newref}, open(WORK + '/cmp_auth_' + svr.label + '.json', 'w'))


