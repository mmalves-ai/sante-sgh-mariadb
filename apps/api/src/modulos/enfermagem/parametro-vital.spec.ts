import { SINAIS_VITAIS } from '@sgh/contratos';
import { describe, expect, it, vi } from 'vitest';
import { grauDoVinculo, vinculoDoGrau } from '../operadora/vocabulario-banco.js';
import { codigoDoParametro, lerParametroVital, sinalDoParametro } from './parametro-vital.js';

describe('sinal da tela e parâmetro do cadastro', () => {
  it('cada sinal vai ao parâmetro de fábrica e volta com o nome da tela', () => {
    const sinais = Object.keys(SINAIS_VITAIS);
    expect(sinais.map((s) => sinalDoParametro(codigoDoParametro(s)))).toEqual(sinais);
    expect(['pas', 'fc', 'o2'].map(codigoDoParametro)).toEqual([
      'pressao_sistolica',
      'frequencia_cardiaca',
      'oxigenio_suplementar',
    ]);
  });

  it('o parâmetro que o hospital criou mantém o código dele', () => {
    expect(codigoDoParametro('pvc')).toBe('pvc');
    expect(sinalDoParametro('pvc')).toBe('pvc');
    expect(codigoDoParametro('constructor')).toBe('constructor');
  });

  it('a busca prefere o de fábrica e aceita o que foi cadastrado com o código da tela', async () => {
    const uma = vi.fn(async () => ({ id: 7 }));
    expect(await lerParametroVital({ uma } as never, 'fc')).toEqual({ id: 7 });
    expect(uma).toHaveBeenCalledWith(expect.stringContaining('ORDER BY codigo = ? DESC'), [
      'frequencia_cardiaca',
      'fc',
      'frequencia_cardiaca',
    ]);
  });
});

describe('vínculo com o titular e grau de parentesco', () => {
  it('grava o nome nativo, lê o nome nativo e ainda lê o grau numerado', () => {
    for (const v of [2, 3, 4, 5, 6, 7, 8]) expect(vinculoDoGrau(grauDoVinculo(v))).toBe(v);
    expect(vinculoDoGrau('5')).toBe(5);
    expect(vinculoDoGrau('neto')).toBe(8);
  });
});
