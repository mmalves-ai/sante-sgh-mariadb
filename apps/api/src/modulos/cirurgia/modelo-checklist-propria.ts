// Cadastro do modelo do checklist de cirurgia segura (modelo_checklist_cirurgia e item_checklist_cirurgia). O hospital
// novo parte do modelo de fábrica (lista da OMS e do protocolo do Ministério da Saúde): ele vale enquanto não houver
// modelo gravado e nasce no banco no primeiro checklist aberto. Cada gravação cria uma versão nova e encerra a anterior:
// o checklist já preenchido continua com os itens da versão em que foi aberto.
import { randomUUID } from 'node:crypto';
import { type ItemChecklist, LISTA_CHECKLIST_VIGENTE, type ListaChecklist } from '@sgh/contratos';
import {
  type ContextoOperacao,
  definirOperacao,
  type Executor,
  type Leitor,
  type NucleoProprio,
  recusa,
  type ResultadoOperacao,
  type TxOperacao,
} from '@sgh/nucleo';
import { z } from 'zod';
import type { ContextoPortaM18 } from '../exames/public-api.js';
import { n } from './banco-apoio.js';
import { MOMENTO_CHECKLIST } from './vocabulario-banco.js';

export const PORTA_MODELO_CHECKLIST = Symbol('PORTA_MODELO_CHECKLIST');
export const TABELAS_MODELO_CHECKLIST = ['modelo_checklist_cirurgia', 'item_checklist_cirurgia'] as const;
/** A versão do modelo de fábrica enquanto o hospital não tem nenhum gravado. */
export const MODELO_DE_FABRICA = 0;
const CODIGO = 'cirurgia_segura';
const DESCRICAO = 'Checklist de cirurgia segura';

export const esquemaModeloChecklist = z
  .object({
    /** O número da versão que a tela leu (0: nenhum modelo gravado). */
    versaoLida: z.number().int().min(0),
    itens: z
      .array(
        z
          .object({
            /** Vazio no item novo: o código nasce do texto. */
            codigo: z
              .string()
              .regex(/^[a-zA-Z]{3,30}$/)
              .nullable()
              .default(null),
            momento: z.enum(['inducao', 'incisao', 'saida']),
            rotulo: z.string().trim().min(3, 'Escreva o texto do item.').max(300),
            tipo: z.enum(['confirmacao', 'confirmacaoOuNa', 'pergunta']),
            atencaoSe: z.enum(['sim', 'nao']).nullable().default(null),
          })
          .strict(),
      )
      // Cada momento é confirmado num pedido só, de até 20 itens.
      .max(60)
      .refine(
        (l) =>
          (['inducao', 'incisao', 'saida'] as const).every((m) => {
            const q = l.filter((i) => i.momento === m).length;
            return q >= 1 && q <= 20;
          }),
        'Cada momento precisa de 1 a 20 itens.',
      ),
  })
  .strict();
export type ModeloChecklistEntrada = z.infer<typeof esquemaModeloChecklist>;

const semAcento = (t: string) => t.normalize('NFD').replace(/[^a-zA-Z ]/g, '');

/** O código de cada item: o que já tinha, ou o texto em camelCase; a repetição ganha letras no fim. */
export function codigosDosItens(
  itens: readonly { codigo: string | null; rotulo: string }[],
): readonly string[] {
  const usados = new Set(itens.flatMap((i) => (i.codigo ? [i.codigo.toLowerCase()] : [])));
  const vistos = new Set<string>();
  return itens.map((i) => {
    if (i.codigo && !vistos.has(i.codigo.toLowerCase())) {
      vistos.add(i.codigo.toLowerCase());
      return i.codigo;
    }
    const base =
      semAcento(i.rotulo)
        .toLowerCase()
        .split(' ')
        .filter((p) => p.length > 2)
        .slice(0, 4)
        .map((p, k) => (k ? p[0]!.toUpperCase() + p.slice(1) : p))
        .join('')
        .slice(0, 26) || 'item';
    let c = base;
    for (let k = 0; usados.has(c.toLowerCase()) || vistos.has(c.toLowerCase()); k++)
      c = `${base}${String.fromCharCode(65 + Math.floor(k / 26))}${String.fromCharCode(97 + (k % 26))}`;
    vistos.add(c.toLowerCase());
    return c;
  });
}

const itemDaLinha = (x: Record<string, unknown>): ItemChecklist => {
  const atencao = x['resposta_atencao'] === null ? null : (String(x['resposta_atencao']) as 'sim' | 'nao');
  return {
    codigo: String(x['codigo']),
    momento: MOMENTO_CHECKLIST.doBanco(String(x['momento'])),
    rotulo: String(x['pergunta']),
    tipo: Number(x['aceita_nao_se_aplica'])
      ? 'confirmacaoOuNa'
      : Number(x['trava_incisao'])
        ? 'confirmacao'
        : 'pergunta',
    ...(atencao ? { observacaoSe: atencao, alertaSe: atencao } : {}),
  };
};

/** O modelo vigente do estabelecimento (o de fábrica, sem nenhum gravado) e os modelos pedidos pelo id. */
export async function lerModelosChecklist(
  l: Leitor,
  est: number,
  ids: readonly number[] = [],
): Promise<{ vigente: ListaChecklist; porId: Map<number, ListaChecklist>; numero: number }> {
  const pedidos = [...new Set(ids)].filter((i) => i > 0);
  const ms = await l.consultar(
    `SELECT id, descricao, numero_versao, ativo FROM modelo_checklist_cirurgia
      WHERE estabelecimento_id = ? AND tipo = 'cirurgia_segura'
        AND (ativo = TRUE${pedidos.length ? ` OR id IN (${pedidos.map(() => '?').join(', ')})` : ''})
      ORDER BY ativo DESC, numero_versao DESC, id DESC`,
    [est, ...pedidos],
  );
  const itens = ms.length
    ? await l.consultar(
        `SELECT modelo_checklist_cirurgia_id, codigo, momento, pergunta, trava_incisao, aceita_nao_se_aplica, resposta_atencao
           FROM item_checklist_cirurgia WHERE modelo_checklist_cirurgia_id IN (${ms.map(() => '?').join(', ')}) AND ativo = TRUE
          ORDER BY FIELD(momento, 'inducao', 'incisao', 'saida'), ordem, id`,
        ms.map((m) => n(m['id'])),
      )
    : [];
  const porId = new Map<number, ListaChecklist>(
    ms.map((m) => [
      n(m['id']),
      {
        versao: n(m['id']),
        fonte: String(m['descricao']),
        itens: itens.filter((i) => n(i['modelo_checklist_cirurgia_id']) === n(m['id'])).map(itemDaLinha),
      },
    ]),
  );
  const ativo = ms.find((m) => Number(m['ativo']) === 1);
  return {
    vigente: ativo ? porId.get(n(ativo['id']))! : { ...LISTA_CHECKLIST_VIGENTE, versao: MODELO_DE_FABRICA },
    porId,
    numero: ativo ? n(ativo['numero_versao']) : 0,
  };
}

/** Grava a versão nova do modelo e encerra a que valia. */
export async function gravarVersaoDoModelo(
  tx: TxOperacao,
  est: number,
  versaoLida: number,
  itens: ModeloChecklistEntrada['itens'],
): Promise<{ modelo: number; numero: number }> {
  // A trava do estabelecimento serializa a primeira versão (ainda não há linha do modelo para travar).
  const [e] = await tx.consultarParaAtualizar('SELECT id, fuso_horario FROM estabelecimento WHERE id = ?', [
    est,
  ]);
  if (!e) throw recusa('sem-estabelecimento', 'Escolha o estabelecimento da sessão.');
  const vivos = await tx.consultarParaAtualizar(
    `SELECT id, versao, codigo, numero_versao, ativo, vigencia_inicio FROM modelo_checklist_cirurgia
      WHERE estabelecimento_id = ? AND tipo = 'cirurgia_segura' ORDER BY numero_versao DESC, id DESC`,
    [est],
  );
  const vigente = vivos.find((m) => Number(m['ativo']) === 1);
  if ((vigente ? n(vigente['numero_versao']) : 0) !== versaoLida)
    throw recusa(
      'modelo-checklist-mudou',
      'O modelo do checklist foi alterado por outra pessoa: recarregue a tela e confira.',
    );
  const hoje = new Intl.DateTimeFormat('en-CA', {
    timeZone: String(e['fuso_horario'] || 'America/Sao_Paulo'),
  }).format(new Date());
  for (const m of vivos.filter((x) => Number(x['ativo']) === 1))
    await tx.alterar('modelo_checklist_cirurgia', n(m['id']), n(m['versao']), {
      ativo: false,
      vigencia_fim: hoje,
    });
  const numero = Math.max(0, ...vivos.map((m) => n(m['numero_versao']))) + 1;
  const modelo = await tx.incluir('modelo_checklist_cirurgia', {
    estabelecimento_id: est,
    codigo: CODIGO,
    descricao: DESCRICAO,
    numero_versao: numero,
    tipo: 'cirurgia_segura',
    vigencia_inicio: hoje,
    ativo: true,
  });
  const codigos = codigosDosItens(itens);
  const ordem = { inducao: 0, incisao: 0, saida: 0 };
  for (const [k, i] of itens.entries())
    await tx.incluir('item_checklist_cirurgia', {
      modelo_checklist_cirurgia_id: modelo,
      codigo: codigos[k]!,
      momento: MOMENTO_CHECKLIST.paraBanco(i.momento),
      pergunta: i.rotulo,
      ordem: ++ordem[i.momento],
      trava_incisao: i.tipo !== 'pergunta',
      aceita_nao_se_aplica: i.tipo === 'confirmacaoOuNa',
      resposta_atencao: i.atencaoSe,
      obrigatorio: true,
    });
  return { modelo, numero };
}

export const itensDaLista = (l: ListaChecklist): ModeloChecklistEntrada['itens'] =>
  l.itens.map((i) => ({
    codigo: i.codigo,
    momento: i.momento,
    rotulo: i.rotulo,
    tipo: i.tipo,
    atencaoSe: i.observacaoSe === 'sim' || i.observacaoSe === 'nao' ? i.observacaoSe : null,
  }));

const gravarModelo = definirOperacao<ModeloChecklistEntrada, ResultadoOperacao>({
  nome: 'cirurgia.modelo-checklist.gravar',
  tabelas: [...TABELAS_MODELO_CHECKLIST],
  entrada: esquemaModeloChecklist as never,
  async gravar(tx, e) {
    const est = tx.contexto.estabelecimento;
    if (est === null) throw recusa('sem-estabelecimento', 'Escolha o estabelecimento da sessão.');
    return { ...(await gravarVersaoDoModelo(tx, est, e.versaoLida, e.itens)) };
  },
  alvo: (_e, r) => ({ tabela: 'modelo_checklist_cirurgia', id: n(r['modelo']) }),
});

export class PortaModeloChecklistPropria {
  private readonly executor: Executor;

  constructor(private readonly nucleo: Pick<NucleoProprio, 'lerSomente' | 'criarExecutor'>) {
    this.executor = nucleo.criarExecutor();
  }

  /** O modelo que vale hoje, com a versão (0: o de fábrica) e as versões anteriores. */
  cadastro(c: ContextoPortaM18) {
    const est = c.estabelecimento;
    if (est === null)
      return Promise.reject(recusa('sem-estabelecimento', 'Escolha o estabelecimento da sessão.'));
    return this.nucleo.lerSomente(
      { cliente: c.cliente, correlacao: c.correlacao || 'cirurgia' },
      async (l) => {
        const { vigente, numero } = await lerModelosChecklist(l, est);
        const versoes = await l.consultar(
          `SELECT m.numero_versao, DATE_FORMAT(m.vigencia_inicio, '%Y-%m-%d') AS inicio,
                  DATE_FORMAT(m.vigencia_fim, '%Y-%m-%d') AS fim, m.ativo,
                  (SELECT COUNT(*) FROM item_checklist_cirurgia i WHERE i.modelo_checklist_cirurgia_id = m.id AND i.ativo = TRUE) AS itens
             FROM modelo_checklist_cirurgia m WHERE m.estabelecimento_id = ? AND m.tipo = 'cirurgia_segura'
            ORDER BY m.numero_versao DESC, m.id DESC LIMIT 50`,
          [est],
        );
        return {
          versao: numero,
          itens: itensDaLista(vigente),
          versoes: versoes.map((v) => ({
            numero: n(v['numero_versao']),
            inicio: String(v['inicio']),
            fim: v['fim'] === null ? null : String(v['fim']),
            vigente: Number(v['ativo']) === 1,
            itens: n(v['itens']),
          })),
        };
      },
    );
  }

  async gravar(c: ContextoPortaM18, entrada: unknown, ctx: ContextoOperacao) {
    const r = await this.executor.executar(gravarModelo, c.cliente, entrada as never, {
      ...ctx,
      chaveIdempotencia: ctx.chaveIdempotencia || `modelo-checklist-${randomUUID()}`,
    });
    return { versao: n(r.resultado['numero']), repetida: r.repetida };
  }
}
