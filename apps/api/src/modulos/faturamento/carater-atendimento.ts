// Caráter do atendimento informado pelo faturista (decisão 72): o atendimento migrado sem caráter não monta a guia TISS
// (tiss/operacoes.ts, faltas). A porta lê o caráter do atendimento da conta com as opções vigentes da terminologia e
// grava o escolhido pelo executor (trilha com o código na mesma transação), só quando o caráter atual é NULL.
import { randomUUID } from 'node:crypto';
import type {
  CaraterAtendimentoConta,
  OpcaoCaraterAtendimento,
  RespostaInformarCarater,
} from '@sgh/contratos';
import { errosInformarCarater, type ErroInformarCarater } from '@sgh/dominio-faturamento';
import { definirOperacao, ErroOperacao, type Executor, type Leitor, recusa } from '@sgh/nucleo';
import { z } from 'zod';

export const CARATER_ATENDIMENTO = Symbol('CARATER_ATENDIMENTO');

export const MENSAGENS_CARATER: Record<ErroInformarCarater | 'conta-inexistente', string> = {
  'carater-ja-informado': 'O atendimento já tem caráter; ele não é trocado por esta ação.',
  'carater-invalido': 'Escolha um caráter da terminologia TISS.',
  'conta-inexistente': 'Conta não encontrada.',
};

/** Quem informa: o usuário e o estabelecimento da sessão. */
export interface ContextoInformarCarater {
  readonly usuario: number | null;
  readonly estabelecimento: number | null;
  readonly correlacao: string;
}

export interface PortaCaraterAtendimento {
  /** O caráter do atendimento da conta do estabelecimento da sessão e as opções; null quando a conta não existe nele. */
  ler(contaId: number, estabelecimento: number): Promise<CaraterAtendimentoConta | null>;
  informar(contaId: number, codigo: string, c: ContextoInformarCarater): Promise<RespostaInformarCarater>;
}

/** Recusa da porta em memória (o controller traduz como a do executor). */
export class ErroCaraterMemoria extends Error {
  constructor(
    readonly status: 404 | 409,
    readonly codigo: ErroInformarCarater | 'conta-inexistente',
  ) {
    super(codigo);
  }
}

export const OPCOES_CARATER_PADRAO: readonly OpcaoCaraterAtendimento[] = [
  { codigo: '1', descricao: 'Eletivo' },
  { codigo: '2', descricao: 'Urgência/Emergência' },
];

/** Porta em memória (testes e fonte sintética): conta -> atendimento e caráter. */
export class PortaCaraterAtendimentoMemoria implements PortaCaraterAtendimento {
  readonly informados: { contaId: number; codigo: string; usuario: number | null }[] = [];
  private readonly contas: Map<
    number,
    { atendimentoId: number; codigo: string | null; estabelecimento: number }
  >;

  constructor(
    contas: readonly {
      contaId: number;
      atendimentoId: number;
      codigo: string | null;
      /** Estabelecimento da conta (padrão 1). */
      estabelecimento?: number;
    }[],
    private readonly opcoes: readonly OpcaoCaraterAtendimento[] = OPCOES_CARATER_PADRAO,
  ) {
    this.contas = new Map(
      contas.map((c) => [
        c.contaId,
        { atendimentoId: c.atendimentoId, codigo: c.codigo, estabelecimento: c.estabelecimento ?? 1 },
      ]),
    );
  }

  async ler(contaId: number, estabelecimento: number): Promise<CaraterAtendimentoConta | null> {
    const c = this.contas.get(contaId);
    if (!c || c.estabelecimento !== estabelecimento) return null;
    const carater = c.codigo === null ? null : (this.opcoes.find((o) => o.codigo === c.codigo) ?? null);
    return { contaId, atendimentoId: c.atendimentoId, carater, opcoes: [...this.opcoes] };
  }

  async informar(
    contaId: number,
    codigo: string,
    ctx: ContextoInformarCarater,
  ): Promise<RespostaInformarCarater> {
    const c = this.contas.get(contaId);
    if (!c || c.estabelecimento !== ctx.estabelecimento)
      throw new ErroCaraterMemoria(404, 'conta-inexistente');
    const erros = errosInformarCarater(
      c.codigo,
      codigo,
      this.opcoes.map((o) => o.codigo),
    );
    if (erros.length) throw new ErroCaraterMemoria(409, erros[0]!);
    c.codigo = codigo.trim();
    this.informados.push({ contaId, codigo: c.codigo, usuario: ctx.usuario });
    return { contaId, atendimentoId: c.atendimentoId, codigo: c.codigo };
  }
}

const SQL_OPCOES = `SELECT id, codigo_tiss AS codigo, descricao FROM carater_atendimento_tiss
  WHERE (vigencia_inicio IS NULL OR vigencia_inicio <= CURRENT_DATE)
    AND (vigencia_fim IS NULL OR vigencia_fim >= CURRENT_DATE)
  ORDER BY codigo_tiss`;

async function lerOpcoes(l: Pick<Leitor, 'consultar'>): Promise<OpcaoCaraterAtendimento[]> {
  const r = await l.consultar(SQL_OPCOES);
  return r.map((x) => ({ codigo: String(x['codigo']), descricao: String(x['descricao']) }));
}

/** Operação "informar o caráter": trava o atendimento da conta, aplica a regra do domínio e grava a FK. */
export const opInformarCarater = definirOperacao({
  nome: 'faturamento.atendimento.informar-carater',
  tabelas: ['atendimento'],
  entrada: z
    .object({ contaId: z.number().int().positive(), codigo: z.string().trim().min(1).max(10) })
    .strict(),
  acao: 'alteracao',
  async gravar(tx, e, ctx) {
    // Só a conta do estabelecimento da sessão (como as demais operações sobre a conta): a de outro estabelecimento do
    // mesmo cliente responde como inexistente.
    if (ctx.estabelecimento === null)
      throw recusa('sem-estabelecimento', 'Escolha o estabelecimento da sessão.', { campos: [] });
    const a = await tx.uma(
      `SELECT a.id, a.versao, ca.codigo_tiss AS codigo
         FROM conta_hospitalar c
         JOIN atendimento a ON a.id = c.atendimento_id AND a.excluido_em IS NULL
         LEFT JOIN carater_atendimento_tiss ca ON ca.id = a.carater_atendimento_tiss_id
        WHERE c.id = ? AND c.estabelecimento_id = ? AND c.excluido_em IS NULL
        FOR UPDATE`,
      [e.contaId, ctx.estabelecimento],
    );
    if (!a)
      throw new ErroOperacao(
        404,
        'conta-inexistente',
        'Não encontrado',
        MENSAGENS_CARATER['conta-inexistente'],
      );
    const opcoes = await tx.consultar(SQL_OPCOES);
    const erros = errosInformarCarater(
      a['codigo'] == null ? null : String(a['codigo']),
      e.codigo,
      opcoes.map((o) => String(o['codigo'])),
    );
    if (erros.length)
      throw recusa(erros[0]!, erros.map((x) => MENSAGENS_CARATER[x]).join(' '), { campos: ['codigo'] });
    const escolhido = opcoes.find((o) => String(o['codigo']) === e.codigo.trim())!;
    const atendimentoId = Number(a['id']);
    await tx.alterar('atendimento', atendimentoId, Number(a['versao']), {
      carater_atendimento_tiss_id: Number(escolhido['id']),
    });
    return { id: atendimentoId, atendimentoId, codigo: e.codigo.trim() };
  },
  alvo: (_e, r) => ({ tabela: 'atendimento', id: r.atendimentoId }),
  trilha: (e) => ({ dados: { contaId: e.contaId, codigo: e.codigo.trim(), origem: 'migracao-sem-carater' } }),
});

/** O que a porta própria usa do NucleoProprio (os testes trocam). */
export interface NucleoCarater {
  lerSomente<T>(
    contexto: { readonly cliente: string; readonly correlacao: string },
    fn: (l: Leitor) => Promise<T>,
  ): Promise<T>;
  criarExecutor(): Executor;
}

/** Porta sobre o banco do cliente: leitura somente leitura e a gravação pelo executor. */
export class PortaCaraterAtendimentoPropria implements PortaCaraterAtendimento {
  private executor: Executor | null = null;

  constructor(
    private readonly nucleo: NucleoCarater,
    private readonly cliente: string,
  ) {}

  ler(contaId: number, estabelecimento: number): Promise<CaraterAtendimentoConta | null> {
    return this.nucleo.lerSomente({ cliente: this.cliente, correlacao: 'carater-atendimento' }, async (l) => {
      const a = await l.uma(
        `SELECT a.id, ca.codigo_tiss AS codigo, ca.descricao
           FROM conta_hospitalar c
           JOIN atendimento a ON a.id = c.atendimento_id AND a.excluido_em IS NULL
           LEFT JOIN carater_atendimento_tiss ca ON ca.id = a.carater_atendimento_tiss_id
          WHERE c.id = ? AND c.estabelecimento_id = ? AND c.excluido_em IS NULL`,
        [contaId, estabelecimento],
      );
      if (!a) return null;
      return {
        contaId,
        atendimentoId: Number(a['id']),
        carater:
          a['codigo'] == null ? null : { codigo: String(a['codigo']), descricao: String(a['descricao']) },
        opcoes: await lerOpcoes(l),
      };
    });
  }

  async informar(
    contaId: number,
    codigo: string,
    c: ContextoInformarCarater,
  ): Promise<RespostaInformarCarater> {
    this.executor ??= this.nucleo.criarExecutor();
    const s = await this.executor.executar(
      opInformarCarater,
      this.cliente,
      { contaId, codigo },
      {
        cliente: this.cliente,
        estabelecimento: c.estabelecimento,
        usuario: c.usuario,
        correlacao: c.correlacao.slice(0, 64) || 'carater-atendimento',
        chaveIdempotencia: `direta:${randomUUID()}`,
      },
    );
    return { contaId, atendimentoId: s.resultado.atendimentoId, codigo: s.resultado.codigo };
  }
}
