// Dimensionamento de enfermagem: o setor escrito à mão só aparece quando é guardado (`setorLivre`); no histórico, o setor
// igual ao escolhido na lista não se repete. Dados SINTÉTICOS; o fetch é simulado.
import { criarI18n, instalarUi, resolverMarca } from '@sgh/ui';
import { QueryClient, VueQueryPlugin } from '@tanstack/vue-query';
import { flushPromises, mount } from '@vue/test-utils';
import { afterEach, expect, it, vi } from 'vitest';
import type { App } from 'vue';
import { mensagensWeb } from '../../../i18n/pt-BR.js';
import DimensionamentoTela from './DimensionamentoTela.vue';

window.matchMedia ??= ((consulta: string) => ({
  matches: false,
  media: consulta,
  addEventListener: () => undefined,
  removeEventListener: () => undefined,
})) as never;
(globalThis as { ResizeObserver?: unknown }).ResizeObserver ??= class {
  observe(): void {}
  unobserve(): void {}
  disconnect(): void {}
};
afterEach(() => {
  vi.unstubAllGlobals();
  document.body.innerHTML = '';
});

const lido = {
  id: 1,
  unidade: 3,
  unidadeNome: 'UTI SINTÉTICA',
  setor: 'UTI SINTÉTICA',
  data: '2026-10-31',
  turno: 'manha',
  fonte: 'informada',
  calculo: { totalHoras: 20, totalProfissionais: 4, enfermeiros: 2, tecnicos: 2, coberturaSugerida: 1 },
  calculadoPor: 'SINT.GESTOR',
  calculadoEm: '2026-10-31T10:00',
};
async function abrir(setorLivre: boolean) {
  const apoio = {
    hoje: '2026-10-31',
    unidades: [{ codigo: 3, rotulo: 'UTI SINTÉTICA' }],
    unidadesInternacao: [],
    minimoEnfermeiros: 6,
    setorLivre,
    gravacao: { ligada: true, motivo: null },
    acoes: { calcular: true, aplicarNaEscala: false, motivo: null },
  };
  vi.stubGlobal(
    'fetch',
    vi.fn(async (url: unknown) =>
      Response.json(String(url).includes('/dimensionamento/apoio') ? apoio : { itens: [lido] }),
    ),
  );
  const w = mount(DimensionamentoTela, {
    attachTo: document.body,
    global: {
      plugins: [
        criarI18n(mensagensWeb as unknown as Record<string, unknown>),
        { install: (app: App) => instalarUi(app, resolverMarca(undefined).pacote) },
        [VueQueryPlugin, { queryClient: new QueryClient({ defaultOptions: { queries: { retry: false } } }) }],
      ] as never,
      stubs: { RouterLink: true },
    },
  });
  await flushPromises();
  await vi.waitFor(() => expect(w.find('[data-testid="tabela-dimensionamentos"]').exists()).toBe(true));
  return w;
}

it('sem setor livre: o campo some e o histórico mostra o setor uma vez só', async () => {
  const w = await abrir(false);
  expect(w.find('[data-testid="dim-unidade"]').exists()).toBe(true);
  expect(w.find('[data-testid="dim-setor"]').exists()).toBe(false);
  expect(w.find('[data-testid="tabela-dimensionamentos"] tbody td').text()).toBe('UTI SINTÉTICA');
  w.unmount();
});
it('com setor livre: o campo continua', async () => {
  const w = await abrir(true);
  expect(w.find('[data-testid="dim-setor"]').exists()).toBe(true);
  w.unmount();
});
