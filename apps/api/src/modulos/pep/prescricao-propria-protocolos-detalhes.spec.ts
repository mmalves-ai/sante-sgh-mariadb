// S9-P: gravação dos detalhes do item de protocolo (componentes da solução, velocidade por etapa, escala de glicemia e
// condições "se necessário"). Sem banco: a transação falsa guarda as linhas e confere as UNIQUE da 99zz_s8b (que valem
// também para a linha excluída), como o MariaDB faria a cada comando.
import { describe, expect, it } from 'vitest';
import type { TxOperacao } from '@sgh/nucleo';
import { acertarDetalhesDoItemProtocolo } from './prescricao-propria-protocolos.js';

type Linha = Record<string, unknown>;
const UNICAS: Record<string, string[][]> = {
  protocolo_prescricao_item_componente: [['protocolo_prescricao_item_id', 'tipo_componente', 'sequencia']],
  protocolo_prescricao_item_velocidade: [['protocolo_prescricao_item_id', 'etapa']],
  protocolo_prescricao_item_glicemia: [
    ['protocolo_prescricao_item_id', 'sequencia'],
    ['protocolo_prescricao_item_id', 'glicemia_minima'],
  ],
  protocolo_prescricao_item_se_necessario: [['protocolo_prescricao_item_id', 'condicao_se_necessario_id']],
};

function txFalsa() {
  const tabelas: Record<string, Linha[]> = {};
  const escritas: string[] = [];
  let proximo = 1;
  const conferir = (t: string) => {
    for (const u of UNICAS[t] ?? []) {
      const vistas = new Set<string>();
      for (const l of tabelas[t] ?? []) {
        const k = u.map((c) => String(l[c])).join('|');
        if (vistas.has(k)) throw new Error(`UNIQUE ${t} (${u.join(',')}) ${k}`);
        vistas.add(k);
      }
    }
  };
  const tx = {
    contexto: { usuario: 5 },
    consultar: async (sql: string, p: unknown[]) => {
      const t = /FROM (\w+)/.exec(sql)![1]!;
      return (tabelas[t] ?? [])
        .filter((l) => l['protocolo_prescricao_item_id'] === p[0])
        .filter((l) => !sql.includes("'componente_solucao'") || l['tipo_componente'] === 'componente_solucao')
        .map((l) => ({ ...l }));
    },
    incluir: async (t: string, v: Linha) => {
      (tabelas[t] ??= []).push({ id: proximo, versao: 1, excluido_em: null, excluido_por: null, ...v });
      escritas.push(`I ${t}`);
      conferir(t);
      return proximo++;
    },
    alterar: async (t: string, id: number, versao: number, v: Linha) => {
      const l = tabelas[t]!.find((x) => x['id'] === id)!;
      if (l['versao'] !== versao) throw new Error('conflito-versao');
      Object.assign(l, v, { versao: versao + 1 });
      escritas.push(`A ${t} ${id}`);
      conferir(t);
      return versao + 1;
    },
  } as unknown as TxOperacao;
  return { tx, tabelas, escritas };
}

const base = {
  sequencia: 1,
  tipoItem: 'solucao' as const,
  item: 10,
  descricao: null,
  dose: null,
  unidade: null,
  quantidade: null,
  frequencia: null,
  via: null,
  seNecessario: true,
  preSelecionado: true,
  observacao: null,
};
const comp = (sequencia: number, etapa: number, item: number, principal = false) => ({
  sequencia,
  etapa,
  item,
  itemNaoPadronizado: null,
  dose: 100,
  unidade: 3,
  principal,
});
const faixa = (glicemiaMinima: number, glicemiaMaxima: number | null, dose: number) => ({
  glicemiaMinima,
  glicemiaMaxima,
  dose,
  unidade: 3,
  via: 4,
  item: dose > 0 ? 20 : null,
  itemNaoPadronizado: null,
});

describe('S9-P: detalhes do item de protocolo', () => {
  it('grava os quatro detalhes; o que sai fica excluído com autor; o que volta reaproveita a linha; sem mudança não regrava', async () => {
    const { tx, tabelas, escritas } = txFalsa();
    await acertarDetalhesDoItemProtocolo(tx, 7, {
      ...base,
      componentesSolucao: [comp(1, 1, 30, true), comp(2, 1, 31), comp(3, 2, 30, true)],
      velocidades: [
        { etapa: 1, velocidade: 21, unidadeInfusao: 8, volumeMl: 500, arredondar: false },
        { etapa: 2, velocidade: 42, unidadeInfusao: 8, volumeMl: 500, arredondar: true },
      ],
      glicemia: [faixa(181, 250, 2), faixa(0, 180, 0), faixa(251, null, 4)],
      condicoesSeNecessario: [2, 2, 6],
    });
    const comps = tabelas['protocolo_prescricao_item_componente']!;
    expect(
      comps.map((c) => [c['tipo_componente'], c['sequencia'], c['etapa'], c['componente_principal']]),
    ).toEqual([
      ['componente_solucao', 1, 1, true],
      ['componente_solucao', 2, 1, false],
      ['componente_solucao', 3, 2, true],
    ]);
    // a sequência das faixas é a ordem pelo início
    expect(
      tabelas['protocolo_prescricao_item_glicemia']!.map((g) => [g['sequencia'], g['glicemia_minima']]),
    ).toEqual([
      [1, 0],
      [2, 181],
      [3, 251],
    ]);
    expect(
      tabelas['protocolo_prescricao_item_se_necessario']!.map((s) => s['condicao_se_necessario_id']),
    ).toEqual([2, 6]);
    // tira o componente 2, a etapa 2 e a condição 6; insere uma faixa no meio (as sequências se deslocam)
    escritas.length = 0;
    await acertarDetalhesDoItemProtocolo(tx, 7, {
      ...base,
      componentesSolucao: [comp(1, 1, 30, true), comp(3, 2, 30, true)],
      velocidades: [{ etapa: 1, velocidade: 21, unidadeInfusao: 8, volumeMl: 500, arredondar: false }],
      glicemia: [faixa(0, 180, 0), faixa(181, 250, 2), faixa(251, 300, 4), faixa(301, null, 6)],
      condicoesSeNecessario: [2],
    });
    expect(
      comps.filter((c) => c['excluido_em'] !== null).map((c) => [c['sequencia'], c['excluido_por']]),
    ).toEqual([[2, 5]]);
    expect(tabelas['protocolo_prescricao_item_velocidade']!.map((v) => v['excluido_em'] === null)).toEqual([
      true,
      false,
    ]);
    const vivas = tabelas['protocolo_prescricao_item_glicemia']!.filter((g) => g['excluido_em'] === null)
      .sort((a, b) => Number(a['sequencia']) - Number(b['sequencia']))
      .map((g) => [g['sequencia'], g['glicemia_minima'], g['glicemia_maxima']]);
    expect(vivas).toEqual([
      [1, 0, 180],
      [2, 181, 250],
      [3, 251, 300],
      [4, 301, null],
    ]);
    // o que não mudou não foi regravado (componente 1 e 3, etapa 1, faixas 0 e 181, condição 2)
    expect(escritas.filter((e) => e.includes('componente'))).toHaveLength(1);
    expect(escritas.filter((e) => e.includes('velocidade'))).toHaveLength(1);
    // a etapa 2 e a condição 6 voltam: mesma linha, viva de novo
    const idEtapa2 = tabelas['protocolo_prescricao_item_velocidade']![1]!['id'];
    await acertarDetalhesDoItemProtocolo(tx, 7, {
      ...base,
      velocidades: [
        { etapa: 1, velocidade: 21, unidadeInfusao: 8, volumeMl: 500, arredondar: false },
        { etapa: 2, velocidade: 50, unidadeInfusao: 8, volumeMl: 500, arredondar: true },
      ],
      glicemia: [faixa(0, 300, 0)],
      condicoesSeNecessario: [2, 6],
    });
    const vel = tabelas['protocolo_prescricao_item_velocidade']!;
    expect(vel).toHaveLength(2);
    expect(vel[1]).toMatchObject({ id: idEtapa2, velocidade: 50, excluido_em: null, excluido_por: null });
    expect(tabelas['protocolo_prescricao_item_se_necessario']!.every((s) => s['excluido_em'] === null)).toBe(
      true,
    );
    const gl = tabelas['protocolo_prescricao_item_glicemia']!;
    expect(
      gl.filter((g) => g['excluido_em'] === null).map((g) => [g['sequencia'], g['glicemia_maxima']]),
    ).toEqual([[1, 300]]);
    // a faixa que saiu e cedia a sequência ficou estacionada acima de 1000; nada se apagou
    expect(gl).toHaveLength(4);
    // o componente não citado (ausente da entrada) ficou como estava
    expect(comps.filter((c) => c['excluido_em'] === null)).toHaveLength(2);
  });

  it('não mexe em material nem característica da dieta; componente não padronizado novo é recusado', async () => {
    const { tx, tabelas } = txFalsa();
    tabelas['protocolo_prescricao_item_componente'] = [
      {
        id: 90,
        versao: 1,
        protocolo_prescricao_item_id: 7,
        tipo_componente: 'material',
        sequencia: 1,
        excluido_em: null,
      },
    ];
    await acertarDetalhesDoItemProtocolo(tx, 7, { ...base, componentesSolucao: [comp(1, 1, 30, true)] });
    expect(
      tabelas['protocolo_prescricao_item_componente']!.map((c) => [c['tipo_componente'], c['versao']]),
    ).toEqual([
      ['material', 1],
      ['componente_solucao', 1],
    ]);
    await expect(
      acertarDetalhesDoItemProtocolo(tx, 7, {
        ...base,
        componentesSolucao: [comp(1, 1, 30, true), { ...comp(2, 1, 30), item: null, itemNaoPadronizado: 4 }],
      }),
    ).rejects.toMatchObject({ problema: { status: 422 } });
  });
});
