// Senha migrada (dono, 07/12/2026): quem entrou com a senha do sistema anterior só troca a senha até trocá-la. A guarda
// real recusa no servidor (403 troca-senha-pendente) toda rota sem @LiberadaNaTrocaDeSenha (PIN incluído); a senha provisória
// comum não muda de comportamento. Sessão sintética.
import type { ExecutionContext } from '@nestjs/common';
import { Reflector } from '@nestjs/core';
import { ESCOPOS_SEM_RESTRICAO, PERMISSOES_ACESSO, type Sessao } from '@sgh/contratos';
import { describe, expect, it } from 'vitest';
import { LiberadaNaTrocaDeSenha, Permissao } from './decoradores.js';
import { GuardaPermissao } from './guarda.js';
import type { ResolvedorSessao } from './resolvedor-sessao.js';
import { RegistradorTrilhaMemoria } from './trilha.js';

class Rotas {
  @Permissao(PERMISSOES_ACESSO.senhaTrocar)
  @LiberadaNaTrocaDeSenha('teste')
  trocar() {
    return 1;
  }

  // Mesma permissão da troca, mas sem a marca: o PIN não escapa da troca obrigatória.
  @Permissao(PERMISSOES_ACESSO.senhaTrocar)
  pin() {
    return 1;
  }

  @Permissao('cadastro.paciente.ler')
  pacientes() {
    return 1;
  }
}

const sessao = (trocaSenha: Sessao['trocaSenha'], trocaSenhaPeloNovo = true) =>
  ({
    id: 'sessao-sintetica',
    bloqueada: false,
    permissoes: [PERMISSOES_ACESSO.senhaTrocar, 'cadastro.paciente.ler'],
    escopos: { ...ESCOPOS_SEM_RESTRICAO },
    estabelecimentoAtivo: 'aa',
    rede: 'rede-sintetica',
    usuario: { id: 'u1', login: 'SINT.MIG', nome: 'SINTETICO' },
    trocaSenha,
    trocaSenhaPeloNovo,
  }) as unknown as Sessao;

function guarda(s: Sessao) {
  const resolvedor = {
    resolver: async () => ({ sessao: s, real: true }),
    csrfConfere: async () => true,
  } as unknown as ResolvedorSessao;
  return new GuardaPermissao(new Reflector(), resolvedor, new RegistradorTrilhaMemoria());
}

const ctx = (handler: () => unknown) =>
  ({
    getHandler: () => handler,
    getClass: () => Rotas,
    switchToHttp: () => ({ getRequest: () => ({ method: 'GET', url: '/api/x', headers: {} }) }),
  }) as unknown as ExecutionContext;

const resultado = (p: Promise<unknown>) =>
  p.then(
    () => 'ok',
    (e: { tipo?: string }) => e.tipo ?? 'erro',
  );

describe('troca de senha pendente pela senha migrada', () => {
  it('só a troca da senha passa; o resto é 403 troca-senha-pendente', async () => {
    const g = guarda(sessao('senha-migrada'));
    expect(await resultado(g.canActivate(ctx(Rotas.prototype.trocar)))).toBe('ok');
    expect(await resultado(g.canActivate(ctx(Rotas.prototype.pacientes)))).toBe('troca-senha-pendente');
    expect(await resultado(g.canActivate(ctx(Rotas.prototype.pin)))).toBe('troca-senha-pendente');
  });

  it('a senha provisória comum, a sessão sem troca e a troca indisponível por aqui não são travadas', async () => {
    for (const s of [sessao('senha-provisoria'), sessao(null), sessao('senha-migrada', false)])
      expect(await resultado(guarda(s).canActivate(ctx(Rotas.prototype.pacientes)))).toBe('ok');
  });
});
