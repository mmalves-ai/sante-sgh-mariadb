// Contratos da tela "Cadastros > Pacientes > Pendências da migração": as pendências que a carga apontou e que só o
// hospital corrige no cadastro (CNS inválido primeiro; CPF inválido na mesma lista; a lista de regras é aberta).
// A pendência sai da lista quando o cadastro do paciente deixa de ter o problema (conferência na leitura, pelo próprio
// cadastro). LGPD: a resposta não traz o documento; a correção é feita na ficha, que aplica cadastro.paciente.verDocumento.
import { z } from 'zod';

/** Regras de cadastro acionáveis pelo hospital, na ordem da tela. */
export const REGRAS_PENDENCIA_CADASTRO = ['cns_invalido', 'cpf_invalido'] as const;
export type RegraPendenciaCadastro = (typeof REGRAS_PENDENCIA_CADASTRO)[number];

export const TETO_PAGINA_PENDENCIA_CADASTRO = 100;

export const esquemaConsultaPendenciasCadastro = z.object({
  regra: z.enum(REGRAS_PENDENCIA_CADASTRO).default('cns_invalido'),
  pagina: z.coerce.number().int().min(1).max(100_000).default(1),
  tamanho: z.coerce.number().int().min(1).max(TETO_PAGINA_PENDENCIA_CADASTRO).default(50),
});
export type ConsultaPendenciasCadastro = z.infer<typeof esquemaConsultaPendenciasCadastro>;

export const esquemaPendenciaCadastro = z.object({
  /** Id da pendência (pendencia_cadastro_migracao.id), para marcar "não se aplica". */
  id: z.number().int().positive(),
  regra: z.enum(REGRAS_PENDENCIA_CADASTRO),
  gravidade: z.enum(['critica', 'alta', 'media', 'baixa']),
  pacienteId: z.number().int().positive(),
  prontuario: z.string().nullable(),
  nome: z.string(),
  /** Quando a carga apontou a pendência pela última vez (ISO). */
  apontadaEm: z.string().nullable(),
});
export type PendenciaCadastro = z.infer<typeof esquemaPendenciaCadastro>;

export const esquemaPaginaPendenciasCadastro = z.object({
  regra: z.enum(REGRAS_PENDENCIA_CADASTRO),
  pagina: z.number().int().min(1),
  tamanho: z.number().int().min(1),
  total: z.number().int().min(0),
  /** Contagem das ainda abertas por regra (o filtro mostra quantas faltam em cada uma). */
  porRegra: z.record(z.enum(REGRAS_PENDENCIA_CADASTRO), z.number().int().min(0)),
  itens: z.array(esquemaPendenciaCadastro),
});
export type PaginaPendenciasCadastro = z.infer<typeof esquemaPaginaPendenciasCadastro>;

/** Situações da pendência no banco do cliente (decisão 77). */
export const SITUACOES_PENDENCIA_CADASTRO = ['aberta', 'resolvida', 'nao_se_aplica'] as const;
export type SituacaoPendenciaCadastro = (typeof SITUACOES_PENDENCIA_CADASTRO)[number];

/** POST /api/cadastros/pendencias-migracao/:id/nao-se-aplica: o motivo é obrigatório (ex.: paciente sem CNS). */
export const esquemaNaoSeAplicaPendencia = z
  .object({ motivo: z.string().trim().min(3).max(500) })
  .strict();
export type NaoSeAplicaPendencia = z.infer<typeof esquemaNaoSeAplicaPendencia>;

export const esquemaRespostaNaoSeAplicaPendencia = z.object({
  id: z.number().int().positive(),
  situacao: z.literal('nao_se_aplica'),
});
export type RespostaNaoSeAplicaPendencia = z.infer<typeof esquemaRespostaNaoSeAplicaPendencia>;
