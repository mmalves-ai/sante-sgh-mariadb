// @vitest-environment jsdom
// Agenda nova sem categoria cadastrada: a tela explica o que falta e leva ao cadastro, em vez do formulário que não
// grava. Dados SINTÉTICOS; o fetch é simulado.
import { criarI18n, instalarUi, resolverMarca } from '@sgh/ui';
import { QueryClient, VueQueryPlugin } from '@tanstack/vue-query';
import { enableAutoUnmount, flushPromises, mount } from '@vue/test-utils';
import { afterEach, describe, expect, it, vi } from 'vitest';
import type { App } from 'vue';
import { createMemoryHistory, createRouter } from 'vue-router';
import { definirSessaoDaTela } from '../../casca/sessao/pode.js';
import { mensagensWeb } from '../../i18n/pt-BR.js';
import AgendasTela from './telas/AgendasTela.vue';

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
type Categorias = { codigo: number; nome: string }[];

async function montar(categorias: () => Categorias, permissoes: string[]) {
  const opcoes = () => ({
    convenios: [],
    especialidades: [],
    locais: [],
    unidades: [],
    novaAgenda: { categorias: categorias(), profissionais: [], setores: [] },
    motivosCancelamento: [],
    canais: [],
    motivosBloqueio: [],
    resultadosConfirmacao: [],
    hoje: '2026-10-21',
    agora: '07:00',
  });
  vi.stubGlobal(
    'fetch',
    vi.fn(async (url: string) => {
      const u = String(url);
      const corpo = u.includes('/opcoes')
        ? opcoes()
        : u.includes('/gravacao')
          ? {
              ligada: true,
              motivo: null,
              operacoes: { 'agenda.incluirAgenda': { pode: true, motivo: null } },
            }
          : { itens: [], total: 0, destino: 'legado' };
      return new Response(JSON.stringify(corpo), { headers: { 'content-type': 'application/json' } });
    }),
  );
  definirSessaoDaTela({ permissoes } as unknown as Parameters<typeof definirSessaoDaTela>[0]);
  const vazio = { template: '<div />' };
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [{ path: '/:p(.*)*', component: vazio }],
  });
  const w = mount(AgendasTela, {
    global: {
      plugins: [
        criarI18n(mensagensWeb as unknown as Record<string, unknown>),
        { install: (app: App) => instalarUi(app, resolverMarca(undefined).pacote) },
        [VueQueryPlugin, { queryClient: new QueryClient({ defaultOptions: { queries: { retry: false } } }) }],
        router,
      ] as never,
    },
  });
  await vi.waitFor(() => expect(w.find('[data-testid="agenda-nova-abrir"]').exists()).toBe(true));
  await flushPromises();
  return w;
}
const abrir = async (w: Awaited<ReturnType<typeof montar>>) => {
  await w.get('[data-testid="agenda-nova-abrir"]').trigger('click');
  await flushPromises();
};
const AVISO = '[data-testid="agenda-nova-sem-categoria"]';
const CAMPO = '[data-testid="agenda-nova-categoria"]';

afterEach(() => {
  vi.unstubAllGlobals();
  definirSessaoDaTela(null);
});
enableAutoUnmount(afterEach);

describe('Agendas: agenda nova sem categoria cadastrada', () => {
  it('quem cadastra vê o motivo e o atalho para o cadastro, sem o formulário', async () => {
    const w = await montar(() => [], ['config.dominio.ler', 'config.dominioAuxiliar.criar']);
    await abrir(w);
    expect(w.get(AVISO).text()).toContain('Nenhuma categoria de agenda');
    expect(w.get(`${AVISO} a`).attributes('href')).toBe('/cadastros/dominios/agenda/categoriaAgenda');
    expect(w.find(CAMPO).exists()).toBe(false);
  });

  it('quem não cadastra é orientado a pedir, sem atalho que daria recusa', async () => {
    const w = await montar(() => [], ['config.dominio.ler']);
    await abrir(w);
    expect(w.get(AVISO).text()).toContain('Peça a quem administra');
    expect(w.find(`${AVISO} a`).exists()).toBe(false);
  });

  it('a categoria cadastrada depois da primeira leitura aparece ao abrir o formulário', async () => {
    let lista: Categorias = [];
    const w = await montar(() => lista, []);
    lista = [{ codigo: 5, nome: 'Consultas' }];
    await abrir(w);
    await vi.waitFor(() => expect(w.find(CAMPO).exists()).toBe(true));
    expect(w.find(AVISO).exists()).toBe(false);
  });
});
