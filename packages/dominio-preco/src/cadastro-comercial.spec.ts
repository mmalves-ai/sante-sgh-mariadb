import { describe, expect, it } from 'vitest';
import {
  dataComercialValida,
  periodosSeCruzam,
  totalDoPrecoItem,
  validarContratoFonte,
  validarEdicaoTabela,
  validarItemFaturavel,
  validarPrecoItem,
} from './cadastro-comercial.js';

const zero = { honorario: 0, custoOperacional: 0, filme: 0, anestesia: 0, outros: 0 };

describe('cadastros comerciais', () => {
  it('a data precisa existir e o último dia do mês vale', () => {
    expect(dataComercialValida('2028-02-29')).toBe(true);
    expect(dataComercialValida('2027-02-29')).toBe(false);
  });
  it('o período aberto cruza com tudo depois dele; o encerrado na véspera não cruza', () => {
    const a = { inicio: '2026-01-01', fim: '2026-06-30' };
    expect(periodosSeCruzam(a, { inicio: '2026-06-30', fim: null })).toBe(true);
    expect(periodosSeCruzam(a, { inicio: '2026-07-01', fim: null })).toBe(false);
  });
  it('dois contratos em vigor do mesmo plano no mesmo período são recusados; o de outro plano e o rascunho, não', () => {
    const c = { inicio: '2026-03-01', fim: null, planoId: null, situacao: 'vigente' };
    const outro = { ...c, inicio: '2026-01-01' };
    expect(validarContratoFonte(c, [outro])).toHaveProperty('inicio');
    expect(validarContratoFonte({ ...c, planoId: 7 }, [outro])).toEqual({});
    expect(validarContratoFonte({ ...c, situacao: 'rascunho' }, [outro])).toEqual({});
    expect(validarContratoFonte({ ...c, fim: '2026-02-01' }, [])).toHaveProperty('fim');
  });
  it('edição com nome repetido ou período cruzado é recusada', () => {
    const e = { edicao: '2026', inicio: '2026-01-01', fim: null };
    expect(validarEdicaoTabela({ ...e, edicao: ' 2026 ' }, [e])).toHaveProperty('edicao');
    expect(validarEdicaoTabela({ ...e, edicao: '2027', inicio: '2027-01-01' }, [e])).toHaveProperty('inicio');
    expect(
      validarEdicaoTabela({ ...e, edicao: '2027', inicio: '2027-01-01' }, [{ ...e, fim: '2026-12-31' }]),
    ).toEqual({});
  });
  it('item: idade invertida e inativação sem motivo são recusadas', () => {
    const i = { idadeMinima: 18, idadeMaxima: 10, situacao: 'inativo', motivoInativacao: ' ' };
    expect(Object.keys(validarItemFaturavel(i)).sort()).toEqual(['idadeMaxima', 'motivoInativacao']);
  });
  it('preço: soma em centavos; zero, negativo e milésimo são recusados', () => {
    expect(totalDoPrecoItem({ ...zero, honorario: 0.1, filme: 0.2 })).toBe(0.3);
    expect(validarPrecoItem({ inicio: '2026-01-31', valores: { ...zero, honorario: 1234.56 } })).toEqual({});
    expect(validarPrecoItem({ inicio: '2026-01-31', valores: zero })).toHaveProperty('honorario');
    expect(validarPrecoItem({ inicio: '2026-01-31', valores: { ...zero, filme: -1 } })).toHaveProperty(
      'filme',
    );
    expect(validarPrecoItem({ inicio: '2026-01-31', valores: { ...zero, filme: 1.005 } })).toHaveProperty(
      'filme',
    );
  });
});
