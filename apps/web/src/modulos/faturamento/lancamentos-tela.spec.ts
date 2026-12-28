// @vitest-environment jsdom
// Lançamentos da conta: o item excluído aparece riscado e sem ação, e a exclusão pede o motivo e manda a versão do item.
// Dados SINTÉTICOS; o fetch é simulado.
import { criarI18n, instalarUi, resolverMarca } from '@sgh/ui';
import { QueryClient, VueQueryPlugin } from '@tanstack/vue-query';
import { flushPromises, mount } from '@vue/test-utils';
import { afterEach, describe, expect, it, vi } from 'vitest';
import type { App } from 'vue';
import { createMemoryHistory, createRouter, type Router } from 'vue-router';
import { mensagensWeb } from '../../i18n/pt-BR.js';
import LancamentosTela from './telas/LancamentosTela.vue';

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
// O combo (SanteSelecao) usa ResizeObserver, que o jsdom não tem.
if (!('ResizeObserver' in window)) {
  (window as unknown as { ResizeObserver: unknown }).ResizeObserver = class {
    observe(): void {}
    unobserve(): void {}
    disconnect(): void {}
  };
}
const ui = { install: (app: App) => instalarUi(app, resolverMarca(undefined).pacote) };
const roteador = (): Router =>
  createRouter({
    history: createMemoryHistory(),
    routes: [{ path: '/:p(.*)*', component: { template: '<div />' } }],
  });
const montar = (c: unknown, r: Router = roteador(), props: Record<string, unknown> = {}) =>
  mount(c as never, {
    props: props as never,
    global: {
      plugins: [
        r,
        criarI18n(mensagensWeb as unknown as Record<string, unknown>),
        ui,
        [VueQueryPlugin, { queryClient: new QueryClient({ defaultOptions: { queries: { retry: false } } }) }],
      ] as never,
      stubs: { RouterLink: { template: '<a><slot /></a>' } },
    },
  });

const item = (id: number, foraDoTotal: string) => ({
  id,
  versao: '3',
  tipo: 3,
  grupo: 'Procedimento',
  data: '2026-12-28',
  hora: '10:00',
  codigo: 90010101,
  nome: `Curativo sintético ${id}`,
  quantidade: 1,
  unitario: 80.5,
  valor: 80.5,
  ch: 0,
  cop: 0,
  filme: 0,
  perc: 100,
  reducaoAcrescimo: null,
  veio: 'manual',
  origemRotulo: 'Lançamento manual',
  origemAConfirmar: false,
  documentoOrigem: null,
  noPacote: false,
  pacoteRotulo: '',
  conferidoPor: '',
  foraDoTotal,
  usuario: 'x',
  sigtap: null,
});
const pedidos: { url: string; corpo: unknown }[] = [];
function servidor(podeExcluir: boolean) {
  vi.stubGlobal(
    'fetch',
    vi.fn(async (u: string, o?: RequestInit) => {
      const url = String(u);
      if ((o?.method ?? 'GET') !== 'GET') pedidos.push({ url, corpo: JSON.parse(String(o!.body)) });
      const corpo = url.includes('/exclusao')
        ? { id: 1, total: 0 }
        : url.includes('/itens')
          ? {
              itens: [item(1, ''), item(2, 'Excluído da conta')],
              total: 2,
              pagina: 0,
              porPagina: 500,
              somaPagina: 80.5,
              regua: 'competencia',
            }
          : {
              funcionalidades: {},
              operacoes: { excluirItem: { ligada: podeExcluir, motivo: null } },
            };
      return new Response(JSON.stringify(corpo), {
        status: 200,
        headers: { 'content-type': 'application/json' },
      });
    }),
  );
}
afterEach(() => {
  vi.unstubAllGlobals();
  pedidos.length = 0;
});

describe('lançamentos da conta: excluir item', () => {
  it('exclui com o motivo e mostra o que já saiu da conta', async () => {
    servidor(true);
    const w = montar(LancamentosTela, roteador(), { id: '77' });
    await flushPromises();
    await flushPromises();
    expect(w.find('[data-testid="lan-fora-2"]').text()).toBe('Excluído da conta');
    expect(w.find('[data-testid="lan-excluir-2"]').exists()).toBe(false);
    expect(w.find('[data-testid="lan-marca-2"]').exists()).toBe(false);
    await w.find('[data-testid="lan-excluir-1"]').trigger('click');
    await w.find('[data-testid="lan-exc-motivo"]').setValue('Lançado em duplicidade');
    await w.find('[data-testid="lan-exclusao"] form').trigger('submit');
    await flushPromises();
    expect(pedidos).toEqual([
      {
        url: '/api/faturamento/contas/77/itens/1/exclusao',
        corpo: { versao: '3', motivo: 'Lançado em duplicidade' },
      },
    ]);
    expect(w.find('[data-testid="lan-exclusao"]').exists()).toBe(false);
    expect(w.find('[data-testid="lan-mensagem"]').text()).toContain('Item excluído da conta.');
  });
  it('sem o direito próprio, o botão não aparece', async () => {
    servidor(false);
    const w = montar(LancamentosTela, roteador(), { id: '77' });
    await flushPromises();
    await flushPromises();
    expect(w.find('[data-testid="lan-item-1"]').exists()).toBe(true);
    expect(w.find('[data-testid="lan-excluir-1"]').exists()).toBe(false);
  });
});
