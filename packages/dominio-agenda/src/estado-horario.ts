// Estado do horário e da marcação (ficha do M17, regras 1, 2, 3 e 8; Anexo A §A.3; ref 01 §2.1 e §9.1).
//   - Vocabulário neutro: a situação da marcação pelo significado (`SituacaoMarcacao`), o bloqueio e o encaixe em
//     booleano. Nenhum sinal de texto de sistema anterior entra aqui (C/A/S/F/T, S/N): quem lê o banco já entrega
//     o significado.
//   - Vaga = paciente vazio (nunca o bloqueio): bloqueado é bloqueado e o horário com paciente continua ocupado.
//   - Confirmada não é cancelada: a cancelada sai da grade e vai para o histórico de cancelamentos.
//   - Encaixe nunca vira vaga pública.
//   - Comparecimento é a situação "realizada"; vigência = ativa e com horário que ainda não começou.
import { horarioJaPassou, type Horario, type Relogio } from './tempo.js';

/** Situação da marcação pelo significado (a mesma da porta da agenda). */
export type SituacaoMarcacao =
  | 'marcada'
  | 'confirmada'
  | 'chegou'
  | 'em_atendimento'
  | 'realizada'
  | 'falta'
  | 'transferida'
  | 'nao_informada';

export interface SituacaoAgenda {
  readonly codigo: SituacaoMarcacao;
  readonly rotulo: string;
  /** A agenda grava esta situação (as demais vêm da recepção, do atendimento ou da migração). */
  readonly gravadaPelaAgenda: boolean;
}

/** Legenda das situações da marcação ('nao_informada': migrada sem situação na origem). */
export const SITUACOES_AGENDA: readonly SituacaoAgenda[] = [
  { codigo: 'marcada', rotulo: 'Marcado', gravadaPelaAgenda: true },
  { codigo: 'confirmada', rotulo: 'Confirmado', gravadaPelaAgenda: true },
  { codigo: 'falta', rotulo: 'Faltou', gravadaPelaAgenda: true },
  { codigo: 'transferida', rotulo: 'Transferido (remarcado)', gravadaPelaAgenda: true },
  { codigo: 'chegou', rotulo: 'Aguardando (chegou)', gravadaPelaAgenda: false },
  { codigo: 'em_atendimento', rotulo: 'Em atendimento', gravadaPelaAgenda: false },
  { codigo: 'realizada', rotulo: 'Realizado', gravadaPelaAgenda: false },
  { codigo: 'nao_informada', rotulo: 'Não informado', gravadaPelaAgenda: false },
];

export function situacao(codigo: SituacaoMarcacao | null | undefined): SituacaoAgenda | null {
  return SITUACOES_AGENDA.find((s) => s.codigo === (codigo ?? 'marcada')) ?? null;
}

/** Rótulo da situação; sem situação é "Marcado". */
export function rotuloSituacao(codigo: SituacaoMarcacao | null | undefined): string {
  return situacao(codigo)?.rotulo ?? 'Outra situação';
}

/** Linha da grade de horários como as leituras a devolvem (vocabulário neutro). */
export interface LinhaGrade extends Horario {
  /** Nome de quem ocupa ('' = horário sem paciente). */
  readonly paciente: string;
  readonly bloqueado: boolean;
  /** Situação da marcação que ocupa o horário (null: sem marcação). */
  readonly situacao: SituacaoMarcacao | null;
  readonly encaixe: boolean;
}

export type EstadoHorario = 'vago' | 'bloqueado' | 'ocupado' | 'encaixe' | 'passado' | 'situacao-especial';

const vazio = (s: string | null | undefined) => (s ?? '').trim() === '';

/** Regra 2: vaga = paciente vazio, horário normal, não bloqueado e sem situação. */
export function ehVaga(h: LinhaGrade): boolean {
  return vazio(h.paciente) && !h.bloqueado && h.situacao === null && !h.encaixe;
}

/** Estado para a tela (cor e ação): o relógio do banco decide o "passado". */
export function estadoDoHorario(h: LinhaGrade, relogio: Relogio | null): EstadoHorario {
  const passou = relogio ? horarioJaPassou(h, relogio) : false;
  if (!vazio(h.paciente)) return h.encaixe ? 'encaixe' : 'ocupado';
  if (h.bloqueado) return 'bloqueado';
  if (h.situacao !== null) return 'situacao-especial';
  if (h.encaixe) return 'situacao-especial';
  return passou ? 'passado' : 'vago';
}

/** Vaga oferecida para marcar: vaga e ainda não começou pelo relógio do banco. */
export function vagaOferecida(h: LinhaGrade, relogio: Relogio): boolean {
  return ehVaga(h) && !horarioJaPassou(h, relogio);
}

/** Pode bloquear: horário sem paciente, ainda não bloqueado. Desbloquear: bloqueado e sem paciente. */
export function podeBloquear(h: Pick<LinhaGrade, 'paciente' | 'bloqueado'>): boolean {
  return vazio(h.paciente) && !h.bloqueado;
}
export function podeDesbloquear(h: Pick<LinhaGrade, 'paciente' | 'bloqueado'>): boolean {
  return vazio(h.paciente) && h.bloqueado;
}

/** Marcação com o estado da grade ao lado. */
export interface SinaisMarcacao {
  readonly situacao: SituacaoMarcacao;
  /** Senha de atendimento ligada (check-in feito). */
  readonly temSenha: boolean;
}

/** 'nao_informada': marcação migrada sem situação na origem, encerrada: nenhuma ação. */
export type EstadoMarcacao =
  'marcada' | 'confirmada' | 'chegou' | 'atendida' | 'faltou' | 'transferida' | 'nao_informada' | 'outra';

export function estadoDaMarcacao(m: SinaisMarcacao): EstadoMarcacao {
  switch (m.situacao) {
    case 'realizada':
      return 'atendida';
    case 'falta':
      return 'faltou';
    case 'transferida':
      return 'transferida';
    case 'nao_informada':
      return 'nao_informada';
    case 'chegou':
    case 'em_atendimento':
      return 'chegou';
    case 'confirmada':
      return m.temSenha ? 'chegou' : 'confirmada';
    case 'marcada':
      return m.temSenha ? 'chegou' : 'marcada';
    default:
      return 'outra';
  }
}

/** O que a pessoa pode fazer com a marcação (as recusas do banco e do executor continuam valendo). */
export interface AcoesMarcacao {
  readonly cancelar: boolean;
  readonly remarcar: boolean;
  readonly confirmar: boolean;
  readonly registrarFalta: boolean;
}

/**
 * Ações pelo estado: cancelar e remarcar só até o check-in (senha ligada ou atendido recusam); confirmar só
 * marcada; falta só de horário que já passou e sem chegada.
 */
export function acoesDaMarcacao(m: SinaisMarcacao, h: Horario, relogio: Relogio): AcoesMarcacao {
  const e = estadoDaMarcacao(m);
  const aberta = e === 'marcada' || e === 'confirmada';
  const passou = horarioJaPassou(h, relogio);
  return {
    cancelar: aberta || e === 'faltou',
    remarcar: aberta || e === 'faltou',
    confirmar: e === 'marcada' && !passou,
    registrarFalta: aberta && passou,
  };
}

/** Regra 1: vigente = ativa e ao menos um horário que ainda não começou (o período de cadastro da agenda não é vigência). */
export function agendaVigente(ativa: boolean, horariosFuturos: number): boolean {
  return ativa && horariosFuturos > 0;
}
