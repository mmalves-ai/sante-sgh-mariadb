// Caráter do atendimento informado pelo faturista (decisão 72): o atendimento migrado sem caráter (NULL) não monta a
// guia TISS; a conta mostra o aviso e o faturista escolhe o caráter (código da terminologia TISS) uma vez só.
//   GET  /api/faturamento/contas/:id/carater-atendimento
//   POST /api/faturamento/contas/:id/carater-atendimento { codigo }
import { z } from 'zod';

export const esquemaOpcaoCaraterAtendimento = z.object({ codigo: z.string(), descricao: z.string() });
export type OpcaoCaraterAtendimento = z.infer<typeof esquemaOpcaoCaraterAtendimento>;

export const esquemaCaraterAtendimentoConta = z.object({
  contaId: z.number().int(),
  atendimentoId: z.number().int(),
  /** O caráter gravado no atendimento, ou null (migrado sem caráter). */
  carater: esquemaOpcaoCaraterAtendimento.nullable(),
  /** Os caráteres vigentes da terminologia TISS, para a escolha. */
  opcoes: z.array(esquemaOpcaoCaraterAtendimento),
});
export type CaraterAtendimentoConta = z.infer<typeof esquemaCaraterAtendimentoConta>;

export const esquemaInformarCaraterAtendimento = z
  .object({ codigo: z.string().trim().min(1).max(10) })
  .strict();
export type InformarCaraterAtendimento = z.infer<typeof esquemaInformarCaraterAtendimento>;

export const esquemaRespostaInformarCarater = z.object({
  contaId: z.number().int(),
  atendimentoId: z.number().int(),
  codigo: z.string(),
});
export type RespostaInformarCarater = z.infer<typeof esquemaRespostaInformarCarater>;
