// Cadastro do caixa do balcão e de quem o opera (07-FIN), sobre o banco próprio. Sem caixa e sem operador ninguém recebe
// do particular: a abertura do caixa procura aqui o caixa da pessoa.
// Contrato de efeito (caixa-cadastro.int.spec.ts): caixa (código único no estabelecimento) e um operador_caixa por
// pessoa; quem sai da lista fica marcado excluído, com autor e data, e quem volta no mesmo dia retoma a mesma linha.
import { type ContextoOperacao, definirOperacao, erroConflitoVersao, type Leitor, recusa } from '@sgh/nucleo';
import { z } from 'zod';

type Linha = Record<string, unknown>;
const n = (v: unknown) => Number(v ?? 0);
const txt = (v: unknown) => (v === null || v === undefined ? '' : String(v));

const id = z.number().int().positive();
export const esquemaGravarCaixa = z
  .object({
    /** Nulo: caixa novo. */
    id: id.nullable(),
    versao: id.nullable(),
    codigo: z.string().trim().min(1, 'Informe o código.').max(30),
    descricao: z.string().trim().min(3, 'Informe a descrição.').max(150),
    ativo: z.boolean(),
    operadores: z.array(id).max(200),
  })
  .strict()
  .refine((e) => (e.id === null) === (e.versao === null), { path: ['versao'], message: 'Releia o caixa.' });
export type GravarCaixa = z.infer<typeof esquemaGravarCaixa>;

const estDe = (ctx: ContextoOperacao): number => {
  if (ctx.estabelecimento === null)
    throw recusa('sem-estabelecimento', 'Escolha o estabelecimento da sessão.');
  return ctx.estabelecimento;
};

/** Os caixas do estabelecimento com os operadores, e as pessoas que trabalham nele (para escolher o operador). */
export async function caixasDoCadastro(l: Leitor, est: number) {
  const caixas = await l.consultar<Linha>(
    `SELECT id, versao, codigo, descricao, ativo FROM caixa
      WHERE estabelecimento_id = ? AND excluido_em IS NULL ORDER BY ativo DESC, codigo`,
    [est],
    { teto: 500 },
  );
  const operadores = await l.consultar<Linha>(
    `SELECT oc.caixa_id, oc.usuario_id, u.nome, u.login FROM operador_caixa oc
       JOIN caixa c ON c.id = oc.caixa_id JOIN usuario u ON u.id = oc.usuario_id
      WHERE c.estabelecimento_id = ? AND oc.excluido_em IS NULL
        AND (oc.data_desativacao IS NULL OR oc.data_desativacao >= CURRENT_DATE)
      ORDER BY u.nome`,
    [est],
    { teto: 5_000 },
  );
  const pessoas = await l.consultar<Linha>(
    `SELECT DISTINCT u.id, u.nome, u.login FROM usuario_estabelecimento ue JOIN usuario u ON u.id = ue.usuario_id
      WHERE ue.estabelecimento_id = ? AND ue.excluido_em IS NULL AND u.excluido_em IS NULL
        AND (ue.vigencia_fim IS NULL OR ue.vigencia_fim >= CURRENT_DATE)
      ORDER BY u.nome`,
    [est],
    { teto: 5_000 },
  );
  const pessoa = (x: Linha, chave: string) => ({
    id: n(x[chave]),
    nome: `${txt(x['nome'])} (${txt(x['login'])})`,
  });
  return {
    caixas: caixas.map((c) => ({
      id: n(c['id']),
      versao: n(c['versao']),
      codigo: txt(c['codigo']),
      descricao: txt(c['descricao']),
      ativo: n(c['ativo']) === 1,
      operadores: operadores
        .filter((o) => n(o['caixa_id']) === n(c['id']))
        .map((o) => pessoa(o, 'usuario_id')),
    })),
    pessoas: pessoas.map((x) => pessoa(x, 'id')),
  };
}

export const opGravarCaixa = definirOperacao({
  nome: 'faturamento.gravar-caixa',
  tabelas: ['caixa', 'operador_caixa'],
  entrada: esquemaGravarCaixa,
  async gravar(tx, e: GravarCaixa, ctx) {
    const est = estDe(ctx);
    const repetido = await tx.uma<Linha>(
      'SELECT id FROM caixa WHERE estabelecimento_id = ? AND codigo = ? AND id <> ?',
      [est, e.codigo, e.id ?? 0],
    );
    if (repetido)
      throw recusa('codigo-repetido', 'Já existe um caixa com este código.', { campos: ['codigo'] });
    let caixa = e.id;
    if (caixa === null) {
      caixa = await tx.incluir('caixa', {
        estabelecimento_id: est,
        codigo: e.codigo,
        descricao: e.descricao,
        ativo: e.ativo,
      });
    } else {
      const [c] = await tx.consultarParaAtualizar<Linha>(
        'SELECT id, versao FROM caixa WHERE id = ? AND estabelecimento_id = ? AND excluido_em IS NULL',
        [caixa, est],
        { teto: 1 },
      );
      if (!c) throw recusa('caixa-inexistente', 'O caixa não existe neste hospital.', { campos: ['id'] });
      if (n(c['versao']) !== e.versao) throw erroConflitoVersao(['caixa']);
      await tx.alterar('caixa', caixa, n(c['versao']), {
        codigo: e.codigo,
        descricao: e.descricao,
        ativo: e.ativo,
      });
    }
    // Quem está com o caixa aberto precisa fechá-lo antes de perder o acesso.
    const abertas = await tx.consultar<Linha>(
      `SELECT s.operador_usuario_id AS u, us.nome FROM sessao_caixa s JOIN usuario us ON us.id = s.operador_usuario_id
        WHERE s.caixa_id = ? AND s.situacao IN ('aberta','reaberta') AND s.excluido_em IS NULL`,
      [caixa],
      { teto: 500 },
    );
    const presa = abertas.find((s) => !e.ativo || !e.operadores.includes(n(s['u'])));
    if (presa)
      throw recusa(
        'caixa-aberto',
        `${txt(presa['nome'])} está com este caixa aberto: feche o caixa antes de inativá-lo ou de tirar o operador.`,
        { campos: [e.ativo ? 'operadores' : 'ativo'] },
      );
    const atuais = await tx.consultarParaAtualizar<Linha>(
      `SELECT id, versao, usuario_id, excluido_em, data_ativacao = CURRENT_DATE AS de_hoje FROM operador_caixa
        WHERE caixa_id = ? AND (data_desativacao IS NULL OR data_desativacao >= CURRENT_DATE)`,
      [caixa],
      { teto: 5_000 },
    );
    const desejados = new Set(e.operadores);
    for (const a of atuais)
      if (a['excluido_em'] === null && !desejados.has(n(a['usuario_id'])))
        await tx.excluir('operador_caixa', n(a['id']), n(a['versao']));
    for (const u of desejados) {
      if (atuais.some((a) => n(a['usuario_id']) === u && a['excluido_em'] === null)) continue;
      const daqui = await tx.uma(
        `SELECT ue.id FROM usuario_estabelecimento ue JOIN usuario u ON u.id = ue.usuario_id
          WHERE ue.usuario_id = ? AND ue.estabelecimento_id = ? AND ue.excluido_em IS NULL AND u.excluido_em IS NULL
            AND (ue.vigencia_fim IS NULL OR ue.vigencia_fim >= CURRENT_DATE) LIMIT 1`,
        [u, est],
      );
      if (!daqui)
        throw recusa('operador-de-fora', 'O operador escolhido não trabalha neste hospital.', {
          campos: ['operadores'],
        });
      const deHoje = atuais.find((a) => n(a['usuario_id']) === u && n(a['de_hoje']) === 1);
      if (deHoje)
        await tx.alterar('operador_caixa', n(deHoje['id']), n(deHoje['versao']), {
          excluido_em: null,
          excluido_por: null,
        });
      else {
        const hoje = await tx.uma<Linha>("SELECT DATE_FORMAT(CURRENT_DATE, '%Y-%m-%d') AS d", []);
        await tx.incluir('operador_caixa', {
          caixa_id: caixa,
          usuario_id: u,
          data_ativacao: txt(hoje?.['d']),
        });
      }
    }
    return { id: caixa, operadores: desejados.size };
  },
  alvo: (_e, r) => ({ tabela: 'caixa', id: Number(r['id']) }),
});
