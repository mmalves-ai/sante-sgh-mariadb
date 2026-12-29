// Cliente do cadastro das salas cirúrgicas: todas as salas (também as inativas), as unidades do tipo centro cirúrgico e
// os centros de custo; incluir e alterar (a sala nunca é apagada, fica inativa).
import { z } from 'zod';
import { enviar, ler } from '../exames/api-exames.js';

const P = '/api/cirurgia/cadastro-salas';
const opcao = z.object({ id: z.number(), nome: z.string() });
const opcaoDeSala = opcao.extend({ ativo: z.boolean().default(true) });
const esquemaCadastro = z.object({
  salas: z.array(
    z.object({
      id: z.number(),
      versao: z.number(),
      codigo: z.string(),
      nome: z.string(),
      nomeCurto: z.string().nullable(),
      unidade: z.number().nullable(),
      unidadeNome: z.string().nullable(),
      centroCusto: z.number().nullable(),
      setor: z.number().nullable(),
      preparoMinutos: z.number(),
      situacao: z.enum(['ativa', 'interditada', 'inativa']),
    }),
  ),
  unidades: z.array(opcao),
  centrosCusto: z.array(opcaoDeSala),
  setores: z.array(opcaoDeSala),
});
export type CadastroSalas = z.infer<typeof esquemaCadastro>;
export type SalaCadastro = CadastroSalas['salas'][number];

export interface EntradaSala {
  readonly id?: number;
  readonly versao?: number;
  readonly codigo: string;
  readonly nome: string;
  readonly nomeCurto: string | null;
  readonly unidade: number;
  readonly centroCusto: number | null;
  readonly setor: number | null;
  readonly preparoMinutos: number;
  readonly situacao: SalaCadastro['situacao'];
}

export const lerCadastroSalas = (): Promise<CadastroSalas> => ler(P, esquemaCadastro);
export const gravarSala = (e: EntradaSala, chave: string) =>
  enviar(P, e, z.object({ sala: z.number(), repetida: z.boolean() }), chave);
