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
      if (/FROM protocolo_prescricao_item_(velocidade|glicemia|se_necessario)/.test(sql)) return [];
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
        item: null,
        itemNome: null,
        etapa: null,
        dose: null,
        principal: false,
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
        if (/FROM protocolo_prescricao_item_(velocidade|glicemia|se_necessario)/.test(sql)) return [];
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

// S9-F: os detalhes do item de PROTOCOLO da migração 99zz_s8b (solução por etapa, velocidade, escala de glicemia e
// "se necessário") voltam na leitura, cada um no seu item, como os do item da prescrição; o que entra é utilizável.
describe('protocolos: detalhe da solução, glicemia e se necessário do item de protocolo (S9-F)', () => {
  function leitorS9(consultas: { sql: string; params: unknown[] }[]) {
    return {
      uma: async (sql: string) => (sql.includes('FROM estabelecimento') ? { id: 1 } : { id: 7 }),
      consultar: async (sql: string, params: unknown[]): Promise<Linha[]> => {
        consultas.push({ sql, params });
        if (sql.includes('FROM protocolo_prescricao_item_componente'))
          return [
            {
              it: 21,
              tipo_componente: 'componente_solucao',
              sequencia: 1,
              insumo_id: null,
              item_nao_padronizado_id: null,
              quantidade: null,
              unidade_prescricao_id: 4,
              item_de_kit: 0,
              etapa: 1,
              dose: '500.0000',
              componente_principal: 1,
              item_prescritivel_id: 60,
              item_nome: 'SORO FISIOLOGICO 0,9%',
            },
            {
              it: 21,
              tipo_componente: 'componente_solucao',
              sequencia: 2,
              insumo_id: null,
              item_nao_padronizado_id: 8,
              quantidade: null,
              unidade_prescricao_id: 4,
              item_de_kit: 0,
              etapa: 2,
              dose: null,
              componente_principal: 0,
            },
          ];
        if (sql.includes('FROM protocolo_prescricao_item_velocidade'))
          return [
            {
              it: 21,
              etapa: 1,
              velocidade: '125.0000',
              unidade_infusao_id: 2,
              volume_ml: '500.0000',
              arredondar: 1,
              ini: null,
              fim: null,
              profissional_id: null,
            },
            {
              it: 21,
              etapa: 2,
              velocidade: null,
              unidade_infusao_id: null,
              volume_ml: null,
              arredondar: 0,
              ini: '2026-12-01T08:00:00',
              fim: null,
              profissional_id: 33,
            },
          ];
        if (sql.includes('FROM protocolo_prescricao_item_glicemia'))
          return [
            {
              it: 22,
              sequencia: 1,
              glicemia_minima: 0,
              glicemia_maxima: 180,
              dose: '0.0000',
              unidade_prescricao_id: 5,
              via_de_uso_id: 6,
              item_prescritivel_id: null,
              item_nao_padronizado_id: null,
              justificativa_nao_padronizado: null,
              justificativa_alergia: null,
            },
            {
              it: 22,
              sequencia: 2,
              glicemia_minima: 181,
              glicemia_maxima: null,
              dose: '4.0000',
              unidade_prescricao_id: 5,
              via_de_uso_id: 6,
              item_prescritivel_id: 70,
              item_nome: 'INSULINA REGULAR',
              item_nao_padronizado_id: null,
              justificativa_nao_padronizado: null,
              justificativa_alergia: 'sem alternativa',
            },
          ];
        if (sql.includes('FROM protocolo_prescricao_item_se_necessario'))
          return [
            { it: 23, condicao_se_necessario_id: 3 },
            { it: 23, condicao_se_necessario_id: 9 },
          ];
        if (sql.includes('FROM protocolo_prescricao_item i'))
          return [
            {
              id: 21,
              p: 100,
              sequencia: 1,
              tipo_item: 'solucao',
              se_necessario: 0,
              pre_selecionado: 1,
              tipo_infusao_id: 2,
              kit_prescricao_id: 40,
              volume_total: '1000.0000',
              volume_total_unidade_prescricao_id: 4,
            },
            {
              id: 22,
              p: 100,
              sequencia: 2,
              tipo_item: 'medicamento',
              item_prescritivel_id: 70,
              se_necessario: 0,
              pre_selecionado: 1,
            },
            { id: 23, p: 100, sequencia: 3, tipo_item: null, se_necessario: 1, pre_selecionado: 0 },
          ];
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
  }

  it('cada detalhe no seu item, com os tipos convertidos; só os vivos, pelos ids dos itens', async () => {
    const consultas: { sql: string; params: unknown[] }[] = [];
    const leitor = leitorS9(consultas);
    const cad = new CadastroProtocolosPrescricaoPropria(
      { lerSomente: async (_c: unknown, fn: (l: unknown) => Promise<unknown>) => fn(leitor) } as never,
      'teste',
    );
    const [p] = await cad.protocolos({ hospital: 'H1', login: 'u' } as never);
    const [sol, insulina, livre] = p!.itens as Linha[];
    expect(sol).toMatchObject({ tipoInfusao: 2, kitSolucao: 40, volumeTotal: 1000, unidadeVolumeTotal: 4 });
    expect(
      (sol!['componentes'] as Linha[]).map((c) => [c['tipo'], c['etapa'], c['dose'], c['principal']]),
    ).toEqual([
      ['componente_solucao', 1, 500, true],
      ['componente_solucao', 2, null, false], // dose ausente fica nula, nunca inventada
    ]);
    // S12-P: o nome do item do catálogo vem com o componente (a tela não mostra só o id); sem item, nulo
    expect((sol!['componentes'] as Linha[]).map((c) => [c['item'], c['itemNome']])).toEqual([
      [60, 'SORO FISIOLOGICO 0,9%'],
      [null, null],
    ]);
    expect(sol!['velocidades']).toEqual([
      {
        etapa: 1,
        velocidade: 125,
        unidadeInfusao: 2,
        volumeMl: 500,
        arredondar: true,
        inicioEm: null,
        fimEm: null,
        profissional: null,
      },
      {
        etapa: 2,
        velocidade: null,
        unidadeInfusao: null,
        volumeMl: null,
        arredondar: false,
        inicioEm: '2026-12-01T08:00:00',
        fimEm: null,
        profissional: 33,
      },
    ]);
    expect(sol!['glicemia']).toEqual([]);
    expect(sol!['condicoesSeNecessario']).toEqual([]);
    expect(insulina!['glicemia']).toEqual([
      expect.objectContaining({ sequencia: 1, glicemiaMinima: 0, glicemiaMaxima: 180, dose: 0, item: null }),
      expect.objectContaining({
        sequencia: 2,
        glicemiaMinima: 181,
        glicemiaMaxima: null,
        dose: 4,
        item: 70,
        itemNome: 'INSULINA REGULAR',
        justificativaAlergia: 'sem alternativa',
      }),
    ]);
    expect(insulina!['velocidades']).toEqual([]);
    expect(insulina).toMatchObject({ tipoInfusao: null, kitSolucao: null, volumeTotal: null });
    expect(livre!['tipoItem']).toBeNull(); // item migrado sem o tipo na origem (J-2)
    expect(livre!['condicoesSeNecessario']).toEqual([3, 9]);
    for (const t of ['velocidade', 'glicemia', 'se_necessario']) {
      const q = consultas.filter((c) => c.sql.includes(`FROM protocolo_prescricao_item_${t}`));
      expect(q).toHaveLength(1);
      expect(q[0]!.params).toEqual([21, 22, 23]);
      expect(q[0]!.sql).toContain('excluido_em IS NULL');
    }
    for (const t of ['componente', 'glicemia'])
      expect(consultas.find((c) => c.sql.includes(`FROM protocolo_prescricao_item_${t}`))!.sql).toMatch(
        /LEFT JOIN item_prescritivel ip ON ip\.id = \w\.item_prescritivel_id/,
      );
  });

  it('muitos itens: cada detalhe também em lotes de no máximo LOTE_IN ids por IN', async () => {
    const N = LOTE_IN + 7;
    const lotes: Record<string, number[]> = { velocidade: [], glicemia: [], se_necessario: [] };
    const leitor = {
      uma: async (sql: string) => (sql.includes('FROM estabelecimento') ? { id: 1 } : { id: 7 }),
      consultar: async (sql: string, params: unknown[]): Promise<Linha[]> => {
        const m = /FROM protocolo_prescricao_item_(velocidade|glicemia|se_necessario)/.exec(sql);
        if (m) {
          lotes[m[1]!]!.push((params as number[]).length);
          expect(sql.match(/\?/g)!.length).toBe((params as number[]).length);
          return m[1] === 'se_necessario'
            ? (params as number[]).map((i) => ({ it: i, condicao_se_necessario_id: i }))
            : [];
        }
        if (sql.includes('FROM protocolo_prescricao_item_componente')) return [];
        if (sql.includes('FROM protocolo_prescricao_item i'))
          return Array.from({ length: N }, (_, k) => ({
            id: k + 1,
            p: 100,
            sequencia: k + 1,
            tipo_item: 'medicamento',
          }));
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
    expect(lotes).toEqual({ velocidade: [LOTE_IN, 7], glicemia: [LOTE_IN, 7], se_necessario: [LOTE_IN, 7] });
    const itens = p!.itens as Linha[];
    expect(itens[N - 1]!['condicoesSeNecessario']).toEqual([N]);
    expect(itens[0]!['condicoesSeNecessario']).toEqual([1]);
  });
});
