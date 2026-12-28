import { describe, expect, it } from 'vitest';
import { codigoSugerido, mudancas, nomeDoModulo, soConsulta } from './perfis-acesso-tela.js';

describe('tela dos perfis de acesso', () => {
  it('sugere o código sem acento e com até 30 letras', () => {
    expect(codigoSugerido('Recepção — noite')).toBe('RECEPCAO NOITE');
    expect(codigoSugerido('a'.repeat(50))).toHaveLength(30);
  });
  it('aponta só o que mudou e reconhece a consulta', () => {
    expect(mudancas(new Set(['a', 'b']), new Set(['b', 'c']))).toEqual({ incluir: ['c'], retirar: ['a'] });
    expect(soConsulta('acesso.usuario.ler')).toBe(true);
    expect(soConsulta('acesso.usuario.criar')).toBe(false);
    expect(nomeDoModulo('novidade')).toBe('Novidade');
  });
});
