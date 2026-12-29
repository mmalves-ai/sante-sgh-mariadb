import { describe, expect, it } from 'vitest';
import {
  ACAO_GERIR_PERFIS,
  acoesForaDoAlcance,
  codigoReservado,
  gestaoForaDoAlcance,
  planoPerfilAcesso,
  recusaDeAlcance,
} from './perfil-acesso.js';

const gestor = { plataforma: false, unico: false };
const plataforma = { plataforma: true, unico: false };
const base = {
  deTodos: false,
  administracao: false,
  atuais: new Set(['a.b.ler', ACAO_GERIR_PERFIS]),
  incluir: [] as string[],
  retirar: [] as string[],
  textoMudou: false,
  doAutor: false,
};

describe('perfil de acesso', () => {
  it('ninguém dá a ação que não tem; o administrador da plataforma pode', () => {
    const tenho = new Set(['a.b.ler']);
    expect(acoesForaDoAlcance(['a.b.ler', 'a.b.editar', 'a.b.editar'], tenho, false)).toEqual(['a.b.editar']);
    expect(acoesForaDoAlcance(['a.b.editar'], tenho, true)).toEqual([]);
  });

  it('perfil de todos e de administração: só a plataforma (ou o cliente de um estabelecimento só)', () => {
    expect(recusaDeAlcance({ deTodos: true, administracao: false }, gestor)).toBe('perfil-de-todos');
    expect(
      recusaDeAlcance({ deTodos: true, administracao: false }, { plataforma: false, unico: true }),
    ).toBeNull();
    expect(recusaDeAlcance({ deTodos: true, administracao: true }, { plataforma: false, unico: true })).toBe(
      'perfil-administracao',
    );
    expect(recusaDeAlcance({ deTodos: true, administracao: true }, plataforma)).toBeNull();
  });

  it('só o que muda entra no plano, e a retirada da gestão é apontada', () => {
    expect(
      planoPerfilAcesso(
        { ...base, incluir: ['a.b.ler', 'c.d.ler'], retirar: ['x.y.z', ACAO_GERIR_PERFIS] },
        gestor,
      ),
    ).toEqual({ incluir: ['c.d.ler'], retirar: [ACAO_GERIR_PERFIS], tiraGestao: true });
    expect(planoPerfilAcesso(base, gestor)).toEqual({ recusa: 'sem-alteracao' });
    expect(planoPerfilAcesso({ ...base, textoMudou: true }, gestor)).toMatchObject({ incluir: [] });
  });

  it('as ações do próprio perfil não; o nome pode', () => {
    expect(planoPerfilAcesso({ ...base, doAutor: true, incluir: ['c.d.ler'] }, gestor)).toEqual({
      recusa: 'proprio-perfil',
    });
    expect(planoPerfilAcesso({ ...base, doAutor: true, textoMudou: true }, gestor)).toMatchObject({
      retirar: [],
    });
    expect(planoPerfilAcesso({ ...base, administracao: true, incluir: ['c.d.ler'] }, plataforma)).toEqual({
      recusa: 'administracao-ja-tem-tudo',
    });
  });

  it('código reservado sem diferença de maiúscula', () => {
    expect(codigoReservado(' Gestor-Acessos ')).toBe(true);
    expect(codigoReservado('ENFERMAGEM NOITE')).toBe(false);
  });

  it('pôr alguém num perfil não entrega gestão de acessos que o autor não tem; o clínico não conta', () => {
    const autor = new Set(['acesso.usuario.editar']);
    const doPerfil = ['acesso.usuario.editar', 'acesso.perfil.editar', 'pep.evolucao.assinar'];
    expect(gestaoForaDoAlcance(doPerfil, autor, false)).toEqual(['acesso.perfil.editar']);
    expect(gestaoForaDoAlcance(['pep.evolucao.assinar', 'acesso.perfil.ler'], autor, false)).toEqual([]);
    expect(gestaoForaDoAlcance(doPerfil, autor, true)).toEqual([]);
  });
});
