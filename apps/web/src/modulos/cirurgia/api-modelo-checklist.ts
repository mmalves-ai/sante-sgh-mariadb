// Cliente do modelo do checklist de cirurgia segura: o que vale hoje (o de fábrica, sem nenhum gravado), as versões
// anteriores e a gravação de uma versão nova.
import { z } from 'zod';
import { enviar, ler } from '../exames/api-exames.js';

const P = '/api/cirurgia/modelo-checklist';
export const MOMENTOS = ['inducao', 'incisao', 'saida'] as const;
export const TIPOS = ['confirmacao', 'confirmacaoOuNa', 'pergunta'] as const;
const esquemaItem = z.object({
  codigo: z.string().nullable(),
  momento: z.enum(MOMENTOS),
  rotulo: z.string(),
  tipo: z.enum(TIPOS),
  atencaoSe: z.enum(['sim', 'nao']).nullable(),
});
export type ItemModelo = z.infer<typeof esquemaItem>;
const esquemaModelo = z.object({
  versao: z.number(),
  itens: z.array(esquemaItem),
  versoes: z.array(
    z.object({
      numero: z.number(),
      inicio: z.string(),
      fim: z.string().nullable(),
      vigente: z.boolean(),
      itens: z.number(),
    }),
  ),
});
export type ModeloChecklist = z.infer<typeof esquemaModelo>;

export const lerModeloChecklist = (): Promise<ModeloChecklist> => ler(P, esquemaModelo);
export const gravarModeloChecklist = (
  e: { readonly versaoLida: number; readonly itens: readonly ItemModelo[] },
  chave: string,
) => enviar(P, e, z.object({ versao: z.number(), repetida: z.boolean() }), chave);
