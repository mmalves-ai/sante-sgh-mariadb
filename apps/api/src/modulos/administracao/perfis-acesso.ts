// Leituras dos perfis de acesso e do profissional da conta. No banco próprio, as gravações vão pela fonte da
// administração (as mesmas operações do Executor); em memória (dev/ci sem banco), as mesmas regras do domínio.
import {
  codigoReservado,
  MENSAGEM_PERFIL_ACESSO,
  planoPerfilAcesso,
  type RecusaPerfilAcesso,
} from '@sgh/dominio-acesso';
import { erroConflitoVersao, type Leitor, recusa } from '@sgh/nucleo';
import { CATALOGO_COMPLETO, indiceDoCatalogo } from '../../autorizacao/catalogo.js';
import { ErroProblema } from '../../problema.filter.js';
import { LIGACOES_DA_CONTA } from '../cadastro/vinculo-login-proprio.js';
import type { FonteAdministracao } from './fonte.js';
import {
  clienteDeUmEstabelecimento,
  esquemaAlterarPerfilAcesso,
  esquemaCriarPerfilAcesso,
  esquemaSituacaoPerfilAcesso,
} from './operacoes-perfil-acesso-propria.js';
import type { ContextoGestao, Ctx } from './tipos.js';

export const PERFIS_ACESSO = Symbol('PERFIS_ACESSO');

export interface PerfilAcessoLido {
  readonly id: number;
  readonly versao: number;
  readonly codigo: string;
  readonly nome: string;
  readonly descricao: string | null;
  readonly ativo: boolean;
  readonly administracao: boolean;
  /** Vale para todos os estabelecimentos do cliente. */
  readonly deTodos: boolean;
  /** Pessoas que o usam (neste estabelecimento). */
  readonly usuarios: number;
  readonly acoes: number;
}
export interface AcaoLida {
  readonly codigo: string;
  readonly descricao: string;
}
export interface ProfissionalDaConta {
  readonly id: number;
  readonly nome: string;
  readonly registro: string | null;
  readonly desde: string;
}
export interface CandidatoProfissional {
  readonly id: number;
  readonly nome: string;
  readonly registro: string | null;
  /** Login já ligado a ele neste estabelecimento. */
  readonly login: string | null;
}

export interface PortaPerfisAcesso {
  /** `unico`: o cliente tem um estabelecimento só (o perfil "de todos" é o dele). */
  listar(c: Ctx): Promise<{ perfis: PerfilAcessoLido[]; unico: boolean }>;
  acoesDoPerfil(c: Ctx, id: number): Promise<string[]>;
  catalogo(c: Ctx): Promise<AcaoLida[]>;
  executar(nome: string, entrada: unknown, ctx: ContextoGestao): Promise<Record<string, unknown>>;
  /** null: a ligação não é oferecida aqui (sem banco). */
  profissionalDaConta(c: Ctx, login: string): Promise<{ atual: ProfissionalDaConta | null } | null>;
  candidatos(c: Ctx, busca: string): Promise<CandidatoProfissional[]>;
}

interface NucleoLeitura {
  lerSomente<T>(
    c: { readonly cliente: string; readonly correlacao: string },
    fn: (l: Leitor) => Promise<T>,
  ): Promise<T>;
}

const num = (v: unknown): number => Number(v);
const txtOuNull = (v: unknown): string | null => (v === null || v === undefined ? null : String(v));
const REGISTRO = `(SELECT TRIM(CONCAT_WS(' ', cc.sigla, ic.numero_inscricao, uf.sigla)) FROM inscricao_conselho ic
    LEFT JOIN conselho_classe cc ON cc.id = ic.conselho_classe_id LEFT JOIN unidade_federativa uf ON uf.id = ic.unidade_federativa_id
   WHERE ic.profissional_id = pr.id AND ic.excluido_em IS NULL ORDER BY ic.principal DESC, ic.id LIMIT 1)`;
const VIGENTE = `v.excluido_em IS NULL AND (v.vigencia_fim IS NULL OR v.vigencia_fim >= CURRENT_DATE)`;

export class PerfisAcessoPropria implements PortaPerfisAcesso {
  constructor(
    private readonly nucleo: NucleoLeitura,
    private readonly cliente: string,
    private readonly fonte: Pick<FonteAdministracao, 'executar'>,
  ) {}

  private ler<T>(c: Ctx, fn: (l: Leitor, est: number) => Promise<T>): Promise<T> {
    return this.nucleo.lerSomente(
      { cliente: this.cliente, correlacao: c.traceId.slice(0, 64) || 'perfis-acesso' },
      async (l) => {
        const x = await l.uma('SELECT id FROM estabelecimento WHERE codigo = ? AND excluido_em IS NULL', [
          c.hospital,
        ]);
        if (!x) throw new ErroProblema('nao-encontrado', 404, 'Estabelecimento não encontrado');
        return fn(l, num(x['id']));
      },
    );
  }

  listar(c: Ctx) {
    return this.ler(c, async (l, est) => {
      const ls = await l.consultar(
        `SELECT p.id, p.versao, p.codigo, p.nome, p.descricao, p.ativo, p.administrador OR p.acesso_amplo AS administracao,
                p.estabelecimento_id IS NULL AS de_todos,
                (SELECT COUNT(DISTINCT u.id) FROM usuario_perfil v JOIN usuario u ON u.id = v.usuario_id
                  WHERE v.perfil_acesso_id = p.id AND v.estabelecimento_id = ? AND ${VIGENTE} AND u.excluido_em IS NULL
                    AND u.situacao <> 'inativo') AS usuarios,
                (SELECT COUNT(*) FROM perfil_acao pa WHERE pa.perfil_acesso_id = p.id AND pa.permitido
                    AND pa.excluido_em IS NULL) AS acoes
           FROM perfil_acesso p WHERE p.excluido_em IS NULL AND (p.estabelecimento_id IS NULL OR p.estabelecimento_id = ?)
          ORDER BY p.ativo DESC, p.nome, p.id`,
        [est, est],
        { teto: 5_000 },
      );
      return {
        unico: await clienteDeUmEstabelecimento(l),
        perfis: ls.map((x) => ({
          id: num(x['id']),
          versao: num(x['versao']),
          codigo: String(x['codigo']),
          nome: String(x['nome']),
          descricao: txtOuNull(x['descricao']),
          ativo: num(x['ativo']) === 1,
          administracao: num(x['administracao']) === 1,
          deTodos: num(x['de_todos']) === 1,
          usuarios: num(x['usuarios']),
          acoes: num(x['acoes']),
        })),
      };
    });
  }

  acoesDoPerfil(c: Ctx, id: number) {
    return this.ler(c, async (l, est) =>
      (
        await l.consultar(
          `SELECT a.codigo FROM perfil_acao pa JOIN acao_sistema a ON a.id = pa.acao_sistema_id
             JOIN perfil_acesso p ON p.id = pa.perfil_acesso_id AND p.excluido_em IS NULL
            WHERE p.id = ? AND (p.estabelecimento_id IS NULL OR p.estabelecimento_id = ?) AND pa.permitido
              AND pa.excluido_em IS NULL ORDER BY a.codigo`,
          [id, est],
          { teto: 100_000 },
        )
      ).map((x) => String(x['codigo'])),
    );
  }

  /** Só as ações que o produto reconhece (o resto a sessão ignora). */
  catalogo(c: Ctx) {
    return this.ler(c, async (l) => {
      const conhecidas = indiceDoCatalogo().categorias;
      return (
        await l.consultar(
          'SELECT codigo, descricao FROM acao_sistema WHERE ativo AND permissionavel ORDER BY codigo',
          [],
          { teto: 100_000 },
        )
      )
        .map((x) => ({ codigo: String(x['codigo']), descricao: String(x['descricao']) }))
        .filter((a) => conhecidas.has(a.codigo));
    });
  }

  executar(nome: string, entrada: unknown, ctx: ContextoGestao) {
    return this.fonte.executar(nome, entrada, ctx);
  }

  profissionalDaConta(c: Ctx, login: string) {
    return this.ler(c, async (l, est) => {
      const x = await l.uma(
        `SELECT pr.id, COALESCE(pr.nome_exibicao, pf.nome) AS nome, ${REGISTRO} AS registro,
                DATE_FORMAT(v.vigencia_inicio, '%Y-%m-%d') AS desde
           FROM usuario u JOIN ${LIGACOES_DA_CONTA} v ON v.usuario_id = u.id
           JOIN profissional pr ON pr.id = v.profissional_id JOIN pessoa_fisica pf ON pf.id = pr.pessoa_fisica_id
          WHERE u.login = ? AND u.excluido_em IS NULL ORDER BY v.id DESC LIMIT 1`,
        [est, login],
      );
      return {
        atual: x
          ? {
              id: num(x['id']),
              nome: String(x['nome']),
              registro: txtOuNull(x['registro']),
              desde: String(x['desde']),
            }
          : null,
      };
    });
  }

  candidatos(c: Ctx, busca: string) {
    return this.ler(c, async (l, est) =>
      (
        await l.consultar(
          `SELECT pr.id, COALESCE(pr.nome_exibicao, pf.nome) AS nome, ${REGISTRO} AS registro,
                  (SELECT u.login FROM ${LIGACOES_DA_CONTA} v JOIN usuario u ON u.id = v.usuario_id AND u.excluido_em IS NULL
                    WHERE v.profissional_id = pr.id ORDER BY v.geral, v.id DESC LIMIT 1) AS login
             FROM profissional pr JOIN pessoa_fisica pf ON pf.id = pr.pessoa_fisica_id
            WHERE pr.excluido_em IS NULL AND pr.situacao <> 'inativo'
              AND (pf.nome LIKE ? OR pr.nome_exibicao LIKE ? OR EXISTS (SELECT 1 FROM inscricao_conselho i
                    WHERE i.profissional_id = pr.id AND i.excluido_em IS NULL AND i.numero_inscricao = ?))
            ORDER BY nome, pr.id LIMIT 30`,
          [est, ...Array(2).fill(`%${busca.replace(/[\\%_]/g, '\\$&')}%`), busca],
          { teto: 30 },
        )
      ).map((x) => ({
        id: num(x['id']),
        nome: String(x['nome']),
        registro: txtOuNull(x['registro']),
        login: txtOuNull(x['login']),
      })),
    );
  }
}

/** Dev/ci sem banco (E2E das telas): perfis próprios deste processo, com as mesmas recusas do domínio. */
export class PerfisAcessoMemoria implements PortaPerfisAcesso {
  private readonly perfis: (Omit<PerfilAcessoLido, 'acoes'> & { lista: Set<string> })[] = [
    {
      id: 1,
      versao: 1,
      codigo: 'ADMIN',
      nome: 'Administrador do cliente',
      descricao: null,
      ativo: true,
      administracao: true,
      deTodos: true,
      usuarios: 1,
      lista: new Set(),
    },
    {
      id: 2,
      versao: 1,
      codigo: 'RECEPCAO',
      nome: 'Recepção (sintético)',
      descricao: null,
      ativo: true,
      administracao: false,
      deTodos: false,
      usuarios: 2,
      lista: new Set(['acesso.preferencia.ler']),
    },
  ];

  async listar() {
    return { unico: false, perfis: this.perfis.map(({ lista, ...p }) => ({ ...p, acoes: lista.size })) };
  }
  async acoesDoPerfil(_c: Ctx, id: number) {
    return [...(this.perfis.find((p) => p.id === id)?.lista ?? [])].sort();
  }
  async catalogo() {
    return CATALOGO_COMPLETO.map((p) => ({ codigo: p.codigo, descricao: p.descricao }));
  }
  async profissionalDaConta() {
    return null;
  }
  async candidatos() {
    return [];
  }

  private alvo(id: number, versao: number) {
    const p = this.perfis.find((x) => x.id === id);
    if (!p) throw this.recusar('perfil-inexistente');
    if (p.versao !== versao) throw erroConflitoVersao(['versao']);
    return p;
  }
  private recusar(r: RecusaPerfilAcesso) {
    return recusa(r, MENSAGEM_PERFIL_ACESSO[r]);
  }

  async executar(nome: string, entrada: unknown): Promise<Record<string, unknown>> {
    if (nome === 'acesso.criarPerfilAcesso') {
      const e = esquemaCriarPerfilAcesso.parse(entrada);
      if (codigoReservado(e.codigo)) throw this.recusar('codigo-reservado');
      if (this.perfis.some((p) => p.codigo.toUpperCase() === e.codigo.toUpperCase()))
        throw this.recusar('codigo-repetido');
      const { acoes, ...dados } = e;
      const id = this.perfis.length + 1;
      this.perfis.push({
        ...dados,
        id,
        versao: 1,
        ativo: true,
        administracao: false,
        usuarios: 0,
        lista: new Set(acoes),
      });
      return { id };
    }
    if (nome === 'acesso.alterarPerfilAcesso') {
      const e = esquemaAlterarPerfilAcesso.parse(entrada);
      const p = this.alvo(e.id, e.versao);
      const plano = planoPerfilAcesso(
        {
          ...p,
          atuais: p.lista,
          incluir: e.incluir,
          retirar: e.retirar,
          textoMudou: e.nome !== p.nome || (e.descricao || null) !== p.descricao,
          doAutor: false,
        },
        { plataforma: false, unico: false },
      );
      if ('recusa' in plano) throw this.recusar(plano.recusa);
      for (const a of plano.retirar) p.lista.delete(a);
      for (const a of plano.incluir) p.lista.add(a);
      Object.assign(p, { nome: e.nome, descricao: e.descricao || null, versao: p.versao + 1 });
      return { id: p.id };
    }
    const e = esquemaSituacaoPerfilAcesso.parse(entrada);
    const p = this.alvo(e.id, e.versao);
    if (!e.ativo && p.usuarios > 0) throw this.recusar('perfil-em-uso');
    Object.assign(p, { ativo: e.ativo, versao: p.versao + 1 });
    return { id: p.id };
  }
}
