// A operação da escala sai do evento da trilha, lido antes de gravar: a linha que usa o resultado (o id) não pode
// derrubar essa leitura, senão toda inclusão da tela vira erro 500.
import { describe, expect, it } from 'vitest';
import type { TrilhaDaGravacao } from '../../exames/public-api.js';
import { eventoDaTrilha, gravarPorAcao } from './gravacao-por-acao.js';

const linha = (id: string): TrilhaDaGravacao =>
  ({ entidadeId: id, dadosDepois: { evento: 'pessoas.regime.gravado' } }) as unknown as TrilhaDaGravacao;

describe('gravação por ação da escala', () => {
  it('lê o evento quando o resultado é o próprio id', () => {
    expect(eventoDaTrilha((id: number) => linha(String(id)))).toBe('pessoas.regime.gravado');
    expect(eventoDaTrilha((id: number) => linha(`${id}`))).toBe('pessoas.regime.gravado');
  });
  it('lê o evento quando o resultado é um registro', () => {
    expect(eventoDaTrilha((r: { id: number }) => linha(String(r.id)))).toBe('pessoas.regime.gravado');
  });

  const gravar = (configuracao: boolean, plataforma?: string) => {
    const visto: { trilha?: unknown } = {};
    const executor = {
      executar: async (op: { trilha: () => unknown }) => {
        visto.trilha = op.trilha();
        return { resultado: { valor: '7' } };
      },
    };
    const c = { cliente: 'x', estabelecimento: 1, usuario: null, correlacao: 't', plataforma };
    const acao = { nome: 'pessoas.regime.gravar', tabelas: ['regime_jornada'], configuracao };
    return gravarPorAcao(executor as never, c as never, 't', acao, linha('7'), async () => 7).then((id) => ({
      id,
      ...visto,
    }));
  };
  it('o administrador da plataforma grava o cadastro, com o login na trilha', async () => {
    expect(await gravar(true, 'plataforma:admin')).toMatchObject({
      id: 7,
      trilha: { dados: { ator: 'plataforma:admin' } },
    });
  });
  it('o ato em nome de alguém exige o usuário do hospital', async () => {
    await expect(gravar(false, 'plataforma:admin')).rejects.toMatchObject({
      problema: { codigo: 'sem-usuario' },
    });
    await expect(gravar(true)).rejects.toMatchObject({ problema: { codigo: 'sem-usuario' } });
  });
});
