// S9-F: a lista de protocolos recebe o item migrado sem o tipo (J-2) e os detalhes do item de protocolo da migração
// 99zz_s8b (componentes da solução por etapa, velocidade, escala de glicemia, "se necessário") sem recusar a resposta.
import { describe, expect, it } from 'vitest';
import {
  corpoDosDetalhes,
  detalhesDoItemLido,
  gravarProtocoloPadrao,
  listarProtocolosPadrao,
} from './api-padroes-prescricao.js';

const protocolo = (itens: unknown[]) => ({
  id: 1,
  versao: 1,
  codigo: 'P1',
  nome: 'Protocolo',
  todosEstabelecimentos: true,
  indicacao: null,
  sexo: 'A',
  idadeMin: null,
  idadeMax: null,
  pesoMin: null,
  pesoMax: null,
  vigenciaInicio: null,
  vigenciaFim: null,
  ativo: true,
  itens,
});
const itemBase = {
  sequencia: 1,
  item: null,
  itemNome: null,
  descricao: null,
  dose: null,
  unidade: null,
  quantidade: null,
  frequencia: null,
  via: null,
  seNecessario: false,
  preSelecionado: true,
  observacao: null,
};
const buscar = (corpo: unknown) =>
  (async () => new Response(JSON.stringify(corpo), { status: 200 })) as unknown as typeof fetch;

describe('listarProtocolosPadrao (S9-F)', () => {
  it('aceita o item migrado sem o tipo e traz os detalhes da solução', async () => {
    const r = await listarProtocolosPadrao(
      buscar({
        protocolos: [
          protocolo([
            {
              ...itemBase,
              tipoItem: 'solucao',
              componentes: [
                {
                  tipo: 'componente_solucao',
                  sequencia: 1,
                  insumo: null,
                  itemNaoPadronizado: null,
                  quantidade: null,
                  unidade: 4,
                  formula: null,
                  kit: null,
                  itemDeKit: false,
                  observacaoEnfermagem: null,
                  caracteristicaDieta: null,
                  resposta: null,
                  etapa: 1,
                  dose: 500,
                  principal: true,
                },
              ],
              tipoInfusao: 2,
              kitSolucao: null,
              volumeTotal: 1000,
              unidadeVolumeTotal: 4,
              velocidades: [
                {
                  etapa: 1,
                  velocidade: 125,
                  unidadeInfusao: 2,
                  volumeMl: 500,
                  arredondar: false,
                  inicioEm: null,
                  fimEm: null,
                  profissional: null,
                },
              ],
              glicemia: [],
              condicoesSeNecessario: [],
            },
            { ...itemBase, sequencia: 2, tipoItem: null, condicoesSeNecessario: [3] },
          ]),
        ],
      }),
    );
    const [sol, migrado] = r[0]!.itens;
    expect(sol!.componentes[0]).toMatchObject({ etapa: 1, dose: 500, principal: true });
    expect(sol!.velocidades[0]!.velocidade).toBe(125);
    expect(migrado!.tipoItem).toBeNull();
    expect(migrado!.condicoesSeNecessario).toEqual([3]);
    expect(migrado!.componentes).toEqual([]); // resposta antiga, sem os campos novos: padrão vazio
    expect(migrado!.glicemia).toEqual([]);
  });
});

// S10-P: o salvar do protocolo manda os detalhes do item no contrato da API (S9-P, esquemas .strict()): lidos da lista,
// editados na tela e devolvidos sem campo a mais nem a menos.
const solucaoLida = {
  ...itemBase,
  tipoItem: 'solucao',
  item: 10,
  via: 3,
  frequencia: 7,
  observacao: 'obs',
  componentes: [
    {
      tipo: 'material',
      sequencia: 1,
      insumo: 9,
      itemNaoPadronizado: null,
      quantidade: 1,
      unidade: null,
      caracteristicaDieta: null,
      resposta: null,
    },
    {
      tipo: 'componente_solucao',
      sequencia: 2,
      insumo: null,
      itemNaoPadronizado: null,
      quantidade: null,
      unidade: 4,
      caracteristicaDieta: null,
      resposta: null,
      item: 11,
      etapa: 2,
      dose: 500,
      principal: true,
    },
  ],
  tipoInfusao: 2,
  kitSolucao: 6,
  volumeTotal: 1000,
  unidadeVolumeTotal: 4,
  velocidades: [
    {
      etapa: 2,
      velocidade: 125,
      unidadeInfusao: 1,
      volumeMl: 500,
      arredondar: true,
      inicioEm: null,
      fimEm: null,
    },
  ],
  glicemia: [
    {
      sequencia: 1,
      glicemiaMinima: 0,
      glicemiaMaxima: 180,
      dose: 0,
      unidade: 3,
      via: 2,
      item: 12,
      itemNaoPadronizado: null,
    },
  ],
  condicoesSeNecessario: [5],
};
const lerUm = async (item: unknown) =>
  (await listarProtocolosPadrao(buscar({ protocolos: [protocolo([item])] })))[0]!.itens[0]!;

describe('detalhes do item de protocolo no salvar (S10-P)', () => {
  it('S12-P: o componente e a faixa lidos trazem o nome do item do catálogo para a tela', async () => {
    const lida = {
      ...solucaoLida,
      componentes: solucaoLida.componentes.map((c) =>
        c.tipo === 'componente_solucao' ? { ...c, itemNome: 'SORO FISIOLOGICO 0,9%' } : c,
      ),
      glicemia: solucaoLida.glicemia.map((g) => ({ ...g, itemNome: 'INSULINA REGULAR' })),
    };
    const d = detalhesDoItemLido(await lerUm(lida));
    expect(d.componentesSolucao.map((c) => [c.item, c.itemNome])).toEqual([[11, 'SORO FISIOLOGICO 0,9%']]);
    expect(d.glicemia.map((g) => [g.item, g.itemNome])).toEqual([[12, 'INSULINA REGULAR']]);
  });
  it('lê só os componentes da solução e devolve o contrato estrito da API', async () => {
    const d = detalhesDoItemLido(await lerUm(solucaoLida));
    expect(d.componentesSolucao).toEqual([
      {
        sequencia: 2,
        etapa: 2,
        item: 11,
        itemNome: '',
        itemNaoPadronizado: null,
        dose: 500,
        unidade: 4,
        principal: true,
      },
    ]);
    d.seNecessario = true;
    const c = corpoDosDetalhes('solucao', d);
    expect(c).toEqual({
      frequencia: 7,
      via: 3,
      seNecessario: true,
      preSelecionado: true,
      observacao: 'obs',
      tipoInfusao: 2,
      kitSolucao: 6,
      volumeTotal: 1000,
      unidadeVolumeTotal: 4,
      componentesSolucao: [
        {
          sequencia: 2,
          etapa: 2,
          item: 11,
          itemNaoPadronizado: null,
          dose: 500,
          unidade: 4,
          principal: true,
        },
      ],
      velocidades: [{ etapa: 2, velocidade: 125, unidadeInfusao: 1, volumeMl: 500, arredondar: true }],
      glicemia: [
        {
          glicemiaMinima: 0,
          glicemiaMaxima: 180,
          dose: 0,
          unidade: 3,
          via: 2,
          item: 12,
          itemNaoPadronizado: null,
        },
      ],
      condicoesSeNecessario: [5],
    });
  });

  it('item que não é solução manda a solução vazia; sem "se necessário", nenhuma condição; campo vazio vira nulo', async () => {
    const d = detalhesDoItemLido(await lerUm(solucaoLida));
    (d.velocidades[0] as { velocidade: unknown }).velocidade = '';
    expect(corpoDosDetalhes('solucao', d).velocidades[0]!.velocidade).toBeNull();
    const c = corpoDosDetalhes('medicamento', d);
    expect(c).toMatchObject({
      volumeTotal: null,
      unidadeVolumeTotal: null,
      componentesSolucao: [],
      velocidades: [],
      condicoesSeNecessario: [],
    });
    expect(c.glicemia).toHaveLength(1); // a escala de glicemia vale para o medicamento (insulina)
  });

  it('gravarProtocoloPadrao envia os detalhes no corpo', async () => {
    let corpo: unknown = null;
    const b = (async (_u: string, init?: RequestInit) => {
      corpo = JSON.parse(String(init?.body));
      return new Response(JSON.stringify({ id: 1, versao: 2 }), { status: 200 });
    }) as unknown as typeof fetch;
    const d = detalhesDoItemLido(await lerUm(solucaoLida));
    await gravarProtocoloPadrao({ itens: [{ sequencia: 1, ...corpoDosDetalhes('solucao', d) }] }, b);
    expect(corpo).toMatchObject({
      itens: [{ velocidades: [{ etapa: 2, velocidade: 125 }], componentesSolucao: [{ item: 11 }] }],
    });
  });
});
