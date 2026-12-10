// S9-F: a lista de protocolos recebe o item migrado sem o tipo (J-2) e os detalhes do item de protocolo da migração
// 99zz_s8b (componentes da solução por etapa, velocidade, escala de glicemia, "se necessário") sem recusar a resposta.
import { describe, expect, it } from 'vitest';
import { listarProtocolosPadrao } from './api-padroes-prescricao.js';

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
