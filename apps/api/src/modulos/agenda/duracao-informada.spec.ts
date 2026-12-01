// Contrato de efeito da ação que a trava 'duracao-nao-informada' pede (recusas L'2, R1-3 da revisão L', G3): a
// marcação migrada sem a duração recebe a duração informada; nada mais muda, e a duração reservada nunca é
// sobrescrita. Tx falsa: registra o que seria gravado (sem banco).
import { ErroOperacao } from '@sgh/nucleo';
import { describe, expect, it } from 'vitest';
import { esquemaInformarDuracao, gravarDuracaoInformada, opInformarDuracao } from './itens-agendaveis.js';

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
    } as unknown as Parameters<typeof gravarDuracaoInformada>[0],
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

describe('informar a duração da marcação migrada', () => {
  it('a marcação sem duração recebe a informada, só a duração e pela versão lida', async () => {
    const f = txFalsa({ id: 7, versao: 3, duracao_minutos: null, significado: 'nao_informada' });
    const r = await gravarDuracaoInformada(f.tx, { marcacao: 7, duracaoMinutos: 30 }, 1);
    expect(r).toEqual({ marcacao: 7, duracaoMinutos: 30 });
    expect(f.alteracoes).toEqual([
      { tabela: 'marcacao_horario', id: 7, versao: 3, valores: { duracao_minutos: 30 } },
    ]);
  });
  it('a duração reservada nunca é sobrescrita', async () => {
    const f = txFalsa({ id: 7, versao: 3, duracao_minutos: 20, significado: 'agendada' });
    expect(await codigo(gravarDuracaoInformada(f.tx, { marcacao: 7, duracaoMinutos: 30 }, 1))).toBe(
      'duracao-ja-informada',
    );
    expect(f.alteracoes).toEqual([]);
  });
  it('marcação cancelada ou inexistente não recebe a duração', async () => {
    const f = txFalsa({ id: 7, versao: 3, duracao_minutos: null, significado: 'cancelada' });
    expect(await codigo(gravarDuracaoInformada(f.tx, { marcacao: 7, duracaoMinutos: 30 }, 1))).toBe(
      'marcacao-encerrada',
    );
    const g = txFalsa(null);
    expect(await codigo(gravarDuracaoInformada(g.tx, { marcacao: 9, duracaoMinutos: 30 }, 1))).not.toBe(
      'aceita',
    );
    expect([...f.alteracoes, ...g.alteracoes]).toEqual([]);
  });
  it('a entrada respeita o CHECK do banco (1 a 1440 minutos)', () => {
    expect(esquemaInformarDuracao.safeParse({ marcacao: 7, duracaoMinutos: 0 }).success).toBe(false);
    expect(esquemaInformarDuracao.safeParse({ marcacao: 7, duracaoMinutos: 1441 }).success).toBe(false);
    expect(esquemaInformarDuracao.safeParse({ marcacao: 7, duracaoMinutos: 45 }).success).toBe(true);
  });
});

// R''-4: a operação 'agenda.marcacao_duracao_informar' inteira (entrada, gravação no estabelecimento da sessão, alvo e
// tabelas declaradas), como o executor a roda; sem banco, pela tx falsa.
describe('operação agenda.marcacao_duracao_informar', () => {
  type Ctx = Parameters<typeof opInformarDuracao.gravar>[2];
  type Tx = Parameters<typeof opInformarDuracao.gravar>[0];
  it('declara só marcacao_horario, grava a duração e o alvo é a marcação', async () => {
    expect(opInformarDuracao.nome).toBe('agenda.marcacao_duracao_informar');
    expect(opInformarDuracao.tabelas).toEqual(['marcacao_horario']);
    const e = opInformarDuracao.entrada.parse({ marcacao: 9, duracaoMinutos: 30 });
    const f = txFalsa({ id: 9, versao: 4, duracao_minutos: null, significado: 'agendada' });
    const r = await opInformarDuracao.gravar(f.tx as unknown as Tx, e, {
      estabelecimento: 2,
    } as unknown as Ctx);
    expect(r).toEqual({ marcacao: 9, duracaoMinutos: 30 });
    expect(f.alteracoes).toEqual([
      { tabela: 'marcacao_horario', id: 9, versao: 4, valores: { duracao_minutos: 30 } },
    ]);
    expect(opInformarDuracao.alvo?.(e, r)).toEqual({ tabela: 'marcacao_horario', id: 9 });
  });
  it('a entrada fora do CHECK não chega à gravação', () => {
    expect(opInformarDuracao.entrada.safeParse({ marcacao: 9, duracaoMinutos: 0 }).success).toBe(false);
    expect(opInformarDuracao.entrada.safeParse({ marcacao: 9, duracaoMinutos: 1441 }).success).toBe(false);
  });
});
