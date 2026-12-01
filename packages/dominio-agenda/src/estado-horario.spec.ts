// Regras 2, 3 e 8: vaga é paciente vazio (não o bloqueio); a legenda da situação (confirmada não é cancelada);
// estados da marcação e as ações permitidas. Vocabulário neutro: nenhum sinal de texto.
import { describe, expect, it } from 'vitest';
import {
  acoesDaMarcacao,
  ehVaga,
  estadoDaMarcacao,
  estadoDoHorario,
  type LinhaGrade,
  type SinaisMarcacao,
  podeBloquear,
  podeDesbloquear,
  rotuloSituacao,
  situacao,
  SITUACOES_AGENDA,
  vagaOferecida,
} from './estado-horario.js';

const relogio = { hoje: '2026-10-21', hhmm: '10:00' };
const h = (x: Partial<LinhaGrade> = {}): LinhaGrade => ({
  data: '2026-10-22',
  hora: '0800',
  paciente: '',
  bloqueado: false,
  situacao: null,
  encaixe: false,
  ...x,
});

describe('estado do horário', () => {
  it('vaga = paciente vazio, normal, livre e sem situação', () => {
    expect(ehVaga(h())).toBe(true);
    expect(ehVaga(h({ paciente: 'FULANO' }))).toBe(false);
    expect(ehVaga(h({ bloqueado: true }))).toBe(false);
    expect(ehVaga(h({ situacao: 'confirmada' }))).toBe(false);
    expect(ehVaga(h({ encaixe: true }))).toBe(false);
  });
  it('horário com paciente é ocupado, mesmo não bloqueado', () => {
    expect(estadoDoHorario(h({ paciente: 'X' }), relogio)).toBe('ocupado');
    expect(estadoDoHorario(h({ paciente: 'X', encaixe: true }), relogio)).toBe('encaixe');
  });
  it('bloqueado, situação especial, encaixe livre e passado', () => {
    expect(estadoDoHorario(h({ bloqueado: true }), relogio)).toBe('bloqueado');
    expect(estadoDoHorario(h({ situacao: 'transferida' }), relogio)).toBe('situacao-especial');
    expect(estadoDoHorario(h({ encaixe: true }), relogio)).toBe('situacao-especial');
    expect(estadoDoHorario(h({ data: '2026-10-20' }), relogio)).toBe('passado');
    expect(estadoDoHorario(h(), null)).toBe('vago');
    expect(estadoDoHorario(h(), relogio)).toBe('vago');
  });
  it('vaga oferecida só se não começou', () => {
    expect(vagaOferecida(h(), relogio)).toBe(true);
    expect(vagaOferecida(h({ data: '2026-10-21', hora: '1000' }), relogio)).toBe(false);
  });
  it('bloquear só sem paciente; desbloquear só bloqueado e sem paciente', () => {
    expect(podeBloquear(h())).toBe(true);
    expect(podeBloquear(h({ paciente: 'X' }))).toBe(false);
    expect(podeBloquear(h({ bloqueado: true }))).toBe(false);
    expect(podeDesbloquear(h({ bloqueado: true }))).toBe(true);
    expect(podeDesbloquear(h())).toBe(false);
  });
});

describe('legenda da situação', () => {
  it('confirmada é Confirmado; transferida é Transferido; sem situação é Marcado', () => {
    expect(rotuloSituacao('confirmada')).toBe('Confirmado');
    expect(rotuloSituacao('transferida')).toMatch(/Transferido/);
    expect(rotuloSituacao('em_atendimento')).toBe('Em atendimento');
    expect(rotuloSituacao(null)).toBe('Marcado');
    expect(rotuloSituacao(undefined)).toBe('Marcado');
  });
  it('tabela completa: 8 situações, e a agenda grava só marcada, confirmada, falta e transferida', () => {
    expect(SITUACOES_AGENDA).toHaveLength(8);
    expect(SITUACOES_AGENDA.filter((s) => s.gravadaPelaAgenda).map((s) => s.codigo)).toEqual([
      'marcada',
      'confirmada',
      'falta',
      'transferida',
    ]);
    expect(situacao('nao_informada')?.rotulo).toBe('Não informado');
    expect(situacao(null)?.codigo).toBe('marcada');
  });
  it('nenhum sinal de texto de sistema anterior na legenda', () => {
    for (const s of SITUACOES_AGENDA) expect(s.codigo.length).toBeGreaterThan(2);
  });
});

describe('estado da marcação e ações', () => {
  const m = (x: Partial<SinaisMarcacao> = {}): SinaisMarcacao => ({
    situacao: 'marcada',
    temSenha: false,
    ...x,
  });
  it('estados', () => {
    expect(estadoDaMarcacao(m())).toBe('marcada');
    expect(estadoDaMarcacao(m({ situacao: 'confirmada' }))).toBe('confirmada');
    expect(estadoDaMarcacao(m({ situacao: 'chegou' }))).toBe('chegou');
    expect(estadoDaMarcacao(m({ situacao: 'em_atendimento' }))).toBe('chegou');
    expect(estadoDaMarcacao(m({ temSenha: true }))).toBe('chegou');
    expect(estadoDaMarcacao(m({ situacao: 'confirmada', temSenha: true }))).toBe('chegou');
    expect(estadoDaMarcacao(m({ situacao: 'realizada' }))).toBe('atendida');
    expect(estadoDaMarcacao(m({ situacao: 'realizada', temSenha: true }))).toBe('atendida');
    expect(estadoDaMarcacao(m({ situacao: 'falta' }))).toBe('faltou');
    expect(estadoDaMarcacao(m({ situacao: 'transferida' }))).toBe('transferida');
  });
  it('marcação migrada sem situação na origem: estado próprio, encerrada, sem nenhuma ação', () => {
    expect(estadoDaMarcacao(m({ situacao: 'nao_informada' }))).toBe('nao_informada');
    for (const h of [
      { data: '2026-10-22', hora: '0800' },
      { data: '2026-10-20', hora: '0800' },
    ])
      expect(acoesDaMarcacao(m({ situacao: 'nao_informada' }), h, relogio)).toEqual({
        cancelar: false,
        remarcar: false,
        confirmar: false,
        registrarFalta: false,
      });
  });
  it('ações: cancelar e remarcar até o check-in; confirmar só futura; falta só passada', () => {
    const futuro = { data: '2026-10-22', hora: '0800' };
    const passado = { data: '2026-10-20', hora: '0800' };
    expect(acoesDaMarcacao(m(), futuro, relogio)).toEqual({
      cancelar: true,
      remarcar: true,
      confirmar: true,
      registrarFalta: false,
    });
    expect(acoesDaMarcacao(m(), passado, relogio)).toEqual({
      cancelar: true,
      remarcar: true,
      confirmar: false,
      registrarFalta: true,
    });
    expect(acoesDaMarcacao(m({ temSenha: true }), futuro, relogio).cancelar).toBe(false);
    expect(acoesDaMarcacao(m({ situacao: 'falta' }), passado, relogio)).toEqual({
      cancelar: true,
      remarcar: true,
      confirmar: false,
      registrarFalta: false,
    });
    expect(acoesDaMarcacao(m({ situacao: 'confirmada' }), futuro, relogio).confirmar).toBe(false);
  });
});
