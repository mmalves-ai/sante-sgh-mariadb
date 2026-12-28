// @vitest-environment jsdom
// Consulta de catálogos: só as tabelas que o banco do hospital tem aparecem para escolher (a que falta dava "não
// encontrado" ao abrir a tela).
import { VueQueryPlugin } from '@tanstack/vue-query';
import { flushPromises, mount } from '@vue/test-utils';
import { afterEach, expect, it, vi } from 'vitest';
import { ref } from 'vue';

vi.mock('vue-i18n', async (o) => ({
  ...(await o<object>()),
  useI18n: () => ({ t: (k: string) => k, locale: ref('pt-BR') }),
}));
const consultar = vi.fn(async (entidade: string) => ({
  entidade,
  titulo: entidade,
  colunas: [],
  itens: [],
  total: 0,
  pagina: 0,
  porPagina: 50,
}));
let entidades: string[] | null = null;
vi.mock('./api-catalogos.js', () => ({
  buscarEntidadesConsultaveis: async () => ({ entidades }),
  buscarPainel: async () => ({ catalogos: [] }),
  consultarCatalogo: (e: string) => consultar(e),
}));
const { default: Tela } = await import('./telas/ConsultaCatalogoTela.vue');
const montar = (grupo: string) =>
  mount(Tela, {
    props: { grupo },
    global: { plugins: [VueQueryPlugin], stubs: { RouterLink: true, SanteSelecao: true, SanteBotao: true } },
  });
afterEach(() => consultar.mockClear());

it('abre na primeira tabela que existe no banco, sem pedir a que falta', async () => {
  entidades = ['tissTipoGuia'];
  montar('tuss');
  await flushPromises();
  expect(consultar.mock.calls.map((c) => c[0])).toEqual(['tissTipoGuia']);
});

it('sem nenhuma tabela da lista, a tela diz isso e nada é pedido', async () => {
  entidades = [];
  const w = montar('tuss');
  await flushPromises();
  expect(w.find('[data-testid="consulta-sem-tabela"]').exists()).toBe(true);
  expect(consultar).not.toHaveBeenCalled();
});
