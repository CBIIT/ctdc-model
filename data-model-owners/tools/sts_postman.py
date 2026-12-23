#!/usr/bin/env python3
"""Build the STS v2 Postman collection from the bento-sts source.

Reads the FastAPI route definitions in CBIIT/bento-sts-monorepo (backend/src/bento_sts)
without running the service, and writes a Postman v2.1 collection with one request per
GET route, grouped by tag, plus Prod and Local environments. Rebuild it when STS adds or
changes routes.

  git clone --depth 1 https://github.com/CBIIT/bento-sts-monorepo
  python3 sts_postman.py bento-sts-monorepo/backend/src/bento_sts --out sts-postman/
"""
import argparse, ast, json, os, re, uuid
from pathlib import Path

# Example values, all CTDC. Change them in Postman's collection variables.
VARIABLES = {
    'modelHandle': 'CTDC', 'versionString': '4.10.0', 'nodeHandle': 'diagnosis', 'propHandle': 'ctep_disease_term',
    'termValue': 'AIDS-related Kaposi sarcoma', 'cdeId': '16476366', 'cdeVersion': '1', 'useNullCde': 'false',
    'edpOrigin': 'CRDC', 'edpId': 'CRDC0010', 'edpVersion': '2', 'cdeOrigin': 'caDSR', 'nanoid': '0wNzGF',
    'tagKey': 'Category', 'tagValue': 'clinical', 'property': 'ctep_disease_term', 'skip': '0', 'limit': '20',
}
# route parameter -> collection variable
PARAM_VARS = {'modelHandle': 'modelHandle', 'versionString': 'versionString', 'nodeHandle': 'nodeHandle',
              'propHandle': 'propHandle', 'termValue': 'termValue', 'id': 'nanoid', 'key': 'tagKey', 'value': 'tagValue',
              'model': 'modelHandle', 'property': 'property', 'version': 'versionString', 'use_null_cde': 'useNullCde',
              'originName': 'edpOrigin', 'originId': 'edpId', 'originVersion': 'edpVersion'}
# per-route overrides, keyed by the path before its first parameter
ROUTE_VARS = {'/terms/cde-pvs/': {'id': 'cdeId', 'version': 'cdeVersion'}}
SKIP_ROUTES = {'/admin/cache/clear'}  # admin only


def kw(call, name):
    for k in call.keywords:
        if k.arg == name:
            return k.value


def routes(src):
    out = []
    for fn in sorted(os.listdir(os.path.join(src, 'routers'))):
        if not fn.endswith('.py'):
            continue
        tree = ast.parse(open(os.path.join(src, 'routers', fn)).read())
        prefix, tags = '', []
        for n in tree.body:
            if isinstance(n, ast.Assign) and isinstance(n.value, ast.Call) and getattr(n.value.func, 'id', '') == 'APIRouter':
                p = kw(n.value, 'prefix'); prefix = p.value if isinstance(p, ast.Constant) else ''
                t = kw(n.value, 'tags'); tags = [e.value for e in t.elts] if t else []
        for n in tree.body:
            if not isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)):
                continue
            for d in n.decorator_list:
                if not (isinstance(d, ast.Call) and getattr(d.func, 'attr', '') == 'get'):
                    continue
                path = prefix + (d.args[0].value if d.args else kw(d, 'path').value)
                if path in SKIP_ROUTES:
                    continue
                summ = kw(d, 'summary')
                names = [a.arg for a in n.args.args]
                paging = any('paging' in ast.unparse(x) for x in (n.args.defaults or [])) or 'request' in names and 'skip' in ast.get_source_segment(open(os.path.join(src, 'routers', fn)).read(), n)
                query = [x for x in names if x not in ('request', 'mdb_reader', 'session') and not re.search(r'\{' + x + r'(:path)?\}', path)]
                out.append(dict(tag=(tags or [fn[:-3]])[0], path=path, query=query, paging=paging,
                                summary=summ.value if isinstance(summ, ast.Constant) else n.name.replace('_', ' ')))
    return out


def request(r):
    pv = dict(PARAM_VARS, **ROUTE_VARS.get(r['path'].split('{')[0], {}))
    path = re.sub(r'\{(\w+)(?::path)?\}', lambda m: '{{' + pv.get(m.group(1), m.group(1)) + '}}', r['path'])
    q = [{'key': x, 'value': '{{' + pv.get(x, x) + '}}'} for x in r['query']]
    if r['paging']:
        q += [{'key': 'skip', 'value': '{{skip}}', 'disabled': True}, {'key': 'limit', 'value': '{{limit}}', 'disabled': True}]
    raw = '{{baseUrl}}' + path + ('?' + '&'.join(f"{x['key']}={x['value']}" for x in q if not x.get('disabled')) if any(not x.get('disabled') for x in q) else '')
    return {'name': r['summary'][:90], 'request': {'method': 'GET', 'header': [{'key': 'Accept', 'value': 'application/json'}],
            'url': {'raw': raw, 'host': ['{{baseUrl}}'], 'path': [s for s in path.split('/') if s], 'query': q},
            'description': r['summary']}}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('src', help='bento-sts-monorepo/backend/src/bento_sts')
    ap.add_argument('--out', default='sts-postman')
    a = ap.parse_args()
    rs = routes(a.src)
    folders = {}
    for r in rs:
        folders.setdefault(r['tag'], []).append(request(r))
    coll = {'info': {'_postman_id': str(uuid.uuid5(uuid.NAMESPACE_URL, 'ctdc-sts-v2')), 'name': 'STS v2 (CTDC)',
                     'description': 'Simple Terminology Service v2 (CBIIT/bento-sts-monorepo). Built by sts_postman.py from the STS source. STS is reachable only on the NIH VPN.',
                     'schema': 'https://schema.getpostman.com/json/collection/v2.1.0/collection.json'},
            'item': [{'name': k, 'item': v} for k, v in folders.items()],
            'variable': [{'key': k, 'value': v} for k, v in VARIABLES.items()]}
    out = Path(a.out); out.mkdir(parents=True, exist_ok=True)
    (out / 'STS_v2_CTDC.postman_collection.json').write_text(json.dumps(coll, indent=2) + '\n')
    for name, url in (('Prod', 'https://sts.cancer.gov/v2'), ('Local', 'http://localhost:8000/v2')):
        env = {'id': str(uuid.uuid5(uuid.NAMESPACE_URL, 'ctdc-sts-' + name)), 'name': f'STS {name}',
               'values': [{'key': 'baseUrl', 'value': url, 'enabled': True}], '_postman_variable_scope': 'environment'}
        (out / f'STS_{name}.postman_environment.json').write_text(json.dumps(env, indent=2) + '\n')
    print(f'{len(rs)} requests in {len(folders)} folders written to {out}')


if __name__ == '__main__':
    main()
