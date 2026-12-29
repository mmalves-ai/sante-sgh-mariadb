// Contratos de Cadastros › Estrutura (M10, ficha seções 4, 5 e 7; cap-06a §6.1): empresa, hospital (CNES) e
// unidades; blocos, acomodações e leitos num cadastro só, com a conferência contra o registro de conferência que
// o banco mantém (o novo nunca o grava). Credenciais de estabelecimento nunca entram no SELECT.
import { z } from 'zod';
import { idBanco } from '../validacao/id-banco.js';

export const esquemaEstrutura = z.object({
  empresa: z
    .object({ codigo: z.number().int(), nome: z.string(), cnpj: z.string().nullable(), ativa: z.boolean() })
    .nullable(),
  hospital: z
    .object({
      codigo: z.number().int(),
      nome: z.string(),
      cnes: z.number().int().nullable(),
      cnpj: z.string().nullable(),
      municipio: z.string().nullable(),
      uf: z.string().nullable(),
      esfera: z.string().nullable(),
      complexidade: z.string().nullable(),
      fusoHorario: z.string().nullable(),
    })
    .nullable(),
  unidades: z.array(
    z.object({
      codigo: z.number().int(),
      nome: z.string(),
      cnes: z.number().int().nullable(),
      ativa: z.boolean(),
      sentinela: z.boolean(),
    }),
  ),
  destino: z.enum(['banco', 'memoria']),
});
export type Estrutura = z.infer<typeof esquemaEstrutura>;

export const esquemaLeitoTela = z.object({
  id: z.number().int(),
  leito: z.string(),
  ativo: z.boolean(),
  ocupado: z.boolean(),
  ramal: z.number().int().nullable(),
  andar: z.number().int().nullable(),
  versao: z.string(),
});
export type LeitoTela = z.infer<typeof esquemaLeitoTela>;

export const esquemaAcomodacaoTela = z.object({
  acomodacao: z.string(),
  nome: z.string(),
  andar: z.number().int().nullable(),
  leitosPrevistos: z.number().int().nullable(),
  sexo: z.string().nullable(),
  tipo: z.number().int().nullable(),
  /** Que tipo de cobertura pode ocupar (COBERTURAS_ACOMODACAO). */
  cobertura: z.string().nullable(),
  centroCusto: z.number().int().nullable(),
  /** Faixa etária em anos completos; nulo não limita. */
  idadeMinima: z.number().int().nullable(),
  idadeMaxima: z.number().int().nullable(),
  /** Unidade de internação (id e nome) a que a acomodação pertence. */
  unidade: z.number().int(),
  unidadeNome: z.string(),
  ativa: z.boolean(),
  ativos: z.number().int(),
  ocupados: z.number().int(),
  leitos: z.array(esquemaLeitoTela),
  versao: z.string(),
});
export type AcomodacaoTela = z.infer<typeof esquemaAcomodacaoTela>;

export const esquemaLeitos = z.object({
  blocos: z.array(
    z.object({
      bloco: z.string(),
      nome: z.string(),
      andares: z.number().int().nullable(),
      /** Falso: bloco inativado no cadastro (ausente: ativo). */
      ativo: z.boolean().optional(),
      ativos: z.number().int(),
      ocupados: z.number().int(),
      acomodacoes: z.array(esquemaAcomodacaoTela),
    }),
  ),
  orfaos: z.array(
    z.object({ id: z.number().int(), bloco: z.string(), acomodacao: z.string(), leito: z.string() }),
  ),
  totais: z.object({ leitos: z.number().int(), ativos: z.number().int(), ocupados: z.number().int() }),
  /** Domínios dos campos da acomodação (sem as sentinelas). */
  opcoes: z.object({
    tipos: z.array(z.object({ valor: z.number().int(), rotulo: z.string() })),
    centrosCusto: z.array(z.object({ valor: z.number().int(), rotulo: z.string() })),
    /** Unidades de internação ativas, com o código do bloco delas (vazio: sem bloco). */
    unidades: z.array(z.object({ valor: z.number().int(), rotulo: z.string(), bloco: z.string() })),
  }),
  operacoes: z.array(
    z.object({
      operacao: z.string(),
      rotulo: z.string(),
      ligada: z.boolean(),
      motivo: z.string().nullable(),
    }),
  ),
  destino: z.enum(['banco', 'memoria']),
});
export type Leitos = z.infer<typeof esquemaLeitos>;

export const esquemaConferenciaLeitos = z.object({
  divergencias: z.array(z.object({ tipo: z.string(), chave: z.string(), orientacao: z.string() })),
  contagens: z.object({
    leitosCadastro: z.number().int(),
    leitosEspelho: z.number().int(),
    leitosEspelhoExterno: z.number().int(),
    acomodacoesCadastro: z.number().int(),
    acomodacoesEspelho: z.number().int(),
    acomodacoesEspelhoExterno: z.number().int(),
    iguais: z.number().int(),
  }),
  porTipo: z.record(z.string(), z.number().int()),
  /** Retratos do registro de conferência: quantidade, só leitura. */
  retratos: z.number().int(),
  tempoMs: z.number().int(),
});
export type ConferenciaLeitos = z.infer<typeof esquemaConferenciaLeitos>;

// ── Entradas das receitas de acomodação e leito ───────────────────────────────────────────────────

const chave = (max: number, rotulo: string) =>
  z
    .string()
    .min(1, `Informe ${rotulo}.`)
    .max(max, `${rotulo} tem no máximo ${max} caracteres.`)
    .regex(/^[A-Za-z0-9._/-]+$/, `Use só letras sem acento, números e . _ / - em ${rotulo}.`);
/** Código já cadastrado (só localiza o registro: não refaz a regra de quem o criou). */
const codigoExistente = z.string().min(1).max(20);
const nomeAcomodacao = z.string().trim().min(1, 'Informe o nome.').max(100);

export const SEXOS_ACOMODACAO = ['indiferente', 'feminino', 'masculino'] as const;
export const COBERTURAS_ACOMODACAO = ['todas', 'saude_suplementar', 'particular', 'publica'] as const;

/** A acomodação pelo bloco, pela unidade de internação e pelo código. */
const chaveAcomodacao = { bloco: codigoExistente, unidade: idBanco, acomodacao: codigoExistente };
const caracteristicas = {
  andar: z.number().int().min(0).max(200),
  leitos: z.number().int().min(1).max(999),
  sexo: z.enum(SEXOS_ACOMODACAO),
  /** Categoria da acomodação (tabela auxiliar): traz o código do tipo no padrão TISS. */
  tipo: idBanco,
  cobertura: z.enum(COBERTURAS_ACOMODACAO),
};

export const esquemaIncluirAcomodacao = z
  .object({
    ...chaveAcomodacao,
    acomodacao: chave(20, 'o código da acomodação'),
    nome: nomeAcomodacao,
    ...caracteristicas,
    centroCusto: idBanco.nullable().optional(),
    /** Em anos; sem valor, não há limite. */
    idadeMinima: z.number().int().min(0).max(150).nullable().optional(),
    idadeMaxima: z.number().int().min(0).max(150).nullable().optional(),
  })
  .strict()
  .refine((a) => a.idadeMinima == null || a.idadeMaxima == null || a.idadeMinima <= a.idadeMaxima, {
    message: 'A idade máxima é menor que a idade mínima.',
    path: ['idadeMaxima'],
  });
export type IncluirAcomodacaoEntrada = z.infer<typeof esquemaIncluirAcomodacao>;

export const esquemaAlterarAcomodacao = z
  .object({
    ...chaveAcomodacao,
    versao: z.string().min(1).max(2000),
    nome: nomeAcomodacao.optional(),
    leitos: caracteristicas.leitos.optional(),
    andar: caracteristicas.andar.optional(),
    sexo: caracteristicas.sexo.optional(),
    tipo: caracteristicas.tipo.optional(),
    cobertura: caracteristicas.cobertura.optional(),
    /** Nulo tira o centro de custo; sem valor, não muda. */
    centroCusto: idBanco.nullable().optional(),
    /** Nulo tira o limite de idade; sem valor, não muda (a ordem da faixa é conferida com a gravada). */
    idadeMinima: z.number().int().min(0).max(150).nullable().optional(),
    idadeMaxima: z.number().int().min(0).max(150).nullable().optional(),
  })
  .strict();
export type AlterarAcomodacaoEntrada = z.infer<typeof esquemaAlterarAcomodacao>;

export const esquemaSituacaoAcomodacao = z
  .object({ ...chaveAcomodacao, versao: z.string().min(1).max(2000) })
  .strict();
export type SituacaoAcomodacaoEntrada = z.infer<typeof esquemaSituacaoAcomodacao>;

export const esquemaIncluirLeito = z
  .object({
    ...chaveAcomodacao,
    leito: chave(20, 'o código do leito'),
    andar: z.number().int().min(0).max(200),
    ramal: z.number().int().min(0).max(99_999_999).optional(),
  })
  .strict();
export type IncluirLeitoEntrada = z.infer<typeof esquemaIncluirLeito>;

export const esquemaAlterarLeito = z
  .object({
    id: z.number().int().positive(),
    versao: z.string().min(1).max(2000),
    ramal: z.number().int().min(0).max(99_999_999).nullable().optional(),
    /** O andar nunca fica vazio (perfil): sem valor, não muda. */
    andar: z.number().int().min(0).max(200).optional(),
  })
  .strict();
export type AlterarLeitoEntrada = z.infer<typeof esquemaAlterarLeito>;

export const esquemaSituacaoLeito = z
  .object({ id: z.number().int().positive(), versao: z.string().min(1).max(2000) })
  .strict();
export type SituacaoLeitoEntrada = z.infer<typeof esquemaSituacaoLeito>;

export const OPERACOES_LEITOS = {
  'organizacao.incluirAcomodacao': 'Incluir acomodação',
  'organizacao.alterarAcomodacao': 'Alterar acomodação',
  'organizacao.inativarAcomodacao': 'Inativar acomodação',
  'organizacao.reativarAcomodacao': 'Reativar acomodação',
  'organizacao.incluirLeito': 'Incluir leito',
  'organizacao.alterarLeito': 'Alterar leito',
  'organizacao.inativarLeito': 'Inativar leito',
  'organizacao.reativarLeito': 'Reativar leito',
} as const;
export type OperacaoLeito = keyof typeof OPERACOES_LEITOS;
export const NOMES_OPERACOES_LEITOS = Object.keys(OPERACOES_LEITOS) as OperacaoLeito[];
