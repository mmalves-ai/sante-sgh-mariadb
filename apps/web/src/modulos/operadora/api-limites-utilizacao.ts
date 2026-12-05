// Cliente do limite de utilização por período (P10-08, 08-SGO L98, C2-116): o cadastro do limite do produto ou do
// contrato, encerrar pela vigência e o saldo do beneficiário na data. Respostas validadas aqui; Problem Details viram
// ErroApi.
import { z } from 'zod';
import { enviar, ler, novaChave } from '../exames/api-exames.js';

const A = '/api/operadora/limites-utilizacao';
const n = z.number();
const nn = n.nullable();
const tn = z.string().nullable();
const gravado = z.object({ id: n, versao: n }).passthrough();
const opcao = z.object({ id: n, rotulo: z.string() });
export type Opcao = z.infer<typeof opcao>;

export const ABRANGENCIAS = [
  'procedimento',
  'grupo_procedimento',
  'especialidade',
  'especialidade_procedimento',
  'grupo_carencia',
  'volume_total',
] as const;
export type Abrangencia = (typeof ABRANGENCIAS)[number];
export const UNIDADES = ['dia', 'mes', 'ano', 'vigencia_contrato'] as const;
export type Unidade = (typeof UNIDADES)[number];
export const ACOES = ['bloquear', 'alertar', 'auditar'] as const;
export type Acao = (typeof ACOES)[number];

export const esquemaLimite = z
  .object({
    id: n,
    versao: n,
    abrangencia: z.enum(ABRANGENCIAS),
    procedimento: nn,
    grupo: nn,
    especialidade: nn,
    grupoCarencia: nn,
    plano: nn,
    contrato: nn,
    prestador: nn,
    tipo: z.enum(['quantidade', 'valor']),
    quantidadeMaxima: nn,
    valorMaximo: nn,
    periodoQuantidade: n,
    periodoUnidade: z.enum(UNIDADES),
    consideraMesAtendimento: z.boolean(),
    reiniciaAniversarioContrato: z.boolean(),
    consideraPrestador: z.boolean(),
    acaoExcedente: z.enum(ACOES),
    inicio: z.string(),
    fim: tn,
    nivelAcumulo: nn,
    nivelAcumuloDescricao: tn,
    alvoDescricao: tn,
    vigente: z.boolean(),
  })
  .passthrough();
export type Limite = z.infer<typeof esquemaLimite>;
export const esquemaOpcoesLimite = z.object({
  produtos: z.array(opcao),
  contratos: z.array(opcao),
  prestadores: z.array(opcao),
  grupos: z.array(opcao),
  especialidades: z.array(opcao),
  gruposCarencia: z.array(opcao),
});
export type OpcoesLimite = z.infer<typeof esquemaOpcoesLimite>;
export const esquemaSaldo = z.object({
  limite: n,
  descricao: z.string(),
  tipo: z.enum(['quantidade', 'valor']),
  maximo: n,
  janela: z.object({ inicio: z.string(), fim: z.string() }),
  consumido: nn,
  restante: nn,
  acaoExcedente: z.enum(ACOES),
  motivoNaoApurado: z.enum(['nivel-acumulo', 'prestador']).nullable(),
});
export type SaldoLimite = z.infer<typeof esquemaSaldo>;

export interface NovoLimite {
  abrangencia: Abrangencia;
  procedimento: number | null;
  grupo: number | null;
  especialidade: number | null;
  grupoCarencia: number | null;
  produto: number | null;
  contrato: number | null;
  prestador: number | null;
  tipo: 'quantidade' | 'valor';
  quantidadeMaxima: number | null;
  valorMaximo: number | null;
  periodoQuantidade: number;
  periodoUnidade: Unidade;
  consideraMesAtendimento: boolean;
  reiniciaAniversarioContrato: boolean;
  consideraPrestador: boolean;
  acaoExcedente: Acao;
  inicio: string;
  fim: string | null;
}

export const lerOpcoesLimite = (op: number) => ler(`${A}/${op}/opcoes`, esquemaOpcoesLimite);
export const lerLimites = (op: number, alvo: { produto: number | null; contrato: number | null }) => {
  const q = alvo.produto ? `?produto=${alvo.produto}` : alvo.contrato ? `?contrato=${alvo.contrato}` : '';
  return ler(`${A}/${op}${q}`, z.array(esquemaLimite));
};
export const incluirLimite = (op: number, corpo: NovoLimite) =>
  enviar(`${A}/${op}`, corpo, gravado, novaChave('limite-utilizacao'));
export const encerrarLimite = (id: number, corpo: { versao: number; fim: string }) =>
  enviar(`${A}/limite/${id}/encerrar`, corpo, gravado, novaChave('limite-encerrar'));
export const lerSaldoLimites = (beneficiario: number, data: string) =>
  ler(`/api/operadora/limites-utilizacao-saldo/${beneficiario}?data=${data}`, z.array(esquemaSaldo));
