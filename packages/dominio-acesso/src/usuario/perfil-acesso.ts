// Perfil de acesso (o "grupo" da conta): criar, renomear, escolher as ações, inativar e reativar, sem I/O. A API apura o
// fato no banco e grava só o que estas regras deixam:
//   - ninguém dá a um perfil uma ação que não tem (só o administrador da plataforma passa por cima);
//   - ninguém muda as ações nem a situação do perfil que ele próprio usa (segregação de funções);
//   - o perfil que vale para todos os estabelecimentos e o de administração só mudam pelo administrador da plataforma;
//   - o perfil de administração já concede tudo: não se escolhem ações nele;
//   - perfil em uso não se inativa: antes, as pessoas trocam de perfil;
//   - o estabelecimento nunca fica sem quem gere os acessos.
import { PERFIL_GESTOR_ACESSOS } from './ultimo-gestor.js';

export const ACAO_GERIR_PERFIS = 'acesso.perfil.gerir';

export type RecusaPerfilAcesso =
  | 'perfil-inexistente'
  | 'codigo-repetido'
  | 'codigo-reservado'
  | 'acao-que-nao-tem'
  | 'acao-inexistente'
  | 'proprio-perfil'
  | 'perfil-de-todos'
  | 'perfil-administracao'
  | 'administracao-ja-tem-tudo'
  | 'perfil-em-uso'
  | 'ultimo-gestor'
  | 'sem-alteracao';

export const MENSAGEM_PERFIL_ACESSO: Readonly<Record<RecusaPerfilAcesso, string>> = {
  'perfil-inexistente': 'O perfil não existe neste estabelecimento.',
  'codigo-repetido': 'Já existe um perfil com este código. Escolha outro.',
  'codigo-reservado':
    'Este código é de um perfil de gestão do sistema: só o administrador da plataforma pode usá-lo.',
  'acao-que-nao-tem': 'Você só pode incluir num perfil as ações que você mesmo tem.',
  'acao-inexistente': 'Uma das ações escolhidas não existe mais. Abra o perfil de novo.',
  'proprio-perfil':
    'Este é um perfil que você usa: outra pessoa precisa mudar as ações dele (segregação de funções).',
  'perfil-de-todos':
    'Este perfil vale para todos os estabelecimentos: só o administrador da plataforma o altera. Crie uma cópia para este estabelecimento.',
  'perfil-administracao': 'O perfil de administração só é alterado pelo administrador da plataforma.',
  'administracao-ja-tem-tudo': 'O perfil de administração já concede todas as ações: não há o que escolher.',
  'perfil-em-uso': 'Há pessoas usando este perfil. Troque o perfil delas antes de inativar.',
  'ultimo-gestor':
    'Sem este perfil, ninguém mais poderia gerir os acessos do estabelecimento. Dê a gestão de acessos a outra pessoa antes.',
  'sem-alteracao': 'Nada mudou no perfil.',
};

/** Códigos que o sistema reconhece por nome (gestão): perfil comum não os usa. */
const RESERVADOS: ReadonlySet<string> = new Set([
  PERFIL_GESTOR_ACESSOS,
  'administrador-sistema',
  'auditor',
  'suporte-tecnico',
  'admin',
  'master',
]);

export const codigoReservado = (codigo: string): boolean => RESERVADOS.has(codigo.trim().toLowerCase());

/** As ações pedidas que o autor não tem. `plataforma`: o administrador da plataforma pode tudo. */
export function acoesForaDoAlcance(
  pedidas: readonly string[],
  doAutor: ReadonlySet<string>,
  plataforma: boolean,
): string[] {
  return plataforma ? [] : [...new Set(pedidas)].filter((a) => !doAutor.has(a)).sort();
}

/** O que dá poder sobre os acessos dos outros. O resto (o clínico, o faturamento) quem gere acessos entrega sem ter. */
const GESTAO_DE_ACESSOS = /^acesso\.(usuario|perfil|opcao|escopo|grupo|politica2fa|segundofator)\.(?!ler$)/;

/**
 * Pôr alguém num perfil não pode dar a essa pessoa mais poder sobre os acessos do que tem quem a põe: devolve as ações
 * de gestão de acessos do perfil que o autor não tem.
 */
export const gestaoForaDoAlcance = (
  doPerfil: readonly string[],
  doAutor: ReadonlySet<string>,
  plataforma: boolean,
): string[] =>
  acoesForaDoAlcance(
    doPerfil.filter((a) => GESTAO_DE_ACESSOS.test(a)),
    doAutor,
    plataforma,
  );

export interface PerfilApurado {
  /** Vale para todos os estabelecimentos do cliente. */
  readonly deTodos: boolean;
  readonly administracao: boolean;
}

/** Quem pode mexer no perfil (nome, ações ou situação). `unico`: o cliente tem um estabelecimento só. */
export function recusaDeAlcance(
  p: PerfilApurado,
  autor: { readonly plataforma: boolean; readonly unico: boolean },
): RecusaPerfilAcesso | null {
  if (autor.plataforma) return null;
  if (p.administracao) return 'perfil-administracao';
  if (p.deTodos && !autor.unico) return 'perfil-de-todos';
  return null;
}

export interface AlteracaoPerfilAcesso extends PerfilApurado {
  readonly atuais: ReadonlySet<string>;
  readonly incluir: readonly string[];
  readonly retirar: readonly string[];
  readonly textoMudou: boolean;
  /** O autor usa este perfil. */
  readonly doAutor: boolean;
}

export type PlanoPerfilAcesso =
  { recusa: RecusaPerfilAcesso } | { incluir: string[]; retirar: string[]; tiraGestao: boolean };

/** O que de fato muda (o que já está como pedido não conta), ou a recusa. */
export function planoPerfilAcesso(
  a: AlteracaoPerfilAcesso,
  autor: { readonly plataforma: boolean; readonly unico: boolean },
): PlanoPerfilAcesso {
  const r = recusaDeAlcance(a, autor);
  if (r) return { recusa: r };
  const incluir = [...new Set(a.incluir)].filter((x) => !a.atuais.has(x)).sort();
  const retirar = [...new Set(a.retirar)].filter((x) => a.atuais.has(x) && !a.incluir.includes(x)).sort();
  const acoes = incluir.length + retirar.length;
  if (acoes === 0 && !a.textoMudou) return { recusa: 'sem-alteracao' };
  if (acoes > 0 && a.administracao) return { recusa: 'administracao-ja-tem-tudo' };
  if (acoes > 0 && a.doAutor) return { recusa: 'proprio-perfil' };
  return { incluir, retirar, tiraGestao: retirar.includes(ACAO_GERIR_PERFIS) };
}
