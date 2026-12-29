// Porta própria do cadastro das regras de cobertura do rol, das alçadas do autorizador e da ligação da alçada ao auditor
// (08-SGO L103, P10) sobre o banco do cliente (regra_cobertura_rol, alcada_autorizador_plano, auditor_plano). A validação
// é do domínio (cadastro-rol-alcada.ts: problemasDaRegraRol, problemasDoCadastroDaAlcada, problemasDaLigacaoAlcada); o banco só
// guarda. Nada é apagado: regra e alçada são encerradas pelo fim da vigência e o histórico fica. Cada gravação é uma
// operação do Executor (trilha na mesma transação). O escopo é a operadora ligada ao estabelecimento da sessão; fora
// dele, 404 sem dizer se existe. A autorização lê estas regras (regrasDoRol, alcadaDoAuditor da porta da autorização).
import {
  type AlcadaCadastro,
  type ProblemaCadastroRol,
  problemasDoCadastroDaAlcada,
  problemasDaLigacaoAlcada,
  problemasDaRegraRol,
  problemasDeSobreposicao,
  type RegraRolCadastro,
  type TipoAutorizador,
} from '@sgh/dominio-operadora';
import {
  definirOperacao,
  ErroOperacao,
  type Executor,
  type Leitor,
  type NucleoProprio,
  recusa,
  type TxOperacao,
} from '@sgh/nucleo';
import { z } from 'zod';
import type { ContextoPorta } from '../cadastro/porta.js';
import type { RegistroTrilhaTela } from '../cadastro/tipos.js';
import {
  booleano,
  contextoDireto,
  dataIso,
  estabelecimentoDaSessao,
  inicioLike,
  inteiro,
  type NucleoOperadora,
  numero,
  semEstabelecimento,
  textoObrigatorio,
  trechoLike,
} from './apoio-banco.js';
import { HOJE_SQL } from './dia-do-hospital-sql.js';

export const PORTA_REGRAS_ROL_ALCADAS = Symbol('PORTA_REGRAS_ROL_ALCADAS_OPERADORA');
export const TABELAS_REGRAS_ROL_ALCADAS = [
  'regra_cobertura_rol',
  'alcada_autorizador_plano',
  'auditor_plano',
] as const;

export type GravadoRol = { readonly id: number; readonly versao: number };
type Trilha = (r: GravadoRol) => RegistroTrilhaTela;

export interface OpcaoRol {
  readonly id: number;
  readonly rotulo: string;
}

export interface RegraRolLida extends RegraRolCadastro {
  readonly id: number;
  readonly versao: number;
  readonly procedimentoRotulo: string;
  readonly ativo: boolean;
}

export interface AlcadaLida extends AlcadaCadastro {
  readonly id: number;
  readonly versao: number;
  readonly usuarioRotulo: string;
  readonly superiorRotulo: string | null;
  readonly ativo: boolean;
}

export interface AuditorAlcada {
  readonly id: number;
  readonly versao: number;
  readonly nome: string;
  readonly categoria: string;
  readonly alcada: number | null;
  readonly limite: number | null;
}

const naoEncontrado = () =>
  new ErroOperacao(
    404,
    'nao-encontrado',
    'Registro não encontrado',
    'O registro não existe neste estabelecimento.',
  );

const DETALHE: Record<string, string> = {
  'procedimento-obrigatorio': 'Escolha o procedimento da regra.',
  'sexo-invalido': 'Sexo permitido inválido.',
  'idade-invalida': 'A idade deve ser um inteiro de 0 a 130.',
  'idade-maxima-abaixo-da-minima': 'A idade máxima não pode ser menor que a mínima.',
  'nivel-invalido': 'O nível deve ser um inteiro de 1 a 99.',
  'quantidade-invalida': 'A quantidade máxima deve ser um inteiro a partir de 1.',
  'quantidade-periodo-incoerente': 'O limite do período mais curto não pode passar do limite do mais longo.',
  'intervalo-invalido': 'O intervalo mínimo deve ser um inteiro de 1 a 3650 dias.',
  'junta-sem-auditoria': 'Procedimento que exige junta exige também a auditoria.',
  'inicio-invalido': 'Início da vigência inválido.',
  'fim-antes-do-inicio': 'O fim da vigência não pode ser antes do início.',
  'usuario-obrigatorio': 'Escolha o usuário autorizador.',
  'tipo-autorizador-invalido': 'Tipo de autorizador inválido.',
  'valor-limite-invalido': 'O valor limite não pode ser negativo.',
  'alcada-sem-poder':
    'Marque ao menos o que a alçada libera (guia, procedimento, prorrogação ou negar item).',
  'superior-de-nivel-menor': 'A alçada superior precisa ter nível maior que esta.',
  'alcada-fora-da-vigencia': 'A alçada escolhida não está vigente.',
  'alcada-de-outra-categoria': 'A alçada é de outro tipo de autorizador que a categoria do auditor.',
  'limite-acima-da-alcada': 'O limite do auditor não pode passar do valor limite da alçada.',
  'regra-sobreposta':
    'Já existe regra deste procedimento vigente no período; encerre a anterior antes do início da nova.',
  'alcada-sobreposta':
    'Este usuário já tem alçada vigente no período; encerre a anterior antes do início da nova.',
};

/** As vigências gravadas (ativas) para a conferência de sobreposição, que é do domínio. */
function vigencias(rs: readonly Record<string, unknown>[]): { inicio: string; fim: string | null }[] {
  return rs.map((r) => ({ inicio: dataIso(r['vigencia_inicio']) ?? '', fim: dataIso(r['vigencia_fim']) }));
}

function exigir(problemas: readonly ProblemaCadastroRol[]): void {
  const p = problemas[0];
  if (p)
    throw recusa(p.codigo, DETALHE[p.codigo] ?? 'Cadastro inválido.', {
      campos: [...new Set(problemas.map((x) => x.campo))],
    });
}

const esquemaEntrada = z.record(z.string(), z.unknown());
const nulo = (v: unknown): number | null => (v === null || v === undefined ? null : inteiro(v));

const SELECT_REGRA = `SELECT r.*, CONCAT(f.codigo, ' — ', f.descricao) AS procedimento_rotulo
  FROM regra_cobertura_rol r JOIN item_faturavel f ON f.id = r.item_faturavel_id`;
const SELECT_ALCADA = `SELECT a.*, CONCAT(u.login, ' — ', u.nome) AS usuario_rotulo,
       CONCAT('Nível ', s.nivel, ' — ', us.login) AS superior_rotulo
  FROM alcada_autorizador_plano a JOIN usuario u ON u.id = a.usuario_id
  LEFT JOIN alcada_autorizador_plano s ON s.id = a.superior_alcada_autorizador_plano_id
  LEFT JOIN usuario us ON us.id = s.usuario_id`;

function regraLida(r: Record<string, unknown>): RegraRolLida {
  const sexo = textoObrigatorio(r['sexo_permitido']);
  return {
    id: Number(r['id']),
    versao: Number(r['versao']),
    procedimento: Number(r['item_faturavel_id']),
    procedimentoRotulo: textoObrigatorio(r['procedimento_rotulo']),
    exigeAutorizacao: booleano(r['exige_autorizacao']),
    exigeAuditoria: booleano(r['exige_auditoria']),
    exigePericia: booleano(r['exige_pericia']),
    exigeJunta: booleano(r['exige_junta']),
    nivelAutorizacao: nulo(r['nivel_autorizacao']),
    sexoPermitido: sexo === 'feminino' || sexo === 'masculino' ? sexo : null,
    idadeMinima: nulo(r['idade_minima']),
    idadeMaxima: nulo(r['idade_maxima']),
    quantidadeMaximaSolicitacao: nulo(r['quantidade_maxima_solicitacao']),
    quantidadeMaximaDia: nulo(r['quantidade_maxima_dia']),
    quantidadeMaximaMes: nulo(r['quantidade_maxima_mes']),
    quantidadeMaximaAno: nulo(r['quantidade_maxima_ano']),
    intervaloMinimoDias: nulo(r['intervalo_minimo_dias']),
    inicio: dataIso(r['vigencia_inicio']) ?? '',
    fim: dataIso(r['vigencia_fim']),
    ativo: booleano(r['ativo']),
  };
}

function alcadaLida(r: Record<string, unknown>): AlcadaLida {
  return {
    id: Number(r['id']),
    versao: Number(r['versao']),
    usuario: Number(r['usuario_id']),
    usuarioRotulo: textoObrigatorio(r['usuario_rotulo']),
    nivel: Number(r['nivel']),
    tipoAutorizador: textoObrigatorio(r['tipo_autorizador']) as TipoAutorizador,
    superior: nulo(r['superior_alcada_autorizador_plano_id']),
    superiorRotulo: r['superior_rotulo'] == null ? null : textoObrigatorio(r['superior_rotulo']),
    valorLimite: numero(r['valor_limite']),
    autorizaGuia: booleano(r['autoriza_guia']),
    autorizaProcedimento: booleano(r['autoriza_procedimento']),
    autorizaProrrogacao: booleano(r['autoriza_prorrogacao']),
    negaItem: booleano(r['nega_item']),
    inicio: dataIso(r['vigencia_inicio']) ?? '',
    fim: dataIso(r['vigencia_fim']),
    ativo: booleano(r['ativo']),
  };
}

const DA_OPERADORA_DO_EST = `EXISTS (SELECT 1 FROM operadora_saude_estabelecimento oe
  WHERE oe.operadora_saude_id = x.operadora_saude_id AND oe.estabelecimento_id = ? AND oe.excluido_em IS NULL)`;

export class PortaRegrasRolAlcadasPropria {
  readonly destino = 'banco' as const;
  private readonly executor: Executor;

  constructor(
    private readonly nucleo: NucleoOperadora & Pick<NucleoProprio, 'escrever'>,
    private readonly cliente: string,
    executor?: Executor,
  ) {
    this.executor = executor ?? nucleo.criarExecutor();
  }

  private ler<T>(c: ContextoPorta, fn: (l: Leitor, est: number) => Promise<T>): Promise<T> {
    return this.nucleo.lerSomente(
      { cliente: this.cliente, correlacao: c.correlacao || 'operadora-regras-rol' },
      async (l) => {
        const est = await estabelecimentoDaSessao(c, l);
        if (est === null) throw semEstabelecimento();
        return fn(l, est);
      },
    );
  }

  private async gravar(
    c: ContextoPorta,
    nome: string,
    tabela: (typeof TABELAS_REGRAS_ROL_ALCADAS)[number],
    trilha: Trilha,
    fn: (tx: TxOperacao, est: number) => Promise<GravadoRol>,
  ): Promise<GravadoRol> {
    const est = await this.ler(c, async (_l, e) => e);
    const operacao = definirOperacao<Record<string, unknown>, GravadoRol>({
      nome,
      tabelas: TABELAS_REGRAS_ROL_ALCADAS,
      entrada: esquemaEntrada,
      acao: 'operacao',
      gravar: (tx) => fn(tx, est),
      alvo: (_e, r) => ({ tabela, id: r.id }),
      trilha: (_e, r) => {
        const l = trilha(r);
        return { dados: l.dadosDepois, motivo: l.motivo ?? null };
      },
    });
    const ctx = contextoDireto(this.cliente, est, c, null);
    const r = await this.executor.executar(operacao, this.cliente, {}, ctx);
    return r.resultado;
  }

  private static async operadoraDoEst(l: Leitor, est: number, op: number): Promise<void> {
    const r = await l.uma(
      'SELECT 1 AS ok FROM operadora_saude_estabelecimento WHERE operadora_saude_id = ? AND estabelecimento_id = ? AND excluido_em IS NULL',
      [op, est],
    );
    if (!r) throw naoEncontrado();
  }

  /** Procedimentos (item cobrável) pelo código ou pela descrição, para o combo da regra. */
  procedimentos(c: ContextoPorta, termo: string): Promise<OpcaoRol[]> {
    const t = termo.trim();
    if (t.length < 2) return Promise.resolve([]);
    return this.ler(c, async (l) =>
      (
        await l.consultar(
          `SELECT id, CONCAT(codigo, ' — ', descricao) AS rotulo FROM item_faturavel
            WHERE excluido_em IS NULL AND (codigo LIKE ? OR descricao LIKE ?) ORDER BY codigo LIMIT 30`,
          [inicioLike(t), trechoLike(t)],
        )
      ).map((r) => ({ id: Number(r['id']), rotulo: textoObrigatorio(r['rotulo']) })),
    );
  }

  /** Usuários ativos com vínculo vigente no estabelecimento da sessão, pelo login ou pelo nome, para o combo da alçada. */
  usuarios(c: ContextoPorta, termo: string): Promise<OpcaoRol[]> {
    const t = termo.trim();
    if (t.length < 2) return Promise.resolve([]);
    return this.ler(c, async (l, est) =>
      (
        await l.consultar(
          `SELECT DISTINCT u.id, CONCAT(u.login, ' — ', u.nome) AS rotulo, u.login FROM usuario u
             JOIN usuario_estabelecimento ue ON ue.usuario_id = u.id
            WHERE u.excluido_em IS NULL AND ue.estabelecimento_id = ? AND ue.excluido_em IS NULL
              AND (ue.vigencia_fim IS NULL OR ue.vigencia_fim >= ${HOJE_SQL})
              AND (u.login LIKE ? OR u.nome LIKE ?) ORDER BY u.login LIMIT 30`,
          [est, inicioLike(t), trechoLike(t)],
        )
      ).map((r) => ({ id: Number(r['id']), rotulo: textoObrigatorio(r['rotulo']) })),
    );
  }

  /** As regras do rol da operadora, vigentes e encerradas (o histórico fica à vista). */
  regras(c: ContextoPorta, op: number): Promise<RegraRolLida[]> {
    return this.ler(c, async (l, est) => {
      await PortaRegrasRolAlcadasPropria.operadoraDoEst(l, est, op);
      const rs = await l.consultar(
        `${SELECT_REGRA} WHERE r.operadora_saude_id = ?
          ORDER BY r.vigencia_fim IS NOT NULL, f.codigo, r.vigencia_inicio DESC`,
        [op],
        { teto: 5000 },
      );
      return rs.map(regraLida);
    });
  }

  /** Inclui a regra do rol: valores pelo domínio, procedimento conferido e sem vigência sobreposta do mesmo item. */
  async incluirRegra(c: ContextoPorta, op: number, e: RegraRolCadastro, trilha: Trilha): Promise<GravadoRol> {
    exigir(problemasDaRegraRol(e));
    return this.gravar(c, 'operadora.regra-rol.incluir', 'regra_cobertura_rol', trilha, async (tx, est) => {
      await PortaRegrasRolAlcadasPropria.operadoraDoEst(tx, est, op);
      if (
        !(await tx.uma('SELECT 1 AS ok FROM item_faturavel WHERE id = ? AND excluido_em IS NULL', [
          e.procedimento,
        ]))
      )
        throw recusa('referencia-inexistente', 'O procedimento escolhido não existe.', {
          campos: ['procedimento'],
        });
      // Trava as regras do mesmo procedimento na operadora; a sobreposição de vigência é regra do domínio.
      const existentes = await tx.consultarParaAtualizar(
        `SELECT vigencia_inicio, vigencia_fim FROM regra_cobertura_rol
          WHERE operadora_saude_id = ? AND item_faturavel_id = ? AND ativo = TRUE`,
        [op, e.procedimento],
        { teto: 5000 },
      );
      exigir(problemasDeSobreposicao('regra', { inicio: e.inicio, fim: e.fim }, vigencias(existentes)));
      const id = await tx.incluir('regra_cobertura_rol', {
        operadora_saude_id: op,
        item_faturavel_id: e.procedimento,
        exige_autorizacao: e.exigeAutorizacao,
        exige_auditoria: e.exigeAuditoria,
        exige_pericia: e.exigePericia,
        exige_junta: e.exigeJunta,
        nivel_autorizacao: e.nivelAutorizacao,
        sexo_permitido: e.sexoPermitido,
        idade_minima: e.idadeMinima,
        idade_maxima: e.idadeMaxima,
        quantidade_maxima_solicitacao: e.quantidadeMaximaSolicitacao,
        quantidade_maxima_dia: e.quantidadeMaximaDia,
        quantidade_maxima_mes: e.quantidadeMaximaMes,
        quantidade_maxima_ano: e.quantidadeMaximaAno,
        intervalo_minimo_dias: e.intervaloMinimoDias,
        vigencia_inicio: e.inicio,
        vigencia_fim: e.fim,
        ativo: true,
      });
      return { id, versao: 1 };
    });
  }

  private async encerrar(
    tx: TxOperacao,
    est: number,
    tabela: 'regra_cobertura_rol' | 'alcada_autorizador_plano',
    id: number,
    x: { versao: number; fim: string },
  ): Promise<GravadoRol> {
    const [r] = await tx.consultarParaAtualizar(
      `SELECT x.vigencia_inicio, x.vigencia_fim FROM ${tabela} x WHERE x.id = ? AND ${DA_OPERADORA_DO_EST}`,
      [id, est],
      { teto: 1 },
    );
    if (!r) throw naoEncontrado();
    const inicio = dataIso(r['vigencia_inicio']) ?? '';
    const fimAtual = dataIso(r['vigencia_fim']);
    if (x.fim < inicio)
      throw recusa('fim-antes-do-inicio', DETALHE['fim-antes-do-inicio']!, { campos: ['fim'] });
    if (fimAtual !== null && x.fim > fimAtual)
      throw recusa('fim-depois-do-atual', 'O registro já termina antes desta data.', { campos: ['fim'] });
    const versao = await tx.alterar(tabela, id, x.versao, { vigencia_fim: x.fim });
    return { id, versao };
  }

  /** Encerra a regra do rol na data (fim da vigência); a linha fica para o histórico. */
  encerrarRegra(c: ContextoPorta, id: number, x: { versao: number; fim: string }, trilha: Trilha) {
    return this.gravar(c, 'operadora.regra-rol.encerrar', 'regra_cobertura_rol', trilha, (tx, est) =>
      this.encerrar(tx, est, 'regra_cobertura_rol', id, x),
    );
  }

  /** As alçadas do autorizador da operadora e os auditores com a alçada ligada. */
  alcadas(c: ContextoPorta, op: number): Promise<{ alcadas: AlcadaLida[]; auditores: AuditorAlcada[] }> {
    return this.ler(c, async (l, est) => {
      await PortaRegrasRolAlcadasPropria.operadoraDoEst(l, est, op);
      const [als, auds] = await Promise.all([
        l.consultar(
          `${SELECT_ALCADA} WHERE a.operadora_saude_id = ? ORDER BY a.vigencia_fim IS NOT NULL, a.nivel, u.login`,
          [op],
          {
            teto: 2000,
          },
        ),
        l.consultar(
          `SELECT a.id, a.versao, a.categoria, a.alcada_autorizador_plano_id, a.valor_limite_alcada, pf.nome
             FROM auditor_plano a JOIN profissional pr ON pr.id = a.profissional_id
             JOIN pessoa_fisica pf ON pf.id = pr.pessoa_fisica_id
            WHERE a.operadora_saude_id = ? AND a.excluido_em IS NULL AND a.situacao = 'ativo'
            ORDER BY pf.nome`,
          [op],
          { teto: 2000 },
        ),
      ]);
      return {
        alcadas: als.map(alcadaLida),
        auditores: auds.map((r) => ({
          id: Number(r['id']),
          versao: Number(r['versao']),
          nome: textoObrigatorio(r['nome']),
          categoria: textoObrigatorio(r['categoria']),
          alcada: nulo(r['alcada_autorizador_plano_id']),
          limite: numero(r['valor_limite_alcada']),
        })),
      };
    });
  }

  /** Inclui a alçada: valores pelo domínio, usuário e superior conferidos, uma alçada vigente por usuário. */
  async incluirAlcada(c: ContextoPorta, op: number, e: AlcadaCadastro, trilha: Trilha): Promise<GravadoRol> {
    exigir(problemasDoCadastroDaAlcada(e));
    return this.gravar(c, 'operadora.alcada.incluir', 'alcada_autorizador_plano', trilha, async (tx, est) => {
      await PortaRegrasRolAlcadasPropria.operadoraDoEst(tx, est, op);
      // O autorizador precisa ter vínculo vigente no estabelecimento da sessão; de outro, é como se não existisse.
      if (
        !(await tx.uma(
          `SELECT 1 AS ok FROM usuario u JOIN usuario_estabelecimento ue ON ue.usuario_id = u.id
            WHERE u.id = ? AND u.excluido_em IS NULL AND ue.estabelecimento_id = ? AND ue.excluido_em IS NULL
              AND (ue.vigencia_fim IS NULL OR ue.vigencia_fim >= ${HOJE_SQL}) LIMIT 1`,
          [e.usuario, est],
        ))
      )
        throw recusa('referencia-inexistente', 'O usuário escolhido não existe.', { campos: ['usuario'] });
      if (e.superior !== null) {
        const s = await tx.uma(
          'SELECT nivel FROM alcada_autorizador_plano WHERE id = ? AND operadora_saude_id = ? AND ativo = TRUE',
          [e.superior, op],
        );
        if (!s)
          throw recusa('referencia-inexistente', 'A alçada superior não existe.', { campos: ['superior'] });
        exigir(problemasDoCadastroDaAlcada(e, Number(s['nivel'])));
      }
      const existentes = await tx.consultarParaAtualizar(
        `SELECT vigencia_inicio, vigencia_fim FROM alcada_autorizador_plano
          WHERE operadora_saude_id = ? AND usuario_id = ? AND ativo = TRUE`,
        [op, e.usuario],
        { teto: 5000 },
      );
      exigir(problemasDeSobreposicao('alcada', { inicio: e.inicio, fim: e.fim }, vigencias(existentes)));
      const id = await tx.incluir('alcada_autorizador_plano', {
        operadora_saude_id: op,
        usuario_id: e.usuario,
        nivel: e.nivel,
        tipo_autorizador: e.tipoAutorizador,
        superior_alcada_autorizador_plano_id: e.superior,
        valor_limite: e.valorLimite,
        autoriza_guia: e.autorizaGuia,
        autoriza_procedimento: e.autorizaProcedimento,
        autoriza_prorrogacao: e.autorizaProrrogacao,
        nega_item: e.negaItem,
        vigencia_inicio: e.inicio,
        vigencia_fim: e.fim,
        ativo: true,
      });
      return { id, versao: 1 };
    });
  }

  /** Encerra a alçada na data (fim da vigência); o auditor ligado deixa de decidir por ela depois do fim. */
  encerrarAlcada(c: ContextoPorta, id: number, x: { versao: number; fim: string }, trilha: Trilha) {
    return this.gravar(c, 'operadora.alcada.encerrar', 'alcada_autorizador_plano', trilha, (tx, est) =>
      this.encerrar(tx, est, 'alcada_autorizador_plano', id, x),
    );
  }

  /**
   * Liga a alçada ao auditor (ou desliga, com alcada null) e o limite próprio do auditor: alçada da mesma operadora,
   * vigente, do tipo da categoria do auditor e com o limite dele dentro do da alçada (domínio).
   */
  ligarAlcada(
    c: ContextoPorta,
    auditor: number,
    x: { versao: number; alcada: number | null; limite: number | null },
    trilha: Trilha,
  ): Promise<GravadoRol> {
    return this.gravar(c, 'operadora.alcada.ligar-auditor', 'auditor_plano', trilha, async (tx, est) => {
      const [a] = await tx.consultarParaAtualizar(
        `SELECT x.operadora_saude_id, x.categoria FROM auditor_plano x
          WHERE x.id = ? AND x.excluido_em IS NULL AND ${DA_OPERADORA_DO_EST}`,
        [auditor, est],
        { teto: 1 },
      );
      if (!a) throw naoEncontrado();
      if (x.alcada !== null) {
        const al = await tx.uma(
          `SELECT tipo_autorizador, valor_limite, ativo, vigencia_inicio, vigencia_fim
             FROM alcada_autorizador_plano WHERE id = ? AND operadora_saude_id = ?`,
          [x.alcada, a['operadora_saude_id']],
        );
        if (!al)
          throw recusa('referencia-inexistente', 'A alçada escolhida não existe.', { campos: ['alcada'] });
        const relogio = await tx.uma(`SELECT ${HOJE_SQL} AS hoje`, []);
        const categoria = textoObrigatorio(a['categoria']);
        if (categoria !== 'medico' && categoria !== 'enfermeiro')
          throw recusa('alcada-de-outra-categoria', DETALHE['alcada-de-outra-categoria']!, {
            campos: ['alcada'],
          });
        exigir(
          problemasDaLigacaoAlcada({
            categoriaAuditor: categoria,
            alcada: {
              tipoAutorizador: textoObrigatorio(al['tipo_autorizador']) as TipoAutorizador,
              valorLimite: numero(al['valor_limite']),
              ativo: booleano(al['ativo']),
              inicio: dataIso(al['vigencia_inicio']) ?? '',
              fim: dataIso(al['vigencia_fim']),
            },
            limiteDoAuditor: x.limite,
            hoje: dataIso(relogio?.['hoje']) ?? '',
          }),
        );
      } else if (x.limite !== null && x.limite < 0)
        throw recusa('valor-limite-invalido', DETALHE['valor-limite-invalido']!, { campos: ['limite'] });
      const versao = await tx.alterar('auditor_plano', auditor, x.versao, {
        alcada_autorizador_plano_id: x.alcada,
        valor_limite_alcada: x.limite,
      });
      return { id: auditor, versao };
    });
  }
}

export const METODOS_REGRAS_ROL_ALCADAS: ReadonlySet<string> = new Set([
  'procedimentos',
  'usuarios',
  'regras',
  'incluirRegra',
  'encerrarRegra',
  'alcadas',
  'incluirAlcada',
  'encerrarAlcada',
  'ligarAlcada',
]);
