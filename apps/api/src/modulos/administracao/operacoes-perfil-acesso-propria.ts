// Perfil de acesso (criar, renomear, escolher as ações, inativar) e profissional da conta (ligar e encerrar), pelo
// Executor (trilha, saída e idempotência na mesma transação). As regras do perfil ficam no domínio
// (`@sgh/dominio-acesso`, perfil-acesso.ts); aqui só a leitura do fato e a gravação. Quem é o administrador da
// plataforma vem da marca do núcleo, nunca da entrada. Retirar uma ação é exclusão lógica: nada é apagado.
import { esquemaLogin } from '@sgh/contratos';
import {
  ACAO_GERIR_PERFIS,
  codigoReservado,
  MENSAGEM_PERFIL_ACESSO,
  planoPerfilAcesso,
  recusaDeAlcance,
  type RecusaPerfilAcesso,
} from '@sgh/dominio-acesso';
import {
  atorPlataformaAtual,
  definirOperacao,
  type Leitor,
  origemComoAtual,
  recusa,
  type TxOperacao,
} from '@sgh/nucleo';
import { z } from 'zod';
import {
  desligarContaDoProfissional,
  ligarContaAoProfissional,
  TABELAS_VINCULO_PROFISSIONAL,
} from '../cadastro/vinculo-login-proprio.js';

const num = (v: unknown): number => Number(v);
const bool = (v: unknown): boolean => v === true || Number(v) === 1;
const recusar = (r: RecusaPerfilAcesso, campo?: string) =>
  recusa(r, MENSAGEM_PERFIL_ACESSO[r], campo ? { campos: [campo] } : undefined);
const LOTE = 500;

export const autorDaPlataforma = (): boolean =>
  atorPlataformaAtual() !== null || origemComoAtual()?.atorTipo === 'plataforma';

/** O cliente tem um estabelecimento só: o perfil "de todos" é o dele. */
export async function clienteDeUmEstabelecimento(l: Leitor): Promise<boolean> {
  const x = await l.uma('SELECT COUNT(*) AS n FROM estabelecimento WHERE ativo AND excluido_em IS NULL', []);
  return num(x?.['n'] ?? 0) <= 1;
}

const acao = z.string().regex(/^[A-Za-z0-9._-]{3,120}$/, 'Ação inválida.');
const nome = z.string().trim().min(3, 'Informe o nome do perfil (3 letras ou mais).').max(150);
const descricao = z.string().trim().max(500).nullable();
const motivo = z.string().trim().min(3, 'Informe o motivo.').max(500);
const versao = z.number().int().positive();
const id = z.number().int().positive();

export const esquemaCriarPerfilAcesso = z
  .object({
    codigo: z
      .string()
      .trim()
      .regex(
        /^[A-Za-z0-9][A-Za-z0-9 ._-]{1,29}$/,
        'O código tem de 2 a 30 letras, números, espaço, ponto ou hífen, sem acento.',
      ),
    nome,
    descricao,
    deTodos: z.boolean(),
    acoes: z.array(acao).max(20_000),
  })
  .strict();
export const esquemaAlterarPerfilAcesso = z
  .object({
    id,
    versao,
    nome,
    descricao,
    incluir: z.array(acao).max(20_000),
    retirar: z.array(acao).max(20_000),
    motivo,
  })
  .strict();
export const esquemaSituacaoPerfilAcesso = z.object({ id, versao, ativo: z.boolean(), motivo }).strict();

/** Inclui (ou reabre) as ações no perfil; ação que não existe mais recusa tudo. */
async function incluirAcoes(tx: TxOperacao, perfil: number, codigos: readonly string[]): Promise<void> {
  const agora = new Date();
  for (let i = 0; i < codigos.length; i += LOTE) {
    const lote = codigos.slice(i, i + LOTE);
    const marcas = lote.map(() => '?').join(',');
    const x = await tx.uma(
      `SELECT COUNT(*) AS n FROM acao_sistema WHERE ativo AND permissionavel AND codigo IN (${marcas})`,
      lote,
    );
    if (num(x?.['n'] ?? 0) !== lote.length) throw recusar('acao-inexistente', 'acoes');
    await tx.executar(
      `INSERT INTO perfil_acao (perfil_acesso_id, acao_sistema_id, criado_em, criado_por)
       SELECT ?, a.id, ?, ? FROM acao_sistema a WHERE a.codigo IN (${marcas})
       ON DUPLICATE KEY UPDATE permitido = TRUE, abrangencia = 'estabelecimento', excluido_em = NULL, excluido_por = NULL,
         alterado_em = ?, alterado_por = ?, versao = perfil_acao.versao + 1`,
      [perfil, agora, tx.contexto.usuario, ...lote, agora, tx.contexto.usuario],
    );
  }
}

async function retirarAcoes(tx: TxOperacao, perfil: number, codigos: readonly string[]): Promise<void> {
  const agora = new Date();
  for (let i = 0; i < codigos.length; i += LOTE) {
    const lote = codigos.slice(i, i + LOTE);
    await tx.executar(
      `UPDATE perfil_acao SET excluido_em = ?, excluido_por = ?, alterado_em = ?, alterado_por = ?, versao = versao + 1
        WHERE perfil_acesso_id = ? AND excluido_em IS NULL
          AND acao_sistema_id IN (SELECT id FROM acao_sistema WHERE codigo IN (${lote.map(() => '?').join(',')}))`,
      [agora, tx.contexto.usuario, agora, tx.contexto.usuario, perfil, ...lote],
    );
  }
}

/** O perfil visível no estabelecimento, travado. */
async function perfilTravado(tx: TxOperacao, idPerfil: number) {
  const [p] = await tx.consultarParaAtualizar(
    `SELECT id, estabelecimento_id, codigo, nome, descricao, administrador, acesso_amplo, ativo FROM perfil_acesso
      WHERE id = ? AND excluido_em IS NULL AND (estabelecimento_id IS NULL OR estabelecimento_id = ?)`,
    [idPerfil, tx.contexto.estabelecimento],
    { teto: 1 },
  );
  if (!p) throw recusar('perfil-inexistente');
  return {
    codigo: String(p['codigo']),
    nome: String(p['nome']),
    descricao: p['descricao'] === null ? null : String(p['descricao']),
    ativo: bool(p['ativo']),
    deTodos: p['estabelecimento_id'] === null,
    administracao: bool(p['administrador']) || bool(p['acesso_amplo']),
  };
}

const EM_USO = `up.excluido_em IS NULL AND (up.vigencia_fim IS NULL OR up.vigencia_fim >= CURRENT_DATE)
  AND u.excluido_em IS NULL AND u.situacao <> 'inativo'`;

/** Sem a gestão neste perfil, algum estabelecimento que o usa ficaria sem quem gere os acessos? */
async function deixariaSemGestor(tx: TxOperacao, perfil: number): Promise<boolean> {
  const x = await tx.uma(
    `SELECT COUNT(*) AS n FROM (
       SELECT DISTINCT up.estabelecimento_id AS est FROM usuario_perfil up JOIN usuario u ON u.id = up.usuario_id
        WHERE up.perfil_acesso_id = ? AND ${EM_USO}) d
      WHERE NOT EXISTS (
        SELECT 1 FROM usuario_perfil up JOIN usuario u ON u.id = up.usuario_id
          JOIN perfil_acesso p ON p.id = up.perfil_acesso_id AND p.ativo AND p.excluido_em IS NULL
         WHERE up.estabelecimento_id = d.est AND up.perfil_acesso_id <> ? AND ${EM_USO} AND u.situacao = 'ativo'
           AND up.vigencia_inicio <= CURRENT_DATE
           AND (p.administrador OR EXISTS (SELECT 1 FROM perfil_acao pa JOIN acao_sistema a ON a.id = pa.acao_sistema_id
                 WHERE pa.perfil_acesso_id = p.id AND pa.permitido AND pa.excluido_em IS NULL AND a.codigo = ?)))`,
    [perfil, perfil, ACAO_GERIR_PERFIS],
  );
  return num(x?.['n'] ?? 0) > 0;
}

const operacaoCriar = definirOperacao({
  nome: 'acesso.criar_perfil_acesso',
  tabelas: ['perfil_acesso', 'perfil_acao'],
  entrada: esquemaCriarPerfilAcesso,
  critica: true,
  async gravar(tx, e, ctx) {
    const plataforma = autorDaPlataforma();
    if (!plataforma && codigoReservado(e.codigo)) throw recusar('codigo-reservado', 'codigo');
    if (!plataforma && e.deTodos) throw recusar('perfil-de-todos');
    // O mesmo código no estabelecimento e em todos confundiria a escolha na ficha do usuário: um só, também o excluído.
    const repetido = await tx.uma(
      `SELECT id FROM perfil_acesso WHERE codigo = ? AND (? OR estabelecimento_id IS NULL OR estabelecimento_id = ?) LIMIT 1`,
      [e.codigo, e.deTodos, ctx.estabelecimento],
    );
    if (repetido) throw recusar('codigo-repetido', 'codigo');
    const acoes = [...new Set(e.acoes)].sort();
    const novo = await tx.incluir('perfil_acesso', {
      estabelecimento_id: e.deTodos ? null : ctx.estabelecimento,
      codigo: e.codigo,
      nome: e.nome,
      descricao: e.descricao || null,
      ativo: true,
      ativado_em: new Date(),
      origem: 'sistema',
    });
    await incluirAcoes(tx, novo, acoes);
    return { id: novo, incluidas: acoes.length };
  },
  alvo: (_e, r) => ({ tabela: 'perfil_acesso', id: r.id }),
  trilha: (e) => ({ dados: { perfil: e.codigo, deTodos: e.deTodos, acoesIncluidas: [...e.acoes].sort() } }),
});

const operacaoAlterar = definirOperacao({
  nome: 'acesso.alterar_perfil_acesso',
  tabelas: ['perfil_acesso', 'perfil_acao'],
  entrada: esquemaAlterarPerfilAcesso,
  critica: true,
  async gravar(tx, e) {
    const p = await perfilTravado(tx, e.id);
    const atuais = await tx.consultar(
      `SELECT a.codigo FROM perfil_acao pa JOIN acao_sistema a ON a.id = pa.acao_sistema_id
        WHERE pa.perfil_acesso_id = ? AND pa.permitido AND pa.excluido_em IS NULL`,
      [e.id],
      { teto: 100_000 },
    );
    const doAutor =
      tx.contexto.usuario !== null &&
      (await tx.uma(
        `SELECT up.id FROM usuario_perfil up JOIN usuario u ON u.id = up.usuario_id
          WHERE up.usuario_id = ? AND up.perfil_acesso_id = ? AND ${EM_USO} LIMIT 1`,
        [tx.contexto.usuario, e.id],
      )) !== null;
    const plano = planoPerfilAcesso(
      {
        ...p,
        atuais: new Set(atuais.map((x) => String(x['codigo']))),
        incluir: e.incluir,
        retirar: e.retirar,
        textoMudou: e.nome !== p.nome || (e.descricao || null) !== p.descricao,
        doAutor,
      },
      { plataforma: autorDaPlataforma(), unico: await clienteDeUmEstabelecimento(tx) },
    );
    if ('recusa' in plano) throw recusar(plano.recusa);
    if (plano.tiraGestao && (await deixariaSemGestor(tx, e.id))) throw recusar('ultimo-gestor');
    // A versão do perfil sobe também quando só as ações mudam: duas telas abertas não se sobrescrevem.
    const v = await tx.alterar('perfil_acesso', e.id, e.versao, {
      nome: e.nome,
      descricao: e.descricao || null,
    });
    await retirarAcoes(tx, e.id, plano.retirar);
    await incluirAcoes(tx, e.id, plano.incluir);
    // O resultado da operação só leva valores simples: os códigos vão separados por espaço.
    return { id: e.id, versao: v, incluidas: plano.incluir.join(' '), retiradas: plano.retirar.join(' ') };
  },
  alvo: (e) => ({ tabela: 'perfil_acesso', id: e.id }),
  trilha: (e, r) => ({
    motivo: e.motivo,
    dados: {
      acoesIncluidas: r.incluidas.split(' ').filter(Boolean),
      acoesRetiradas: r.retiradas.split(' ').filter(Boolean),
    },
  }),
});

const operacaoSituacao = definirOperacao({
  nome: 'acesso.situacao_perfil_acesso',
  tabelas: ['perfil_acesso'],
  entrada: esquemaSituacaoPerfilAcesso,
  acao: 'alteracao',
  critica: true,
  async gravar(tx, e) {
    const p = await perfilTravado(tx, e.id);
    const r = recusaDeAlcance(p, {
      plataforma: autorDaPlataforma(),
      unico: await clienteDeUmEstabelecimento(tx),
    });
    if (r) throw recusar(r);
    if (p.ativo === e.ativo) throw recusar('sem-alteracao');
    if (!e.ativo) {
      const uso = await tx.uma(
        `SELECT COUNT(DISTINCT u.id) AS n FROM usuario_perfil up JOIN usuario u ON u.id = up.usuario_id
          WHERE up.perfil_acesso_id = ? AND ${EM_USO}`,
        [e.id],
      );
      if (num(uso?.['n'] ?? 0) > 0) throw recusar('perfil-em-uso');
    }
    const v = await tx.alterar('perfil_acesso', e.id, e.versao, {
      ativo: e.ativo,
      ...(e.ativo ? { ativado_em: new Date(), desativado_em: null } : { desativado_em: new Date() }),
    });
    return { id: e.id, versao: v };
  },
  alvo: (e) => ({ tabela: 'perfil_acesso', id: e.id }),
  trilha: (e) => ({ motivo: e.motivo, dados: { ativo: e.ativo } }),
});

export const OPERACOES_PERFIL_ACESSO = {
  'acesso.criarPerfilAcesso': operacaoCriar,
  'acesso.alterarPerfilAcesso': operacaoAlterar,
  'acesso.situacaoPerfilAcesso': operacaoSituacao,
} as const;
export const NOMES_OPERACOES_PERFIL_ACESSO = Object.keys(OPERACOES_PERFIL_ACESSO);

// ── Profissional da conta (ficha do usuário) ────────────────────────────────────────────────────

const operacaoLigarProfissional = definirOperacao({
  nome: 'acesso.ligar_profissional_usuario',
  tabelas: [...TABELAS_VINCULO_PROFISSIONAL],
  entrada: z
    .object({ login: esquemaLogin, profissional: id, pessoaConferida: z.boolean().optional() })
    .strict(),
  acao: 'inclusao',
  critica: true,
  async gravar(tx, e, ctx) {
    return ligarContaAoProfissional(tx, {
      login: e.login,
      profissional: e.profissional,
      est: num(ctx.estabelecimento),
      pessoaConferida: e.pessoaConferida,
    });
  },
  alvo: (_e, r) => ({ tabela: 'usuario_vinculo_profissional', id: r.vinculo }),
  eventos: (e, r) => [
    {
      tipo: 'acesso.usuario.profissional_ligado',
      carga: { idUsuario: r.usuario, profissional: e.profissional },
    },
  ],
  trilha: (e, r) => ({
    dados: {
      idUsuario: r.usuario,
      profissional: e.profissional,
      // Sem CPF para comparar, valeu a palavra de quem ligou.
      pessoaConferida: r.conferidaPeloCadastro ? 'pelo cadastro' : 'por quem ligou',
    },
  }),
});

const operacaoEncerrarProfissional = definirOperacao({
  nome: 'acesso.encerrar_profissional_usuario',
  tabelas: [...TABELAS_VINCULO_PROFISSIONAL],
  entrada: z.object({ login: esquemaLogin, motivo }).strict(),
  acao: 'alteracao',
  critica: true,
  async gravar(tx, e, ctx) {
    const u = await tx.uma('SELECT id FROM usuario WHERE login = ? AND excluido_em IS NULL', [e.login]);
    if (!u) throw recusa('usuario-inexistente', 'Não há conta com este login neste cliente.');
    const usuario = num(u['id']);
    const r = await desligarContaDoProfissional(tx, { usuario, est: num(ctx.estabelecimento) });
    return { usuario, ...r };
  },
  alvo: (_e, r) => ({ tabela: r.tabela, id: r.vinculo }),
  eventos: (_e, r) => [
    {
      tipo: 'acesso.usuario.profissional_encerrado',
      carga: { idUsuario: r.usuario, profissional: r.profissional },
    },
  ],
  trilha: (e, r) => ({ motivo: e.motivo, dados: { idUsuario: r.usuario, profissional: r.profissional } }),
});

export const OPERACOES_PROFISSIONAL_USUARIO = {
  'acesso.ligarProfissionalUsuario': operacaoLigarProfissional,
  'acesso.encerrarProfissionalUsuario': operacaoEncerrarProfissional,
} as const;
export const NOMES_OPERACOES_PROFISSIONAL_USUARIO = Object.keys(OPERACOES_PROFISSIONAL_USUARIO);
