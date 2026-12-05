import { describe, expect, it } from 'vitest';
import {
  avaliarLimite,
  consumoDoGrupo,
  grupoDoAcumulo,
  type MembroAcumulo,
  nivelDoAcumulo,
  pertenceAoGrupo,
} from './limite-utilizacao.js';

// Contrato 10: titular 1 com os dependentes 2 e 3; titular 4 com o dependente 5. Contrato 20: titular 6.
const T1: MembroAcumulo = { id: 1, contrato: 10, titular: null };
const D2: MembroAcumulo = { id: 2, contrato: 10, titular: 1 };
const D3: MembroAcumulo = { id: 3, contrato: 10, titular: 1 };
const T4: MembroAcumulo = { id: 4, contrato: 10, titular: null };
const D5: MembroAcumulo = { id: 5, contrato: 10, titular: 4 };
const T6: MembroAcumulo = { id: 6, contrato: 20, titular: null };
const TODOS = [T1, D2, D3, T4, D5, T6];
const membros = (g: ReturnType<typeof grupoDoAcumulo>) =>
  TODOS.filter((m) => pertenceAoGrupo(g, m)).map((m) => m.id);

describe('limite de utilização: nível de acúmulo (beneficiário, família, contrato)', () => {
  it('mapeia a classificação do nível; sem nível é do beneficiário; outra classificação não é apurada', () => {
    expect(nivelDoAcumulo(null)).toBe('beneficiario');
    expect(nivelDoAcumulo({ abrangencia: 'beneficiario' })).toBe('beneficiario');
    expect(nivelDoAcumulo({ abrangencia: 'familia' })).toBe('familia');
    expect(nivelDoAcumulo({ abrangencia: 'contrato' })).toBe('contrato');
    for (const a of ['grupo', 'subgrupo', 'procedimento', '', null])
      expect(nivelDoAcumulo({ abrangencia: a })).toBeNull();
  });

  it('beneficiário: só ele', () => {
    expect(membros(grupoDoAcumulo('beneficiario', D2))).toEqual([2]);
  });

  it('família: o titular e os dependentes do mesmo titular, no mesmo contrato, a partir do titular ou do dependente', () => {
    expect(membros(grupoDoAcumulo('familia', T1))).toEqual([1, 2, 3]);
    expect(membros(grupoDoAcumulo('familia', D3))).toEqual([1, 2, 3]);
    expect(grupoDoAcumulo('familia', D3)).toEqual({
      nivel: 'familia',
      contrato: 10,
      titular: 1,
      beneficiario: null,
    });
    expect(membros(grupoDoAcumulo('familia', D5))).toEqual([4, 5]);
  });

  it('contrato: todos os beneficiários do contrato e nenhum de outro', () => {
    expect(membros(grupoDoAcumulo('contrato', D5))).toEqual([1, 2, 3, 4, 5]);
    expect(membros(grupoDoAcumulo('contrato', T6))).toEqual([6]);
  });

  it('o titular com o mesmo id em outro contrato não entra na família', () => {
    const g = grupoDoAcumulo('familia', T1);
    expect(pertenceAoGrupo(g, { id: 7, contrato: 20, titular: 1 })).toBe(false);
  });

  it('soma o consumo do grupo e avalia o pedido contra a soma (o dependente esgota o limite da família)', () => {
    const consumos = [
      { membro: T1, quantidade: 2, valor: 100.1 },
      { membro: D2, quantidade: 1, valor: 50.2 },
      { membro: T4, quantidade: 5, valor: 999 },
      { membro: T6, quantidade: 7, valor: 1 },
    ];
    const fam = consumoDoGrupo(grupoDoAcumulo('familia', D3), consumos);
    expect(fam).toEqual({ quantidade: 3, valor: 150.3 });
    expect(consumoDoGrupo(grupoDoAcumulo('contrato', D3), consumos)).toEqual({
      quantidade: 8,
      valor: 1149.3,
    });
    expect(consumoDoGrupo(grupoDoAcumulo('beneficiario', D3), consumos)).toEqual({ quantidade: 0, valor: 0 });
    const r = {
      tipo: 'quantidade' as const,
      quantidadeMaxima: 3,
      valorMaximo: null,
      acaoExcedente: 'bloquear' as const,
    };
    expect(avaliarLimite(r, fam, { quantidade: 1, valor: 0 })).toMatchObject({
      situacao: 'excedido',
      permitido: false,
      saldoAntes: 0,
      excedente: 1,
    });
    expect(
      avaliarLimite(r, consumoDoGrupo(grupoDoAcumulo('beneficiario', D3), consumos), {
        quantidade: 1,
        valor: 0,
      }),
    ).toMatchObject({ situacao: 'dentro', permitido: true });
  });
});
