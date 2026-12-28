// @vitest-environment jsdom
// Aba "Registros clínicos" do painel de contas do banco. Dados SINTÉTICOS; o fetch é simulado.
import { type ImutabilidadeResposta, type Sessao } from '@sgh/contratos';
import { criarI18n, instalarUi, resolverMarca } from '@sgh/ui';
import { QueryClient, VueQueryPlugin } from '@tanstack/vue-query';
import { flushPromises, mount } from '@vue/test-utils';
import { afterEach, describe, expect, it, vi } from 'vitest';
import type { App, Component } from 'vue';
import { createMemoryHistory, createRouter } from 'vue-router';
import { mensagensWeb } from '../../i18n/pt-BR.js';
import { definirSessaoDaTela } from '../../casca/sessao/pode.js';
import ContasBancoTela from '../administracao/telas/ContasBancoTela.vue';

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

interface Pedido {
  metodo: string;
  url: string;
  corpo: unknown;
}
type Responder = (p: Pedido) => { status: number; corpo: unknown } | undefined;

function simular(responder: Responder): Pedido[] {
  const pedidos: Pedido[] = [];
  vi.stubGlobal(
    'fetch',
    vi.fn(async (url: string, init?: RequestInit) => {
      const p: Pedido = {
        metodo: init?.method ?? 'GET',
        url: String(url),
        corpo: init?.body ? JSON.parse(String(init.body)) : null,
      };
      pedidos.push(p);
      const r = responder(p) ?? { status: 404, corpo: { type: 'nao-encontrado', title: 'x', status: 404 } };
      return new Response(JSON.stringify(r.corpo), {
        status: r.status,
        headers: { 'content-type': r.status >= 400 ? 'application/problem+json' : 'application/json' },
      });
    }),
  );
  return pedidos;
}

const ui = { install: (app: App) => instalarUi(app, resolverMarca(undefined).pacote) };
async function montar(tela: Component) {
  const roteador = createRouter({
    history: createMemoryHistory(),
    routes: [{ path: '/:caminho(.*)*', component: { template: '<div />' } }],
  });
  await roteador.push('/');
  return mount(tela as never, {
    attachTo: document.body,
    global: {
      plugins: [
        criarI18n(mensagensWeb as unknown as Record<string, unknown>),
        ui,
        roteador,
        [VueQueryPlugin, { queryClient: new QueryClient({ defaultOptions: { queries: { retry: false } } }) }],
      ] as never,
      stubs: { RouterLink: { props: ['to'], template: '<a :href="to"><slot /></a>' } },
    },
  });
}

const comPermissoes = (permissoes: string[]) => definirSessaoDaTela({ permissoes } as unknown as Sessao);

afterEach(() => {
  vi.unstubAllGlobals();
  document.body.innerHTML = '';
  definirSessaoDaTela(null);
});

const imutabilidade: ImutabilidadeResposta = {
  hospital: 'aa',
  em: '2026-10-29T10:00:00.000Z',
  tabelasClinicas: { legado: 55, sgh: 14 },
  operacoesComDelete: [],
  planoComDelete: 0,
  excecoes: [{ tabela: 'SGH_PEP_FORMNOVO_CASO', motivo: 'casos de teste do formulário novo' }],
  titulares: [
    { titular: 'SGH_APP_SINT', doSante: true, tabelas: 69 },
    { titular: '(outras)', doSante: false, tabelas: '<5' },
  ],
  concessaoVigente: true,
};

describe('Contas do banco › Registros clínicos', () => {
  it('mostra quem ainda pode apagar registro clínico, o plano e as operações', async () => {
    comPermissoes(['acesso.contaBanco.ler']);
    const pedidos = simular((p) =>
      p.url.endsWith('/contas-banco/imutabilidade') ? { status: 200, corpo: imutabilidade } : undefined,
    );
    const w = await montar(ContasBancoTela);
    await flushPromises();
    await w.get('[data-testid="contas-aba-imutabilidade"]').trigger('click');
    await flushPromises();
    expect(pedidos.some((p) => p.url.endsWith('/imutabilidade'))).toBe(true);
    expect(w.get('[data-testid="imutabilidade-tabelas"]').text()).toBe(
      'Tabelas clínicas: 55 do prontuário e 14 do Sante.',
    );
    expect(w.get('[data-testid="imutabilidade-concessao"]').text()).toContain('ainda pode apagar');
    const tit = w.get('[data-testid="imutabilidade-titulares"]').text();
    expect(tit).toContain('SGH_APP_SINT');
    expect(tit).toContain('Demais contas (somadas, sem nome)');
    expect(w.get('[data-testid="imutabilidade-plano"]').text()).toContain('Nenhum');
    expect(w.find('[data-testid="imutabilidade-operacoes-nenhuma"]').exists()).toBe(true);
  });
});
