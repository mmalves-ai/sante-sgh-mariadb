// Cliente do cadastro das regras de cobertura do rol, das alçadas do autorizador e da ligação ao auditor (08-SGO L103,
// P10). Respostas validadas aqui; Problem Details viram ErroApi.
import { z } from 'zod';
import { enviar, ler, novaChave } from '../exames/api-exames.js';

const R = '/api/operadora/regras-rol';
const A = '/api/operadora/alcadas';
const n = z.number();
const nn = n.nullable();
const tn = z.string().nullable();
const gravado = z.object({ id: n, versao: n }).passthrough();
const opcao = z.object({ id: n, rotulo: z.string() });
export type OpcaoRol = z.infer<typeof opcao>;

export const SEXOS_ROL = ['feminino', 'masculino'] as const;
export const TIPOS_AUTORIZADOR = [
  'administrativo',
  'medico',
  'enfermagem',
  'odontologico',
  'atendimento',
] as const;

const campos = {
  procedimento: n,
  exigeAutorizacao: z.boolean(),
  exigeAuditoria: z.boolean(),
  exigePericia: z.boolean(),
  exigeJunta: z.boolean(),
  nivelAutorizacao: nn,
  sexoPermitido: z.enum(SEXOS_ROL).nullable(),
  idadeMinima: nn,
  idadeMaxima: nn,
  quantidadeMaximaSolicitacao: nn,
  quantidadeMaximaDia: nn,
  quantidadeMaximaMes: nn,
  quantidadeMaximaAno: nn,
  intervaloMinimoDias: nn,
  inicio: z.string(),
  fim: tn,
};
export const esquemaRegraRol = z.object({
  id: n,
  versao: n,
  procedimentoRotulo: z.string(),
  ativo: z.boolean(),
  ...campos,
});
export type RegraRol = z.infer<typeof esquemaRegraRol>;
export type NovaRegraRol = z.infer<z.ZodObject<typeof campos>>;

const camposAlcada = {
  usuario: n,
  nivel: n,
  tipoAutorizador: z.enum(TIPOS_AUTORIZADOR),
  superior: nn,
  valorLimite: nn,
  autorizaGuia: z.boolean(),
  autorizaProcedimento: z.boolean(),
  autorizaProrrogacao: z.boolean(),
  negaItem: z.boolean(),
  inicio: z.string(),
  fim: tn,
};
export const esquemaAlcada = z.object({
  id: n,
  versao: n,
  usuarioRotulo: z.string(),
  superiorRotulo: tn,
  ativo: z.boolean(),
  ...camposAlcada,
});
export type Alcada = z.infer<typeof esquemaAlcada>;
export type NovaAlcada = z.infer<z.ZodObject<typeof camposAlcada>>;
export const esquemaAuditorAlcada = z.object({
  id: n,
  versao: n,
  nome: z.string(),
  categoria: z.string(),
  alcada: nn,
  limite: nn,
});
export type AuditorAlcada = z.infer<typeof esquemaAuditorAlcada>;
const esquemaAlcadas = z.object({
  alcadas: z.array(esquemaAlcada),
  auditores: z.array(esquemaAuditorAlcada),
});

const q = (termo: string) => `?termo=${encodeURIComponent(termo)}`;
export const buscarProcedimentosRol = (termo: string) => ler(`${R}/procedimentos${q(termo)}`, z.array(opcao));
export const lerRegrasRol = (op: number) => ler(`${R}/${op}`, z.array(esquemaRegraRol));
export const incluirRegraRol = (op: number, corpo: NovaRegraRol) =>
  enviar(`${R}/${op}`, corpo, gravado, novaChave('regra-rol'));
export const encerrarRegraRol = (id: number, corpo: { versao: number; fim: string }) =>
  enviar(`${R}/regra/${id}/encerrar`, corpo, gravado, novaChave('regra-rol-encerrar'));

export const buscarUsuariosAlcada = (termo: string) => ler(`${A}/usuarios${q(termo)}`, z.array(opcao));
export const lerAlcadas = (op: number) => ler(`${A}/${op}`, esquemaAlcadas);
export const incluirAlcada = (op: number, corpo: NovaAlcada) =>
  enviar(`${A}/${op}`, corpo, gravado, novaChave('alcada'));
export const encerrarAlcada = (id: number, corpo: { versao: number; fim: string }) =>
  enviar(`${A}/alcada/${id}/encerrar`, corpo, gravado, novaChave('alcada-encerrar'));
export const ligarAlcadaAuditor = (
  auditor: number,
  corpo: { versao: number; alcada: number | null; limite: number | null },
) => enviar(`${A}/auditor/${auditor}/ligacao`, corpo, gravado, novaChave('alcada-ligar'));
