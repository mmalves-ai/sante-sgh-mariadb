// Porta das pendências de cadastro da migração (tela "Cadastros > Pacientes > Pendências da migração"). Pela decisão 77
// a API não lê o controle da carga: a carga publica as pendências acionáveis de cadastro no banco do cliente
// (`pendencia_cadastro_migracao`: regra, entidade, id do destino, situação), e esta porta lê só essa tabela, as abertas,
// juntando o paciente e conferindo no próprio cadastro se o problema continua ("ainda inválido?"). Corrigido o cadastro
// na ficha, a pendência sai da lista; o hospital também pode marcar "não se aplica" com motivo (operação na API).
// Paginação e contagem no servidor. Nenhum documento sai daqui (LGPD): só o id, o prontuário e o nome.
import {
  type ConsultaPendenciasCadastro,
  type PaginaPendenciasCadastro,
  type PendenciaCadastro,
  REGRAS_PENDENCIA_CADASTRO,
  type RegraPendenciaCadastro,
  type SituacaoPendenciaCadastro,
} from '@sgh/contratos';
import type { Leitor } from '@sgh/nucleo';

/** Condição "ainda inválido?" de cada regra, sobre o cadastro atual (pf = pessoa física do paciente). */
export const CONDICAO_AINDA_INVALIDO: Readonly<Record<RegraPendenciaCadastro, string>> = {
  cns_invalido: "(pf.cns IS NULL OR pf.cns NOT REGEXP '^[0-9]{15}$')",
  cpf_invalido: "(pf.cpf IS NULL OR pf.cpf NOT REGEXP '^[0-9]{11}$')",
};

/** Tabela das pendências no banco do cliente (decisão 77). */
export const TABELA_PENDENCIA_CADASTRO = 'pendencia_cadastro_migracao';

const GRAVIDADES = ['critica', 'alta', 'media', 'baixa'] as const;
type Gravidade = (typeof GRAVIDADES)[number];

/** Quem marca "não se aplica" (o usuário da sessão e a correlação da requisição). */
export interface ContextoTratarPendencia {
  readonly usuario: number | null;
  readonly estabelecimento: number | null;
  readonly correlacao: string;
}

export interface PortaPendenciasCadastro {
  listar(consulta: ConsultaPendenciasCadastro): Promise<PaginaPendenciasCadastro>;
  /** Marca a pendência aberta como "não se aplica", com o motivo (404 se não existe; 409 se não está aberta). */
  naoSeAplica(id: number, motivo: string, ctx: ContextoTratarPendencia): Promise<void>;
}

const vazio = (): Record<RegraPendenciaCadastro, number> =>
  Object.fromEntries(REGRAS_PENDENCIA_CADASTRO.map((r) => [r, 0])) as Record<RegraPendenciaCadastro, number>;

/** O trecho FROM/WHERE comum, para uma regra (a regra vai por parâmetro; a condição é da lista fechada). */
export function trechoPendencias(regra: RegraPendenciaCadastro): string {
  return `FROM ${TABELA_PENDENCIA_CADASTRO} p
    JOIN paciente d ON d.id = p.id_destino AND d.excluido_em IS NULL
    JOIN pessoa_fisica pf ON pf.id = d.pessoa_fisica_id
   WHERE p.entidade = 'paciente' AND p.regra = ? AND p.situacao = 'aberta' AND ${CONDICAO_AINDA_INVALIDO[regra]}`;
}

const iso = (v: unknown): string | null =>
  v instanceof Date ? v.toISOString() : v === null || v === undefined ? null : String(v);

/** Leitura sobre o banco do cliente (o Leitor somente leitura da API). */
export async function listarPendenciasCadastro(
  l: Leitor,
  c: ConsultaPendenciasCadastro,
): Promise<PaginaPendenciasCadastro> {
  const base = { regra: c.regra, pagina: c.pagina, tamanho: c.tamanho };
  const porRegra = vazio();
  for (const r of REGRAS_PENDENCIA_CADASTRO) {
    const t = await l.uma<{ n: unknown }>(`SELECT COUNT(*) AS n ${trechoPendencias(r)}`, [r]);
    porRegra[r] = Number(t?.n ?? 0);
  }
  const linhas = await l.consultar(
    `SELECT p.id AS pendencia_id, p.gravidade, COALESCE(p.alterado_em, p.criado_em) AS apontada,
            d.id, d.numero_prontuario, pf.nome
       ${trechoPendencias(c.regra)}
      ORDER BY pf.nome, d.id
      LIMIT ? OFFSET ?`,
    [c.regra, c.tamanho, (c.pagina - 1) * c.tamanho],
  );
  const itens: PendenciaCadastro[] = linhas.map((x) => {
    const g = String(x['gravidade'] ?? 'media');
    return {
      id: Number(x['pendencia_id']),
      regra: c.regra,
      gravidade: (GRAVIDADES as readonly string[]).includes(g) ? (g as Gravidade) : 'media',
      pacienteId: Number(x['id']),
      prontuario:
        x['numero_prontuario'] === null || x['numero_prontuario'] === undefined
          ? null
          : String(x['numero_prontuario']),
      nome: String(x['nome'] ?? ''),
      apontadaEm: iso(x['apontada']),
    };
  });
  return { ...base, total: porRegra[c.regra], porRegra, itens };
}

/** A pendência a tratar, travada na transação da operação (situação e versão), ou null. */
export async function lerPendenciaParaTratar(
  e: Pick<Leitor, 'uma'>,
  id: number,
): Promise<{ situacao: SituacaoPendenciaCadastro; versao: number } | null> {
  const x = await e.uma(`SELECT situacao, versao FROM ${TABELA_PENDENCIA_CADASTRO} WHERE id = ? FOR UPDATE`, [
    id,
  ]);
  return x
    ? { situacao: String(x['situacao']) as SituacaoPendenciaCadastro, versao: Number(x['versao']) }
    : null;
}

/** Linha da porta em memória: o paciente com a pendência e se o cadastro ainda tem o problema. */
export interface PendenciaMemoria extends PendenciaCadastro {
  aindaInvalido: boolean;
  situacao?: SituacaoPendenciaCadastro;
  motivo?: string;
}

/** Porta em memória (fonte sintética e testes): a mesma regra de "sai quando corrigido" e a mesma paginação. */
export class PortaPendenciasCadastroMemoria implements PortaPendenciasCadastro {
  readonly linhas: PendenciaMemoria[];
  constructor(linhas: PendenciaMemoria[] = []) {
    this.linhas = linhas;
  }

  async listar(c: ConsultaPendenciasCadastro): Promise<PaginaPendenciasCadastro> {
    const abertas = this.linhas.filter((x) => x.aindaInvalido && (x.situacao ?? 'aberta') === 'aberta');
    const porRegra = vazio();
    for (const x of abertas) porRegra[x.regra] += 1;
    const daRegra = abertas
      .filter((x) => x.regra === c.regra)
      .sort((a, b) => a.nome.localeCompare(b.nome, 'pt-BR') || a.pacienteId - b.pacienteId);
    const inicio = (c.pagina - 1) * c.tamanho;
    const itens = daRegra.slice(inicio, inicio + c.tamanho).map((x): PendenciaCadastro => ({
      id: x.id,
      regra: x.regra,
      gravidade: x.gravidade,
      pacienteId: x.pacienteId,
      prontuario: x.prontuario,
      nome: x.nome,
      apontadaEm: x.apontadaEm,
    }));
    return { regra: c.regra, pagina: c.pagina, tamanho: c.tamanho, total: daRegra.length, porRegra, itens };
  }

  async naoSeAplica(id: number, motivo: string): Promise<void> {
    const x = this.linhas.find((l) => l.id === id);
    if (!x) throw new ErroPendenciaMemoria(404, 'pendencia-inexistente');
    if ((x.situacao ?? 'aberta') !== 'aberta') throw new ErroPendenciaMemoria(409, 'pendencia-nao-aberta');
    if (motivo.trim().length < 3) throw new ErroPendenciaMemoria(409, 'motivo-obrigatorio');
    x.situacao = 'nao_se_aplica';
    x.motivo = motivo.trim();
  }
}

/** Recusa da porta em memória (a API traduz pelo status e pelo código). */
export class ErroPendenciaMemoria extends Error {
  readonly status: 404 | 409;
  readonly codigo: string;
  constructor(status: 404 | 409, codigo: string) {
    super(codigo);
    this.status = status;
    this.codigo = codigo;
  }
}
