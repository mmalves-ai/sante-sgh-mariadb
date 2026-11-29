// Caráter do atendimento da conta (decisão 72): porta em memória (só preenche o NULL, código da terminologia), controller
// (400, 404, 409, 503 e o contexto do usuário) e a operação do executor (trava, versão lida, FK gravada e trilha com o
// código).
import type { TxOperacao } from '@sgh/nucleo';
import { afterAll, beforeAll, describe, expect, it } from 'vitest';
import type { RequisicaoAutorizada } from '../../autorizacao/guarda.js';
import { desligarMapaEstabelecimentos, ligarMapaEstabelecimentos } from '../cadastro/contexto-nucleo.js';
import { CaraterAtendimentoController } from './carater-atendimento.controller.js';
import {
  ErroCaraterMemoria,
  opInformarCarater,
  PortaCaraterAtendimentoMemoria,
} from './carater-atendimento.js';

const req = () =>
  ({
    headers: {},
    sgh: { sessao: { estabelecimentoAtivo: '1', rede: 'r', usuario: { id: '5', login: 'faturista' } } },
  }) as unknown as RequisicaoAutorizada;
const ctx = { usuario: 5, estabelecimento: 1, correlacao: 'c' };
const porta = () =>
  new PortaCaraterAtendimentoMemoria([
    { contaId: 10, atendimentoId: 100, codigo: null },
    { contaId: 11, atendimentoId: 101, codigo: '2' },
    { contaId: 12, atendimentoId: 102, codigo: null, estabelecimento: 2 },
  ]);

describe('PortaCaraterAtendimentoMemoria', () => {
  it('lê o caráter vazio com as opções e grava o escolhido uma vez só', async () => {
    const p = porta();
    expect(await p.ler(10, 1)).toMatchObject({
      atendimentoId: 100,
      carater: null,
      opcoes: [{ codigo: '1' }, { codigo: '2' }],
    });
    expect(await p.informar(10, ' 1 ', ctx)).toEqual({ contaId: 10, atendimentoId: 100, codigo: '1' });
    expect((await p.ler(10, 1))?.carater).toEqual({ codigo: '1', descricao: 'Eletivo' });
    await expect(p.informar(10, '2', ctx)).rejects.toMatchObject({
      status: 409,
      codigo: 'carater-ja-informado',
    });
    expect(p.informados).toEqual([{ contaId: 10, codigo: '1', usuario: 5 }]);
  });
  it('recusa código fora da terminologia e conta inexistente', async () => {
    const p = porta();
    await expect(p.informar(10, '9', ctx)).rejects.toBeInstanceOf(ErroCaraterMemoria);
    await expect(p.informar(99, '1', ctx)).rejects.toMatchObject({ status: 404 });
    expect(await p.ler(99, 1)).toBeNull();
  });
  it('a conta de outro estabelecimento do mesmo cliente não aparece nem é gravada (404)', async () => {
    const p = porta();
    expect(await p.ler(12, 1)).toBeNull();
    await expect(p.informar(12, '1', ctx)).rejects.toMatchObject({ status: 404 });
    expect(await p.ler(12, 2)).toMatchObject({ atendimentoId: 102, carater: null });
  });
});

describe('CaraterAtendimentoController', () => {
  // A sessão do estabelecimento de código '1' resolve para o id 1 (mapa do cliente).
  beforeAll(async () => {
    desligarMapaEstabelecimentos();
    await ligarMapaEstabelecimentos('cliente_teste', {
      lerSomente: async (_c, fn) =>
        fn({ consultar: async () => [{ id: 1, codigo: '1' }] } as unknown as Parameters<typeof fn>[0]),
    });
  });
  afterAll(() => desligarMapaEstabelecimentos());
  it('sem porta: 503', async () => {
    const c = new CaraterAtendimentoController(null);
    await expect(c.ler('10', req())).rejects.toMatchObject({ status: 503 });
    await expect(c.informar('10', { codigo: '1' }, req())).rejects.toMatchObject({ status: 503 });
  });
  it('lê, informa e recusa a troca (409), a conta inexistente (404) e o corpo inválido (400)', async () => {
    const p = porta();
    const c = new CaraterAtendimentoController(p);
    expect((await c.ler('10', req())).carater).toBeNull();
    await expect(c.ler('99', req())).rejects.toMatchObject({ status: 404 });
    expect(await c.informar('10', { codigo: '2' }, req())).toEqual({
      contaId: 10,
      atendimentoId: 100,
      codigo: '2',
    });
    expect(p.informados[0]).toMatchObject({ usuario: 5 });
    await expect(c.informar('11', { codigo: '1' }, req())).rejects.toMatchObject({ status: 409 });
    await expect(c.informar('99', { codigo: '1' }, req())).rejects.toMatchObject({ status: 404 });
    await expect(c.ler('12', req())).rejects.toMatchObject({ status: 404 });
    await expect(c.informar('12', { codigo: '1' }, req())).rejects.toMatchObject({ status: 404 });
    await expect(c.informar('10', {}, req())).rejects.toMatchObject({ status: 400 });
    await expect(c.informar('10', { codigo: '1', extra: 1 }, req())).rejects.toMatchObject({ status: 400 });
  });
});

describe('operação "informar o caráter"', () => {
  const tx = (codigoAtual: string | null, existe = true) => {
    const alteracoes: unknown[] = [];
    const leituras: unknown[][] = [];
    const t = {
      uma: async (_sql: string, p: unknown[]) => (
        leituras.push(p),
        existe ? { id: 100, versao: 3, codigo: codigoAtual } : null
      ),
      consultar: async () => [
        { id: 7, codigo: '1', descricao: 'Eletivo' },
        { id: 8, codigo: '2', descricao: 'Urgência/Emergência' },
      ],
      alterar: async (...a: unknown[]) => (alteracoes.push(a), 4),
    } as unknown as TxOperacao;
    return { t, alteracoes, leituras };
  };
  const c = { cliente: 'x', estabelecimento: 1, usuario: 5, correlacao: 'c', chaveIdempotencia: 'k' };

  it('grava a FK do caráter com a versão lida; trilha com o código', async () => {
    const { t, alteracoes, leituras } = tx(null);
    const r = await opInformarCarater.gravar(t, { contaId: 10, codigo: '2' }, c);
    expect(leituras[0]).toEqual([10, 1]);
    expect(r).toEqual({ id: 100, atendimentoId: 100, codigo: '2' });
    expect(alteracoes[0]).toEqual(['atendimento', 100, 3, { carater_atendimento_tiss_id: 8 }]);
    expect(opInformarCarater.alvo({ contaId: 10, codigo: '2' }, r)).toEqual({
      tabela: 'atendimento',
      id: 100,
    });
    expect(JSON.stringify(opInformarCarater.trilha?.({ contaId: 10, codigo: '2' }, r, c))).toContain(
      '"codigo":"2"',
    );
  });
  it('recusa a troca (409), o código inválido (409) e a conta inexistente (404)', async () => {
    await expect(opInformarCarater.gravar(tx('1').t, { contaId: 10, codigo: '2' }, c)).rejects.toMatchObject({
      problema: { status: 409 },
    });
    await expect(opInformarCarater.gravar(tx(null).t, { contaId: 10, codigo: '9' }, c)).rejects.toMatchObject(
      {
        problema: { status: 409 },
      },
    );
    await expect(
      opInformarCarater.gravar(tx(null, false).t, { contaId: 10, codigo: '1' }, c),
    ).rejects.toMatchObject({
      problema: { status: 404 },
    });
    await expect(
      opInformarCarater.gravar(tx(null).t, { contaId: 10, codigo: '1' }, { ...c, estabelecimento: null }),
    ).rejects.toMatchObject({ problema: { status: 409 } });
  });
});
