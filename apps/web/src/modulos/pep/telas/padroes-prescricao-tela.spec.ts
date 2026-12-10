// @vitest-environment jsdom
// S10-P: a tela dos protocolos de prescrição mostra e edita os detalhes do item (componentes da solução por etapa,
// velocidade por etapa, escala de glicemia, condições "se necessário", tipo de infusão, kit e volume total) e o
// salvar os envia no contrato da API. Dados SINTÉTICOS; o fetch é simulado.
import { criarI18n, instalarUi, resolverMarca } from '@sgh/ui';
import { QueryClient, VueQueryPlugin } from '@tanstack/vue-query';
import { flushPromises, mount } from '@vue/test-utils';
import { afterEach, describe, expect, it, vi } from 'vitest';
import type { App } from 'vue';
import { mensagensWeb } from '../../../i18n/pt-BR.js';
import PadroesPrescricaoTela from './PadroesPrescricaoTela.vue';

if (!window.matchMedia) {
  window.matchMedia = (consulta: string) =>
    ({
      matches: false,
      media: consulta,
      onchange: null,
      addEventListener: () => undefined,
      removeEventListener: () => undefined,
      addListener: () => undefined,
      removeListener: () => undefined,
      dispatchEvent: () => false,
    }) as MediaQueryList;
}

const P = '/api/pep/prescricao';
const item = {
  sequencia: 1,
  tipoItem: 'solucao',
  item: 10,
  itemNome: 'Soro sintético',
  descricao: null,
  dose: null,
  unidade: 4,
  quantidade: 1,
  frequencia: 7,
  via: 3,
  seNecessario: true,
  preSelecionado: true,
  observacao: 'obs',
  componentes: [
    {
      tipo: 'componente_solucao',
      sequencia: 1,
      insumo: null,
      itemNaoPadronizado: null,
      quantidade: null,
      unidade: 4,
      caracteristicaDieta: null,
      resposta: null,
      item: 11,
      etapa: 1,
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
      etapa: 1,
      velocidade: 125,
      unidadeInfusao: 1,
      volumeMl: 500,
      arredondar: false,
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
const protocolo = {
  id: 1,
  versao: 3,
  codigo: 'P1',
  nome: 'Hidratação',
  todosEstabelecimentos: false,
  indicacao: null,
  sexo: 'todos',
  idadeMin: null,
  idadeMax: null,
  pesoMin: null,
  pesoMax: null,
  vigenciaInicio: null,
  vigenciaFim: null,
  ativo: true,
  itens: [item],
};
const respostas: Record<string, unknown> = {
  [`${P}/padroes/protocolos`]: { protocolos: [protocolo] },
  [`${P}/padroes/kits`]: { kits: [] },
  [`${P}/catalogo/condicoes`]: {
    condicoes: [
      {
        id: 5,
        versao: 1,
        codigo: 'DOR',
        descricao: 'Dor',
        ativo: true,
        parametroVital: null,
        parametro: null,
        limiar: null,
      },
      {
        id: 6,
        versao: 1,
        codigo: 'FEB',
        descricao: 'Febre',
        ativo: true,
        parametroVital: null,
        parametro: null,
        limiar: null,
      },
    ],
  },
  [`${P}/dominios`]: {
    unidadesPorId: [
      { id: '4', nome: 'mL' },
      { id: '3', nome: 'UI' },
    ],
    viasPorId: [{ id: '2', nome: 'Subcutânea' }],
    tiposInfusao: [{ id: '2', nome: 'Contínua' }],
    unidadesInfusao: [{ id: '1', nome: 'mL/h' }],
  },
};
interface Pedido {
  metodo: string;
  url: string;
  corpo: Record<string, unknown> | null;
}
function simular(): Pedido[] {
  const pedidos: Pedido[] = [];
  vi.stubGlobal(
    'fetch',
    vi.fn(async (url: string, init?: RequestInit) => {
      const p: Pedido = {
        metodo: init?.method ?? 'GET',
        url: String(url),
        corpo: init?.body ? (JSON.parse(String(init.body)) as Record<string, unknown>) : null,
      };
      pedidos.push(p);
      const corpo = p.metodo === 'POST' ? { id: 1, versao: 4 } : respostas[p.url];
      return new Response(JSON.stringify(corpo ?? {}), {
        status: corpo ? 200 : 404,
        headers: { 'content-type': 'application/json' },
      });
    }),
  );
  return pedidos;
}
const ui = { install: (app: App) => instalarUi(app, resolverMarca(undefined).pacote) };
const montadas: { unmount: () => void }[] = [];
async function montar() {
  const w = mount(PadroesPrescricaoTela as never, {
    attachTo: document.body,
    props: { secao: 'protocolos' } as never,
    global: {
      plugins: [
        criarI18n(mensagensWeb as unknown as Record<string, unknown>),
        ui,
        [VueQueryPlugin, { queryClient: new QueryClient({ defaultOptions: { queries: { retry: false } } }) }],
      ] as never,
    },
  });
  montadas.push(w);
  await flushPromises();
  return w;
}
const $ = (id: string) => document.querySelector<HTMLElement>(`[data-testid="${id}"]`);
const campo = (id: string) => {
  const el = $(id);
  const c = (el?.tagName === 'INPUT' ? el : el?.querySelector('input')) as HTMLInputElement | null;
  if (!c) throw new Error(`campo ${id} ausente`);
  return c;
};
async function digitar(id: string, valor: string) {
  const c = campo(id);
  c.value = valor;
  c.dispatchEvent(new Event('input'));
  await flushPromises();
}
async function clicar(id: string) {
  const el = $(id);
  const b = (el?.tagName === 'BUTTON' ? el : el?.querySelector('button')) as HTMLButtonElement | null;
  if (!b) throw new Error(`botão ${id} ausente`);
  b.click();
  await flushPromises();
}
async function marcar(id: string, v: boolean) {
  const c = campo(id);
  c.checked = v;
  c.dispatchEvent(new Event('change'));
  await flushPromises();
}

afterEach(async () => {
  await flushPromises();
  for (const w of montadas.splice(0)) w.unmount();
  document.body.innerHTML = '';
  vi.unstubAllGlobals();
});

describe('PadroesPrescricaoTela: detalhes do item de protocolo (S10-P)', () => {
  it('mostra os detalhes lidos da API', async () => {
    simular();
    await montar();
    await clicar('padrao-1');
    expect($('padrao-solucao-0')).not.toBeNull();
    expect(campo('padrao-volume-0').value).toBe('1000');
    expect($('padrao-tipo-infusao-0')?.getAttribute('data-valor')).toBe('2');
    expect($('padrao-volume-unidade-0')?.getAttribute('data-valor')).toBe('4');
    expect(campo('padrao-componente-etapa-0-0').value).toBe('1');
    expect(campo('padrao-componente-dose-0-0').value).toBe('500');
    expect(campo('padrao-componente-principal-0-0').checked).toBe(true);
    expect(campo('padrao-velocidade-valor-0-0').value).toBe('125');
    expect($('padrao-velocidade-unidade-0-0')?.getAttribute('data-valor')).toBe('1');
    expect(campo('padrao-condicao-0-5').checked).toBe(true);
    expect(campo('padrao-condicao-0-6').checked).toBe(false);
    expect(campo('padrao-faixa-max-0-0').value).toBe('180');
    expect($('padrao-faixa-via-0-0')?.getAttribute('data-valor')).toBe('2');
    expect($('padrao-item-unidade-0')?.getAttribute('data-valor')).toBe('4'); // a unidade pelo id, não pela sigla
  });

  it('edita e o salvar envia os detalhes no contrato da API, com via e frequência preservadas', async () => {
    const pedidos = simular();
    await montar();
    await clicar('padrao-1');
    await digitar('padrao-velocidade-valor-0-0', '80');
    await clicar('padrao-velocidade-incluir-0');
    await digitar('padrao-velocidade-valor-0-1', '0'); // etapa 2 parada: velocidade 0 sem unidade é válida
    await clicar('padrao-faixa-incluir-0'); // a faixa nova começa acima da última e herda unidade, via e item
    await digitar('padrao-faixa-max-0-1', '300');
    await digitar('padrao-faixa-dose-0-1', '2');
    await marcar('padrao-condicao-0-6', true);
    await marcar('padrao-condicao-0-5', false);
    await digitar('padrao-volume-0', '1500');
    expect($('padrao-problemas')?.textContent ?? '').toBe('');
    await clicar('padrao-salvar');
    const post = pedidos.filter((p) => p.metodo === 'POST').at(-1);
    expect(post?.url).toBe(`${P}/padroes/protocolos`);
    const it0 = (post!.corpo!['itens'] as Record<string, unknown>[])[0]!;
    expect(it0).toMatchObject({
      frequencia: 7,
      via: 3,
      seNecessario: true,
      observacao: 'obs',
      unidade: 4,
      tipoInfusao: 2,
      kitSolucao: 6,
      volumeTotal: 1500,
      unidadeVolumeTotal: 4,
      condicoesSeNecessario: [6],
      velocidades: [
        { etapa: 1, velocidade: 80, unidadeInfusao: 1, volumeMl: 500, arredondar: false },
        { etapa: 2, velocidade: 0, unidadeInfusao: null, volumeMl: null, arredondar: false },
      ],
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
        {
          glicemiaMinima: 181,
          glicemiaMaxima: 300,
          dose: 2,
          unidade: 3,
          via: 2,
          item: 12,
          itemNaoPadronizado: null,
        },
      ],
    });
    expect(it0['componentesSolucao']).toEqual([
      { sequencia: 1, etapa: 1, item: 11, itemNaoPadronizado: null, dose: 500, unidade: 4, principal: true },
    ]);
  });

  it('a regra do domínio trava o salvar: velocidade > 0 sem unidade; componente sem item', async () => {
    const pedidos = simular();
    await montar();
    await clicar('padrao-1');
    await clicar('padrao-componente-incluir-0');
    await digitar('padrao-componente-etapa-0-1', '2');
    expect($('padrao-problemas')?.textContent).toContain('componente da solução precisa do item');
    await clicar('padrao-componente-retirar-0-1');
    expect($('padrao-problemas')).toBeNull();
    await clicar('padrao-velocidade-incluir-0');
    await digitar('padrao-velocidade-valor-0-1', '50');
    expect($('padrao-problemas')?.textContent).toContain('velocidade');
    await clicar('padrao-salvar');
    expect(pedidos.some((p) => p.metodo === 'POST')).toBe(false);
  });

  it('desmarcar "se necessário" esconde as condições e não as envia', async () => {
    const pedidos = simular();
    await montar();
    await clicar('padrao-1');
    await marcar('padrao-se-necessario-0', false);
    expect($('padrao-condicoes-0')).toBeNull();
    await clicar('padrao-salvar');
    const it0 = (
      pedidos.filter((p) => p.metodo === 'POST').at(-1)!.corpo!['itens'] as Record<string, unknown>[]
    )[0]!;
    expect(it0).toMatchObject({ seNecessario: false, condicoesSeNecessario: [] });
  });
});
