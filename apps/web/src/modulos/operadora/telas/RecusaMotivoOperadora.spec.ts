// @vitest-environment jsdom
// Recusa de negócio nas telas da operadora: o 409 com `codigo` mostra o motivo que a regra do domínio escreveu
// (`detail`), não só o título genérico "Operação recusada"; fora da recusa, a tela mostra o título pt-BR da casca e
// nunca o detail, o título técnico do servidor nem a mensagem do navegador. Dados SINTÉTICOS; a API é simulada.
import { criarI18n, instalarUi, resolverMarca } from '@sgh/ui';
import { QueryClient, VueQueryPlugin } from '@tanstack/vue-query';
import { flushPromises, mount } from '@vue/test-utils';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import type { App } from 'vue';
import { ErroApi } from '../../../casca/erros/problem-details.js';
import { mensagensWeb } from '../../../i18n/pt-BR.js';
import DeclaracoesAnsTela from './DeclaracoesAnsTela.vue';
import ProvisoesTecnicasTela from './ProvisoesTecnicasTela.vue';

const apoio = vi.hoisted(() => ({ lerApoioAns: vi.fn() }));
vi.mock('../api-ans.js', () => apoio);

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
const montar = (tela: unknown) =>
  mount(tela as never, {
    global: {
      plugins: [
        criarI18n(mensagensWeb as unknown as Record<string, unknown>),
        ui,
        [VueQueryPlugin, { queryClient: new QueryClient({ defaultOptions: { queries: { retry: false } } }) }],
      ] as never,
      stubs: { RouterLink: { template: '<a><slot /></a>' } },
    },
  });

const DETALHE = 'detalhe técnico sintético do servidor (pilha e tabela)';
const MOTIVO = 'A operadora sintética está com o registro suspenso.';
const recusa = () =>
  new ErroApi(
    {
      type: 'recusa',
      title: 'Operação recusada',
      status: 409,
      detail: MOTIVO,
      codigo: 'registro_suspenso',
    } as never,
    409,
  );

beforeEach(() => {
  // As demais leituras da tela ficam pendentes: só a recusa simulada chega ao aviso de erro.
  vi.stubGlobal(
    'fetch',
    vi.fn(() => new Promise(() => undefined)),
  );
});
afterEach(() => {
  vi.unstubAllGlobals();
  apoio.lerApoioAns.mockReset();
});

describe('telas da operadora: motivo da recusa de negócio', () => {
  it.each([
    ['DeclaracoesAnsTela', DeclaracoesAnsTela, 'decl-erro'],
    ['ProvisoesTecnicasTela', ProvisoesTecnicasTela, 'prov-erro'],
  ])('%s mostra o motivo escrito pelo domínio no 409 com código', async (_nome, tela, id) => {
    apoio.lerApoioAns.mockRejectedValue(recusa());
    const w = montar(tela);
    await flushPromises();
    const texto = w.find(`[data-testid="${id}"]`).text();
    expect(texto).toContain(MOTIVO);
    expect(texto).not.toContain('Operação recusada');
  });

  it('o 409 sem código não é recusa de negócio: mostra o título pt-BR, não o detail', async () => {
    apoio.lerApoioAns.mockRejectedValue(
      new ErroApi({ type: 'about:blank', title: 'Conflict', status: 409, detail: DETALHE } as never, 409),
    );
    const w = montar(DeclaracoesAnsTela);
    await flushPromises();
    const texto = w.find('[data-testid="decl-erro"]').text();
    expect(texto).not.toContain(DETALHE);
    expect(texto).not.toContain('Conflict');
    expect(texto).toContain('O registro foi alterado em outro lugar');
  });

  it('o 500 com detail mostra o título pt-BR, sem o detail nem o título técnico', async () => {
    apoio.lerApoioAns.mockRejectedValue(
      new ErroApi(
        { type: 'about:blank', title: 'Internal Server Error', status: 500, detail: DETALHE } as never,
        500,
      ),
    );
    const w = montar(ProvisoesTecnicasTela);
    await flushPromises();
    const texto = w.find('[data-testid="prov-erro"]').text();
    expect(texto).not.toContain(DETALHE);
    expect(texto).not.toContain('Internal Server Error');
    expect(texto).toContain('Algo deu errado');
  });

  it('a falha de rede mostra texto pt-BR, não a mensagem técnica do navegador', async () => {
    apoio.lerApoioAns.mockRejectedValue(new TypeError('Failed to fetch'));
    const w = montar(DeclaracoesAnsTela);
    await flushPromises();
    const texto = w.find('[data-testid="decl-erro"]').text();
    expect(texto).not.toContain('Failed to fetch');
    expect(texto).toContain('Sem conexão com o servidor');
  });

  it('o erro inesperado fora da API não expõe a mensagem técnica', async () => {
    apoio.lerApoioAns.mockRejectedValue(new Error('falha sintética'));
    const w = montar(DeclaracoesAnsTela);
    await flushPromises();
    const texto = w.find('[data-testid="decl-erro"]').text();
    expect(texto).not.toContain('falha sintética');
    expect(texto).toContain('Algo deu errado');
  });
});
