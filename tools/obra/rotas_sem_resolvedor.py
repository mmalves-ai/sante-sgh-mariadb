#!/usr/bin/env python3
"""C2-011: rotas clínicas com id genérico sem resolvedor (mesmo critério do acesso-restrito.interceptor.spec).
Uso: python3 -I tools/obra/rotas_sem_resolvedor.py <raiz-da-arvore> <saida.tsv>  (resumo por módulo no stdout)."""
import os, re, sys
from collections import OrderedDict

raiz, saida = sys.argv[1], sys.argv[2]
mod = os.path.join(raiz, 'apps/api/src/modulos')
inter = open(os.path.join(mod, 'cadastro/acesso-restrito.interceptor.ts'), encoding='utf8').read()
modulos = re.findall(r"'([a-z-]+)'", inter[inter.index('MODULOS_CLINICOS_RESTRITOS'):inter.index('] as const')])
clinico = re.compile(r'^/api/(?:api/)?(?:%s)(?:/|$)' % '|'.join(map(re.escape, modulos)))
bloco = inter[inter.index('CHAVES_ALVO'):inter.index('};', inter.index('CHAVES_ALVO'))]
chaves = set(re.findall(r'^\s*([A-Za-z]+):', bloco, re.M))
resolv = [(re.compile(r.replace('\\/', '/')), p) for r, p in
          re.findall(r"rota: /(.+?)/, param: '([a-z]+)'", inter[inter.index('RESOLVEDORES_DE_ROTA'):])]
pastas = ['pep', 'enfermagem', 'sadt', 'internacao', 'cirurgia', 'farmacia', 'nutricao', 'adt']
dec = re.compile(r"@(Controller|Get|Post|Put|Patch|Delete)\(\s*(?:'([^']*)')?")
linhas = []
for pasta in pastas:
    base = os.path.join(mod, pasta)
    for d, _, fs in sorted(os.walk(base)):
        for f in sorted(fs):
            if not f.endswith('.controller.ts'):
                continue
            arq = os.path.join(d, f)
            src = open(arq, encoding='utf8').read()
            prefixo, classe = '', ''
            for m in dec.finditer(src):
                if m.group(1) == 'Controller':
                    prefixo = m.group(2) or ''
                    c = re.search(r'class\s+(\w+)', src[m.end():])
                    classe = c.group(1) if c else ''
                    continue
                rota = '/' + '/'.join(x.strip('/') for x in ['api', prefixo, m.group(2) or ''] if x.strip('/'))
                params = re.findall(r':([A-Za-z]+)', rota)
                if not clinico.match(rota) or not params:
                    continue
                if any(p in chaves for p in params) or any(r.match(rota) and p in params for r, p in resolv):
                    continue
                linha = src.count('\n', 0, m.start()) + 1
                modulo = re.sub(r'^/api/(?:api/)?', '', rota).split('/')[0]
                linhas.append((modulo, m.group(1).upper(), rota, classe, f'{os.path.relpath(arq, raiz)}:{linha}'))
with open(saida, 'w', encoding='utf8') as o:
    o.write('modulo\tmetodo\tcaminho\tcontroller\tarquivo_linha\n')
    for l in linhas:
        o.write('\t'.join(l) + '\n')
res = OrderedDict()
for l in sorted(linhas):
    t = res.setdefault(l[0], [0, 0])
    t[0] += 1
    t[1] += l[1] != 'GET'
print(f'total: {len(linhas)} rotas, {sum(v[1] for v in res.values())} gravações')
for k, v in res.items():
    print(f'{k}: {v[0]} rotas, {v[1]} gravações')
