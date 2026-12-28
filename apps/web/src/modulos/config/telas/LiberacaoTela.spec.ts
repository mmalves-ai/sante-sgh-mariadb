// @vitest-environment jsdom
// Chaves de liberação: reverter o desligamento de uma chave volta a ligar e, com alerta, o servidor pede a confirmação.
// O alerta, a confirmação e o motivo aparecem mesmo com "Desligar" marcado, e a segunda reversão leva o motivo.
import { criarI18n, instalarUi, resolverMarca } from '@sgh/ui';
import { QueryClient, VueQueryPlugin } from '@tanstack/vue-query';
import { flushPromises, mount } from '@vue/test-utils';
import { afterEach, describe, expect, it, vi } from 'vitest';
import type { App } from 'vue';
import { mensagensWeb } from '../../../i18n/pt-BR.js';
import LiberacaoTela from './LiberacaoTela.vue';

if (!window.matchMedia)
  window.matchMedia = (consulta: string) =>
    ({
      matches: false,
      media: consulta,
      addEventListener: () => undefined,
      removeEventListener: () => undefined,
    }) as unknown as MediaQueryList;
afterEach(() => vi.unstubAllGlobals());
const ui = { install: (app: App) => instalarUi(app, resolverMarca(undefined).pacote) };
const ALERTA = 'Nenhuma unidade tem a prescrição eletrônica em uso.';
const resposta = (corpo: unknown, status = 200) =>
  new Response(JSON.stringify(corpo), {
    status,
    headers: { 'content-type': status < 400 ? 'application/json' : 'application/problem+json' },
  });

describe('chaves de liberação: reverter um desligamento com alerta', () => {
  it('mostra o alerta, pede a confirmação e o motivo, e só então reverte', async () => {
    const reversoes: Record<string, unknown>[] = [];
    vi.stubGlobal(
      'fetch',
      vi.fn(async (url: string, init?: RequestInit) => {
        const corpo = init?.body ? (JSON.parse(String(init.body)) as Record<string, unknown>) : {};
        if (String(url).endsWith('/reverter')) {
          reversoes.push(corpo);
          return corpo['motivoConfirmacao']
            ? resposta({ lote: '8', alteradas: 1, destino: 'legado' })
            : resposta(
                {
                  type: 'urn:sgh:problema:recusa-de-negocio',
                  title: 'Confira',
                  status: 409,
                  detail: ALERTA,
                  confirmavel: true,
                },
                409,
              );
        }
        if (init?.method === 'POST') return resposta({ lote: '7', alteradas: 1, destino: 'legado' });
        return resposta({
          estabelecimento: 'pc',
          destino: 'legado',
          funcionalidades: [
            {
              tipo: 'recurso',
              chave: 'suprimentos.dispensacao',
              titulo: 'Dispensação',
              descricao: 'Dispensação',
              marco: null,
              estadoCatalogo: null,
              ligadaNoEstabelecimento: true,
              chaves: [],
              prerequisitos: [],
              podeLigar: true,
              motivoBloqueio: null,
              alerta: null,
            },
          ],
        });
      }),
    );
    const w = mount(LiberacaoTela, {
      global: {
        plugins: [
          criarI18n(mensagensWeb as unknown as Record<string, unknown>),
          ui,
          [
            VueQueryPlugin,
            { queryClient: new QueryClient({ defaultOptions: { queries: { retry: false } } }) },
          ],
        ] as never,
      },
    });
    await flushPromises();
    await w.get('[data-testid="abrir-suprimentos.dispensacao"]').trigger('click');
    // A chave está ligada: o formulário abre em "Desligar".
    await w.get('[data-testid="form-liberacao"] form').trigger('submit');
    await flushPromises();
    const reverter = async () => {
      await w.get('[data-testid="liberacao-reverter"]').trigger('click');
      await flushPromises();
    };
    await reverter();
    expect(w.get('[data-testid="alerta-liberacao"]').text()).toContain(ALERTA);
    expect(w.get('[data-testid="recusa-liberacao"]').text()).toContain('Reverter vai ligar de novo');
    // Sem confirmar, nem chega ao servidor.
    await reverter();
    expect(reversoes).toHaveLength(1);
    await w.get('[data-testid="alerta-confirmar"]').setValue(true);
    const motivo = w.get('[data-testid="alerta-motivo"]');
    await (motivo.element.tagName === 'INPUT' ? motivo : motivo.get('input')).setValue(
      'A equipe já foi treinada',
    );
    await reverter();
    expect(reversoes).toHaveLength(2);
    expect(reversoes[1]).toMatchObject({ motivoConfirmacao: 'A equipe já foi treinada' });
    expect(w.find('[data-testid="alerta-liberacao"]').exists()).toBe(false);
    expect(w.find('[data-testid="liberacao-reverter"]').exists()).toBe(false);
  });
});
