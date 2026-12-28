// O ponto único da sessão do administrador da plataforma (ADR 0002): o resolvedor troca o usuário pela conta técnica do
// cliente; sem a conta, a sessão segue sem usuário. As exceções do ato profissional existem no catálogo.
import { CLINICAS_DE_GESTAO, PESSOAIS } from '@sgh/dominio-acesso';
import { LOGIN_CONTA_PLATAFORMA } from '@sgh/nucleo';
import { esquemaLogin, LOGIN_RESERVADO_PLATAFORMA } from '@sgh/contratos';
import { describe, expect, it } from 'vitest';
import { ehLoginDaPlataforma, idUsuarioDaSessao } from '../modulos/cadastro/contexto-nucleo.js';
import type { SessaoSintetica } from '../modulos/acesso/sessao-sintetica.js';
import type { ServicoSessao } from '../sessao/servico-sessao.js';
import { CATALOGO_COMPLETO } from './catalogo.js';
import { atoDePessoaDoHospital } from './plataforma.js';
import { type FonteContaPlataforma, ResolvedorSessao } from './resolvedor-sessao.js';

function resolvedor(registro: object, conta: FonteContaPlataforma | null) {
  const servico = {
    ler: () =>
      Promise.resolve({
        registro: { login: 'plataforma:dono', rede: 'r', estabelecimento: 'e', ...registro },
        sessao: { usuario: { id: 'plataforma:7', nome: 'Dono', login: 'plataforma:dono' } },
      }),
  } as unknown as ServicoSessao;
  return new ResolvedorSessao(servico, {} as SessaoSintetica, { resolver: () => 'r' }, false, conta);
}
const req = { headers: { host: 'x', cookie: 'sgh_sessao=abc' } };
const conta = { id: () => Promise.resolve(42) };

describe('sessão do administrador da plataforma', () => {
  it('opera pela conta técnica do cliente e guarda o login da pessoa', async () => {
    const r = await resolvedor({ plataforma: { idAdministrador: 7 } }, conta).resolver(req);
    expect(r?.sessao.usuario).toMatchObject({ id: '42', login: LOGIN_CONTA_PLATAFORMA, nome: 'Dono' });
    expect(r?.plataforma).toBe('plataforma:dono');
    expect(ehLoginDaPlataforma(r?.sessao.usuario.login ?? '')).toBe(true);
  });

  it('sem a conta, segue sem usuário (a porta recusa a gravação); usuário comum nunca é trocado', async () => {
    const semConta = await resolvedor({ plataforma: { idAdministrador: 7 } }, null).resolver(req);
    expect(idUsuarioDaSessao(semConta?.sessao.usuario.id)).toBeNull();
    expect(semConta?.plataforma).toBe('plataforma:dono');
    const comum = await resolvedor({}, conta).resolver(req);
    expect(comum?.plataforma).toBeUndefined();
    expect(comum?.sessao.usuario.login).toBe('plataforma:dono');
  });

  it('o login da conta técnica é um só no núcleo e no contrato, e nenhuma entrada o aceita', () => {
    expect(LOGIN_RESERVADO_PLATAFORMA).toBe(LOGIN_CONTA_PLATAFORMA);
    expect(esquemaLogin.safeParse(LOGIN_CONTA_PLATAFORMA).success).toBe(false);
    expect(esquemaLogin.safeParse('ADMINISTRADOR-DA-PLATAFORMA').success).toBe(false);
    expect(esquemaLogin.safeParse('maria.silva').success).toBe(true);
  });

  it('o ato clínico sai da escrita dele; toda exceção da lista existe no catálogo', () => {
    expect(atoDePessoaDoHospital('pep.evolucao.criar')).toBe(true);
    expect(atoDePessoaDoHospital('organizacao.local.editar')).toBe(false);
    const codigos = new Set(CATALOGO_COMPLETO.map((p) => p.codigo));
    expect([...CLINICAS_DE_GESTAO, ...PESSOAIS].filter((c) => !codigos.has(c))).toEqual([]);
  });
});
