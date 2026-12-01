// Contrato de efeito da ação que a trava 'conta-sem-dado-informado' pede (R1-3 da revisão L', G3): a conta migrada sem
// competência ou sem início recebe só o que falta, pela versão travada, e nada mais muda. Tx falsa (sem banco).
import { ErroOperacao } from '@sgh/nucleo';
import { describe, expect, it } from 'vitest';
import { gravarDadoInformadoConta, opInformarDadoConta } from './conta-complementos-propria.js';

function txFalsa(linha: Record<string, unknown> | null) {
  const alteracoes: { tabela: string; id: number; versao: number; valores: Record<string, unknown> }[] = [];
  return {
    alteracoes,
    tx: {
      consultarParaAtualizar: async () => (linha ? [linha] : []),
      alterar: async (tabela: string, id: number, versao: number, valores: Record<string, unknown>) => {
        alteracoes.push({ tabela, id, versao, valores });
        return versao + 1;
      },
    } as unknown as Parameters<typeof gravarDadoInformadoConta>[0],
  };
}
const codigo = async (p: Promise<unknown>) => {
  try {
    await p;
  } catch (e) {
    if (e instanceof ErroOperacao) return String(e.problema['codigo'] ?? e.problema.type ?? '');
    throw e;
  }
  return 'aceita';
};
const fim = new Date(2026, 2, 10, 12, 0, 0);

describe('informar a competência e o início da conta migrada', () => {
  it('grava só as colunas que faltam, pela versão lida', async () => {
    const f = txFalsa({ id: 5, versao: 2, competencia: null, inicio_em: null, fim_em: fim });
    const r = await gravarDadoInformadoConta(f.tx, 1, {
      contaId: 5,
      competencia: '2026-03',
      inicio: '2026-03-01T08:30',
    });
    expect(r).toEqual({ id: 5, competencia: '2026-03-01', inicio: '2026-03-01 08:30:00' });
    expect(f.alteracoes).toEqual([
      {
        tabela: 'conta_hospitalar',
        id: 5,
        versao: 2,
        valores: { competencia: '2026-03-01', inicio_em: '2026-03-01 08:30:00' },
      },
    ]);
  });
  it('a competência que a conta já tem nunca é sobrescrita', async () => {
    const f = txFalsa({ id: 5, versao: 2, competencia: new Date(2026, 1, 1), inicio_em: null, fim_em: fim });
    expect(
      await codigo(gravarDadoInformadoConta(f.tx, 1, { contaId: 5, competencia: '2026-04', inicio: null })),
    ).toBe('dado-ja-informado');
    expect(f.alteracoes).toEqual([]);
  });
  it('início depois do fim e conta de outro estabelecimento são recusados sem gravar', async () => {
    const f = txFalsa({ id: 5, versao: 2, competencia: null, inicio_em: null, fim_em: fim });
    expect(
      await codigo(
        gravarDadoInformadoConta(f.tx, 1, { contaId: 5, competencia: null, inicio: '2026-03-11T00:00' }),
      ),
    ).toBe('entrada-invalida');
    const g = txFalsa(null);
    expect(
      await codigo(gravarDadoInformadoConta(g.tx, 1, { contaId: 5, competencia: '2026-03', inicio: null })),
    ).toBe('nao-encontrado');
    expect([...f.alteracoes, ...g.alteracoes]).toEqual([]);
  });
});

// R''-4: a operação 'faturamento.informar-dado-conta' inteira (entrada, gravação pelo estabelecimento da sessão, alvo
// e tabelas declaradas), como o executor a roda; sem banco, pela tx falsa.
describe('operação faturamento.informar-dado-conta', () => {
  type Ctx = Parameters<typeof opInformarDadoConta.gravar>[2];
  type Tx = Parameters<typeof opInformarDadoConta.gravar>[0];
  it('declara só conta_hospitalar e o alvo é a conta gravada', async () => {
    expect(opInformarDadoConta.nome).toBe('faturamento.informar-dado-conta');
    expect(opInformarDadoConta.tabelas).toEqual(['conta_hospitalar']);
    const e = opInformarDadoConta.entrada.parse({ contaId: 5, competencia: ' 2026-03 ' });
    expect(e).toEqual({ contaId: 5, competencia: '2026-03', inicio: null });
    const f = txFalsa({ id: 5, versao: 2, competencia: null, inicio_em: new Date(2026, 2, 1), fim_em: fim });
    const r = await opInformarDadoConta.gravar(f.tx as unknown as Tx, e, {
      estabelecimento: 1,
    } as unknown as Ctx);
    expect(r).toEqual({ id: 5, competencia: '2026-03-01', inicio: null });
    expect(f.alteracoes.map((a) => a.valores)).toEqual([{ competencia: '2026-03-01' }]);
    expect(opInformarDadoConta.alvo?.(e, r)).toEqual({ tabela: 'conta_hospitalar', id: 5 });
  });
  it('sem estabelecimento na sessão recusa sem gravar; conta id inválida não passa da entrada', async () => {
    const f = txFalsa({ id: 5, versao: 2, competencia: null, inicio_em: null, fim_em: fim });
    const e = opInformarDadoConta.entrada.parse({ contaId: 5, competencia: '2026-03' });
    expect(
      await codigo(
        (async () =>
          opInformarDadoConta.gravar(f.tx as unknown as Tx, e, {
            estabelecimento: null,
          } as unknown as Ctx))(),
      ),
    ).toBe('sem-estabelecimento');
    expect(f.alteracoes).toEqual([]);
    expect(opInformarDadoConta.entrada.safeParse({ contaId: 0, competencia: '2026-03' }).success).toBe(false);
  });
});
