// Cadastro da sala cirúrgica no banco do cliente: incluir, alterar, interditar, inativar e reativar. Sem ele o hospital
// novo não tinha como criar a primeira sala, e sem sala não há mapa, agendamento, checklist nem ficha. A sala pertence à
// unidade cirúrgica; na primeira sala de um centro cirúrgico, a unidade cirúrgica nasce junto (funcionamento de 24
// horas: quem restringe o horário é a grade da sala). A sala nunca é apagada: fica inativa.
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
import { n, nn } from './banco-apoio.js';

export const PORTA_SALA_CIRURGICA = Symbol('PORTA_SALA_CIRURGICA');

const id = z.number().int().positive();
export const esquemaGravarSala = z
  .object({
    id: id.optional(),
    versao: id.optional(),
    codigo: z.string().trim().min(1, 'Informe o código da sala.').max(30),
    nome: z.string().trim().min(1, 'Informe o nome da sala.').max(150),
    nomeCurto: z.string().trim().max(20).nullable().default(null),
    /** Unidade assistencial do tipo centro cirúrgico. */
    unidade: id,
    centroCusto: id.nullable().default(null),
    /** Setor da sala: sem ele a recuperação anestésica não se registra. Omitido, fica como está. */
    setor: id.nullable().optional(),
    preparoMinutos: z.number().int().min(0).max(600).default(0),
    situacao: z.enum(['ativa', 'interditada', 'inativa']).default('ativa'),
  })
  .strict();
export type GravarSalaEntrada = z.infer<typeof esquemaGravarSala>;

export interface SalaDoCadastro {
  readonly id: number;
  readonly versao: number;
  readonly codigo: string;
  readonly nome: string;
  readonly nomeCurto: string | null;
  readonly unidade: number | null;
  readonly unidadeNome: string | null;
  readonly centroCusto: number | null;
  readonly setor: number | null;
  readonly preparoMinutos: number;
  readonly situacao: 'ativa' | 'interditada' | 'inativa';
}
export interface OpcaoDeSala {
  readonly id: number;
  readonly nome: string;
  readonly ativo: boolean;
}
export interface CadastroDeSalas {
  readonly salas: readonly SalaDoCadastro[];
  readonly unidades: readonly { readonly id: number; readonly nome: string }[];
  /** Os ativos e os inativos que ainda estão em alguma sala. */
  readonly centrosCusto: readonly OpcaoDeSala[];
  readonly setores: readonly OpcaoDeSala[];
}

const gravarSala = definirOperacao<GravarSalaEntrada, ResultadoOperacao>({
  nome: 'cirurgia.sala.gravar',
  tabelas: ['sala_cirurgica', 'unidade_cirurgica'],
  entrada: esquemaGravarSala as never,
  async gravar(tx, e) {
    const est = tx.contexto.estabelecimento;
    if (est === null) throw recusa('sem-estabelecimento', 'Escolha o estabelecimento da sessão.');
    // A trava da unidade assistencial serializa duas primeiras salas simultâneas do mesmo centro cirúrgico.
    const [ua] = await tx.consultarParaAtualizar(
      "SELECT id FROM unidade_assistencial WHERE id = ? AND estabelecimento_id = ? AND tipo_unidade = 'centro_cirurgico' AND excluido_em IS NULL",
      [e.unidade, est],
    );
    if (!ua)
      throw recusa('unidade-inexistente', 'Escolha uma unidade do tipo centro cirúrgico.', {
        campos: ['unidade'],
      });
    const [atual] =
      e.id === undefined
        ? []
        : await tx.consultarParaAtualizar(
            `SELECT id, versao, situacao, centro_custo_id, setor_funcional_id FROM sala_cirurgica
              WHERE id = ? AND estabelecimento_id = ? AND excluido_em IS NULL`,
            [e.id, est],
          );
    if (e.id !== undefined && !atual)
      throw recusa('sala-inexistente', 'A sala cirúrgica não existe neste estabelecimento.');
    // O centro de custo e o setor que a sala já tinha continuam valendo depois de inativados: só a troca é conferida.
    if (
      e.centroCusto !== null &&
      e.centroCusto !== nn(atual?.['centro_custo_id']) &&
      !(await tx.uma(
        'SELECT id FROM centro_custo WHERE id = ? AND estabelecimento_id = ? AND ativo = TRUE AND excluido_em IS NULL',
        [e.centroCusto, est],
      ))
    )
      throw recusa('centro-custo-inexistente', 'O centro de custo não existe ou está inativo.', {
        campos: ['centroCusto'],
      });
    if (
      e.setor &&
      e.setor !== nn(atual?.['setor_funcional_id']) &&
      !(await tx.uma(
        'SELECT id FROM setor_funcional WHERE id = ? AND estabelecimento_id = ? AND ativo = TRUE',
        [e.setor, est],
      ))
    )
      throw recusa('setor-inexistente', 'O setor não existe ou está inativo.', { campos: ['setor'] });
    if (
      await tx.uma('SELECT id FROM sala_cirurgica WHERE estabelecimento_id = ? AND codigo = ? AND id <> ?', [
        est,
        e.codigo,
        e.id ?? 0,
      ])
    )
      throw recusa('codigo-repetido', 'Já existe uma sala com esse código.', { campos: ['codigo'] });
    const uc = await tx.uma(
      'SELECT id FROM unidade_cirurgica WHERE unidade_assistencial_id = ? AND estabelecimento_id = ? AND excluido_em IS NULL ORDER BY id LIMIT 1',
      [e.unidade, est],
    );
    const unidade = uc
      ? n(uc['id'])
      : await tx.incluir('unidade_cirurgica', {
          estabelecimento_id: est,
          unidade_assistencial_id: e.unidade,
          funciona_24_horas: true,
        });
    const valores = {
      unidade_cirurgica_id: unidade,
      codigo: e.codigo,
      descricao: e.nome,
      descricao_resumida: e.nomeCurto || null,
      centro_custo_id: e.centroCusto,
      ...(e.setor === undefined ? {} : { setor_funcional_id: e.setor }),
      tempo_preparo_minutos: e.preparoMinutos,
      situacao: e.situacao,
    };
    if (e.id === undefined || !atual)
      return { sala: await tx.incluir('sala_cirurgica', { estabelecimento_id: est, ...valores }) };
    if (e.situacao === 'inativa' && atual['situacao'] !== 'inativa') {
      const marcada = await tx.uma(
        `SELECT a.id FROM agendamento_cirurgico a
          WHERE a.sala_cirurgica_id = ? AND a.excluido_em IS NULL AND a.situacao IN ('agendado', 'confirmado', 'no_bloco', 'em_andamento') LIMIT 1`,
        [e.id],
      );
      if (marcada)
        throw recusa(
          'sala-com-agenda',
          'A sala tem cirurgia marcada: remarque ou cancele antes de inativar.',
          {
            campos: ['situacao'],
          },
        );
    }
    await tx.alterar('sala_cirurgica', e.id, e.versao ?? n(atual['versao']), valores);
    return { sala: e.id };
  },
  alvo: (_e, r) => ({ tabela: 'sala_cirurgica', id: n(r['sala']) }),
});

export class PortaSalaCirurgicaPropria {
  private readonly executor: Executor;

  constructor(private readonly nucleo: Pick<NucleoProprio, 'lerSomente' | 'criarExecutor'>) {
    this.executor = nucleo.criarExecutor();
  }

  cadastro(c: ContextoPortaM18): Promise<CadastroDeSalas> {
    const est = c.estabelecimento;
    if (est === null)
      return Promise.reject(recusa('sem-estabelecimento', 'Escolha o estabelecimento da sessão.'));
    return this.nucleo.lerSomente(
      { cliente: c.cliente, correlacao: c.correlacao || 'cirurgia' },
      async (l) => {
        const salas = await l.consultar(
          `SELECT s.id, s.versao, s.codigo, s.descricao, s.descricao_resumida, u.unidade_assistencial_id, ua.nome,
                  s.centro_custo_id, s.setor_funcional_id, s.tempo_preparo_minutos, s.situacao
             FROM sala_cirurgica s
             LEFT JOIN unidade_cirurgica u ON u.id = s.unidade_cirurgica_id
             LEFT JOIN unidade_assistencial ua ON ua.id = u.unidade_assistencial_id
            WHERE s.estabelecimento_id = ? AND s.excluido_em IS NULL ORDER BY s.descricao, s.id`,
          [est],
        );
        const lista = async (sql: string) =>
          (await l.consultar(sql, [est])).map((x) => ({ id: n(x['id']), nome: String(x['nome']) }));
        const emUso = async (tabela: 'setor_funcional' | 'centro_custo') => {
          const sql =
            tabela === 'setor_funcional'
              ? `SELECT x.id, x.nome, x.ativo FROM setor_funcional x WHERE x.estabelecimento_id = ? AND (x.ativo = TRUE
                   OR x.id IN (SELECT s.setor_funcional_id FROM sala_cirurgica s WHERE s.estabelecimento_id = ? AND s.excluido_em IS NULL))
                 ORDER BY x.nome`
              : `SELECT x.id, x.nome, x.ativo AND x.excluido_em IS NULL AS ativo FROM centro_custo x
                  WHERE x.estabelecimento_id = ? AND ((x.ativo = TRUE AND x.excluido_em IS NULL)
                   OR x.id IN (SELECT s.centro_custo_id FROM sala_cirurgica s WHERE s.estabelecimento_id = ? AND s.excluido_em IS NULL))
                 ORDER BY x.nome`;
          return (await l.consultar(sql, [est, est])).map((x) => ({
            id: n(x['id']),
            nome: String(x['nome']),
            ativo: Boolean(n(x['ativo'])),
          }));
        };
        return {
          salas: salas.map((s) => ({
            id: n(s['id']),
            versao: n(s['versao']),
            codigo: String(s['codigo']),
            nome: String(s['descricao']),
            nomeCurto: s['descricao_resumida'] === null ? null : String(s['descricao_resumida']),
            unidade: nn(s['unidade_assistencial_id']),
            unidadeNome: s['nome'] === null ? null : String(s['nome']),
            centroCusto: nn(s['centro_custo_id']),
            setor: nn(s['setor_funcional_id']),
            preparoMinutos: n(s['tempo_preparo_minutos']),
            situacao: s['situacao'] as SalaDoCadastro['situacao'],
          })),
          unidades: await lista(
            "SELECT id, nome FROM unidade_assistencial WHERE estabelecimento_id = ? AND tipo_unidade = 'centro_cirurgico' AND ativo = TRUE AND excluido_em IS NULL ORDER BY nome",
          ),
          setores: await emUso('setor_funcional'),
          centrosCusto: await emUso('centro_custo'),
        };
      },
    );
  }

  async gravar(c: ContextoPortaM18, entrada: unknown, ctx: ContextoOperacao) {
    const r = await this.executor.executar(gravarSala, c.cliente, entrada as never, {
      ...ctx,
      chaveIdempotencia: ctx.chaveIdempotencia || `sala-cirurgica-${randomUUID()}`,
    });
    return { sala: n(r.resultado['sala']), repetida: r.repetida };
  }
}
