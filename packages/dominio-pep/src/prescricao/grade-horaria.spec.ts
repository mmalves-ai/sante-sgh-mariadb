// Horários das regras de medicação: a regra de unidade ou de bloco sem horários seus usa os da regra de que é cópia.
import { describe, expect, it } from 'vitest';
import { horariosDasRegras, type RegraComHorarios } from './grade-horaria.js';

const regra = (id: number, x: Partial<RegraComHorarios> = {}): RegraComHorarios => ({
  id,
  tipoAtendimento: 'internacao',
  configuracao: '1601|1|0',
  padrao: false,
  doHospital: false,
  ...x,
});
const PADRAO = regra(1, { doHospital: true, padrao: true });
const ROTEIRO = regra(2, { doHospital: true, configuracao: '1300|1|0' });
const URGENCIA = regra(3, { doHospital: true, padrao: true, tipoAtendimento: 'urgencia' });
const PROPRIOS = new Map([
  [1, new Map([[3, ['2200', '0600', '1400']]])],
  [2, new Map([[3, ['1300', '2100', '0500']]])],
  [3, new Map([[3, ['0000', '0800', '1600']]])],
]);
const tres = (r: RegraComHorarios, proprios = PROPRIOS) =>
  horariosDasRegras([PADRAO, ROTEIRO, URGENCIA, r], proprios, new Map()).get(r.id)?.get(3);

describe('horários das regras de medicação', () => {
  it('cópia sem horários: os da regra com a mesma configuração, não os da padrão', () => {
    expect(tres(regra(9, { configuracao: '1300|1|0' }))).toEqual(['1300', '2100', '0500']);
    expect(tres(regra(9))).toEqual(['2200', '0600', '1400']);
  });
  it('sem regra igual, os da padrão do mesmo tipo de atendimento', () => {
    expect(tres(regra(9, { configuracao: '0700|1|0' }))).toEqual(['2200', '0600', '1400']);
    expect(tres(regra(9, { configuracao: '0700|1|0', tipoAtendimento: 'urgencia' }))).toEqual([
      '0000',
      '0800',
      '1600',
    ]);
    expect(tres(regra(9, { tipoAtendimento: 'domiciliar' }))).toBeUndefined();
  });
  it('o horário próprio prevalece no número de doses dele; o resto vem da padrão e dos gerais', () => {
    const r = horariosDasRegras(
      [PADRAO, regra(9)],
      new Map([...PROPRIOS, [9, new Map([[1, ['0800']]])]]),
      new Map([
        [1, ['1000']],
        [2, ['1000', '2200']],
      ]),
    );
    expect(Object.fromEntries(r.get(9)!)).toEqual({
      1: ['0800'],
      2: ['1000', '2200'],
      3: ['2200', '0600', '1400'],
    });
    expect(Object.fromEntries(r.get(1)!)).toEqual({
      1: ['1000'],
      2: ['1000', '2200'],
      3: ['2200', '0600', '1400'],
    });
  });
});
