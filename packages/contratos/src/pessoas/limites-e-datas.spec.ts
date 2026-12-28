// O contrato recusa o que o banco recusaria: data que não existe no calendário e texto maior que a coluna.
import { expect, it } from 'vitest';
import { esquemaCienciaPropria, esquemaIncluirCompetencia } from './avaliacao.js';
import { esquemaIncluirFaixaSalarial } from './cargos.js';
import { esquemaRegraPlantao } from './regra-plantao.js';
import { esquemaInstanteEscala } from './escala-entradas.js';
import { esquemaTarifaPlantao } from './treinamento-entradas.js';

const tarifa = (inicio: string) =>
  esquemaTarifaPlantao.safeParse({ tipo: 'diarista', inicio, valorHora: 10 }).success;
const regra = (inicio: string) =>
  esquemaRegraPlantao.safeParse({ descricao: 'R', setor: 1, forma: 'por_hora', valorPadrao: 1, inicio })
    .success;
const faixa = (desde: string) =>
  esquemaIncluirFaixaSalarial.safeParse({ cargo: 1, faixa: 'A', nivel: '1', valor: 1, desde }).success;

it('data inexistente é recusada; 29/02 de ano bissexto e 31/12 passam', () => {
  for (const f of [tarifa, regra, faixa]) {
    expect(f('2026-02-30')).toBe(false);
    expect(f('2028-02-29')).toBe(true);
    expect(f('2026-12-31')).toBe(true);
  }
  expect(esquemaInstanteEscala.safeParse('2026-02-30T07:00').success).toBe(false);
  expect(esquemaInstanteEscala.safeParse('2028-02-29T07:00').success).toBe(true);
});

it('a descrição da competência vai até 1000 e a observação da ciência até 500 caracteres', () => {
  const c = (n: number) =>
    esquemaIncluirCompetencia.safeParse({ nome: 'Ética', descricao: 'ã'.repeat(n) }).success;
  const o = (n: number) =>
    esquemaCienciaPropria.safeParse({ avaliacao: 1, versao: 1, observacao: 'ã'.repeat(n) }).success;
  expect([c(1000), c(1001), o(500), o(501)]).toEqual([true, false, true, false]);
});
