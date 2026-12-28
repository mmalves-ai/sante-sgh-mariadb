// A recusa de negócio levantada dentro da transação chega à tela com o motivo (409), nunca como erro interno (500).
import { type Executor, ErroOperacao, traduzirErro } from '@sgh/nucleo';
import { describe, expect, it } from 'vitest';
import { ErroProblema } from '../../problema.filter.js';
import { gravacaoDireta } from './gravacao-direta.js';

// O executor desfaz a transação e traduz qualquer erro que não seja o dele: o mesmo comportamento do núcleo.
const executor = {
  executar: async (op: { gravar: (tx: unknown, e: unknown, c: unknown) => Promise<unknown> }) => {
    try {
      await op.gravar({}, {}, {});
    } catch (e) {
      throw traduzirErro(e);
    }
  },
} as unknown as Executor;
const contexto = { cliente: 'sintetico', estabelecimento: 1, usuario: 1, correlacao: 'c' } as never;
const gravar = (erro: Error) =>
  gravacaoDireta(executor, contexto, {
    nome: 'teste.recusa',
    tabelas: ['notificacao_incidente'],
    trilha: null as never,
    gravador: () => ({}),
    fn: () => Promise.reject(erro),
  });

describe('gravação direta: a recusa dentro da transação', () => {
  it('a recusa da tela sai como foi escrita', async () => {
    const recusa = new ErroProblema(
      'recusa-de-negocio',
      409,
      'Análise',
      'Recarregue para ver a versão atual.',
    );
    await expect(gravar(recusa)).rejects.toBe(recusa);
  });

  it('o erro do banco e o inesperado seguem traduzidos pelo núcleo', async () => {
    await expect(gravar(new Error('falha'))).rejects.toBeInstanceOf(ErroOperacao);
  });
});
