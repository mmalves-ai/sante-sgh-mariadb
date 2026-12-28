// A seção do cliente inteiro exige permissão própria (F3.3, linha 03-PEP L124, correção): quem só administra o
// estabelecimento não muda os outros estabelecimentos do cliente.
import { criarAbility, regrasDeAcesso } from '@sgh/dominio-acesso';
import { describe, expect, it, vi } from 'vitest';
import {
  exigirNivelDoCliente,
  gravaNoCliente,
  SumarioAltaSecoesController,
  PERMISSOES_SUMARIO_SECOES,
} from './sumario-alta-secoes.controller.js';

describe('nível do cliente nas seções do sumário de alta', () => {
  const corpo = { doCliente: true, codigo: 'orient', descricao: 'Orientações', tipoConteudo: 'orientacoes' };

  it('recusa 403 a seção do cliente inteiro sem pep.admin.cliente', () => {
    let status = 0;
    try {
      exigirNivelDoCliente(corpo, (c) => c === PERMISSOES_SUMARIO_SECOES.editar);
    } catch (e) {
      status = (e as { status?: number }).status ?? (e as { getStatus?: () => number }).getStatus?.() ?? -1;
    }
    expect(status).toBe(403);
  });

  it('o período de consulta vale para todos os estabelecimentos: gravar pede pep.admin.cliente', async () => {
    const gravarPeriodo = vi.fn(async () => ({ id: 1 }));
    const tela = new SumarioAltaSecoesController({ gravarPeriodo } as never);
    const req = (permissoes: string[]) =>
      ({
        id: 'teste',
        headers: {},
        sgh: {
          sessao: { usuario: { id: '1', login: 'SINT' }, rede: 'r', estabelecimentoAtivo: 'aa' },
          ability: criarAbility(regrasDeAcesso(permissoes, null)),
        },
      }) as never;
    let status = 0;
    try {
      await tela.gravarPeriodo(req([PERMISSOES_SUMARIO_SECOES.editar]), {});
    } catch (e) {
      status = (e as { getStatus?: () => number }).getStatus?.() ?? (e as { status?: number }).status ?? -1;
    }
    expect(status).toBe(403);
    expect(gravarPeriodo).not.toHaveBeenCalled();
    await tela.gravarPeriodo(req([PERMISSOES_SUMARIO_SECOES.editar, PERMISSOES_SUMARIO_SECOES.cliente]), {});
    expect(gravarPeriodo).toHaveBeenCalledTimes(1);
  });

  it('aceita com a permissão do cliente; a seção do estabelecimento só pede a de editar', () => {
    expect(() => exigirNivelDoCliente(corpo, (c) => c === PERMISSOES_SUMARIO_SECOES.cliente)).not.toThrow();
    expect(() => exigirNivelDoCliente({ ...corpo, doCliente: false }, () => false)).not.toThrow();
    expect(gravaNoCliente({ doCliente: 'true' })).toBe(false);
    expect(gravaNoCliente(null)).toBe(false);
  });
});
