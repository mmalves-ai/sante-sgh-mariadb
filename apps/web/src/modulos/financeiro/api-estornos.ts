// Cliente do estorno da baixa manual e do cancelamento do título da conta (07-FIN).
import type { ResultadoFinanceiro } from '@sgh/contratos';
import { z } from 'zod';
import { enviar, ler } from '../exames/api-exames.js';

const E = '/api/financeiro/estornos';
const resultado = z.custom<ResultadoFinanceiro>((v) => v !== null && typeof v === 'object');
const baixas = z.array(
  z.object({
    id: z.number(),
    data: z.string(),
    valor: z.number(),
    situacao: z.enum(['efetivada', 'estornada']),
    motivoEstorno: z.string().nullable(),
    usuario: z.string(),
    estornavel: z.boolean(),
  }),
);
export type LadoDoTitulo = 'pagar' | 'receber';

export const lerBaixas = (lado: LadoDoTitulo, id: number) => ler(`${E}/${lado}/${id}`, baixas);
export const estornarBaixa = (lado: LadoDoTitulo, id: number, motivo: string, chave: string) =>
  enviar(`${E}/${lado}/${id}`, { motivo }, resultado, chave);
export const cancelarTituloReceber = (id: number, motivo: string, chave: string) =>
  enviar(`${E}/titulo-receber/${id}/cancelar`, { motivo }, resultado, chave);
