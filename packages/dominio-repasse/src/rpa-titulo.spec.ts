// C3-006: o destino do RPA emitido (natureza do rendimento e título a pagar do líquido), com as parcelas no teste.
import { describe, expect, it } from 'vitest';
import { lerNaturezaRendimento, tituloDoRpa } from './rpa.js';

const destino = {
  naturezaRendimento: '12345',
  documento: 'RPA',
  naturezaFinanceira: 'HONOR',
  tipoCredor: 'AUTONOMO',
};
const rpa = {
  brutoCentavos: 100000,
  retencoesCentavos: 11000 + 2500 + 5000,
  liquidoCentavos: 100000 - 11000 - 2500 - 5000,
  emissao: '2026-11-30',
  vencimento: '2026-12-05',
};

describe('lerNaturezaRendimento', () => {
  it('vazio fica nulo (sem dado presumido)', () => {
    expect(lerNaturezaRendimento('  ')).toEqual({ ok: true, valor: null });
  });
  it('aceita 5 dígitos e recusa o resto', () => {
    expect(lerNaturezaRendimento('12345')).toEqual({ ok: true, valor: '12345' });
    expect(lerNaturezaRendimento('1234').ok).toBe(false);
    expect(lerNaturezaRendimento('abcde').ok).toBe(false);
  });
});

describe('tituloDoRpa', () => {
  it('título do líquido: 1.000,00 − (110,00 + 25,00 + 50,00) = 815,00', () => {
    expect(tituloDoRpa(rpa, destino)).toEqual({
      criar: true,
      brutoCentavos: 100000,
      retencoesCentavos: 18500,
      liquidoCentavos: 81500,
      vencimento: '2026-12-05',
    });
  });
  it('sem documento ou natureza financeira: sem título, com aviso', () => {
    const r = tituloDoRpa(rpa, { ...destino, documento: null });
    expect(r.criar).toBe(false);
    expect('aviso' in r && r.aviso).toMatch(/parâmetros/);
    expect(tituloDoRpa(rpa, { ...destino, naturezaFinanceira: null }).criar).toBe(false);
    // O tipo de credor não é presumido (o primeiro de médico cadastrado): sem o parâmetro, sem título e com aviso.
    const semCredor = tituloDoRpa(rpa, { ...destino, tipoCredor: null });
    expect(semCredor.criar).toBe(false);
    expect(semCredor).toMatchObject({ aviso: expect.stringMatching(/tipo de credor/) });
  });
  it('recusa a conta que não fecha, o bruto zero e o vencimento antes da emissão', () => {
    const conta = tituloDoRpa({ ...rpa, liquidoCentavos: 81501 }, destino);
    expect('recusa' in conta && conta.recusa).toBe('retencoes-divergentes');
    const zero = tituloDoRpa({ ...rpa, brutoCentavos: 0, retencoesCentavos: 0, liquidoCentavos: 0 }, destino);
    expect('recusa' in zero && zero.recusa).toBe('rpa-sem-valor');
    const venc = tituloDoRpa({ ...rpa, vencimento: '2026-11-29' }, destino);
    expect('recusa' in venc && venc.recusa).toBe('vencimento-anterior');
  });
});
