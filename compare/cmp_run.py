#!/usr/bin/env python3
import sys, json, importlib
from cmp_core import *

def main():
    phase = sys.argv[1]
    mod = importlib.import_module('cmp_' + phase)
    servers = [Server('blood', '127.0.0.1', 8080), Server('rust', '127.0.0.1', 8081)]
    for svr in servers:
        if phase == 's1':
            pass
        else:
            st = json.load(open(WORK + '/cmp_state_' + svr.label + '.json'))
            for k, v in st.items():
                setattr(svr, k, v)
            if st.get('slug'): svr.reg(st['slug'], '<SLUG>')
            if st.get('pid'): svr.reg(st['pid'], '<PID>')
            if st.get('svc'): svr.reg(st['svc'], '<SVCKEY>')
            if st.get('anon'): svr.reg(st['anon'], '<ANONKEY>')
            if st.get('svc_kid'): svr.reg(st['svc_kid'], '<SVCKID>')
            if st.get('anon_kid'): svr.reg(st['anon_kid'], '<ANONKID>')
            svr.reg('Compare Blood' if svr.label == 'blood' else 'Compare Rust', '<NAME>')
            svr.reg('Temp Blood' if svr.label == 'blood' else 'Temp Rust', '<NAME2>')
        try:
            mod.run(svr)
        except Exception as e:
            import traceback
            tb = traceback.format_exc()[-1500:]
            svr.obs.append({'step': 'RUNNER ERROR', 'err': tb})
            print('RUNNER ERROR', svr.label, tb)
        if phase == 's1':
            if hasattr(svr, 'pid'):
                st = {'pid': svr.pid, 'slug': svr.slug, 'svc': svr.svc, 'anon': svr.anon, 'svc_kid': svr.svc_kid, 'anon_kid': getattr(svr, 'anon_kid', '')}
                json.dump(st, open(WORK + '/cmp_state_' + svr.label + '.json', 'w'))
            else:
                print('no pid for', svr.label)
        else:
            st = json.load(open(WORK + '/cmp_state_' + svr.label + '.json'))
            if getattr(svr, 'user_tok', None): st['user_tok'] = svr.user_tok
            if getattr(svr, 'user_ref', None): st['user_ref'] = svr.user_ref
            json.dump(st, open(WORK + '/cmp_state_' + svr.label + '.json', 'w'))
    # compare
    a, b = servers[0].obs, servers[1].obs
    diffs = []
    maxlen = max(len(a), len(b))
    for i in range(maxlen):
        if i >= len(a): diffs.append((i, '<missing blood>', b[i])); continue
        if i >= len(b): diffs.append((i, a[i], '<missing rust>')); continue
        ja = json.dumps(a[i], sort_keys=True, ensure_ascii=False)
        jb = json.dumps(b[i], sort_keys=True, ensure_ascii=False)
        if ja != jb:
            diffs.append((i, a[i], b[i]))
    out = {'phase': phase, 'steps': len(a), 'diffs': len(diffs), 'observations': {'blood': a, 'rust': b}}
    json.dump(out, open(WORK + '/cmp_result_' + phase + '.json', 'w'), ensure_ascii=False, indent=1)
    print('PHASE', phase, 'steps', len(a), 'diffs', len(diffs))
    for i, x, y in diffs[:40]:
        name = (x.get('step') if isinstance(x, dict) else '?') or '?'
        print('--- diff #%d [%s]' % (i, name))
        print('  blood:', json.dumps(x, ensure_ascii=False)[:700])
        print('  rust :', json.dumps(y, ensure_ascii=False)[:700])
    return 0 if not diffs else 1

if __name__ == '__main__':
    sys.exit(main())
