// @vitest-environment jsdom
// Devolução da saída: a gravação identifica a saída pelo id do documento, como o contrato da API pede (antes ia o
// número com o ano e o mês, e toda devolução era recusada). Dados SINTÉTICOS; o fetch é simulado.
import { criarI18n, instalarUi, resolverMarca } from '@sgh/ui';
import { QueryClient, VueQueryPlugin } from '@tanstack/vue-query';
import { flushPromises, mount } from '@vue/test-utils';
import { afterEach, describe, expect, it, vi } from 'vitest';
import type { App } from 'vue';
import { esquemaRegistrarDevolucao } from '@sgh/contratos';
import { mensagensWeb } from '../../i18n/pt-BR.js';
import DevolucoesTela from './telas/DevolucoesTela.vue';

vi.mock('../../casca/sessao/pode.js', async (original) => ({
  ...(await original<Record<string, unknown>>()),
  pode: () => true,
}));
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

describe('devolução da saída', () => {
  it('envia o id da saída aberta, no formato do contrato', async () => {
    const enviados: unknown[] = [];
    vi.stubGlobal(
      'fetch',
      vi.fn(async (url: string, o?: RequestInit) => {
        let corpo: unknown = { itens: [], pagina: 1, cortada: false };
        if (o?.method === 'POST') {
          enviados.push(JSON.parse(String(o.body)));
          corpo = {};
        } else if (String(url).endsWith('/suprimentos/gravacao'))
          corpo = {
            funcionalidades: {},
            operacoes: { 'suprimentos.registrarDevolucao': { ligada: true, motivo: null } },
          };
        else if (String(url).includes('/documentos/saida/'))
          corpo = {
            tipo: 'saida',
            id: 1028,
            chave: { ano: 2026, mes: 12, doc: 2 },
            data: '2026-12-28',
            hora: '10:00',
            local: 10,
            localNome: 'Farmácia',
            localDestino: null,
            destino: 1,
            centroCusto: 1,
            consolidado: true,
            usuario: 'SINT.ALMOXARIFE',
            itens: 1,
            valor: 5,
            paciente: null,
            nota: null,
            observacao: '',
            itensDetalhe: [
              {
                id: 1029,
                seq: 1,
                item: 5003,
                nome: 'Dipirona',
                quantidade: 2,
                valor: 5,
                consolidado: true,
                lotes: [{ id: 1030, lote: 'DIP-A1', validade: '2028-01-31', quantidade: 2 }],
                devolvido: 0,
              },
            ],
            ocorrencias: [],
          };
        return new Response(JSON.stringify(corpo), {
          status: 200,
          headers: { 'content-type': 'application/json' },
        });
      }),
    );
    const w = mount(DevolucoesTela, {
      global: {
        plugins: [
          criarI18n(mensagensWeb as unknown as Record<string, unknown>),
          ui,
          [
            VueQueryPlugin,
            { queryClient: new QueryClient({ defaultOptions: { queries: { retry: false } } }) },
          ],
        ] as never,
        stubs: { RouterLink: { template: '<a><slot /></a>' } },
      },
    });
    await flushPromises();
    await w.get('[data-testid="dev-doc"]').setValue('2');
    await w.get('[data-testid="dev-abrir"]').trigger('click');
    await flushPromises();
    await w.get('[data-testid="dev-qtde-5003"]').setValue('1');
    await w.get('[data-testid="dev-lote-5003-DIP-A1"]').setValue('1');
    expect(w.find('[data-testid="dev-gravar"]').exists()).toBe(true);
    await w.get('form').trigger('submit');
    await flushPromises();
    expect(enviados).toEqual([
      {
        saida: 1028,
        local: 10,
        itens: [
          { lancamentoSaida: 1029, item: 5003, quantidade: 1, lotes: [{ loteSaida: 1030, quantidade: 1 }] },
        ],
      },
    ]);
    expect(esquemaRegistrarDevolucao.safeParse(enviados[0]).success).toBe(true);
  });
});
