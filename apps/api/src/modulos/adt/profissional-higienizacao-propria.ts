// Cadastro de quem faz a limpeza dos leitos (profissional_higienizacao): colaborador próprio ou de empresa
// terceirizada, com o usuário do sistema de quem usa o aplicativo da higienização. Sem ele nenhuma limpeza podia ser
// atribuída, e o leito não voltava a ficar livre depois da alta. Nunca se apaga: fica inativo.
import { randomUUID } from 'node:crypto';
import {
  type ContextoOperacao,
  definirOperacao,
  type Executor,
  type NucleoProprio,
  recusa,
  type ResultadoOperacao,
} from '@sgh/nucleo';
import { z } from 'zod';
import type { ContextoPortaM18 } from '../exames/public-api.js';

export const PORTA_PROFISSIONAL_HIGIENIZACAO = Symbol('PORTA_PROFISSIONAL_HIGIENIZACAO');

const id = z.number().int().positive();
export const esquemaProfissionalHigienizacao = z
  .object({
    id: id.optional(),
    versao: id.optional(),
    vinculo: z.enum(['proprio', 'terceirizado']),
    /** Obrigatório no próprio: o nome vem do cadastro do colaborador. */
    colaborador: id.nullable().default(null),
    /** Obrigatória no terceirizado. */
    empresa: id.nullable().default(null),
    nome: z.string().trim().max(150).nullable().default(null),
    /** Login de quem usa o aplicativo da higienização. */
    login: z.string().trim().max(60).nullable().default(null),
    ativo: z.boolean().default(true),
  })
  .strict();
export type ProfissionalHigienizacaoEntrada = z.infer<typeof esquemaProfissionalHigienizacao>;

const n = (v: unknown) => Number(v);
const nn = (v: unknown) => (v === null || v === undefined ? null : Number(v));

const gravarProfissional = definirOperacao<ProfissionalHigienizacaoEntrada, ResultadoOperacao>({
  nome: 'hotelaria.profissional-higienizacao.gravar',
  tabelas: ['profissional_higienizacao'],
  entrada: esquemaProfissionalHigienizacao as never,
  async gravar(tx, e) {
    const est = tx.contexto.estabelecimento;
    if (est === null) throw recusa('sem-estabelecimento', 'Escolha o estabelecimento da sessão.');
    let nome = e.nome?.trim() || '';
    if (e.vinculo === 'proprio') {
      const c = e.colaborador
        ? await tx.uma('SELECT nome FROM colaborador WHERE id = ? AND excluido_em IS NULL', [e.colaborador])
        : null;
      if (!c) throw recusa('colaborador-obrigatorio', 'Escolha o colaborador.', { campos: ['colaborador'] });
      nome = String(c['nome']);
    } else {
      if (
        !e.empresa ||
        !(await tx.uma('SELECT id FROM empresa_fornecedora WHERE id = ? AND excluido_em IS NULL', [
          e.empresa,
        ]))
      )
        throw recusa('empresa-obrigatoria', 'Escolha a empresa terceirizada.', { campos: ['empresa'] });
      if (nome.length < 3) throw recusa('nome-obrigatorio', 'Informe o nome.', { campos: ['nome'] });
    }
    let usuario: number | null = null;
    if (e.login) {
      const u = await tx.uma('SELECT id FROM usuario WHERE login = ? AND excluido_em IS NULL', [e.login]);
      if (!u) throw recusa('usuario-inexistente', 'O usuário não existe.', { campos: ['login'] });
      usuario = n(u['id']);
    }
    const repetido = await tx.uma(
      `SELECT id FROM profissional_higienizacao WHERE estabelecimento_id = ? AND id <> ?
          AND (usuario_id = ? OR colaborador_id = ?) LIMIT 1`,
      [est, e.id ?? 0, usuario, e.vinculo === 'proprio' ? e.colaborador : null],
    );
    if (repetido)
      throw recusa('profissional-repetido', 'Esse colaborador ou usuário já está no cadastro da limpeza.', {
        campos: [usuario !== null ? 'login' : 'colaborador'],
      });
    const valores = {
      vinculo: e.vinculo,
      colaborador_id: e.vinculo === 'proprio' ? e.colaborador : null,
      empresa_fornecedora_id: e.vinculo === 'terceirizado' ? e.empresa : null,
      nome,
      usuario_id: usuario,
      ativo: e.ativo,
    };
    if (e.id === undefined)
      return {
        profissional: await tx.incluir('profissional_higienizacao', { estabelecimento_id: est, ...valores }),
      };
    const [atual] = await tx.consultarParaAtualizar(
      'SELECT versao FROM profissional_higienizacao WHERE id = ? AND estabelecimento_id = ? AND excluido_em IS NULL',
      [e.id, est],
    );
    if (!atual) throw recusa('registro-inexistente', 'O profissional da limpeza não existe.');
    await tx.alterar('profissional_higienizacao', e.id, e.versao ?? n(atual['versao']), valores);
    return { profissional: e.id };
  },
  alvo: (_e, r) => ({ tabela: 'profissional_higienizacao', id: n(r['profissional']) }),
});

export class PortaProfissionalHigienizacao {
  private readonly executor: Executor;

  constructor(private readonly nucleo: Pick<NucleoProprio, 'lerSomente' | 'criarExecutor'>) {
    this.executor = nucleo.criarExecutor();
  }

  listar(c: ContextoPortaM18) {
    const est = c.estabelecimento;
    if (est === null)
      return Promise.reject(recusa('sem-estabelecimento', 'Escolha o estabelecimento da sessão.'));
    return this.nucleo.lerSomente(
      { cliente: c.cliente, correlacao: c.correlacao || 'higienizacao' },
      async (l) => {
        const itens = await l.consultar(
          `SELECT p.id, p.versao, p.vinculo, p.colaborador_id, p.empresa_fornecedora_id, p.nome, u.login, p.ativo,
                  e.razao_social AS empresa_nome
             FROM profissional_higienizacao p
             LEFT JOIN usuario u ON u.id = p.usuario_id
             LEFT JOIN empresa_fornecedora e ON e.id = p.empresa_fornecedora_id
            WHERE p.estabelecimento_id = ? AND p.excluido_em IS NULL ORDER BY p.ativo DESC, p.nome`,
          [est],
        );
        const cn = async (sql: string) =>
          (await l.consultar(sql, [])).map((x) => ({ codigo: n(x['id']), nome: String(x['nome']) }));
        return {
          itens: itens.map((x) => ({
            id: n(x['id']),
            versao: n(x['versao']),
            vinculo: String(x['vinculo']) as 'proprio' | 'terceirizado',
            colaborador: nn(x['colaborador_id']),
            empresa: nn(x['empresa_fornecedora_id']),
            empresaNome: x['empresa_nome'] === null ? null : String(x['empresa_nome']),
            nome: String(x['nome']),
            login: x['login'] === null ? null : String(x['login']),
            ativo: Boolean(Number(x['ativo'])),
          })),
          colaboradores: await cn(
            'SELECT id, nome FROM colaborador WHERE ativo = TRUE AND excluido_em IS NULL ORDER BY nome LIMIT 2000',
          ),
          empresas: await cn(
            'SELECT id, razao_social AS nome FROM empresa_fornecedora WHERE excluido_em IS NULL ORDER BY razao_social LIMIT 2000',
          ),
        };
      },
    );
  }

  async gravar(c: ContextoPortaM18, entrada: unknown, ctx: ContextoOperacao) {
    const r = await this.executor.executar(gravarProfissional, c.cliente, entrada as never, {
      ...ctx,
      chaveIdempotencia: ctx.chaveIdempotencia || `prof-limpeza-${randomUUID()}`,
    });
    return { id: n(r.resultado['profissional']), repetida: r.repetida };
  }
}
