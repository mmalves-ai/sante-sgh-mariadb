// @vitest-environment jsdom
// Contagem do inventário por lote: o item que controla lote mostra os lotes do local e aceita outro achado na prateleira;
// a gravação leva os lotes e a soma, no formato do contrato. Dados SINTÉTICOS; o fetch é simulado.
import { esquemaRegistrarContagem } from '@sgh/contratos';
import { criarI18n, instalarUi, resolverMarca } from '@sgh/ui';
import { QueryClient, VueQueryPlugin } from '@tanstack/vue-query';
import { flushPromises, mount } from '@vue/test-utils';
import { afterEach, describe, expect, it, vi } from 'vitest';
import type { App } from 'vue';
import { mensagensWeb } from '../../i18n/pt-BR.js';
import InventariosTela from './telas/InventariosTela.vue';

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

const item = {
  contagens: 0,
  saldo: null,
  contado: null,
  diferenca: null,
  divergenciaPct: null,
  situacao: 'pendente',
};
const inventario = {
  id: 7,
  local: 1,
  localNome: 'Almoxarifado',
  tipo: 'geral',
  curva: null,
  situacao: 'aberto',
  limitePct: 5,
  abertoPor: 'SINT',
  abertoEm: '2030-03-12T10:00:00',
  balanco: null,
  itens: [
    {
      ...item,
      item: 10,
      nome: 'Dipirona',
      controlaLote: true,
      lotes: [
        { lote: 'DIP-A1', validade: '2030-12-31' },
        { lote: 'DIP-A2', validade: '2031-01-31' },
      ],
      contagemPorLote: [{ lote: 'DIP-A1', validade: '2030-12-31', contado: 13, diferenca: 3 }],
    },
    { ...item, item: 11, nome: 'Gaze', controlaLote: false, saldo: 4 },
  ],
};

describe('contagem do inventário', () => {
  it('por lote no item que controla lote; pela quantidade nos demais', async () => {
    const enviados: unknown[] = [];
    vi.stubGlobal(
      'fetch',
      vi.fn(async (url: string, o?: RequestInit) => {
        let corpo: unknown = [];
        if (o?.method === 'POST') {
          enviados.push(JSON.parse(String(o.body)));
          corpo = { mensagem: 'Contagem gravada.' };
        } else if (String(url).endsWith('/suprimentos/gravacao'))
          corpo = { funcionalidades: {}, operacoes: {} };
        else if (/\/inventarios\/7$/.test(String(url))) corpo = inventario;
        else if (/\/inventarios$/.test(String(url))) corpo = [inventario];
        return new Response(JSON.stringify(corpo), {
          status: 200,
          headers: { 'content-type': 'application/json' },
        });
      }),
    );
    const w = mount(InventariosTela, {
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
    await w.get('[data-testid="inv-7"]').trigger('click');
    await flushPromises();
    expect(w.get('[data-testid="inv-lote-10-0"]').text()).toContain('DIP-A1');
    expect(w.get('[data-testid="inv-por-lote-10"]').text()).toContain('contado 13, diferença 3');
    await w.get('#inv-q-10-0').setValue('3');
    // Lote em branco não vale zero: avisa e não grava até alguém digitar.
    expect(w.find('[data-testid="inv-falta-lote-10"]').exists()).toBe(true);
    expect(w.get('[data-testid="inv-gravar-10"]').attributes('disabled')).toBeDefined();
    await w.get('#inv-q-10-1').setValue('0');
    expect(w.find('[data-testid="inv-falta-lote-10"]').exists()).toBe(false);
    await w.get('[data-testid="inv-outro-lote-10"]').trigger('click');
    await w.get('#inv-l-10-2').setValue('DIP-B2');
    await w.get('#inv-q-10-2').setValue('1,5');
    await w.get('[data-testid="inv-gravar-10"]').trigger('click');
    await flushPromises();
    await w.get('[data-testid="inv-contagem-11"]').setValue('4');
    await w.get('[data-testid="inv-gravar-11"]').trigger('click');
    await flushPromises();
    expect(enviados).toEqual([
      {
        item: 10,
        quantidade: 4.5,
        lotes: [
          { lote: 'DIP-A1', validade: '2030-12-31', quantidade: 3 },
          { lote: 'DIP-A2', validade: '2031-01-31', quantidade: 0 },
          { lote: 'DIP-B2', validade: null, quantidade: 1.5 },
        ],
      },
      { item: 11, quantidade: 4 },
    ]);
    for (const e of enviados) expect(esquemaRegistrarContagem.safeParse(e).success).toBe(true);
  });
});
