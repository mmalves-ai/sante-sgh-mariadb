// S8-EC: a redução/acréscimo relativo do item da conta (percentual_reducao_acrescimo) é lida pela API: contrato do
// item, passo informativo do explicador da porta própria (já está no unitário: não muda o cálculo).
import { esquemaItemConta } from '@sgh/contratos';
import { describe, expect, it } from 'vitest';
import { passoReducaoAcrescimo } from './porta-propria.js';

const base = {
  id: 1,
  versao: '1',
  tipo: 1,
  grupo: '',
  data: '',
  hora: '',
  codigo: 1,
  nome: '',
  quantidade: 1,
  unitario: 50,
  valor: 50,
  ch: 0,
  cop: 0,
  filme: 0,
  perc: 100,
  veio: 'manual',
  origemRotulo: '',
  origemAConfirmar: false,
  documentoOrigem: null,
  noPacote: false,
  pacoteRotulo: '',
  conferidoPor: '',
  usuario: '',
  sigtap: null,
};

describe('S8-EC: redução/acréscimo relativo do item da conta', () => {
  it('o contrato do item leva a coluna (nula sem ajuste)', () => {
    expect(esquemaItemConta.parse({ ...base, reducaoAcrescimo: -50 }).reducaoAcrescimo).toBe(-50);
    expect(esquemaItemConta.parse({ ...base, reducaoAcrescimo: null }).reducaoAcrescimo).toBeNull();
    expect(esquemaItemConta.safeParse(base).success).toBe(false);
  });
  it('o explicador mostra o ajuste já aplicado, sem passo quando não há', () => {
    expect(passoReducaoAcrescimo('-50.0000')).toEqual([
      {
        ordem: 6,
        etapa: 'reducao-acrescimo',
        texto: 'Redução de 50% já aplicado no valor unitário',
        valor: -50,
      },
    ]);
    expect(passoReducaoAcrescimo(30)[0]?.texto).toBe('Acréscimo de 30% já aplicado no valor unitário');
    expect(passoReducaoAcrescimo(null)).toEqual([]);
    expect(passoReducaoAcrescimo('0.0000')).toEqual([]);
  });
});
