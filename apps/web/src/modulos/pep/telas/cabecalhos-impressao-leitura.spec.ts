// @vitest-environment jsdom
// Cabeçalhos de impressão: a falha da leitura aparece como erro, nunca como "nenhuma regra cadastrada"; a mensagem de
// lista vazia só vale quando o servidor respondeu sem regras. Dados SINTÉTICOS; o fetch é simulado.
import { criarI18n, instalarUi, resolverMarca } from '@sgh/ui';
import { QueryClient, VueQueryPlugin } from '@tanstack/vue-query';
import { flushPromises, mount } from '@vue/test-utils';
import { afterEach, describe, expect, it, vi } from 'vitest';
import type { App } from 'vue';
import { mensagensWeb } from '../../../i18n/pt-BR.js';
import CabecalhosImpressaoTela from './CabecalhosImpressaoTela.vue';

const ui = { install: (app: App) => instalarUi(app, resolverMarca(undefined).pacote) };
const json = (corpo: unknown, status = 200) =>
  new Response(JSON.stringify(corpo), { status, headers: { 'content-type': 'application/json' } });

async function montar(lista: () => Response) {
  vi.stubGlobal(
    'fetch',
    vi.fn(async (alvo: string | URL | Request) => {
      const url = String(alvo instanceof Request ? alvo.url : alvo);
      return url.includes('/previa') ? json({ regra: null, linhas: [], rodape: [] }) : lista();
    }),
  );
  const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  const tela = mount(CabecalhosImpressaoTela, {
    global: { plugins: [criarI18n(mensagensWeb), ui, [VueQueryPlugin, { queryClient }]] },
  });
  await flushPromises();
  await vi.waitFor(() => expect(tela.text()).not.toContain('Carregando'));
  return tela;
}
const tem = (tela: Awaited<ReturnType<typeof montar>>, id: string) =>
  tela.find(`[data-testid="${id}"]`).exists();

afterEach(() => vi.unstubAllGlobals());

describe('leitura dos cabeçalhos de impressão', () => {
  const falhas: [string, () => Response][] = [
    ['403', () => json({ title: 'Sem permissão', status: 403 }, 403)],
    ['500', () => json({ title: 'Falha', status: 500 }, 500)],
    [
      'queda da rede',
      () => {
        throw new TypeError('Failed to fetch');
      },
    ],
  ];
  it.each(falhas)('com %s mostra o erro e não afirma que não há regra', async (_nome, lista) => {
    const tela = await montar(lista);
    expect(tem(tela, 'mensagem-erro')).toBe(true);
    expect(tem(tela, 'cabecalhos-vazio')).toBe(false);
    expect(tem(tela, 'cabecalhos-lista')).toBe(false);
  });

  it('com resposta sem regras mostra a mensagem de lista vazia, sem erro', async () => {
    const tela = await montar(() => json({ regras: [], opcoes: { tiposDocumento: [] } }));
    expect(tem(tela, 'cabecalhos-vazio')).toBe(true);
    expect(tem(tela, 'mensagem-erro')).toBe(false);
  });
});
