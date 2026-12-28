// @vitest-environment jsdom
// Ficha do título a receber (07-FIN, dados sintéticos, API simulada): cancelar o título termina com a mensagem de
// sucesso. O título cancelado não é mais lido pelo servidor, e essa releitura não pode virar erro na tela.
import { criarI18n, instalarUi, resolverMarca } from '@sgh/ui';
import { QueryClient, VueQueryPlugin } from '@tanstack/vue-query';
import { flushPromises, mount } from '@vue/test-utils';
import { afterEach, expect, it, vi } from 'vitest';
import { type App, computed, ref } from 'vue';
import { mensagensWeb } from '../../../i18n/pt-BR.js';
import TituloReceberTela from './TituloReceberTela.vue';

vi.mock('../usar-financeiro.js', async (original) => ({
  ...(await original<typeof import('../usar-financeiro.js')>()),
  usarFinanceiro: () => ({
    apoio: { data: ref({ hoje: '2026-12-28', contas: [], formasPagamento: [] }) },
    pode: () => true,
    tem: () => true,
    motivo: () => null,
    gravacao: { data: computed(() => null) },
    motivoFuncionalidade: () => null,
  }),
}));

window.matchMedia ??= ((media: string) => ({
  matches: false,
  media,
  addEventListener: () => undefined,
  removeEventListener: () => undefined,
})) as unknown as typeof window.matchMedia;

const json = (c: unknown, status = 200) =>
  new Response(JSON.stringify(c), { status, headers: { 'content-type': 'application/json' } });

afterEach(() => {
  vi.unstubAllGlobals();
  document.body.innerHTML = '';
});

it('cancelar o título mostra o resultado e não relê o título que saiu das leituras', async () => {
  const MENSAGEM = 'Título cancelado: a conta do paciente pode ser reaberta ou cobrada de novo.';
  let cancelado = false;
  const leituras: string[] = [];
  vi.stubGlobal(
    'fetch',
    vi.fn(async (url: string, init?: RequestInit) => {
      const u = String(url);
      if (init?.method === 'POST') {
        expect(u).toContain('/estornos/titulo-receber/7/cancelar');
        cancelado = true;
        return json({ mensagem: MENSAGEM, repetida: false, avisos: [] });
      }
      if (!u.includes('/receber/titulos/7')) return json([]);
      leituras.push(u);
      if (cancelado)
        return json({ type: 'nao-encontrado', title: 'Título não encontrado', status: 404 }, 404);
      return json({
        id: 7,
        devedor: 'E',
        nome: 'Paciente Sintético',
        documento: 965004,
        vencimento: '2026-12-31',
        valor: 1000,
        recebido: 0,
        saldo: 1000,
        situacao: 'aberto',
        versao: 'v0000000001',
        contasLigadas: [],
      });
    }),
  );
  const w = mount(TituloReceberTela, {
    props: { id: '7' },
    global: {
      plugins: [
        criarI18n(mensagensWeb as unknown as Record<string, unknown>),
        { install: (app: App) => instalarUi(app, resolverMarca(undefined).pacote) },
        [VueQueryPlugin, { queryClient: new QueryClient({ defaultOptions: { queries: { retry: false } } }) }],
      ],
      stubs: { RouterLink: true, GlosaDoTitulo: true, PortadorDoTitulo: true, RetencaoSofridaTitulo: true },
    },
    attachTo: document.body,
  });
  await flushPromises();
  await w.get('[data-testid="bdt-cancelar-titulo"]').trigger('click');
  await w.get('[data-testid="bdt-motivo"]').setValue('Conta cobrada a mais');
  await w.get('[data-testid="bdt-confirmar"]').trigger('submit');
  await flushPromises();
  await flushPromises();
  expect(cancelado).toBe(true);
  expect(w.text()).toContain(MENSAGEM);
  expect(w.text()).not.toContain('não encontrado');
  expect(w.find('[data-testid="trd-resumo"]').exists()).toBe(false);
  expect(w.find('[data-testid="trd-baixa"]').exists()).toBe(false);
  expect(leituras).toHaveLength(1);
  w.unmount();
});
