// Cliente do cadastro de quem faz a limpeza dos leitos (supervisão da higienização).
import { z } from 'zod';
import { enviar, ler } from '../exames/api-exames.js';

const P = '/api/higienizacao/profissionais';
const opcao = z.object({ codigo: z.number(), nome: z.string() });
const esquemaLista = z.object({
  itens: z.array(
    z.object({
      id: z.number(),
      versao: z.number(),
      vinculo: z.enum(['proprio', 'terceirizado']),
      colaborador: z.number().nullable(),
      empresa: z.number().nullable(),
      empresaNome: z.string().nullable(),
      nome: z.string(),
      login: z.string().nullable(),
      ativo: z.boolean(),
    }),
  ),
  colaboradores: z.array(opcao),
  empresas: z.array(opcao),
});
export type ProfissionaisLimpeza = z.infer<typeof esquemaLista>;
export type ProfissionalLimpeza = ProfissionaisLimpeza['itens'][number];
export interface EntradaProfissional {
  readonly id?: number;
  readonly versao?: number;
  readonly vinculo: 'proprio' | 'terceirizado';
  readonly colaborador: number | null;
  readonly empresa: number | null;
  readonly nome: string | null;
  readonly login: string | null;
  readonly ativo: boolean;
}
export const listarProfissionaisLimpeza = (): Promise<ProfissionaisLimpeza> => ler(P, esquemaLista);
export const gravarProfissionalLimpeza = (e: EntradaProfissional, chave: string) =>
  enviar(P, e, z.object({ id: z.number(), repetida: z.boolean() }), chave);
