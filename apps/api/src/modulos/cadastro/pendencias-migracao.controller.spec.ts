// Controller das pendências de cadastro da migração (decisão 77): a lista pela porta, a marcação "não se aplica"
// (motivo obrigatório, 404, 409, contexto do usuário) e a operação do executor (regra do domínio sobre a pendência
// travada, colunas gravadas e trilha sem o motivo).
import { esquemaConsultaPendenciasCadastro } from '@sgh/contratos';
import type { TxOperacao } from '@sgh/nucleo';
import { PortaPendenciasCadastroMemoria } from '@sgh/persistencia';
import { describe, expect, it } from 'vitest';
import type { RequisicaoAutorizada } from '../../autorizacao/guarda.js';
import { opNaoSeAplica, PendenciasMigracaoController } from './pendencias-migracao.controller.js';

const req = () =>
  ({
    headers: {},
    sgh: { sessao: { estabelecimentoAtivo: '1', rede: 'r', usuario: { id: '5', login: 'recepcao' } } },
  }) as unknown as RequisicaoAutorizada;

const linha = (id: number, nome: string) => ({
  id,
  regra: 'cns_invalido' as const,
  gravidade: 'media' as const,
  pacienteId: id + 10,
  prontuario: null,
  nome,
  apontadaEm: null,
  aindaInvalido: true,
});

describe('PendenciasMigracaoController', () => {
  it('sem porta: 503', async () => {
    const c = new PendenciasMigracaoController(null);
    await expect(c.listar({}, req())).rejects.toMatchObject({ status: 503 });
    await expect(c.naoSeAplica('1', { motivo: 'abc' }, req())).rejects.toMatchObject({ status: 503 });
  });

  it('lista e marca "não se aplica": a pendência sai da lista', async () => {
    const p = new PortaPendenciasCadastroMemoria([linha(1, 'Ana'), linha(2, 'Bia')]);
    const c = new PendenciasMigracaoController(p);
    expect((await c.listar({}, req())).itens.map((x) => x.id)).toEqual([1, 2]);
    expect(await c.naoSeAplica('1', { motivo: 'Paciente sem CNS' }, req())).toEqual({
      id: 1,
      situacao: 'nao_se_aplica',
    });
    expect((await p.listar(esquemaConsultaPendenciasCadastro.parse({}))).itens.map((x) => x.id)).toEqual([2]);
    await expect(c.naoSeAplica('1', { motivo: 'De novo' }, req())).rejects.toMatchObject({ status: 409 });
    await expect(c.naoSeAplica('99', { motivo: 'Nenhuma' }, req())).rejects.toMatchObject({ status: 404 });
  });

  it('motivo obrigatório e corpo estrito: 400', async () => {
    const c = new PendenciasMigracaoController(new PortaPendenciasCadastroMemoria([linha(1, 'Ana')]));
    await expect(c.naoSeAplica('1', { motivo: '  ' }, req())).rejects.toMatchObject({ status: 400 });
    await expect(c.naoSeAplica('1', {}, req())).rejects.toMatchObject({ status: 400 });
    await expect(c.naoSeAplica('1', { motivo: 'ok ok', extra: 1 }, req())).rejects.toMatchObject({
      status: 400,
    });
  });

  it('passa o usuário e o estabelecimento da sessão à porta', async () => {
    const vistos: unknown[] = [];
    const p = {
      listar: async () => {
        throw new Error('não usado');
      },
      naoSeAplica: async (id: number, motivo: string, ctx: unknown) => void vistos.push({ id, motivo, ctx }),
    };
    await new PendenciasMigracaoController(p).naoSeAplica('3', { motivo: ' Sem CNS ' }, req());
    expect(vistos[0]).toMatchObject({ id: 3, motivo: 'Sem CNS', ctx: { usuario: 5 } });
  });
});

describe('operação "não se aplica"', () => {
  const tx = (situacao: string | null) => {
    const alteracoes: unknown[] = [];
    const t = {
      uma: async () => (situacao ? { situacao, versao: 4 } : null),
      alterar: async (...a: unknown[]) => (alteracoes.push(a), 5),
    } as unknown as TxOperacao;
    return { t, alteracoes };
  };
  const ctx = { cliente: 'x', estabelecimento: 1, usuario: 5, correlacao: 'c', chaveIdempotencia: 'k' };

  it('grava situação, motivo e quem resolveu, com a versão lida; trilha sem o motivo', async () => {
    const { t, alteracoes } = tx('aberta');
    await opNaoSeAplica.gravar(t, { id: 7, motivo: ' Sem CNS ' }, ctx);
    expect(alteracoes[0]).toMatchObject([
      'pendencia_cadastro_migracao',
      7,
      4,
      { situacao: 'nao_se_aplica', motivo: 'Sem CNS', resolvido_por: 5 },
    ]);
    expect(
      JSON.stringify(opNaoSeAplica.trilha?.({ id: 7, motivo: 'Sem CNS' }, { id: 7 }, ctx)),
    ).not.toContain('Sem CNS');
  });

  it('recusa a já tratada (409) e a inexistente (404)', async () => {
    await expect(
      opNaoSeAplica.gravar(tx('resolvida').t, { id: 7, motivo: 'Sem CNS' }, ctx),
    ).rejects.toMatchObject({
      problema: { status: 409 },
    });
    await expect(opNaoSeAplica.gravar(tx(null).t, { id: 7, motivo: 'Sem CNS' }, ctx)).rejects.toMatchObject({
      problema: { status: 404 },
    });
  });
});
