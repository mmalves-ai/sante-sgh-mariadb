// 02-CAD linha 20 (solicitante externo): a operação cadastro.cadastrar-solicitante recusa a repetição pela chave do
// domínio (chaveSolicitante: conselho, UF e número normalizados), não pela comparação exata do texto gravado.
// Transação simulada, sem banco.
import type { TxOperacao } from '@sgh/nucleo';
import { describe, expect, it } from 'vitest';
import { OPERACAO_CADASTRAR_SOLICITANTE } from './porta-propria.js';

const ctx = { cliente: 'x', estabelecimento: 1, usuario: 5, correlacao: 'c', chaveIdempotencia: 'k' };

function tx(existentes: { id: number; numero_conselho: string }[], opcoes: { conselho?: boolean } = {}) {
  const inclusoes: unknown[][] = [];
  const t = {
    uma: async (sql: string) => {
      if (sql.includes('conselho_classe')) return opcoes.conselho === false ? null : { id: 1, sigla: 'CRM' };
      if (sql.includes('unidade_federativa')) return { id: 26 };
      if (sql.includes('ocupacao_cbo')) return { id: 225125 };
      return null;
    },
    consultar: async () => existentes,
    incluir: async (...a: unknown[]) => (inclusoes.push(a), 99),
  } as unknown as TxOperacao;
  return { t, inclusoes };
}

const entrada = { nome: 'MEDICO DE FORA', conselho: 1, uf: 'SP', numero: 12345 };

describe('cadastro.cadastrar-solicitante', () => {
  it('recusa o número já gravado com zeros à esquerda (mesma chave do domínio)', async () => {
    const { t, inclusoes } = tx([{ id: 7, numero_conselho: '012345' }]);
    await expect(OPERACAO_CADASTRAR_SOLICITANTE.gravar(t, entrada, ctx)).rejects.toMatchObject({
      problema: { status: 409 },
    });
    expect(inclusoes).toHaveLength(0);
  });

  it('grava quando o candidato tem outra chave', async () => {
    const { t, inclusoes } = tx([{ id: 8, numero_conselho: '123450' }]);
    expect(await OPERACAO_CADASTRAR_SOLICITANTE.gravar(t, entrada, ctx)).toEqual({ solicitante: 99 });
    expect(inclusoes[0]).toMatchObject([
      'solicitante_externo',
      {
        nome: 'MEDICO DE FORA',
        conselho_classe_id: 1,
        numero_conselho: '12345',
        conselho_unidade_federativa_id: 26,
      },
    ]);
  });

  it('recusa conselho inexistente sem gravar', async () => {
    const { t, inclusoes } = tx([], { conselho: false });
    await expect(OPERACAO_CADASTRAR_SOLICITANTE.gravar(t, entrada, ctx)).rejects.toThrow();
    expect(inclusoes).toHaveLength(0);
  });
});
