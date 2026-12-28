// Cadastro dos caixas do balcão e de quem os opera.
import { z } from 'zod';
import { enviar, ler } from '../exames/api-exames.js';

const C = '/api/faturamento/caixas-cadastro';
const pessoa = z.object({ id: z.number(), nome: z.string() });
const esquemaCadastroCaixas = z.object({
  caixas: z.array(
    z.object({
      id: z.number(),
      versao: z.number(),
      codigo: z.string(),
      descricao: z.string(),
      ativo: z.boolean(),
      operadores: z.array(pessoa),
    }),
  ),
  pessoas: z.array(pessoa),
});
export type CaixaDoCadastro = z.infer<typeof esquemaCadastroCaixas>['caixas'][number];

export const lerCadastroCaixas = () => ler(C, esquemaCadastroCaixas);
export const gravarCaixa = (
  corpo: {
    id: number | null;
    versao: number | null;
    codigo: string;
    descricao: string;
    ativo: boolean;
    operadores: number[];
  },
  chave: string,
) => enviar(C, corpo, z.object({ id: z.number() }), chave);
