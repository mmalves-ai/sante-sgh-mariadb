// A data que não existe no calendário é recusada na entrada dos cadastros do diagnóstico, e a recusa do catálogo leva
// os campos à parte, sem o nome interno do campo na frase que a pessoa lê.
import { ErroOperacao } from '@sgh/nucleo';
import { describe, expect, it } from 'vitest';
import { esquemaFaixaCatalogo, recusar } from './catalogo-porta-propria.js';
import { dataIsoReal } from './data-iso.js';

describe('data dos cadastros do diagnóstico', () => {
  it('aceita 29/02 de ano bissexto e 31/12; recusa a data que não existe', () => {
    for (const d of ['2028-02-29', '2026-12-31']) expect(dataIsoReal.safeParse(d).success).toBe(true);
    for (const d of ['2027-02-29', '2026-04-31', '2026-13-01', '29/02/2028', ''])
      expect(dataIsoReal.safeParse(d).success).toBe(false);
    expect(esquemaFaixaCatalogo.safeParse({ vigenciaInicio: '2027-02-29' }).success).toBe(false);
  });
});

describe('recusa do catálogo', () => {
  it('a frase não leva o nome interno do campo; o campo vai na lista', () => {
    try {
      recusar([{ campo: 'tipoServico', mensagem: 'Tipo de serviço desconhecido.' }]);
      expect.unreachable();
    } catch (e) {
      expect((e as ErroOperacao).problema).toMatchObject({
        status: 422,
        detail: 'Tipo de serviço desconhecido.',
        campos: ['tipoServico'],
      });
    }
  });
});
