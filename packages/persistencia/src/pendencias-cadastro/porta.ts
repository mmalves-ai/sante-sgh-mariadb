// Porta das pendências de cadastro da migração (tela "Cadastros > Pacientes > Pendências da migração"). Lê as
// pendências abertas que a carga gravou na base de controle do cliente (`conector_ctl_<cliente>.pendencia`: tabela da
// origem, chave original e regra, nunca o valor), acha o paciente do destino pelo de-para do controle
// (`conector_origem`: chave original -> id do destino, entidade 'paciente') e confere no próprio cadastro se o problema
// continua ("ainda inválido?"). Corrigido o cadastro na ficha, a pendência sai da lista sem gravar nada no controle.
// Paginação e contagem no servidor; o paciente repetido em várias execuções da cadeia sai uma vez (agrupado pelo id).
// Nenhum documento sai daqui (LGPD): só o id, o prontuário e o nome, que a lista de pacientes já mostra.
import {
  type ConsultaPendenciasCadastro,
  type PaginaPendenciasCadastro,
  type PendenciaCadastro,
  REGRAS_PENDENCIA_CADASTRO,
  type RegraPendenciaCadastro,
} from '@sgh/contratos';
import type { Leitor } from '@sgh/nucleo';

/** Condição "ainda inválido?" de cada regra, sobre o cadastro atual (pf = pessoa física do paciente). */
export const CONDICAO_AINDA_INVALIDO: Readonly<Record<RegraPendenciaCadastro, string>> = {
  cns_invalido: "(pf.cns IS NULL OR pf.cns NOT REGEXP '^[0-9]{15}$')",
  cpf_invalido: "(pf.cpf IS NULL OR pf.cpf NOT REGEXP '^[0-9]{11}$')",
};

/** Nome da base de controle do cliente; recusa código fora do padrão (o nome entra no SQL). */
export function baseControleDoCliente(cliente: string): string {
  if (!/^[A-Za-z0-9_]{1,48}$/.test(cliente))
    throw new Error('código de cliente inválido para a base de controle');
  return `conector_ctl_${cliente}`;
}

const GRAVIDADES = ['critica', 'alta', 'media', 'baixa'] as const;
type Gravidade = (typeof GRAVIDADES)[number];

export interface PortaPendenciasCadastro {
  listar(consulta: ConsultaPendenciasCadastro): Promise<PaginaPendenciasCadastro>;
}

const vazio = (): Record<RegraPendenciaCadastro, number> =>
  Object.fromEntries(REGRAS_PENDENCIA_CADASTRO.map((r) => [r, 0])) as Record<RegraPendenciaCadastro, number>;

/** O trecho FROM/WHERE comum, para uma regra (a regra vai por parâmetro; a condição é da lista fechada). */
export function trechoPendencias(ctl: string, regra: RegraPendenciaCadastro): string {
  return `FROM \`${ctl}\`.pendencia p
    JOIN \`${ctl}\`.conector_origem o ON o.tabela_origem = p.tabela_origem AND o.chave_original = p.chave_original
     AND o.entidade_destino = 'paciente' AND o.excluido_em IS NULL
    JOIN paciente d ON d.id = o.id_destino
    JOIN pessoa_fisica pf ON pf.id = d.pessoa_fisica_id
   WHERE p.regra = ? AND p.situacao = 'aberta' AND p.chave_original IS NOT NULL AND ${CONDICAO_AINDA_INVALIDO[regra]}`;
}

const iso = (v: unknown): string | null =>
  v instanceof Date ? v.toISOString() : v === null || v === undefined ? null : String(v);

/** Leitura sobre o banco do cliente (o Leitor somente leitura da API). */
export async function listarPendenciasCadastro(
  l: Leitor,
  c: ConsultaPendenciasCadastro,
): Promise<PaginaPendenciasCadastro> {
  const ctl = baseControleDoCliente(l.cliente);
  const base = { regra: c.regra, pagina: c.pagina, tamanho: c.tamanho };
  const existe = await l.uma(
    "SELECT 1 AS ok FROM information_schema.TABLES WHERE TABLE_SCHEMA = ? AND TABLE_NAME = 'pendencia'",
    [ctl],
  );
  if (!existe) return { ...base, total: 0, porRegra: vazio(), itens: [] };
  const porRegra = vazio();
  for (const r of REGRAS_PENDENCIA_CADASTRO) {
    const t = await l.uma<{ n: unknown }>(`SELECT COUNT(DISTINCT d.id) AS n ${trechoPendencias(ctl, r)}`, [
      r,
    ]);
    porRegra[r] = Number(t?.n ?? 0);
  }
  const linhas = await l.consultar(
    `SELECT d.id, d.numero_prontuario, pf.nome, MIN(p.gravidade) AS gravidade, MAX(p.criado_em) AS apontada
       ${trechoPendencias(ctl, c.regra)}
      GROUP BY d.id, d.numero_prontuario, pf.nome
      ORDER BY pf.nome, d.id
      LIMIT ? OFFSET ?`,
    [c.regra, c.tamanho, (c.pagina - 1) * c.tamanho],
  );
  const itens: PendenciaCadastro[] = linhas.map((x) => {
    const g = String(x['gravidade'] ?? 'baixa');
    return {
      regra: c.regra,
      gravidade: (GRAVIDADES as readonly string[]).includes(g) ? (g as Gravidade) : 'baixa',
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

/** Linha da porta em memória: o paciente com a pendência e se o cadastro ainda tem o problema. */
export interface PendenciaMemoria extends PendenciaCadastro {
  aindaInvalido: boolean;
}

/** Porta em memória (fonte sintética e testes): a mesma regra de "sai quando corrigido" e a mesma paginação. */
export class PortaPendenciasCadastroMemoria implements PortaPendenciasCadastro {
  constructor(readonly linhas: PendenciaMemoria[] = []) {}

  async listar(c: ConsultaPendenciasCadastro): Promise<PaginaPendenciasCadastro> {
    const abertas = this.linhas.filter((x) => x.aindaInvalido);
    const porRegra = vazio();
    for (const x of abertas) porRegra[x.regra] += 1;
    const daRegra = abertas
      .filter((x) => x.regra === c.regra)
      .sort((a, b) => a.nome.localeCompare(b.nome, 'pt-BR') || a.pacienteId - b.pacienteId);
    const inicio = (c.pagina - 1) * c.tamanho;
    const itens = daRegra
      .slice(inicio, inicio + c.tamanho)
      .map((x): PendenciaCadastro => ({
        regra: x.regra,
        gravidade: x.gravidade,
        pacienteId: x.pacienteId,
        prontuario: x.prontuario,
        nome: x.nome,
        apontadaEm: x.apontadaEm,
      }));
    return { regra: c.regra, pagina: c.pagina, tamanho: c.tamanho, total: daRegra.length, porRegra, itens };
  }
}
