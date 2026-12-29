// Fonte do CRUD genérico na API (M08): onde as leituras e as gravações dos domínios acontecem.
//   - `FonteDominiosPropria`: o banco MariaDB do cliente. A declaração vem dos metadados (dominios-catalogo.ts); a
//     leitura filtra o estabelecimento da sessão e a exclusão lógica; a gravação passa pelo Executor do @sgh/nucleo
//     (trilha, outbox e idempotência na mesma transação; trava otimista pela versao);
//   - `fonteDominiosMemoria`: a sessão sintética (dev/ci; testes): domínios sintéticos com a mesma declaração
//     derivada, em memória. Nada vai a banco;
//   - `fonteDominiosIndisponivel`: fora de dev/ci SEM o núcleo: toda chamada responde 503 (nunca cai na memória).
// Melhoria: a inativação grava a coluna ativo do próprio domínio (sem tabela paralela "só no novo"); a exclusão física
// não é oferecida (regra 4 do M08), e a FK do banco protege as referências.
// Melhoria: a referência gravada é conferida na transação contra o estabelecimento da sessão (a FK sozinha aceitaria
// a linha de outro estabelecimento do mesmo cliente).
import { randomUUID } from 'node:crypto';
import { type ItemDominio, normalizarDescricao } from '@sgh/contratos';
import {
  conferirNome,
  type ContextoOperacao,
  definirOperacao,
  erroConflitoVersao,
  erroRegistroInexistente,
  type Executor,
  FORMATO_CHAVE_IDEMPOTENCIA,
  type Leitor,
  type Linha,
  recusa,
} from '@sgh/nucleo';
import { z } from 'zod';
import { ErroProblema } from '../../problema.filter.js';
import { ROTULO_DA_OPCAO, faixaInvertida, marcasDoTipo } from './dominios-estrutura.js';
import {
  type CampoDominio,
  type ColunaMeta,
  declararDominio,
  type DominioDeclarado,
  tabelasDeDominio,
  valorParaTela,
} from './dominios-catalogo.js';
import { listaDaRegra } from './dominios-valores.js';

export const FONTE_DOMINIOS = Symbol('FONTE_DOMINIOS');

/** Fora de dev/ci sem o núcleo: falha fechada, 503 em toda leitura e gravação. */
export class ErroFonteIndisponivel extends ErroProblema {
  constructor() {
    super(
      'indisponivel',
      503,
      'Banco do estabelecimento indisponível',
      'O banco do estabelecimento não está configurado: nada foi lido nem gravado.',
    );
  }
}

/** Teto da lista lida do banco (acima dele a lista vem truncada; a tela filtra no servidor). */
export const TETO_LISTA = 500;
/** Metadados relidos depois deste prazo (mudam só com migração). */
export const RELEITURA_CATALOGO_MS = 10 * 60_000;

export interface ContextoDominio {
  readonly hospital: string;
  /** Id do usuário da sessão (usuario.id), quando a sessão o tem. */
  readonly usuarioId: string | null;
  readonly login: string;
  readonly correlacao: string;
  readonly chaveIdempotencia: string;
  readonly enderecoIp?: string;
}

export interface ReferenciaUso {
  readonly regra: 'RESTRICT' | 'CASCADE' | 'SET NULL' | 'NO ACTION';
  readonly usos: boolean;
}

export interface OpcaoCampo {
  readonly valor: string;
  readonly rotulo: string;
  readonly ativo: boolean;
}

/** `busca`: palavras do rótulo ou do código; `valores`: as opções já gravadas, pelo id (inclusive inativas). */
export interface PedidoOpcoes {
  readonly busca?: string | undefined;
  readonly valores?: readonly number[] | undefined;
}

export interface OpcoesLidas {
  readonly opcoes: OpcaoCampo[];
  /** Há mais opções do que as devolvidas: a tela procura as outras com `busca`. */
  readonly truncada: boolean;
}

/** As palavras da busca, como a lista as compara (sem acento, sem caixa). */
const termosDaBusca = (busca: string | undefined): string[] =>
  normalizarDescricao(busca ?? '')
    .split(' ')
    .filter(Boolean)
    .slice(0, 10);

const paraLike = (t: string): string => `%${t.replace(/[\\%_]/g, '\\$&')}%`;

/** Condição SQL da busca: cada palavra em ao menos uma das colunas (a colação do banco ignora acento e caixa). */
function condicaoDaBusca(colunas: readonly string[], termos: readonly string[]) {
  return {
    sql: termos.map(() => `(${colunas.map((c) => `${conferirNome(c)} LIKE ?`).join(' OR ')})`).join(' AND '),
    params: termos.flatMap((t) => colunas.map(() => paraLike(t))),
  };
}

export interface FonteDominios {
  readonly destino: 'banco' | 'memoria';
  catalogo(): Promise<readonly DominioDeclarado[]>;
  listar(
    hospital: string,
    d: DominioDeclarado,
    inativos: boolean,
    /** Procurada no banco quando a tabela passa do teto (senão, quem chama filtra o que veio). */
    busca?: string,
  ): Promise<{ readonly itens: ItemDominio[]; readonly truncada: boolean }>;
  item(hospital: string, d: DominioDeclarado, codigo: string): Promise<ItemDominio | null>;
  uso(hospital: string, d: DominioDeclarado, codigo: string): Promise<ReferenciaUso[]>;
  opcoes(
    hospital: string,
    d: DominioDeclarado,
    campo: CampoDominio,
    pedido?: PedidoOpcoes,
  ): Promise<OpcoesLidas>;
  incluir(
    c: ContextoDominio,
    d: DominioDeclarado,
    valores: Record<string, unknown>,
  ): Promise<{ codigo: string }>;
  alterar(
    c: ContextoDominio,
    d: DominioDeclarado,
    codigo: string,
    versao: number,
    valores: Record<string, unknown>,
  ): Promise<{ codigo: string }>;
  mudarSituacao(
    c: ContextoDominio,
    d: DominioDeclarado,
    codigo: string,
    versao: number,
    ativo: boolean,
    motivo: string,
  ): Promise<{ codigo: string }>;
}

/** Item da tela a partir da linha lida (colunas pelo nome da coluna). */
export function itemDaLinha(d: DominioDeclarado, r: Linha): ItemDominio {
  const valores: Record<string, ItemDominio['valores'][string]> = {};
  for (const c of d.campos) valores[c.campo] = valorParaTela(c, r[c.coluna]);
  return {
    codigo: String(r[colunaCodigo(d)]),
    ativo: r['ativo'] === true || Number(r['ativo']) === 1,
    valores,
    versao: String(r['versao']),
  };
}

const esquemaGravacao = z.object({
  tabela: z.string().regex(/^[a-z][a-z0-9_]{0,63}$/),
  codigo: z.string().min(1).max(120).nullable(),
  versao: z.number().int().positive().nullable(),
  valores: z.record(z.string(), z.unknown()),
  motivo: z.string().max(200).nullable(),
});
type EntradaGravacao = z.infer<typeof esquemaGravacao>;

/**
 * As referências da gravação apontam para linhas que a sessão enxerga: a FK só garante que a linha existe no cliente;
 * aqui se confere, na mesma transação, que a linha referenciada é do estabelecimento da sessão (ou da rede inteira) e
 * não foi excluída. Senão, 409 `referencia-inexistente` (a mesma resposta para "não existe" e "é de outro
 * estabelecimento": o id de outro estabelecimento não se revela).
 */
async function conferirReferencias(
  tx: Pick<Leitor, 'uma' | 'consultar'>,
  d: DominioDeclarado,
  valores: Record<string, unknown>,
  est: number,
): Promise<void> {
  for (const c of d.campos) {
    const alvo = c.tabelaReferencia;
    const v = valores[c.coluna];
    if (!alvo || v === undefined || v === null) continue;
    const cols = new Set(
      (
        await tx.consultar<{ c: string }>(
          `SELECT COLUMN_NAME AS c FROM information_schema.COLUMNS WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = ?
            AND COLUMN_NAME IN ('estabelecimento_id', 'excluido_em')`,
          [alvo],
        )
      ).map((x) => x.c),
    );
    const onde = [
      'id = ?',
      ...(cols.has('estabelecimento_id') ? ['(estabelecimento_id = ? OR estabelecimento_id IS NULL)'] : []),
      ...(cols.has('excluido_em') ? ['excluido_em IS NULL'] : []),
    ];
    const achada = await tx.uma(
      `SELECT 1 AS ok FROM ${conferirNome(alvo)} WHERE ${onde.join(' AND ')}`,
      cols.has('estabelecimento_id') ? [v, est] : [v],
    );
    if (!achada)
      throw recusa('referencia-inexistente', `${c.rotulo}: a referência não existe neste estabelecimento.`, {
        campos: [c.campo],
      });
  }
}

/** As regras do cadastro de estrutura antes de incluir ou alterar: faixa em ordem e árvore sem ciclo. */
async function conferirEstrutura(
  tx: Pick<Leitor, 'uma'>,
  d: DominioDeclarado,
  valores: Record<string, unknown>,
  id: number | null,
): Promise<void> {
  if (!d.estrutura) return;
  const atual =
    id !== null && d.estrutura.faixas?.length
      ? await tx.uma(
          `SELECT ${d.estrutura.faixas.flatMap((f) => [conferirNome(f.inicio), conferirNome(f.fim)]).join(', ')}
             FROM ${conferirNome(d.tabela)} WHERE id = ?`,
          [id],
        )
      : null;
  const f = faixaInvertida(d.estrutura, { ...atual, ...valores });
  if (f)
    throw recusa(f.codigo, f.mensagem, {
      campos: d.campos.filter((c) => c.coluna === f.fim).map((c) => c.campo),
    });
  if (id === null) return;
  for (const c of d.campos) {
    if (c.tabelaReferencia !== d.tabela) continue;
    let acima = Number(valores[c.coluna] ?? 0);
    // A subida para no próprio registro (ciclo) ou na raiz; o teto cobre uma árvore já gravada em ciclo.
    for (let n = 0; acima > 0 && n < 100; n++) {
      if (acima === id)
        throw recusa('ciclo', `${c.rotulo}: o escolhido é o próprio registro ou está abaixo dele.`, {
          campos: [c.campo],
        });
      const p = await tx.uma<{ acima: number | null }>(
        `SELECT ${conferirNome(c.coluna)} AS acima FROM ${conferirNome(d.tabela)} WHERE id = ?`,
        [acima],
      );
      acima = Number(p?.acima ?? 0);
    }
  }
}

/** A mudança do tipo leva as marcas que ele define (a tela reenvia as marcas antigas junto com o tipo novo). */
async function marcasNaAlteracao(
  tx: Pick<Leitor, 'uma'>,
  d: DominioDeclarado,
  valores: Record<string, unknown>,
  id: number,
): Promise<Record<string, unknown>> {
  if (!d.estrutura?.marcas || valores['tipo'] === undefined) return {};
  const colunas = ['tipo', ...Object.keys(d.estrutura.marcas)].map((c) => conferirNome(c));
  const atual = await tx.uma(`SELECT ${colunas.join(', ')} FROM ${conferirNome(d.tabela)} WHERE id = ?`, [
    id,
  ]);
  return atual ? marcasDoTipo(d.estrutura, valores, atual) : {};
}

/** O que impede a inativação do cadastro de estrutura (algo ativo ainda pendurado nele). */
async function conferirInativacao(tx: Pick<Leitor, 'uma'>, d: DominioDeclarado, id: number): Promise<void> {
  for (const i of d.estrutura?.impedimentos ?? [])
    if (await tx.uma(i.sql, [id])) throw recusa(i.codigo, i.mensagem);
}

/** O que a regra do cadastro não deixa ficar gravado (conferido na mesma transação: a recusa desfaz a gravação). */
async function conferirGravado(tx: Pick<Leitor, 'uma'>, d: DominioDeclarado, id: number): Promise<void> {
  for (const c of d.estrutura?.conferencias ?? [])
    if (await tx.uma(c.sql, [id])) throw recusa(c.codigo, c.mensagem);
}

/** A coluna que identifica o registro na rota: o código, ou o número dele quando o código não o identifica. */
const colunaCodigo = (d: DominioDeclarado): string => (d.estrutura?.semCodigo ? 'id' : 'codigo');

/** A situação (ativo ou não) como o banco a guarda: a coluna, ou a exclusão lógica no cadastro que não a tem. */
const colunaSituacao = (d: DominioDeclarado): string =>
  d.estrutura?.situacaoPorExclusao ? '(excluido_em IS NULL)' : 'ativo';

/** O que a fonte usa do NucleoProprio (os testes trocam). */
export interface NucleoDominios {
  lerSomente<T>(
    contexto: { readonly cliente: string; readonly correlacao: string },
    fn: (l: Leitor) => Promise<T>,
  ): Promise<T>;
  criarExecutor(): Executor;
}

const REGRAS = new Set(['RESTRICT', 'CASCADE', 'SET NULL', 'NO ACTION']);

export class FonteDominiosPropria implements FonteDominios {
  readonly destino = 'banco' as const;
  private readonly executor: Executor;
  private cache: { em: number; lista: readonly DominioDeclarado[] } | null = null;

  constructor(
    private readonly nucleo: NucleoDominios,
    /** Código do cliente na plataforma (o banco é cliente_<codigo>). */
    readonly cliente: string,
    executor?: Executor,
    private readonly agora: () => number = () => Date.now(),
  ) {
    this.executor = executor ?? nucleo.criarExecutor();
  }

  private ler<T>(fn: (l: Leitor) => Promise<T>, correlacao = 'crud-generico'): Promise<T> {
    return this.nucleo.lerSomente({ cliente: this.cliente, correlacao }, fn);
  }

  async catalogo(): Promise<readonly DominioDeclarado[]> {
    if (this.cache && this.agora() - this.cache.em < RELEITURA_CATALOGO_MS) return this.cache.lista;
    const areas = tabelasDeDominio();
    const nomes = [...areas.keys()];
    const marcas = nomes.map(() => '?').join(', ');
    const lista = await this.ler(async (l) => {
      const tabelas = await l.consultar<{ tabela: string; comentario: string }>(
        `SELECT TABLE_NAME AS tabela, TABLE_COMMENT AS comentario FROM information_schema.TABLES
          WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME IN (${marcas})`,
        nomes,
        { teto: nomes.length },
      );
      const colunas = await l.consultar(
        `SELECT TABLE_NAME AS tabela, COLUMN_NAME AS coluna, DATA_TYPE AS tipo, COLUMN_TYPE AS tipo_coluna,
                IS_NULLABLE AS nulo, COLUMN_DEFAULT AS padrao, CHARACTER_MAXIMUM_LENGTH AS tamanho,
                NUMERIC_SCALE AS escala, COLUMN_COMMENT AS comentario, EXTRA AS extra
           FROM information_schema.COLUMNS WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME IN (${marcas})
          ORDER BY TABLE_NAME, ORDINAL_POSITION`,
        nomes,
        { teto: 100_000 },
      );
      const fks = await l.consultar<{ tabela: string; coluna: string; referencia: string }>(
        `SELECT TABLE_NAME AS tabela, COLUMN_NAME AS coluna, REFERENCED_TABLE_NAME AS referencia
           FROM information_schema.KEY_COLUMN_USAGE
          WHERE TABLE_SCHEMA = DATABASE() AND REFERENCED_TABLE_NAME IS NOT NULL AND TABLE_NAME IN (${marcas})`,
        nomes,
        { teto: 100_000 },
      );
      const regras = await l.consultar<{ tabela: string; regra: string }>(
        `SELECT TABLE_NAME AS tabela, CHECK_CLAUSE AS regra FROM information_schema.CHECK_CONSTRAINTS
          WHERE CONSTRAINT_SCHEMA = DATABASE() AND TABLE_NAME IN (${marcas})`,
        nomes,
        { teto: 100_000 },
      );
      const aceitos = new Map<string, readonly string[]>();
      for (const r of regras) {
        const lista = listaDaRegra(String(r.regra));
        if (lista) aceitos.set(`${r.tabela}.${lista.coluna}`, lista.valores);
      }
      const porTabela = new Map<string, ColunaMeta[]>();
      for (const c of colunas) {
        const t = String(c['tabela']);
        const ref = fks.find((f) => f.tabela === t && f.coluna === c['coluna']);
        const lista = porTabela.get(t) ?? [];
        const valores = aceitos.get(`${t}.${String(c['coluna'])}`);
        lista.push({
          coluna: String(c['coluna']),
          tipo: String(c['tipo']).toLowerCase(),
          tipoColuna: String(c['tipo_coluna']).toLowerCase(),
          nulo: c['nulo'] === 'YES',
          temPadrao: c['padrao'] !== null && c['padrao'] !== undefined,
          tamanho: c['tamanho'] === null ? null : Number(c['tamanho']),
          escala: c['escala'] === null ? null : Number(c['escala']),
          comentario: String(c['comentario'] ?? ''),
          gerada: /GENERATED|VIRTUAL|PERSISTENT|STORED/i.test(String(c['extra'] ?? '')),
          referencia: ref ? String(ref.referencia) : null,
          ...(valores ? { valores } : {}),
        });
        porTabela.set(t, lista);
      }
      return tabelas
        .map((t) =>
          declararDominio(
            t.tabela,
            areas.get(t.tabela) ?? '',
            String(t.comentario ?? ''),
            porTabela.get(t.tabela) ?? [],
          ),
        )
        .filter((d): d is DominioDeclarado => d !== null)
        .sort((a, b) => a.rotulo.plural.localeCompare(b.rotulo.plural, 'pt-BR'));
    });
    this.cache = { em: this.agora(), lista };
    return lista;
  }

  private async estabelecimento(l: Leitor, hospital: string): Promise<number> {
    const e = await l.uma<{ id: number }>(
      'SELECT id FROM estabelecimento WHERE codigo = ? AND excluido_em IS NULL',
      [hospital],
    );
    if (!e) throw new ErroProblema('nao-encontrado', 404, 'Estabelecimento não encontrado');
    return Number(e.id);
  }

  /** WHERE comum: estabelecimento da sessão (mais as linhas da rede inteira) e exclusão lógica. */
  private filtro(d: DominioDeclarado, est: number): { sql: string; params: unknown[] } {
    const partes: string[] = [];
    const params: unknown[] = [];
    if (d.porEstabelecimento) {
      // A linha sem estabelecimento vale para a rede inteira (o domínio é compartilhado pelos estabelecimentos).
      partes.push('(estabelecimento_id = ? OR estabelecimento_id IS NULL)');
      params.push(est);
    }
    if (d.exclusaoLogica) partes.push('excluido_em IS NULL');
    const pai = d.estrutura?.escopo;
    if (pai) {
      partes.push(
        `${conferirNome(pai.coluna)} IN (SELECT id FROM ${conferirNome(pai.tabela)} WHERE estabelecimento_id = ?)`,
      );
      params.push(est);
    }
    return { sql: partes.length ? partes.join(' AND ') : 'TRUE', params };
  }

  private colunas(d: DominioDeclarado): string {
    conferirNome(d.tabela);
    const campos = d.campos.map((c) => conferirNome(c.coluna));
    const situacao = d.estrutura?.situacaoPorExclusao ? `${colunaSituacao(d)} AS ativo` : 'ativo';
    return [...new Set(['id', colunaCodigo(d), situacao, 'versao', ...campos])].join(', ');
  }

  async listar(hospital: string, d: DominioDeclarado, inativos: boolean, busca?: string) {
    return this.ler(async (l) => {
      const est = await this.estabelecimento(l, hospital);
      const f = this.filtro(d, est);
      // Com o código repetido entre locais, a lista segue o código e desempata pelo número do registro.
      const ordem =
        d.estrutura?.semCodigo && d.campos.some((c) => c.coluna === 'codigo')
          ? 'codigo, id'
          : colunaCodigo(d);
      const ler = (extra: { readonly sql: string; readonly params: readonly unknown[] } | null) =>
        l.consultar(
          `SELECT ${this.colunas(d)} FROM ${d.tabela} WHERE ${f.sql}${inativos ? '' : ` AND ${colunaSituacao(d)}`}${extra ? ` AND ${extra.sql}` : ''}
            ORDER BY ${ordem} LIMIT ${TETO_LISTA + 1}`,
          [...f.params, ...(extra?.params ?? [])],
          { teto: TETO_LISTA + 1 },
        );
      let linhas = await ler(null);
      const termos = termosDaBusca(busca);
      // Cadastro maior que o teto: o item procurado pode estar além dele, então a busca vai ao banco.
      if (linhas.length > TETO_LISTA && termos.length > 0)
        linhas = await ler(
          condicaoDaBusca(
            [
              ...new Set([
                colunaCodigo(d),
                ...d.campos.filter((c) => c.tipo === 'texto').map((c) => c.coluna),
              ]),
            ],
            termos,
          ),
        );
      return {
        itens: linhas.slice(0, TETO_LISTA).map((r) => itemDaLinha(d, r)),
        truncada: linhas.length > TETO_LISTA,
      };
    });
  }

  private async linha(l: Leitor, d: DominioDeclarado, est: number, codigo: string): Promise<Linha | null> {
    const f = this.filtro(d, est);
    return l.uma(`SELECT ${this.colunas(d)} FROM ${d.tabela} WHERE ${colunaCodigo(d)} = ? AND ${f.sql}`, [
      codigo,
      ...f.params,
    ]);
  }

  async item(hospital: string, d: DominioDeclarado, codigo: string) {
    return this.ler(async (l) => {
      const r = await this.linha(l, d, await this.estabelecimento(l, hospital), codigo);
      return r ? itemDaLinha(d, r) : null;
    });
  }

  async uso(hospital: string, d: DominioDeclarado, codigo: string): Promise<ReferenciaUso[]> {
    return this.ler(async (l) => {
      const r = await this.linha(l, d, await this.estabelecimento(l, hospital), codigo);
      if (!r) throw new ErroProblema('nao-encontrado', 404, 'Item não encontrado');
      // Duas etapas, sem junção entre as visões do information_schema: a junção relia REFERENTIAL_CONSTRAINTS
      // de todos os esquemas para cada linha (abre as ~3,7 mil tabelas de cada cliente) e passava de 15 s; a
      // KEY_COLUMN_USAGE sozinha leva ~0,3 s, e a regra de exclusão sai por tabela (nome constante: o servidor
      // abre só aquela tabela, ~0,05 s).
      const refs = await l.consultar<{ tabela: string; coluna: string; restricao: string }>(
        `SELECT TABLE_NAME AS tabela, COLUMN_NAME AS coluna, CONSTRAINT_NAME AS restricao
           FROM information_schema.KEY_COLUMN_USAGE
          WHERE TABLE_SCHEMA = DATABASE() AND REFERENCED_TABLE_NAME = ? ORDER BY TABLE_NAME, COLUMN_NAME`,
        [d.tabela],
        { teto: 200 },
      );
      const regras = new Map<string, string>();
      for (const tabela of new Set(refs.map((x) => x.tabela))) {
        const rs = await l.consultar<{ restricao: string; regra: string }>(
          `SELECT CONSTRAINT_NAME AS restricao, DELETE_RULE AS regra FROM information_schema.REFERENTIAL_CONSTRAINTS
            WHERE CONSTRAINT_SCHEMA = DATABASE() AND TABLE_NAME = ?`,
          [tabela],
          { teto: 2000 },
        );
        for (const x of rs) regras.set(`${tabela}\u0000${x.restricao}`, x.regra);
      }
      const usos: ReferenciaUso[] = [];
      for (const ref of refs) {
        const u = await l.uma<{ usado: number }>(
          `SELECT EXISTS(SELECT 1 FROM ${conferirNome(ref.tabela)} WHERE ${conferirNome(ref.coluna)} = ?) AS usado`,
          [r['id']],
        );
        const bruta = regras.get(`${ref.tabela}\u0000${ref.restricao}`) ?? '';
        const regra = REGRAS.has(bruta) ? (bruta as ReferenciaUso['regra']) : 'RESTRICT';
        usos.push({ regra, usos: Number(u?.usado) === 1 });
      }
      return usos;
    });
  }

  async opcoes(
    hospital: string,
    d: DominioDeclarado,
    campo: CampoDominio,
    pedido: PedidoOpcoes = {},
  ): Promise<OpcoesLidas> {
    const alvo = campo.tabelaReferencia;
    if (!alvo || !d.campos.includes(campo)) return { opcoes: [], truncada: false };
    return this.ler(async (l) => {
      const est = await this.estabelecimento(l, hospital);
      const cols = new Set(
        (
          await l.consultar<{ c: string }>(
            'SELECT COLUMN_NAME AS c FROM information_schema.COLUMNS WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = ?',
            [alvo],
            { teto: 500 },
          )
        ).map((x) => x.c),
      );
      const composto = ROTULO_DA_OPCAO[alvo];
      const rotulo = composto ?? ['descricao', 'nome', 'codigo'].find((c) => cols.has(c));
      if (!rotulo) return { opcoes: [], truncada: false };
      const { valores } = pedido;
      const termos = termosDaBusca(pedido.busca);
      const busca =
        termos.length > 0
          ? composto
            ? { sql: termos.map(() => `${composto} LIKE ?`).join(' AND '), params: termos.map(paraLike) }
            : condicaoDaBusca([...new Set([rotulo, ...(cols.has('codigo') ? ['codigo'] : [])])], termos)
          : null;
      const onde = [
        // O valor já gravado aparece com o nome mesmo inativo; a escolha nova, só entre os ativos.
        ...(valores ? [valores.length ? `id IN (${valores.map(() => '?').join(', ')})` : 'FALSE'] : []),
        ...(cols.has('ativo') && !valores ? ['ativo'] : []),
        ...(cols.has('excluido_em') ? ['excluido_em IS NULL'] : []),
        ...(cols.has('estabelecimento_id') ? ['(estabelecimento_id = ? OR estabelecimento_id IS NULL)'] : []),
        ...(busca ? [busca.sql] : []),
      ];
      const linhas = await l.consultar(
        `SELECT id, ${rotulo} AS rotulo, ${cols.has('ativo') ? 'ativo' : 'TRUE'} AS ativo FROM ${conferirNome(alvo)}${onde.length ? ` WHERE ${onde.join(' AND ')}` : ''}
          ORDER BY ${rotulo}, id LIMIT ${TETO_LISTA + 1}`,
        [...(valores ?? []), ...(cols.has('estabelecimento_id') ? [est] : []), ...(busca?.params ?? [])],
        { teto: TETO_LISTA + 1 },
      );
      return {
        opcoes: linhas.slice(0, TETO_LISTA).map((x) => ({
          valor: String(x['id']),
          rotulo: String(x['rotulo'] ?? ''),
          ativo: x['ativo'] === true || Number(x['ativo']) === 1,
        })),
        truncada: linhas.length > TETO_LISTA,
      };
    });
  }

  private async contexto(c: ContextoDominio): Promise<ContextoOperacao> {
    return this.ler(async (l) => {
      const estabelecimento = await this.estabelecimento(l, c.hospital);
      let usuario: number | null = null;
      if (c.usuarioId && /^\d{1,18}$/.test(c.usuarioId)) usuario = Number(c.usuarioId);
      else if (c.login) {
        const u = await l.uma<{ id: number }>('SELECT id FROM usuario WHERE login = ?', [c.login]);
        usuario = u ? Number(u.id) : null;
      }
      return {
        cliente: this.cliente,
        estabelecimento,
        usuario,
        correlacao: (c.correlacao || 'crud-generico').slice(0, 64),
        chaveIdempotencia: FORMATO_CHAVE_IDEMPOTENCIA.test(c.chaveIdempotencia)
          ? c.chaveIdempotencia
          : randomUUID(),
        ...(c.enderecoIp ? { enderecoIp: c.enderecoIp } : {}),
      };
    }, c.correlacao);
  }

  /** Grava pela operação do verbo; a linha do código é relida na transação (estabelecimento e exclusão lógica). */
  private async gravar(
    c: ContextoDominio,
    d: DominioDeclarado,
    verbo: 'incluir' | 'alterar' | 'inativar' | 'reativar',
    entrada: EntradaGravacao,
  ): Promise<{ codigo: string }> {
    const ctx = await this.contexto(c);
    const filtro = (est: number) => this.filtro(d, est);
    const op = definirOperacao({
      nome: `dominio.${verbo}`,
      tabelas: [d.tabela],
      entrada: esquemaGravacao,
      acao: verbo === 'incluir' ? 'inclusao' : 'alteracao',
      async gravar(tx, e, cx) {
        const est = cx.estabelecimento!;
        if (verbo === 'incluir' || verbo === 'alterar') await conferirReferencias(tx, d, e.valores, est);
        if (verbo === 'incluir') {
          await conferirEstrutura(tx, d, e.valores, null);
          const id = await tx.incluir(d.tabela, {
            ...e.valores,
            ...(d.estrutura ? marcasDoTipo(d.estrutura, e.valores, null) : {}),
            ...(d.estrutura?.situacaoPorExclusao ? {} : { ativo: true }),
            ...(d.porEstabelecimento && d.estabelecimentoObrigatorio ? { estabelecimento_id: est } : {}),
          });
          await conferirGravado(tx, d, id);
          const r = await tx.uma<{ codigo: string }>(
            `SELECT ${colunaCodigo(d)} AS codigo FROM ${d.tabela} WHERE id = ?`,
            [id],
          );
          return { id, codigo: String(r?.codigo ?? '') };
        }
        const f = filtro(est);
        const atual = await tx.uma<{ id: number }>(
          `SELECT id FROM ${d.tabela} WHERE ${colunaCodigo(d)} = ? AND ${f.sql}`,
          [e.codigo, ...f.params],
        );
        if (!atual) throw erroRegistroInexistente();
        const id = Number(atual.id);
        if (verbo === 'alterar') await conferirEstrutura(tx, d, e.valores, id);
        if (verbo === 'inativar') await conferirInativacao(tx, d, id);
        const inativa = verbo === 'inativar';
        const valores =
          verbo === 'alterar'
            ? { ...e.valores, ...(await marcasNaAlteracao(tx, d, e.valores, id)) }
            : {
                ...(d.estrutura?.situacaoPorExclusao
                  ? { excluido_em: inativa ? new Date() : null, excluido_por: inativa ? cx.usuario : null }
                  : { ativo: !inativa }),
                ...(d.estrutura?.registraDesativacao
                  ? {
                      desativado_em: inativa ? new Date() : null,
                      desativado_por_usuario_id: inativa ? cx.usuario : null,
                    }
                  : {}),
              };
        await tx.alterar(d.tabela, id, e.versao!, valores);
        if (!inativa) await conferirGravado(tx, d, id);
        return { id, codigo: e.codigo! };
      },
      alvo: (_e, r) => ({ tabela: d.tabela, id: r.id }),
      trilha: (e) => ({ motivo: e.motivo, dados: { dominio: `${d.modulo}.${d.recurso}` } }),
    });
    const s = await this.executor.executar(op, this.cliente, entrada, ctx);
    return { codigo: s.resultado.codigo };
  }

  incluir(c: ContextoDominio, d: DominioDeclarado, valores: Record<string, unknown>) {
    return this.gravar(c, d, 'incluir', {
      tabela: d.tabela,
      codigo: null,
      versao: null,
      valores,
      motivo: null,
    });
  }

  alterar(
    c: ContextoDominio,
    d: DominioDeclarado,
    codigo: string,
    versao: number,
    valores: Record<string, unknown>,
  ) {
    return this.gravar(c, d, 'alterar', { tabela: d.tabela, codigo, versao, valores, motivo: null });
  }

  mudarSituacao(
    c: ContextoDominio,
    d: DominioDeclarado,
    codigo: string,
    versao: number,
    ativo: boolean,
    motivo: string,
  ) {
    return this.gravar(c, d, ativo ? 'reativar' : 'inativar', {
      tabela: d.tabela,
      codigo,
      versao,
      valores: {},
      motivo,
    });
  }
}

export function fonteDominiosIndisponivel(): FonteDominios {
  const recusar = async (): Promise<never> => {
    throw new ErroFonteIndisponivel();
  };
  return {
    destino: 'banco',
    catalogo: recusar,
    listar: recusar,
    item: recusar,
    uso: recusar,
    opcoes: recusar,
    incluir: recusar,
    alterar: recusar,
    mudarSituacao: recusar,
  };
}

// ── Memória (dev/ci) ──────────────────────────────────────────────────────────────────────────────

const col = (coluna: string, tipo: string, o: Partial<ColunaMeta> = {}): ColunaMeta => ({
  coluna,
  tipo,
  tipoColuna: tipo,
  nulo: false,
  temPadrao: false,
  tamanho: null,
  escala: null,
  comentario: '',
  gerada: false,
  referencia: null,
  ...o,
});
const AUDITORIA = [
  col('criado_em', 'datetime'),
  col('criado_por', 'bigint', { nulo: true, temPadrao: true }),
  col('alterado_em', 'datetime', { nulo: true, temPadrao: true }),
  col('alterado_por', 'bigint', { nulo: true, temPadrao: true }),
  col('versao', 'int', { temPadrao: true }),
];
const BASICAS = [
  col('id', 'bigint'),
  col('codigo', 'varchar', { tamanho: 30 }),
  col('descricao', 'varchar', { tamanho: 150 }),
  col('ativo', 'tinyint', { tipoColuna: 'tinyint(1)', temPadrao: true }),
];

/** Os domínios sintéticos da memória: a mesma forma dos domínios da matriz de priorização do modelo. */
export function dominiosSinteticos(): DominioDeclarado[] {
  const dimensao = declararDominio('dimensao_priorizacao_gut', 'ADM', 'Dimensões da matriz de priorização', [
    ...BASICAS,
    ...AUDITORIA,
  ]);
  const grau = declararDominio(
    'grau_priorizacao_gut',
    'ADM',
    'Graus de cada dimensão da matriz de priorização, com descrição e pontuação',
    [
      ...BASICAS,
      col('dimensao_priorizacao_gut_id', 'bigint', {
        tipoColuna: 'bigint(20) unsigned',
        referencia: 'dimensao_priorizacao_gut',
      }),
      col('pontuacao', 'tinyint', { tipoColuna: 'tinyint(3) unsigned' }),
      ...AUDITORIA,
    ],
  );
  // O local de assistência (PEP, subitem próprio `prescricaoLocais` no contrato): a mesma forma da tabela do modelo,
  // para a tela de grupo Cadastros › Cadastros clínicos e de prescrição › Locais de assistência ter o que mostrar
  // também sem banco (dev/ci e E2E em memória).
  const local = declararDominio(
    'local_assistencia',
    'PEP',
    'Local de assistência que agrupa setores para o prontuário (UTI, enfermaria, pronto atendimento, ambulatório)',
    [
      ...BASICAS,
      col('tipo_atendimento', 'varchar', {
        tamanho: 30,
        temPadrao: true,
        valores: [
          'todos',
          'internacao',
          'ambulatorial',
          'urgencia',
          'externo',
          'terapia_intensiva',
          'domiciliar',
        ],
      }),
      ...AUDITORIA,
    ],
  );
  // Cadastro de estrutura do pronto atendimento: o local que recebe o paciente em observação.
  const observacao = declararDominio('local_observacao', '', 'Local de observação', [
    ...BASICAS.filter((c) => c.coluna !== 'descricao'),
    col('nome', 'varchar', { tamanho: 150 }),
    ...AUDITORIA,
  ]);
  // Menu próprio em Cadastros: Especialidades (permissão cadastro.especialidade) e Classificações oncológicas.
  const especialidade = declararDominio('especialidade_medica', 'CAD', 'Especialidades', [
    ...BASICAS,
    ...AUDITORIA,
  ]);
  const intencao = declararDominio(
    'intencao_tratamento_oncologico',
    'PEP',
    'Intenção do tratamento oncológico (curativa, paliativa, adjuvante)',
    [...BASICAS, ...AUDITORIA],
  );
  // As formas que as telas do CRUD genérico têm de saber mostrar: número e booleano com padrão, referência opcional e
  // obrigatória (entre domínios), texto longo e catálogo do próprio sistema (só consulta).
  const criticidade = declararDominio(
    'criticidade_area',
    'HOT',
    'Classificação de risco da área para limpeza (crítica, semicrítica, não crítica)',
    [
      ...BASICAS,
      col('classificacao_sanitaria', 'varchar', {
        tamanho: 30,
        valores: ['critica', 'semicritica', 'nao_critica'],
      }),
      ...AUDITORIA,
    ],
  );
  const limpeza = declararDominio(
    'modalidade_limpeza',
    'HOT',
    'Tipo de limpeza (concorrente, terminal, desinfecção) com tempo previsto',
    [
      ...BASICAS,
      col('tipo', 'varchar', {
        tamanho: 30,
        valores: ['concorrente', 'terminal', 'imediata', 'desinfeccao', 'programada'],
      }),
      col('tempo_previsto_minutos', 'smallint', { tipoColuna: 'smallint(5) unsigned' }),
      col('criticidade_area_id', 'bigint', {
        nulo: true,
        temPadrao: true,
        referencia: 'criticidade_area',
        comentario: 'Criticidade de área a que se aplica (nulo para todas)',
      }),
      col('exige_inspecao', 'tinyint', { tipoColuna: 'tinyint(1)', temPadrao: true }),
      ...AUDITORIA,
    ],
  );
  const carater = declararDominio(
    'carater_cirurgia',
    'CC',
    'Caráter da cirurgia (eletiva, urgência, emergência, acidente)',
    [
      ...BASICAS,
      col('natureza', 'varchar', {
        tamanho: 30,
        temPadrao: true,
        valores: ['eletiva', 'urgencia', 'emergencia', 'acidente', 'outro'],
      }),
      ...AUDITORIA,
    ],
  );
  const preparo = declararDominio('orientacao_preparo', 'SADT', 'Orientações de preparo do exame', [
    ...BASICAS,
    col('texto', 'text', { tamanho: 65_535, comentario: 'Texto entregue ao paciente' }),
    ...AUDITORIA,
  ]);
  // Operadora própria (tela de atendimento e índice dos domínios do plano) e recepção (motivo de exclusão, procedência).
  const contato = declararDominio(
    'motivo_contato_beneficiario',
    'SGO',
    'Motivos de contato do beneficiário com a central',
    [
      ...BASICAS,
      col('tipo_contato', 'varchar', {
        tamanho: 20,
        valores: ['informacao', 'solicitacao', 'reclamacao', 'denuncia', 'elogio', 'sugestao'],
      }),
      ...AUDITORIA,
    ],
  );
  const franquia = declararDominio(
    'tipo_franquia',
    'SGO',
    'Tipos de franquia (por evento, por período, por internação)',
    [
      ...BASICAS,
      col('base_calculo', 'varchar', {
        tamanho: 30,
        valores: ['evento', 'periodo', 'internacao', 'procedimento'],
      }),
      ...AUDITORIA,
    ],
  );
  const exclusao = declararDominio(
    'motivo_exclusao_registro',
    'ADM',
    'Motivos padronizados para excluir ou cancelar atendimento, internação, alta ou marcação',
    [
      ...BASICAS,
      col('escopo', 'varchar', {
        tamanho: 30,
        valores: ['geral', 'atendimento', 'internacao', 'alta', 'marcacao', 'documento'],
      }),
      ...AUDITORIA,
    ],
  );
  const procedencia = declararDominio('procedencia', 'REC', 'Procedência do paciente', [
    ...BASICAS,
    ...AUDITORIA,
  ]);
  const acao = declararDominio('acao_sistema', 'ADM', 'Ações do sistema', [...BASICAS, ...AUDITORIA]);
  // Cadastros da folha: a rubrica, a incidência dela, a tabela legal e as faixas (com o que cada um referencia).
  const vigencia = [col('vigencia_inicio', 'date'), col('vigencia_fim', 'date', { nulo: true })];
  const tipoRubrica = declararDominio('tipo_rubrica', 'RH', 'Tipos de rubrica', [...BASICAS, ...AUDITORIA]);
  const referencia = declararDominio('tipo_referencia_rubrica', 'RH', 'Unidades da referência da rubrica', [
    ...BASICAS,
    ...AUDITORIA,
  ]);
  const rubrica = declararDominio('rubrica', '', '', [
    ...BASICAS,
    col('tipo_rubrica_id', 'bigint', { referencia: 'tipo_rubrica' }),
    col('tipo_referencia_rubrica_id', 'bigint', { referencia: 'tipo_referencia_rubrica' }),
    ...vigencia,
    ...AUDITORIA,
  ]);
  const incidencia = declararDominio('incidencia_rubrica', '', '', [
    col('id', 'bigint'),
    col('rubrica_id', 'bigint', { referencia: 'rubrica' }),
    col('tributo', 'varchar', { tamanho: 30 }),
    ...vigencia,
    col('excluido_em', 'datetime', { nulo: true }),
    ...AUDITORIA,
  ]);
  const legal = declararDominio('tabela_legal_vigencia', '', '', [
    col('id', 'bigint'),
    col('tipo_tabela', 'varchar', { tamanho: 30 }),
    ...vigencia,
    col('valor_referencia', 'decimal', { nulo: true, escala: 2 }),
    col('ativo', 'tinyint', { tipoColuna: 'tinyint(1)', temPadrao: true }),
    ...AUDITORIA,
  ]);
  const faixa = declararDominio('faixa_tabela_legal', '', '', [
    col('id', 'bigint'),
    col('tabela_legal_vigencia_id', 'bigint', { referencia: 'tabela_legal_vigencia' }),
    col('sequencia', 'smallint'),
    col('limite_inferior', 'decimal', { escala: 2 }),
    col('limite_superior', 'decimal', { nulo: true, escala: 2 }),
    col('aliquota', 'decimal', { escala: 4 }),
    col('excluido_em', 'datetime', { nulo: true }),
    ...AUDITORIA,
  ]);
  // Cadastros da assinatura digital: os identificadores da ICP-Brasil e os tipos de certificado.
  const oid = declararDominio(
    'oid_icp',
    'ADM',
    'Identificadores de política e de atributos do certificado da infraestrutura nacional, usados na validação',
    [
      ...BASICAS,
      col('oid', 'varchar', { tamanho: 64 }),
      col('tipo_oid', 'varchar', {
        tamanho: 30,
        valores: [
          'politica',
          'cpf',
          'cnpj',
          'nome',
          'data_nascimento',
          'titulo_eleitor',
          'registro_conselho',
          'uf_conselho',
          'especialidade',
          'cnes',
          'responsavel',
          'outro',
        ],
      }),
      ...AUDITORIA,
    ],
  );
  const certificado = declararDominio(
    'tipo_certificado',
    'ADM',
    'Tipos de certificado aceitos (A1, A3, em nuvem, assinatura eletrônica avançada)',
    [
      ...BASICAS,
      col('modalidade', 'varchar', { tamanho: 30, valores: ['a1', 'a3', 'nuvem', 'avancada', 'simples'] }),
      col('repositorio', 'varchar', {
        tamanho: 30,
        valores: ['arquivo', 'cartao', 'token', 'hsm', 'nuvem', 'nenhum'],
      }),
      ...AUDITORIA,
    ],
  );
  return [
    dimensao!,
    grau!,
    local!,
    observacao!,
    especialidade!,
    intencao!,
    criticidade!,
    limpeza!,
    carater!,
    preparo!,
    contato!,
    franquia!,
    exclusao!,
    procedencia!,
    acao!,
    tipoRubrica!,
    referencia!,
    rubrica!,
    incidencia!,
    legal!,
    faixa!,
    oid!,
    certificado!,
  ];
}

interface LinhaMemoria {
  id: number;
  codigo: string;
  ativo: boolean;
  versao: number;
  valores: Record<string, unknown>;
}

export function fonteDominiosMemoria(): FonteDominios {
  const dominios = dominiosSinteticos();
  const linhas = new Map<string, LinhaMemoria[]>(dominios.map((d) => [d.tabela, []]));
  let proximo = 1;
  linhas
    .get('dimensao_priorizacao_gut')!
    .push(
      { id: proximo++, codigo: 'G', ativo: true, versao: 1, valores: { descricao: 'Gravidade (sintética)' } },
      { id: proximo++, codigo: 'U', ativo: true, versao: 1, valores: { descricao: 'Urgência (sintética)' } },
    );
  linhas.get('local_assistencia')!.push({
    id: proximo++,
    codigo: 'ENF',
    ativo: true,
    versao: 1,
    valores: { descricao: 'Enfermaria (sintética)', tipo_atendimento: 'internacao' },
  });
  linhas.get('especialidade_medica')!.push({
    id: proximo++,
    codigo: 'CARDIO',
    ativo: true,
    versao: 1,
    valores: { descricao: 'Cardiologia (sintética)' },
  });
  linhas.get('intencao_tratamento_oncologico')!.push({
    id: proximo++,
    codigo: 'CUR',
    ativo: true,
    versao: 1,
    valores: { descricao: 'Curativa (sintética)' },
  });
  const semear = (tabela: string, codigo: string, valores: Record<string, unknown>): number => {
    const id = proximo++;
    linhas.get(tabela)!.push({ id, codigo, ativo: true, versao: 1, valores });
    return id;
  };
  const critica = semear('criticidade_area', 'CRITICA', {
    descricao: 'Área crítica (sintética)',
    classificacao_sanitaria: 'critica',
  });
  semear('criticidade_area', 'NAO-CRITICA', {
    descricao: 'Área não crítica (sintética)',
    classificacao_sanitaria: 'nao_critica',
  });
  for (const [codigo, descricao, tipo, tempo, criticidade] of [
    ['CONC', 'Concorrente (sintética)', 'concorrente', 30, null],
    ['TERM', 'Terminal (sintética)', 'terminal', 60, critica],
    ['DESINF', 'Desinfecção (sintética)', 'desinfeccao', 90, null],
  ] as const)
    semear('modalidade_limpeza', codigo, {
      descricao,
      tipo,
      tempo_previsto_minutos: tempo,
      criticidade_area_id: criticidade,
      exige_inspecao: false,
    });
  semear('carater_cirurgia', 'ELET', { descricao: 'Eletiva (sintética)', natureza: 'eletiva' });
  semear('orientacao_preparo', 'JEJUM', { descricao: 'Jejum (sintético)', texto: 'Jejum de 8 horas.' });
  semear('motivo_contato_beneficiario', 'INFO', {
    descricao: 'Informação (sintética)',
    tipo_contato: 'informacao',
  });
  semear('tipo_franquia', 'EVENTO', { descricao: 'Por evento (sintética)', base_calculo: 'evento' });
  semear('motivo_exclusao_registro', 'DUPL', { descricao: 'Duplicado (sintético)', escopo: 'geral' });
  semear('procedencia', 'RESID', { descricao: 'Residência (sintética)' });
  semear('oid_icp', 'CPF', {
    descricao: 'CPF do titular (sintético)',
    oid: '2.16.76.1.3.1',
    tipo_oid: 'cpf',
  });
  semear('tipo_certificado', 'A3', {
    descricao: 'Certificado A3 (sintético)',
    modalidade: 'a3',
    repositorio: 'token',
  });
  const provento = semear('tipo_rubrica', 'PROV', { descricao: 'Provento (sintético)' });
  const emValor = semear('tipo_referencia_rubrica', 'VALOR', { descricao: 'Valor (sintético)' });
  // Os mesmos números de registro das rubricas da porta em memória da folha: a tela abre o cadastro pelo número.
  for (const [id, descricao] of [
    [1, 'Salário base'],
    [2, 'Adicional noturno'],
    [3, 'Horas extras 50%'],
  ] as const)
    linhas.get('rubrica')!.push({
      id,
      codigo: String(id),
      ativo: true,
      versao: 1,
      valores: {
        descricao,
        tipo_rubrica_id: provento,
        tipo_referencia_rubrica_id: emValor,
        vigencia_inicio: '2020-01-01',
      },
    });
  semear('incidencia_rubrica', '1', { rubrica_id: 1, tributo: 'inss', vigencia_inicio: '2020-01-01' });
  const irrf = semear('tabela_legal_vigencia', '1', { tipo_tabela: 'irrf', vigencia_inicio: '2026-01-01' });
  semear('faixa_tabela_legal', '1', {
    tabela_legal_vigencia_id: irrf,
    sequencia: 1,
    limite_inferior: 0,
    limite_superior: 2500,
    aliquota: 0,
  });
  semear('acao_sistema', 'sintetica.ler', { descricao: 'Ação sintética' });
  const deTabela = (d: DominioDeclarado) => linhas.get(d.tabela) ?? [];
  const paraLinha = (l: LinhaMemoria): Linha => ({
    id: l.id,
    codigo: l.codigo,
    ativo: l.ativo,
    versao: l.versao,
    ...l.valores,
  });
  const achar = (d: DominioDeclarado, codigo: string) =>
    deTabela(d).find((l) => (d.estrutura?.semCodigo ? String(l.id) : l.codigo) === codigo);
  const conferirReferencias = (d: DominioDeclarado, valores: Record<string, unknown>) => {
    for (const c of d.campos) {
      const v = valores[c.coluna];
      if (!c.tabelaReferencia || v === undefined || v === null) continue;
      if (!(linhas.get(c.tabelaReferencia) ?? []).some((l) => l.id === v))
        throw recusa('referencia-inexistente', `${c.rotulo}: a referência não existe.`, {
          campos: [c.campo],
        });
    }
  };
  return {
    destino: 'memoria',
    catalogo: async () => dominios,
    async listar(_h, d, inativos) {
      const itens = deTabela(d)
        .filter((l) => inativos || l.ativo)
        .sort((a, b) => a.codigo.localeCompare(b.codigo))
        .map((l) => itemDaLinha(d, paraLinha(l)));
      return { itens: itens.slice(0, TETO_LISTA), truncada: itens.length > TETO_LISTA };
    },
    async item(_h, d, codigo) {
      const l = achar(d, codigo);
      return l ? itemDaLinha(d, paraLinha(l)) : null;
    },
    async uso(_h, d, codigo) {
      const l = achar(d, codigo);
      if (!l) throw new ErroProblema('nao-encontrado', 404, 'Item não encontrado');
      const r: ReferenciaUso[] = [];
      for (const outro of dominios)
        for (const c of outro.campos.filter((x) => x.tabelaReferencia === d.tabela))
          r.push({ regra: 'RESTRICT', usos: deTabela(outro).some((x) => x.valores[c.coluna] === l.id) });
      return r;
    },
    async opcoes(_h, d, campo, pedido = {}) {
      if (!campo.tabelaReferencia || !d.campos.includes(campo)) return { opcoes: [], truncada: false };
      const termos = termosDaBusca(pedido.busca);
      const achadas = (linhas.get(campo.tabelaReferencia) ?? [])
        .filter((l) => (pedido.valores ? pedido.valores.includes(l.id) : l.ativo))
        .map((l) => ({
          valor: String(l.id),
          rotulo: String(l.valores['descricao'] ?? l.codigo),
          ativo: l.ativo,
        }))
        .filter((o) => termos.every((t) => normalizarDescricao(o.rotulo).includes(t)));
      return { opcoes: achadas.slice(0, TETO_LISTA), truncada: achadas.length > TETO_LISTA };
    },
    async incluir(_c, d, valores) {
      const codigo = String(valores['codigo'] ?? '');
      if (!d.estrutura?.semCodigo && achar(d, codigo))
        throw recusa('codigo-duplicado', 'Já existe um item com este código.');
      conferirReferencias(d, valores);
      const { codigo: _codigo, ...resto } = valores;
      void _codigo;
      // Como o banco: o campo de sim ou não deixado em branco grava o padrão (não); vazio, a alteração seguinte recusaria.
      for (const c of d.campos)
        if (c.booleano && c.vazioUsaPadrao && resto[c.coluna] === undefined) resto[c.coluna] = false;
      const id = proximo++;
      deTabela(d).push({ id, codigo, ativo: true, versao: 1, valores: { ...resto } });
      return { codigo: d.estrutura?.semCodigo ? String(id) : codigo };
    },
    async alterar(_c, d, codigo, versao, valores) {
      const l = achar(d, codigo);
      if (!l) throw erroRegistroInexistente();
      if (l.versao !== versao) throw erroConflitoVersao(['versao']);
      conferirReferencias(d, valores);
      l.valores = { ...l.valores, ...valores };
      l.versao++;
      return { codigo };
    },
    async mudarSituacao(_c, d, codigo, versao, ativo) {
      const l = achar(d, codigo);
      if (!l) throw erroRegistroInexistente();
      if (l.versao !== versao) throw erroConflitoVersao(['versao']);
      l.ativo = ativo;
      l.versao++;
      return { codigo };
    },
  };
}
