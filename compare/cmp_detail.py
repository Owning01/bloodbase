import json
import os
d = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'cmp_result_s3.json')))
a = d['observations']['blood']; b = d['observations']['rust']
def walk(x, y, path=''):
    if type(x) != type(y): return [(path, x, y)]
    if isinstance(x, dict):
        out = []
        for k in sorted(set(x) | set(y)):
            if k not in x or k not in y: out.append((path + '.' + k, x.get(k, '<missing>'), y.get(k, '<missing>')))
            else: out += walk(x[k], y[k], path + '.' + k)
        return out
    if isinstance(x, list):
        if len(x) != len(y): return [(path + ' len', len(x), len(y))]
        out = []
        for i, (p, q) in enumerate(zip(x, y)): out += walk(p, q, path + '[%d]' % i)
        return out
    if x != y: return [(path, x, y)]
    return []
for i in (0,1):
    pass
for idx in range(min(len(a), len(b))):
    if json.dumps(a[idx], sort_keys=True) != json.dumps(b[idx], sort_keys=True):
        diffs = walk(a[idx], b[idx])
        print('==== #%d %s' % (idx, a[idx].get('step')))
        for p, x, y in diffs[:12]:
            print('  ', p, '\n     B:', repr(x)[:220], '\n     R:', repr(y)[:220])
