// @vitest-environment jsdom
// Conferência do recebimento: "trazer o pedido" preenche os itens da entrega do fornecedor (o contrato da API: o
// fornecedor e os itens dele); trocar o fornecedor traz os itens do outro. Dados SINTÉTICOS; o fetch é simulado.
import { criarI18n, instalarUi, resolverMarca } from '@sgh/ui';
import { QueryClient, VueQueryPlugin } from '@tanstack/vue-query';
import { flushPromises, mount } from '@vue/test-utils';
import { afterEach, describe, expect, it, vi } from 'vitest';
import type { App } from 'vue';
import { mensagensWeb } from '../../i18n/pt-BR.js';
import ConferenciaRecebimentoTela from './telas/ConferenciaRecebimentoTela.vue';

vi.mock('../../casca/sessao/pode.js', async (original) => ({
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
afterEach(() => vi.unstubAllGlobals());
const ui = { install: (app: App) => instalarUi(app, resolverMarca(undefined).pacote) };

describe('conferência do recebimento com pedido', () => {
  it('traz só os itens do fornecedor da entrega e troca a lista com o fornecedor', async () => {
    const pedidos: string[] = [];
    vi.stubGlobal(
      'fetch',
      vi.fn(async (url: string) => {
        let corpo: unknown = [];
        if (String(url).includes('/pedido/')) {
          pedidos.push(String(url));
          const outro = String(url).endsWith('fornecedor=12');
          corpo = {
            fornecedor: outro ? 12 : 11,
            itens: [
              { item: outro ? 502 : 501, nome: outro ? 'Gaze' : 'Luva', esperada: 3, controlaLote: false },
            ],
          };
        }
        return new Response(JSON.stringify(corpo), {
          status: 200,
          headers: { 'content-type': 'application/json' },
        });
      }),
    );
    const w = mount(ConferenciaRecebimentoTela, {
      global: {
        plugins: [
          criarI18n(mensagensWeb as unknown as Record<string, unknown>),
          ui,
          [
            VueQueryPlugin,
            { queryClient: new QueryClient({ defaultOptions: { queries: { retry: false } } }) },
          ],
        ] as never,
        stubs: { RouterLink: { template: '<a><slot /></a>' }, BuscaItem: true },
      },
    });
    await flushPromises();
    await w.get('[data-testid="conf-pedido"]').setValue('77');
    await w.get('[data-testid="conf-trazer-pedido"]').trigger('click');
    await flushPromises();
    const fornecedor = w.get('[data-testid="conf-fornecedor"]');
    expect((fornecedor.element as HTMLInputElement).value).toBe('11');
    expect(w.get('[data-testid="conf-linha-501"]').text()).toContain('Luva');
    await fornecedor.setValue('12');
    await fornecedor.trigger('change');
    await flushPromises();
    expect(pedidos.at(-1)).toMatch(/\/pedido\/\d+\/77\?fornecedor=12$/);
    expect(w.find('[data-testid="conf-linha-501"]').exists()).toBe(false);
    expect(w.get('[data-testid="conf-linha-502"]').text()).toContain('Gaze');
  });
});
