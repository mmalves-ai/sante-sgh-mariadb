// @vitest-environment jsdom
// Convenção única do subitem (correção do índice de domínios): a API devolve no índice a CHAVE do subitem
// (`SubitemDominio`, ex.: 'prescricaoLocais'), e as telas de grupo e de índice filtram pela mesma chave — antes
// comparavam com a identificação do item de menu (SUBITENS_DOMINIOS[chave]) e mostravam "nenhum domínio" a quem lia.
// Dados SINTÉTICOS; o fetch é simulado.
import { criarI18n, instalarUi, resolverMarca } from '@sgh/ui';
import { QueryClient, VueQueryPlugin } from '@tanstack/vue-query';
import { flushPromises, mount } from '@vue/test-utils';
import { afterEach, describe, expect, it, vi } from 'vitest';
import type { App } from 'vue';
import { mensagensWeb } from '../../../i18n/pt-BR.js';
import DominiosIndiceTela from './DominiosIndiceTela.vue';
import GrupoDominiosTela from './GrupoDominiosTela.vue';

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
const montar = (tela: unknown, props: Record<string, unknown>) =>
  mount(tela as never, {
    props: props as never,
    global: {
      plugins: [
        criarI18n(mensagensWeb as unknown as Record<string, unknown>),
        ui,
        [VueQueryPlugin, { queryClient: new QueryClient({ defaultOptions: { queries: { retry: false } } }) }],
      ] as never,
      stubs: {
        RouterLink: { props: ['to'], template: '<a :href="to"><slot /></a>' },
        DominioTela: {
          props: ['modulo', 'recurso'],
          template: '<div data-testid="dominio-aberto">{{ modulo }}.{{ recurso }}</div>',
        },
        ConsultaTela: true,
      },
    },
  });

const dominio = (recurso: string, subitem: string, plural: string) => ({
  modulo: 'pep',
  recurso,
  rotulo: { singular: plural, plural },
  subitem,
  rota: `/cadastros/dominios/pep/${recurso}`,
  natureza: 'editavel',
  permitidas: ['ler'],
});
const INDICE = {
  dominios: [
    dominio('localAssistencia', 'prescricaoLocais', 'Locais de assistência'),
    dominio('tipoInteracao', 'prescricaoInteracoes', 'Tipos de interação'),
  ],
};

function simular() {
  vi.stubGlobal(
    'fetch',
    vi.fn(async (url: string) => {
      const u = String(url);
      const corpo = u.startsWith('/api/cadastros/dominios') ? INDICE : { consultas: [] };
      return new Response(JSON.stringify(corpo), {
        status: 200,
        headers: { 'content-type': 'application/json' },
      });
    }),
  );
}
afterEach(() => vi.unstubAllGlobals());

describe('subitem do índice de domínios: a chave, nos dois lados', () => {
  it('tela de grupo (Locais de assistência) mostra o domínio da chave prescricaoLocais e só ele', async () => {
    simular();
    const w = montar(GrupoDominiosTela, { subitem: 'prescricaoLocais' });
    await flushPromises();
    await flushPromises();
    expect(w.text()).not.toContain('Nenhum cadastro disponível para o seu perfil neste grupo');
    expect(w.get('[data-testid="dominio-aberto"]').text()).toBe('pep.localAssistencia');
    expect(w.text()).not.toContain('Tipos de interação');
  });

  it('tela de grupo de outro subitem não pega o domínio de prescricaoLocais', async () => {
    simular();
    const w = montar(GrupoDominiosTela, { subitem: 'clinicos' });
    await flushPromises();
    await flushPromises();
    expect(w.find('[data-testid="dominio-aberto"]').exists()).toBe(false);
  });

  it('índice agrupa pela chave: cada domínio no seu grupo', async () => {
    simular();
    const w = montar(DominiosIndiceTela, {});
    await flushPromises();
    await flushPromises();
    expect(
      w
        .get('[data-testid="grupo-prescricaoLocais"]')
        .find('[data-testid="dominio-pep.localAssistencia"]')
        .exists(),
    ).toBe(true);
    expect(
      w
        .get('[data-testid="grupo-prescricaoInteracoes"]')
        .find('[data-testid="dominio-pep.tipoInteracao"]')
        .exists(),
    ).toBe(true);
    expect(
      w.get('[data-testid="grupo-clinicos"]').find('[data-testid="dominio-pep.localAssistencia"]').exists(),
    ).toBe(false);
  });

  it('índice com subitem: só o grupo pedido, com o domínio', async () => {
    simular();
    const w = montar(DominiosIndiceTela, { subitem: 'prescricaoLocais' });
    await flushPromises();
    await flushPromises();
    expect(w.findAll('section[data-testid^="grupo-"]')).toHaveLength(1);
    expect(w.find('[data-testid="dominio-pep.localAssistencia"]').exists()).toBe(true);
  });
});
