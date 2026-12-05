// P10-corr (P02): o RPA acompanha o título a pagar dele sobre uma transação FALSA (nada conecta a banco): a baixa que
// quita marca pago com a data; o título reaberto (estorno da baixa ou do encontro de contas) desfaz o pago e, com o
// S-1210 já existente, grava a pendência no eSocial; a leitura vai presa ao estabelecimento da operação.
import type { TxOperacao } from '@sgh/nucleo';
import { describe, expect, it } from 'vitest';
import { acompanharRpasDosTitulos, reabrirRpasDosTitulos } from './rpa-do-titulo.js';

function txFalsa(linhas: Record<string, unknown>[]) {
  const consultas: { sql: string; p: unknown[] }[] = [];
  const alteracoes: { tabela: string; id: number; versao: number; v: Record<string, unknown> }[] = [];
  const tx = {
    consultarParaAtualizar: async (sql: string, p: unknown[]) => {
      consultas.push({ sql, p });
      return linhas;
    },
    alterar: async (tabela: string, id: number, versao: number, v: Record<string, unknown>) => {
      alteracoes.push({ tabela, id, versao, v });
      return versao + 1;
    },
  } as unknown as TxOperacao;
  return { tx, consultas, alteracoes };
}

describe('P10-corr: RPA e o título a pagar dele', () => {
  it('baixa que quita: o RPA fica pago com a data da quitação', async () => {
    const f = txFalsa([
      { id: 5, versao: 2, situacao: 'enviado_esocial', situacao_titulo: 'pago', quitada: '2026-11-10' },
    ]);
    expect(await acompanharRpasDosTitulos(f.tx, [9, 9])).toBe(1);
    expect(f.alteracoes).toEqual([
      { tabela: 'rpa', id: 5, versao: 2, v: { situacao: 'pago', pago_em: '2026-11-10' } },
    ]);
  });

  it('reabrir sem S-1210: o pago volta a informado, sem a data e sem pendência; leitura no estabelecimento', async () => {
    const f = txFalsa([
      {
        id: 5,
        versao: 3,
        situacao: 'pago',
        informado: 1,
        pendencia_esocial: null,
        situacao_titulo: 'pago_parcial',
        s1210: 'nenhum',
      },
    ]);
    expect(await reabrirRpasDosTitulos(f.tx, 7, [9])).toBe(1);
    expect(f.consultas[0]!.p).toEqual([9, 7]);
    expect(f.consultas[0]!.sql).toContain('r.estabelecimento_id = ?');
    expect(f.alteracoes[0]!.v).toEqual({
      situacao: 'enviado_esocial',
      pago_em: null,
      pendencia_esocial: null,
    });
  });

  it('reabrir com o S-1210 transmitido ou só gerado: a pendência fica gravada (nunca em silêncio)', async () => {
    const f = txFalsa([
      {
        id: 5,
        versao: 3,
        situacao: 'pago',
        informado: 0,
        pendencia_esocial: null,
        situacao_titulo: 'aberto',
        s1210: 'transmitido',
      },
      {
        id: 6,
        versao: 1,
        situacao: 'pago',
        informado: 1,
        pendencia_esocial: null,
        situacao_titulo: 'aberto',
        s1210: 'gerado',
      },
    ]);
    expect(await reabrirRpasDosTitulos(f.tx, 7, [9, 10])).toBe(2);
    expect(f.alteracoes.map((a) => a.v)).toEqual([
      { situacao: 'emitido', pago_em: null, pendencia_esocial: 'retificar_s1210' },
      { situacao: 'enviado_esocial', pago_em: null, pendencia_esocial: 'descartar_s1210' },
    ]);
  });

  it('a pendência anterior não some; o título ainda quitado e o RPA não pago não mudam', async () => {
    const f = txFalsa([
      {
        id: 5,
        versao: 3,
        situacao: 'pago',
        informado: 1,
        pendencia_esocial: 'retificar_s1210',
        situacao_titulo: 'aberto',
        s1210: 'nenhum',
      },
      {
        id: 6,
        versao: 1,
        situacao: 'pago',
        informado: 1,
        pendencia_esocial: null,
        situacao_titulo: 'pago',
        s1210: 'nenhum',
      },
      {
        id: 7,
        versao: 1,
        situacao: 'emitido',
        informado: 0,
        pendencia_esocial: null,
        situacao_titulo: 'aberto',
        s1210: 'nenhum',
      },
    ]);
    expect(await reabrirRpasDosTitulos(f.tx, 7, [9])).toBe(1);
    expect(f.alteracoes[0]!.v['pendencia_esocial']).toBe('retificar_s1210');
    expect(await reabrirRpasDosTitulos(f.tx, 7, [])).toBe(0);
  });
});
