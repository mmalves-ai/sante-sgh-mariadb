// Carimbo de versão da conta (controle otimista): o texto que a tela devolve e o número que a porta compara. Sem banco.
// (C2-035: veio do regras-conta.spec.ts da API, apagado; as regras da conta são testadas no domínio.)
import { describe, expect, it } from 'vitest';
import { versaoNumero, versaoTexto } from './esquemas.js';

describe('versão da conta', () => {
  it('o texto da versão volta ao número; texto de data não é versão', () => {
    expect(versaoNumero(versaoTexto(7))).toBe(7);
    expect(versaoTexto(7)).toHaveLength(10);
    expect(versaoNumero('2026-01-01T00:00:00Z')).toBeNull();
  });
});
