import { describe, expect, it } from 'vitest';
import { errosInformarCarater } from './carater-atendimento.js';

describe('errosInformarCarater (decisão 72)', () => {
  const validos = ['1', '2'];
  it('grava quando o caráter está vazio e o código é da terminologia', () => {
    expect(errosInformarCarater(null, '1', validos)).toEqual([]);
    expect(errosInformarCarater('', ' 2 ', validos)).toEqual([]);
  });
  it('nunca troca um caráter já gravado', () => {
    expect(errosInformarCarater('1', '2', validos)).toEqual(['carater-ja-informado']);
  });
  it('recusa código fora da terminologia', () => {
    expect(errosInformarCarater(null, '9', validos)).toEqual(['carater-invalido']);
    expect(errosInformarCarater('2', '', validos)).toEqual(['carater-ja-informado', 'carater-invalido']);
  });
});
