// O ato médico da internação (alta médica, NIR): a mesma regra do desfecho do atendimento, com o conselho ativo exigido.
// O CBO da inscrição é opcional no cadastro (a carga pode trazê-lo vazio): sem ele, vale a inscrição ativa no CRM.
import { ehMedico } from '@sgh/dominio-atendimento';
import type { ProfissionalDaSessao } from '../atendimento/porta.js';

export const medicoComConselhoAtivo = (
  p: ProfissionalDaSessao | null | undefined,
): p is ProfissionalDaSessao =>
  !!p?.conselhoAtivo &&
  ehMedico({
    codigoCbo: p.codigoCbo,
    siglaConselho: p.siglaConselho ?? null,
    inscricaoAtiva: p.conselhoAtivo,
  });
