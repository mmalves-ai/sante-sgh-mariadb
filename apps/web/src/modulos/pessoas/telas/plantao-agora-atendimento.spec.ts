// @vitest-environment jsdom
// Acionar o sobreaviso com o número do atendimento digitado errado: avisa e não grava (antes gravava sem o atendimento).
// Dados SINTÉTICOS; o fetch é simulado.
import { criarI18n, instalarUi, resolverMarca } from '@sgh/ui';
import { QueryClient, VueQueryPlugin } from '@tanstack/vue-query';
import { flushPromises, mount } from '@vue/test-utils';
import { afterEach, describe, expect, it, vi } from 'vitest';
import type { App } from 'vue';
import { mensagensWeb } from '../../../i18n/pt-BR.js';
import PlantaoAgoraTela from './PlantaoAgoraTela.vue';

vi.mock('vue-router', async (original) => ({
  ...(await original<Record<string, unknown>>()),
  useRoute: () => ({ query: {} }),
  useRouter: () => ({ replace: async () => undefined }),
}));
vi.mock('../../../casca/sessao/pode.js', async (original) => ({
  ...(await original<Record<string, unknown>>()),
  pode: () => true,
}));
if (!window.matchMedia)
  window.matchMedia = (consulta: string) =>
    ({
      matches: false,
      media: consulta,
      addEventListener: () => undefined,
      removeEventListener: () => undefined,
    }) as unknown as MediaQueryList;
// O campo multilinha observa o tamanho; o jsdom não tem o ResizeObserver.
if (!('ResizeObserver' in window))
  (window as unknown as { ResizeObserver: unknown }).ResizeObserver = class {
    observe(): void {}
    unobserve(): void {}
    disconnect(): void {}
  };
afterEach(() => vi.unstubAllGlobals());
const ui = { install: (app: App) => instalarUi(app, resolverMarca(undefined).pacote) };

const agora = {
  instante: '2030-03-12T10:00:00',
  linhas: [
    {
      plantao: 5,
      escala: 1,
      unidade: 1,
      unidadeNome: 'Pronto-socorro',
      setor: 'PS',
      tipoEscala: 'medica',
      tipo: 'sobreaviso',
      inicio: '2030-03-12T07:00:00',
      fim: '2030-03-12T19:00:00',
      desdeOntem: false,
      chegadaMin: 30,
      vinculo: 9,
      nome: 'ANA MEDICA SINTETICO',
      conselho: null,
      especialidade: null,
      especialidadeCodigo: null,
      acionamento: null,
    },
  ],
  truncado: false,
  especialidades: [],
  unidades: [],
  acoes: { acionar: true, motivo: null },
};

describe('acionar o sobreaviso', () => {
  it('número de atendimento com letra avisa e não grava; corrigido, grava com ele', async () => {
    const enviados: { atendimento?: unknown }[] = [];
    vi.stubGlobal(
      'fetch',
      vi.fn(async (_url: string, o?: RequestInit) => {
        let corpo: unknown = agora;
        if (o?.method === 'POST') {
          enviados.push(JSON.parse(String(o.body)));
          corpo = { mensagem: 'Acionado.', alertas: [] };
        }
        return new Response(JSON.stringify(corpo), {
          status: 200,
          headers: { 'content-type': 'application/json' },
        });
      }),
    );
    const w = mount(PlantaoAgoraTela, {
      attachTo: document.body,
      global: {
        plugins: [
          criarI18n(mensagensWeb as unknown as Record<string, unknown>),
          ui,
          [
            VueQueryPlugin,
            { queryClient: new QueryClient({ defaultOptions: { queries: { retry: false } } }) },
          ],
        ] as never,
        stubs: { RouterLink: { template: '<a><slot /></a>' }, teleport: true },
      },
    });
    await flushPromises();
    await w.get('[data-testid="acionar-5"]').trigger('click');
    await flushPromises();
    const preencher = async (id: string, v: string) => {
      const e = w.get(`[data-testid="${id}"]`);
      await (['INPUT', 'TEXTAREA'].includes(e.element.tagName) ? e : e.get('input, textarea')).setValue(v);
    };
    await preencher('acionar-motivo', 'Avaliação de urgência');
    await preencher('acionar-atendimento', '12a4');
    await w.get('[data-testid="confirmar-sobreaviso"]').trigger('click');
    await flushPromises();
    expect(enviados).toEqual([]);
    expect(w.get('[data-testid="acionar-atendimento-erro"]').text()).not.toBe('');
    await preencher('acionar-atendimento', '1234');
    await w.get('[data-testid="confirmar-sobreaviso"]').trigger('click');
    await flushPromises();
    expect(enviados).toMatchObject([{ plantao: 5, atendimento: 1234 }]);
    w.unmount();
  });
});
