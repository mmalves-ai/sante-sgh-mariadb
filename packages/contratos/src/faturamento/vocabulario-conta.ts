// Vocabulário da conta do paciente que a API, a tela e o domínio trocam (C2-035): a situação de base, o tipo da conta, a
// situação da tela, as formas de pagamento do particular e o esquema da regra de faturabilidade. As regras sobre eles
// (situação derivada, fechamento, reabertura, faturabilidade) moram em @sgh/dominio-faturamento.
import { z } from 'zod';

/** A situação de base da conta, em palavras: a marca gravada no banco vira esta situação na leitura da porta. */
export const SITUACOES_CONTA_FATURAMENTO = ['aberta', 'fechada', 'apresentada', 'erro-de-dado'] as const;
export type SituacaoContaFaturamento = (typeof SITUACOES_CONTA_FATURAMENTO)[number];

/** O tipo da conta: de internação ou externa (ambulatório, pronto-socorro, exame). */
export const TIPOS_CONTA_FATURAMENTO = ['internacao', 'externa'] as const;
export type TipoContaFaturamento = (typeof TIPOS_CONTA_FATURAMENTO)[number];

/** A situação da conta na tela (derivada pela regra do domínio). */
export const SITUACOES_DERIVADAS = [
  'aberta',
  'em-conferencia',
  'em-auditoria',
  'emitida',
  'fechada',
  'em-lote',
  'apresentada',
  'protocolada',
  'com-retorno',
  'em-recurso',
  'erro-de-dado',
] as const;
export type SituacaoDerivada = (typeof SITUACOES_DERIVADAS)[number];

/** Formas de pagamento do particular. */
export const FORMAS_PAGAMENTO = [
  'dinheiro',
  'pix',
  'cartao-credito',
  'cartao-debito',
  'transferencia',
] as const;
export type FormaPagamento = (typeof FORMAS_PAGAMENTO)[number];

export const EXIGENCIAS_FATURABILIDADE = ['senha', 'carteira-valida', 'guia', 'cid', 'autorizacao'] as const;
export type ExigenciaFaturabilidade = (typeof EXIGENCIAS_FATURABILIDADE)[number];

const DATA = /^\d{4}-\d{2}-\d{2}$/;

export const esquemaSeletorFaturabilidade = z
  .object({
    tipoConta: z.enum(['E', 'I']).nullable().default(null),
    grupos: z
      .array(z.enum(['diarias-taxas', 'honorarios', 'sadt', 'matmed']))
      .max(4)
      .default([]),
    codigos: z.array(z.number().int().positive()).max(200).default([]),
  })
  .strict();
export type SeletorFaturabilidade = z.infer<typeof esquemaSeletorFaturabilidade>;

export const esquemaRegraFaturabilidade = z
  .object({
    convenio: z.number().int().min(0),
    nome: z.string().trim().min(3).max(80),
    exige: z.enum(EXIGENCIAS_FATURABILIDADE),
    seletor: esquemaSeletorFaturabilidade,
    acao: z.literal('avisar').default('avisar'),
    /** A violação também vira pendência que impede o fechamento da conta. */
    bloqueiaFechamento: z.boolean().default(false),
    inicio: z.string().regex(DATA),
    fim: z.string().regex(DATA).nullable().default(null),
  })
  .strict()
  .refine((r) => r.fim === null || r.fim >= r.inicio, { message: 'O fim é antes do início.', path: ['fim'] });
export type RegraFaturabilidade = z.infer<typeof esquemaRegraFaturabilidade>;
