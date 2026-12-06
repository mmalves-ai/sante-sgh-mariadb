// Junta as fatias do registro dos resolvedores do acesso restrito (C2-011) e recusa o registro inconsistente ao
// carregar. Os 4 recursos de base (atendimento, internação, agendamento e ato cirúrgico) ficam na porta própria.
import { fatia as cirurgia } from './cirurgia.js';
import { fatia as enfermagem } from './enfermagem.js';
import { fatia as internacao } from './internacao.js';
import { fatia as pepNutricaoFarmacia } from './pep-nutricao-farmacia.js';
import { fatia as sadtA } from './sadt-a.js';
import { fatia as sadtB } from './sadt-b.js';
import { fatia as servicoSocial } from './servico-social.js';
import {
  type FatiaResolvedores,
  type ResolvedorDeRota,
  type RotaSemPaciente,
  validarRegistro,
} from './tipos.js';

export type { FatiaResolvedores, ResolvedorDeRota, RotaSemPaciente } from './tipos.js';
export { sqlDeResolvedorValido, validarRegistro } from './tipos.js';

/** Recursos resolvidos pela porta própria (SQL fixo nela). */
export const RECURSOS_BASE = ['atendimento', 'internacao', 'agendamento-cirurgico', 'ato-cirurgico'] as const;

export const FATIAS_RESOLVEDORES: Readonly<Record<string, FatiaResolvedores>> = {
  'sadt-a': sadtA,
  'sadt-b': sadtB,
  enfermagem,
  cirurgia,
  internacao,
  'pep-nutricao-farmacia': pepNutricaoFarmacia,
  'servico-social': servicoSocial,
};

const erros = validarRegistro(FATIAS_RESOLVEDORES, { recursos: RECURSOS_BASE, rotas: [] });
if (erros.length)
  throw new Error(`Registro dos resolvedores do acesso restrito inconsistente: ${erros.join('; ')}`);

const fatias = Object.values(FATIAS_RESOLVEDORES);
/** Tipo do recurso → SELECT do paciente (só os do registro; os de base ficam na porta). */
export const SQL_DOS_RECURSOS: ReadonlyMap<string, string> = new Map(
  fatias.flatMap((f) => Object.entries(f.recursos)),
);
export const ROTAS_DO_REGISTRO: readonly ResolvedorDeRota[] = fatias.flatMap((f) => f.rotas);
export const SEM_PACIENTE_DE_ROTA: readonly RotaSemPaciente[] = fatias.flatMap((f) => f.semPaciente);

/** O tipo é um recurso conhecido (de base ou do registro)? */
export const recursoConhecido = (tipo: string): boolean =>
  (RECURSOS_BASE as readonly string[]).includes(tipo) || SQL_DOS_RECURSOS.has(tipo);
