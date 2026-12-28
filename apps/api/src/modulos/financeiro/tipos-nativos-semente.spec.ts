// Os códigos que as operações do financeiro procuram (tipo de credor e tipo de lançamento bancário) existem em todo
// cliente: na semente do cliente novo e na migração do cliente que já existe. Sem eles, lançar título, lançar movimento
// e dar baixa recusavam com "falta no cadastro do financeiro", sem tela onde cadastrar.
import { readFileSync } from 'node:fs';
import { describe, expect, it } from 'vitest';
import {
  CREDOR_DO_TIPO,
  MOVIMENTO_DO_TIPO,
  LANCAMENTO_PAGAMENTO,
  LANCAMENTO_RECEBIMENTO,
} from './vocabulario.js';

const raiz = new URL('../../../../../db/', import.meta.url);
const semente = JSON.parse(readFileSync(new URL('sementes/14_financeiro.json', raiz), 'utf8')) as Record<
  string,
  { codigo: string }[]
>;
const migracao = readFileSync(
  new URL('migracoes/14_FIN/99zz_tipos_nativos_financeiro_chaves.sql', raiz),
  'utf8',
);
const casos: [string, string[]][] = [
  ['tipo_credor', Object.values(CREDOR_DO_TIPO).map((x) => x.codigo)],
  [
    'tipo_lancamento_bancario',
    [
      ...Object.values(MOVIMENTO_DO_TIPO).map((x) => x.codigo),
      LANCAMENTO_PAGAMENTO,
      LANCAMENTO_RECEBIMENTO,
      'coparticipacao',
    ],
  ],
];

describe('tipos nativos do financeiro em todo cliente', () => {
  it.each(casos)('%s: semente e migração trazem todo código que o sistema procura', (tabela, codigos) => {
    expect(semente[tabela]?.map((x) => x.codigo).sort()).toEqual([...codigos].sort());
    for (const c of codigos)
      expect(migracao).toContain(`WHERE NOT EXISTS (SELECT 1 FROM ${tabela} WHERE codigo = '${c}')`);
  });
});
