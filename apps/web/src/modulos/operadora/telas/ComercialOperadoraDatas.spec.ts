// @vitest-environment jsdom
// Comercial da operadora: toda data da tela é campo de data (calendário, dd/mm/aaaa), não texto livre. Dados SINTÉTICOS.
import { criarI18n, instalarUi, resolverMarca } from '@sgh/ui';
import { flushPromises, mount } from '@vue/test-utils';
import { afterEach, describe, expect, it, vi } from 'vitest';
import type { App } from 'vue';
import { definirSessaoDaTela } from '../../../casca/sessao/pode.js';
import { mensagensWeb } from '../../../i18n/pt-BR.js';
import ComercialOperadoraTela from './ComercialOperadoraTela.vue';

vi.mock('../api-cobranca.js', async (original) => ({
  ...(await original<object>()),
  lerTelaCobranca: async () => ({
    operadoras: [{ id: 1, razaoSocial: 'Operadora Sintética', registroAns: '900001' }],
  }),
}));
vi.mock('../api-comercial.js', async (original) => ({
  ...(await original<object>()),
  // Painel sem nenhum cadastro: só os formulários interessam aqui.
  lerPainelComercial: async () => new Proxy({}, { get: (_, c) => (c === 'then' ? undefined : []) }),
}));

window.matchMedia ??= ((media: string) => ({
  matches: false,
  media,
  addEventListener: () => undefined,
  removeEventListener: () => undefined,
})) as never;
globalThis.ResizeObserver ??= class {
  observe(): void {}
  unobserve(): void {}
  disconnect(): void {}
} as never;
const ui = { install: (app: App) => instalarUi(app, resolverMarca(undefined).pacote) };
afterEach(() => definirSessaoDaTela(null));

const DATAS: Record<string, string[]> = {
  propostas: ['prop-data', 'pp-nascimento-1'],
  forca: ['eq-inicio'],
  regras: ['reg-inicio', 'reg-fim'],
  metas: ['meta-inicio', 'meta-fim'],
  campanhas: ['camp-inicio', 'camp-fim'],
  lotes: ['lote-inicio', 'lote-fim'],
};

describe('datas do comercial da operadora', () => {
  it('os onze campos usam o calendário e guardam AAAA-MM-DD', async () => {
    definirSessaoDaTela({
      permissoes: ['operadora.comercial.ler', 'operadora.comercial.registrar', 'operadora.comissao.apurar'],
    } as never);
    const w = mount(ComercialOperadoraTela as never, {
      global: {
        plugins: [criarI18n(mensagensWeb as unknown as Record<string, unknown>), ui] as never,
        stubs: { RouterLink: { template: '<a><slot /></a>' } },
      },
    });
    await flushPromises();
    for (const [aba, campos] of Object.entries(DATAS)) {
      await w.find(`[data-testid="aba-${aba}"]`).trigger('click');
      await flushPromises();
      for (const c of campos) {
        const campo = w.find(`[data-testid="${c}"] input`);
        expect(campo.exists(), c).toBe(true);
        expect(campo.attributes('type'), c).toBe('date');
        await campo.setValue('2028-02-29');
        expect((campo.element as HTMLInputElement).value, c).toBe('2028-02-29');
      }
    }
    w.unmount();
  });
});
