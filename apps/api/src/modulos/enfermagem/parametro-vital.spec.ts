import { SINAIS_VITAIS } from '@sgh/contratos';
import { describe, expect, it, vi } from 'vitest';
import { grauDoVinculo, vinculoDoGrau } from '../operadora/vocabulario-banco.js';
import { PARAMETRO_DO_SINAL } from '../recepcao/classificacao-operacoes.js';
import {
  codigoDoParametro,
  codigosDoMesmoSinal,
  idsDoSinal,
  juntarDoMesmoSinal,
  lerParametroVital,
  sinalDoParametro,
} from './parametro-vital.js';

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

describe('o mesmo sinal num lugar só', () => {
  it('a enfermagem e a classificação de risco gravam cada sinal comum no mesmo parâmetro', () => {
    const { saturacao, glasgow, ...comuns } = PARAMETRO_DO_SINAL;
    expect(glasgow).toBe('escala_glasgow'); // a enfermagem não afere Glasgow: é escala
    for (const [sinal, codigo] of Object.entries({ ...comuns, spo2: saturacao }))
      expect([sinal, codigoDoParametro(sinal)]).toEqual([sinal, codigo]);
  });

  it('o código da tela e o de fábrica são o mesmo sinal, por qualquer um dos dois', () => {
    expect(codigosDoMesmoSinal('glicemia')).toEqual(['glicemia_capilar', 'glicemia']);
    expect(codigosDoMesmoSinal('glicemia_capilar')).toEqual(['glicemia_capilar', 'glicemia']);
    expect(codigosDoMesmoSinal('peso')).toEqual(['peso']);
    expect(codigosDoMesmoSinal('pvc')).toEqual(['pvc']);
  });

  it('os ids do sinal vêm dos dois códigos, o que grava primeiro', async () => {
    const consultar = vi.fn(async () => [{ id: 3 }, { id: 40 }]);
    expect(await idsDoSinal({ consultar } as never, 'fc')).toEqual([3, 40]);
    expect(consultar).toHaveBeenCalledWith(expect.stringContaining('ativo DESC'), [
      'frequencia_cardiaca',
      'fc',
      'frequencia_cardiaca',
    ]);
  });

  it('a faixa de alerta e as exigências do parâmetro do hospital continuam valendo', () => {
    const deFabrica = { id: 3, alerta_minimo: null, alerta_maximo: '130', exige_local_afericao: 0 };
    const doHospital = { id: 40, alerta_minimo: '50', alerta_maximo: '110', exige_local_afericao: 1 };
    expect(juntarDoMesmoSinal(deFabrica, [doHospital])).toEqual({
      id: 3,
      alerta_minimo: '50',
      alerta_maximo: '130',
      exige_local_afericao: 1,
    });
  });
});

describe('vínculo com o titular e grau de parentesco', () => {
  it('grava o nome nativo, lê o nome nativo e ainda lê o grau numerado', () => {
    for (const v of [2, 3, 4, 5, 6, 7, 8]) expect(vinculoDoGrau(grauDoVinculo(v))).toBe(v);
    expect(vinculoDoGrau('5')).toBe(5);
    expect(vinculoDoGrau('neto')).toBe(8);
  });
});
