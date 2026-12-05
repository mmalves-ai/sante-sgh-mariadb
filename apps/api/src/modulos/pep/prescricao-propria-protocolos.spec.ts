// Rodada J (J-2b, decisão 118): a leitura dos protocolos devolve os componentes do item de protocolo (materiais e
// características da dieta), cada um no seu item. Sem banco: o leitor responde às consultas com linhas sintéticas.
import { describe, expect, it } from 'vitest';
import { CadastroProtocolosPrescricaoPropria, LOTE_IN } from './prescricao-propria-protocolos.js';

type Linha = Record<string, unknown>;

function nucleoFalso(consultas: string[]) {
  const leitor = {
    uma: async (sql: string) => (sql.includes('FROM estabelecimento') ? { id: 1 } : { id: 7 }),
    consultar: async (sql: string, params: unknown[]): Promise<Linha[]> => {
      consultas.push(sql);
      if (sql.includes('FROM protocolo_prescricao_item_componente')) {
        expect(params).toEqual([11, 12]);
        return [
          {
            it: 11,
            tipo_componente: 'material',
            sequencia: 1,
            insumo_id: 500,
            item_nao_padronizado_id: null,
            quantidade: '2.0000',
            unidade_prescricao_id: 9,
            formula_calculo_dose_id: null,
            kit_prescricao_id: null,
            item_de_kit: 0,
            observacao_enfermagem: 'trocar a cada 24 h',
            caracteristica_dieta_id: null,
            resposta: null,
          },
          {
            it: 12,
            tipo_componente: 'caracteristica_dieta',
            sequencia: null,
            insumo_id: null,
            item_nao_padronizado_id: null,
            quantidade: null,
            unidade_prescricao_id: null,
            formula_calculo_dose_id: null,
            kit_prescricao_id: null,
            item_de_kit: 0,
            observacao_enfermagem: null,
            caracteristica_dieta_id: 3,
            resposta: '2 g',
          },
        ];
      }
      if (sql.includes('FROM protocolo_prescricao_item i')) {
        return [
          {
            id: 11,
            p: 100,
            sequencia: 1,
            tipo_item: 'procedimento',
            descricao: 'curativo',
            se_necessario: 0,
            pre_selecionado: 1,
          },
          {
            id: 12,
            p: 100,
            sequencia: 2,
            tipo_item: 'dieta',
            descricao: 'dieta branda',
            se_necessario: 0,
            pre_selecionado: 1,
          },
        ];
      }
      return [
        {
          id: 100,
          versao: 1,
          codigo: 'P1',
          nome: 'Protocolo',
          estabelecimento_id: null,
          sexo: 'A',
          ativo: 1,
        },
      ];
    },
  };
  return {
    lerSomente: async (_c: unknown, fn: (l: typeof leitor) => Promise<unknown>) => fn(leitor),
    criarExecutor: () => {
      throw new Error('sem escrita');
    },
  };
}

describe('protocolos: componentes do item de protocolo (J-2b)', () => {
  it('devolve materiais e características no item a que pertencem', async () => {
    const consultas: string[] = [];
    const cad = new CadastroProtocolosPrescricaoPropria(nucleoFalso(consultas) as never, 'teste');
    const [p] = await cad.protocolos({ hospital: 'H1', login: 'u' } as never);
    const [proc, dieta] = p!.itens as Linha[];
    expect(proc!['tipoItem']).toBe('procedimento'); // decisão 119: o item vindo de procedimento fica 'procedimento'
    expect(proc!['componentes']).toEqual([
      {
        tipo: 'material',
        sequencia: 1,
        insumo: 500,
        itemNaoPadronizado: null,
        quantidade: 2,
        unidade: 9,
        formula: null,
        kit: null,
        itemDeKit: false,
        observacaoEnfermagem: 'trocar a cada 24 h',
        caracteristicaDieta: null,
        resposta: null,
      },
    ]);
    expect(dieta!['componentes']).toEqual([
      expect.objectContaining({
        tipo: 'caracteristica_dieta',
        caracteristicaDieta: 3,
        resposta: '2 g',
        insumo: null,
      }),
    ]);
    expect(consultas.some((s) => s.includes('c.excluido_em IS NULL'))).toBe(true); // só os vivos
  });

  it('sem itens, nenhuma consulta de componentes', async () => {
    const consultas: string[] = [];
    const n = nucleoFalso(consultas);
    const cad = new CadastroProtocolosPrescricaoPropria(
      {
        ...n,
        lerSomente: async (_c: unknown, fn: (l: unknown) => Promise<unknown>) =>
          fn({ uma: async () => ({ id: 1 }), consultar: async (sql: string) => (consultas.push(sql), []) }),
      } as never,
      'teste',
    );
    expect(await cad.protocolos({ hospital: 'H1', login: 'u' } as never)).toEqual([]);
    expect(consultas.some((s) => s.includes('protocolo_prescricao_item_componente'))).toBe(false);
  });

  it('muitos itens: componentes em lotes de no máximo LOTE_IN ids por IN, cada um no seu item', async () => {
    const N = 2 * LOTE_IN + 500;
    const lotes: number[][] = [];
    const leitor = {
      uma: async (sql: string) => (sql.includes('FROM estabelecimento') ? { id: 1 } : { id: 7 }),
      consultar: async (sql: string, params: unknown[]): Promise<Linha[]> => {
        if (sql.includes('FROM protocolo_prescricao_item_componente')) {
          const ids = params as number[];
          lotes.push(ids);
          expect(sql.match(/\?/g)!.length).toBe(ids.length);
          // dois componentes por item par, nenhum no ímpar; a resposta vem na ordem do item
          return ids
            .filter((i) => i % 2 === 0)
            .flatMap((i) =>
              [1, 2].map((q) => ({
                it: i,
                tipo_componente: 'material',
                sequencia: q,
                insumo_id: i * 10 + q,
                item_de_kit: 0,
              })),
            );
        }
        if (sql.includes('FROM protocolo_prescricao_item i')) {
          return Array.from({ length: N }, (_, k) => ({
            id: k + 1,
            p: 100,
            sequencia: k + 1,
            tipo_item: 'medicamento',
            se_necessario: 0,
            pre_selecionado: 0,
          }));
        }
        return [
          {
            id: 100,
            versao: 1,
            codigo: 'P1',
            nome: 'Protocolo',
            estabelecimento_id: null,
            sexo: 'A',
            ativo: 1,
          },
        ];
      },
    };
    const cad = new CadastroProtocolosPrescricaoPropria(
      { lerSomente: async (_c: unknown, fn: (l: unknown) => Promise<unknown>) => fn(leitor) } as never,
      'teste',
    );
    const [p] = await cad.protocolos({ hospital: 'H1', login: 'u' } as never);
    expect(lotes.map((x) => x.length)).toEqual([LOTE_IN, LOTE_IN, 500]);
    expect(lotes.flat()).toEqual(Array.from({ length: N }, (_, k) => k + 1)); // cada id uma vez, na ordem
    const itens = p!.itens as Linha[];
    expect(itens).toHaveLength(N);
    for (const i of [1, 2, LOTE_IN, LOTE_IN + 1, LOTE_IN + 2, N - 1, N]) {
      const cs = itens[i - 1]!['componentes'] as Linha[];
      expect(cs.map((c) => c['insumo'])).toEqual(i % 2 === 0 ? [i * 10 + 1, i * 10 + 2] : []);
    }
  });
});
