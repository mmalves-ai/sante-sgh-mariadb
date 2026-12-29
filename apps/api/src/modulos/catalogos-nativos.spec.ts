// Todo código fixo que a API ou o worker procura num cadastro (codigo = 'x', codigo IN ('x', 'y')) precisa vir de fábrica:
// de db/migracoes ou de db/sementes. Um literal novo sem semente reprova aqui, antes de um cliente novo achar o buraco.
// Só lê arquivos. O código que chega por parâmetro não aparece na varredura: esse entra na lista NATIVOS.
import { readdirSync, readFileSync } from 'node:fs';
import { join, relative, resolve } from 'node:path';
import { describe, expect, it } from 'vitest';
import { NATIVOS } from './catalogos-nativos.spec-util.js';

const RAIZ = resolve(import.meta.dirname, '../../../..');

/** O que não vem de fábrica, e por quê: a tabela inteira ou um código dela (tabela:código). */
const FORA_DA_SEMENTE: Readonly<Record<string, string>> = {
  terminologia: 'tabelas oficiais (CID-10, TISS), postas pelo carregador de catálogos',
  sistema_externo: 'criado pelo próprio envio, na primeira configuração da integração',
  'tipo_documento_financeiro:guia_recolhimento': 'criado pelo primeiro recolhimento de tributo retido',
  'tipo_escopo_acesso:tipo_agenda': 'opcional: sem ele, o recorte vale pelo módulo da agenda',
  'tipo_prestador_rede:3': 'opcional: sem ele, conta a classificação de assistência hospitalar',
};

function arquivos(pasta: string, serve: (nome: string) => boolean): string[] {
  return readdirSync(pasta, { withFileTypes: true }).flatMap((d) => {
    if (d.isDirectory())
      return ['node_modules', 'dist', 'e2e'].includes(d.name) ? [] : arquivos(join(pasta, d.name), serve);
    return serve(d.name) ? [join(pasta, d.name)] : [];
  });
}

/** Tabela → textos que as migrações e as sementes gravam nela, em minúsculas (como a comparação do banco). */
function deFabrica(): Map<string, Set<string>> {
  const m = new Map<string, Set<string>>();
  const por = (tabela: string, valor: string) =>
    m.set(tabela, (m.get(tabela) ?? new Set()).add(valor.toLowerCase()));
  for (const f of arquivos(join(RAIZ, 'db/migracoes'), (n) => n.endsWith('.sql'))) {
    const sql = readFileSync(f, 'utf8').replace(/^\s*--.*$/gm, '');
    for (const i of sql.matchAll(/INSERT\s+(?:IGNORE\s+)?INTO\s+`?(\w+)`?((?:'(?:[^']|'')*'|[^;'])*)/gi))
      for (const v of i[2]!.matchAll(/'((?:[^']|'')*)'/g)) por(i[1]!, v[1]!);
  }
  for (const f of arquivos(join(RAIZ, 'db/sementes'), (n) => n.endsWith('.json')))
    for (const [tabela, linhas] of Object.entries(JSON.parse(readFileSync(f, 'utf8')) as object))
      if (Array.isArray(linhas))
        for (const l of linhas as Record<string, unknown>[])
          for (const v of Object.values(l)) if (typeof v === 'string') por(tabela, v);
  return m;
}

/** Os literais comparados com `codigo` nas consultas de um arquivo. */
function literaisDe(fonte: string): { tabela: string; valor: string }[] {
  const FROM = /\b(?:FROM|JOIN)\s+(\w+)(?:\s+(?:AS\s+)?(\w+))?/g;
  const apelidos = (t: string) =>
    new Map(
      [...t.matchAll(FROM)].flatMap(
        (a) =>
          [
            [a[2] ?? a[1]!, a[1]!],
            [a[1]!, a[1]!],
          ] as const,
      ),
    );
  const noArquivo = apelidos(fonte);
  return [...fonte.matchAll(/`(?:[^`\\]|\\.)*`|'(?:[^'\\\n]|\\.)*'|"(?:[^"\\\n]|\\.)*"/g)].flatMap(
    ([sql]) => {
      const doTrecho = apelidos(sql);
      return [
        ...sql.matchAll(/(?:\b(\w+)\.)?\bcodigo\s*(?:=\s*('[^'$]*')|IN\s*\(((?:\s*'[^'$]*'\s*,?)+)\))/g),
      ].flatMap((c) => {
        const antes = [...sql.slice(0, c.index).matchAll(FROM)].at(-1)?.[1];
        const tabela = c[1] ? (doTrecho.get(c[1]) ?? noArquivo.get(c[1])) : antes;
        return tabela
          ? [...(c[2] ?? c[3]!).matchAll(/'([^']*)'/g)].map((v) => ({ tabela, valor: v[1]! }))
          : [];
      });
    },
  );
}

describe('códigos nativos: o que a API procura vem de fábrica', () => {
  const fabrica = deFabrica();

  it('a varredura enxerga as formas de consulta usadas no código', () => {
    expect(
      literaisDe("`SELECT 1 FROM leito l JOIN motivo_x m ON m.id = l.id WHERE m.codigo IN ('a', 'b')`"),
    ).toEqual([
      { tabela: 'motivo_x', valor: 'a' },
      { tabela: 'motivo_x', valor: 'b' },
    ]);
    expect(literaisDe(`"SELECT id FROM motivo_y WHERE codigo = 'c' AND ativo"`)).toEqual([
      { tabela: 'motivo_y', valor: 'c' },
    ]);
  });

  it('nenhum código fixo nas consultas fica sem semente nem migração', () => {
    const vistos: string[] = [];
    const faltam: string[] = [];
    for (const pasta of ['apps/api/src', 'apps/worker/src', 'packages'])
      for (const f of arquivos(
        join(RAIZ, pasta),
        (n) => n.endsWith('.ts') && !/\.(spec|spec-util|d)\.ts$/.test(n),
      ))
        for (const { tabela, valor } of literaisDe(readFileSync(f, 'utf8'))) {
          vistos.push(tabela);
          if (
            !(tabela in FORA_DA_SEMENTE || `${tabela}:${valor}` in FORA_DA_SEMENTE) &&
            !fabrica.get(tabela)?.has(valor.toLowerCase())
          )
            faltam.push(`${tabela}: '${valor}' em ${relative(RAIZ, f)}`);
        }
    expect(vistos.length).toBeGreaterThan(30);
    expect(faltam).toEqual([]);
  });

  it.each(NATIVOS)('%s: os valores da lista estão nas migrações ou nas sementes', (tabela, valores) => {
    expect(valores.filter((v) => !fabrica.get(tabela)?.has(v.toLowerCase()))).toEqual([]);
  });
});
