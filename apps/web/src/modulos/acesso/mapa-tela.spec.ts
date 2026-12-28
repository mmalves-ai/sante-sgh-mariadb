// @vitest-environment jsdom
// "Permissões, menus e papéis SBIS": a ação fora de uso aparece com o motivo que a API manda, ao lado da permissão
// (antes a tela só mostrava o motivo quando não havia permissão, e no modelo próprio toda ação tem uma).
import { criarI18n, instalarUi, resolverMarca, SanteSelecao } from '@sgh/ui';
import { QueryClient, VueQueryPlugin } from '@tanstack/vue-query';
import { flushPromises, mount } from '@vue/test-utils';
import { afterEach, describe, expect, it, vi } from 'vitest';
import type { App } from 'vue';
import { mensagensWeb } from '../../i18n/pt-BR.js';
import MapaPermissoesTela from './telas/MapaPermissoesTela.vue';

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
const ui = { install: (app: App) => instalarUi(app, resolverMarca(undefined).pacote) };
const no = (opcao: number, permissao: string | null, exclusao: string | null) => ({
  opcao,
  pai: null,
  nivel: 1,
  titulo: `Ação sintética ${opcao}`,
  permissao,
  exclusao,
});

afterEach(() => vi.unstubAllGlobals());

describe('mapa de permissões', () => {
  it('mostra a permissão de cada ação e o motivo da que está fora de uso', async () => {
    vi.stubGlobal('fetch', async () => ({
      ok: true,
      status: 200,
      headers: new Headers({ 'content-type': 'application/json' }),
      json: async () => ({
        modulos: [{ id: 1, nome: 'pep', sistema: 'SGH', opcoes: 3 }],
        nos: [no(1, 'pep.a.ler', null), no(2, 'pep.b.ler', 'Ação inativa no catálogo'), no(3, null, null)],
      }),
    }));
    const w = mount(MapaPermissoesTela, {
      global: {
        plugins: [
          ui,
          criarI18n(mensagensWeb),
          [
            VueQueryPlugin,
            { queryClient: new QueryClient({ defaultOptions: { queries: { retry: false } } }) },
          ],
        ],
      },
    });
    await flushPromises();
    // O módulo que só tem o prefixo do código aparece com o nome dele, não com a sigla.
    expect((w.findComponent(SanteSelecao).props() as Record<string, unknown>)['opcoes']).toContainEqual({
      valor: '1',
      rotulo: 'Prontuário do paciente (SGH, 3)',
    });
    const linhas = w.findAll('[data-testid="arvore-mapa"] li').map((l) => l.text());
    expect(linhas[0]).toBe('Ação sintética 1pep.a.ler');
    expect(linhas[1]).toContain('pep.b.ler');
    expect(linhas[1]).toContain('Ação inativa no catálogo');
    expect(linhas[2]).toContain('sem permissão');
    w.unmount();
  });
});
