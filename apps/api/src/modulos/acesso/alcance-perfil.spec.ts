// Dar um perfil a alguém não entrega gestão de acessos que o autor não tem: a concessão nominal, a troca pela tela de
// Perfis e permissões e o "Aplicar acessos de…". Fonte de teste, sem banco; dados SINTÉTICOS.
import type { PreviaModeloTela } from '@sgh/contratos';
import { describe, expect, it, vi } from 'vitest';
import type { RequisicaoAutorizada } from '../../autorizacao/guarda.js';
import { ErroProblema } from '../../problema.filter.js';
import { GestaoAcessoController } from './gestao.controller.js';
import { UsuarioModeloController } from './usuario-modelo.controller.js';

const req = {
  headers: { 'idempotency-key': 'alcance-perfil-1' },
  sgh: {
    sessao: {
      rede: 'aa',
      estabelecimentoAtivo: 'aa',
      usuario: { login: 'SINT.AUTOR' },
      permissoes: ['acesso.perfil.gerir'],
    },
  },
} as unknown as RequisicaoAutorizada;

function montar() {
  const gravar = vi.fn(async () => ({ id: '1' }));
  const fonte = {
    destino: 'memoria',
    acoesDoPerfil: async (_r: string, _h: string, perfil: string) =>
      perfil === 'auditor' ? ['conta.ler'] : ['acesso.perfil.gerir', 'acesso.usuario.criar'],
    receita: () => ({ ligada: true, estado: null, motivo: null }),
    gestoresAcesso: async () => [],
    grupos: async () => [],
    usuario: async (_r: string, _h: string, login: string) => ({
      id: login === 'SINT.MODELO' ? 2 : 3,
      login,
      ativo: true,
      bloqueado: false,
      grupo: null,
    }),
    papeisDoUsuario: async () => [],
    historicoPerfis: async (_r: string, _h: string, login: string) =>
      login === 'SINT.MODELO'
        ? ['auditor', 'controle-infeccao'].map((perfil, k) => ({
            id: String(k + 1),
            perfil,
            inicio: new Date(0),
            fim: null,
            revogadoEm: null,
          }))
        : [],
    concederPerfil: gravar,
    executar: gravar,
  };
  const servico = { servicoAutorizacao: { explicar: async () => ({ origensPerfis: new Map() }) } };
  return {
    gravar,
    gestao: new GestaoAcessoController(fonte as never, null, {} as never),
    modelo: new UsuarioModeloController(fonte as never, servico as never, {} as never),
  };
}
const erro = async (p: Promise<unknown>) =>
  (await p.then(
    () => null,
    (e: unknown) => e,
  )) as ErroProblema;

describe('perfil com gestão de acessos que o autor não tem', () => {
  it('conceder o perfil e trocar o da conta recusam sem gravar; sem gestão a mais, o pedido segue', async () => {
    const { gestao, gravar } = montar();
    const conceder = (perfil: string) =>
      gestao.concederPerfil({ login: 'SINT.COLEGA', perfil, motivo: 'chamado 42', senha: 'x' }, req);
    expect((await erro(conceder('gestor-acessos'))).extras.codigo).toBe('acao-que-nao-tem');
    const trocar = (grupo: string) =>
      gestao.executarOperacao(
        'acesso.trocarGrupoUsuario',
        { entrada: { login: 'SINT.COLEGA', grupo }, senha: 'x' },
        req,
      );
    expect((await erro(trocar('GESTORES'))).extras.codigo).toBe('acao-que-nao-tem');
    // Sem sessão real no unitário, o pedido para na confirmação da senha: a regra do alcance não o recusou.
    expect((await erro(conceder('auditor'))).extras?.codigo).not.toBe('acao-que-nao-tem');
    expect((await erro(trocar('auditor'))).extras?.codigo).not.toBe('acao-que-nao-tem');
    expect(gravar).not.toHaveBeenCalled();
  });

  it('aplicar os acessos do modelo deixa o perfil de fora e a prévia diz o motivo', async () => {
    const { modelo } = montar();
    const p: PreviaModeloTela = await modelo.previa(
      'SINT.COLEGA',
      { modelo: 'SINT.MODELO', modo: 'somar' },
      req,
    );
    expect(p.perfisConceder.map((x) => x.perfil)).toEqual(['auditor']);
    expect(p.ignorados).toEqual([
      { tipo: 'perfil', item: 'controle-infeccao', motivo: 'privilegio-nominal' },
    ]);
  });
});
