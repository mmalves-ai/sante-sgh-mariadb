// O administrador da plataforma não é usuário do hospital (sem id): as leituras do fluxo de aprovação e dos tipos de
// documento a receber respondem para ele; antes davam 401 e a tela dizia "Sessão encerrada".
import type { Leitor, NucleoProprio } from '@sgh/nucleo';
import { describe, expect, it, vi } from 'vitest';
import type { RequisicaoAutorizada } from '../../autorizacao/guarda.js';
import { FluxoAprovacaoController } from './fluxo-aprovacao.controller.js';
import { tiposDocumentoReceberDoUsuario } from './gestao-propria.js';

vi.mock('../cadastro/comum.js', async (original) => ({
  ...(await original<object>()),
  sessaoDe: () => ({
    login: 'plataforma:admin',
    porta: { cliente: 'x', estabelecimento: 1, usuario: null, correlacao: 't' },
  }),
}));

const leitor = (linhas: Record<string, unknown>[] = []) => {
  const consultar = vi.fn(async () => linhas);
  return { consultar, uma: async () => null } as unknown as Leitor & { consultar: typeof consultar };
};
const controlador = (l: Leitor) =>
  new FluxoAprovacaoController({
    criarExecutor: () => ({}),
    lerSomente: (_c: unknown, fn: (x: Leitor) => unknown) => fn(l),
  } as unknown as NucleoProprio);
const req = {} as RequisicaoAutorizada;

describe('leituras do financeiro para o administrador da plataforma', () => {
  it('configuração do fluxo de aprovação abre; a fila de aprovação dele é vazia', async () => {
    const c = controlador(leitor());
    await expect(c.configuracao(req)).resolves.toMatchObject({ fluxos: [], respostas: [] });
    await expect(c.pendencias(req)).resolves.toEqual([]);
  });
  it('tipos de documento a receber: todos liberados, sem perfil que restrinja', async () => {
    const l = leitor([{ id: 1, codigo: 'fatura', descricao: 'Fatura' }]);
    const r = await tiposDocumentoReceberDoUsuario(l, 1, null);
    expect(r).toMatchObject({ restrito: false, padrao: 1, tipos: [{ tipo: 1, liberado: true }] });
    expect(l.consultar).toHaveBeenCalledTimes(1);
  });
});
