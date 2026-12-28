// @vitest-environment jsdom
// Telas do estoque para quem só consulta: sem erro inventado quando nada falhou e sem os botões que a API recusa (403).
// Com o direito que a API pede, os formulários aparecem. Dados SINTÉTICOS; o fetch é simulado.
import { criarI18n, instalarUi, resolverMarca } from '@sgh/ui';
import { QueryClient, VueQueryPlugin } from '@tanstack/vue-query';
import { flushPromises, mount } from '@vue/test-utils';
import { afterEach, describe, expect, it, vi } from 'vitest';
import type { App } from 'vue';
import { definirSessaoDaTela } from '../../casca/sessao/pode.js';
import { mensagensWeb } from '../../i18n/pt-BR.js';
import AtasEmpenhoTela from './telas/AtasEmpenhoTela.vue';
import ConferenciaRecebimentoTela from './telas/ConferenciaRecebimentoTela.vue';
import RomaneiosTela from './telas/RomaneiosTela.vue';

if (!window.matchMedia) {
  window.matchMedia = (consulta: string) =>
    ({
      matches: false,
      media: consulta,
      addEventListener: () => undefined,
      removeEventListener: () => undefined,
    }) as never;
}
const RESPOSTAS: Record<string, unknown> = {
  '/api/suprimentos/romaneios': {
    hoje: '2026-12-28',
    romaneios: [],
    motoristas: [],
    veiculos: [],
    transportadoras: [],
    transferencias: [],
    locais: [],
    saldos: [],
    destinos: [],
  },
  '/api/suprimentos/solicitacoes-compra-publica/apoio': { origens: [], locais: [], insumos: [] },
};

async function montar(tela: unknown, permissoes: string[]) {
  definirSessaoDaTela({ permissoes, escopos: undefined } as never);
  vi.stubGlobal(
    'fetch',
    vi.fn(async (url: string) => {
      const corpo = RESPOSTAS[new URL(String(url), 'http://x').pathname] ?? [];
      return new Response(JSON.stringify(corpo), {
        status: 200,
        headers: { 'content-type': 'application/json' },
      });
    }),
  );
  const w = mount(tela as never, {
    global: {
      plugins: [
        criarI18n(mensagensWeb as unknown as Record<string, unknown>),
        { install: (app: App) => instalarUi(app, resolverMarca(undefined).pacote) },
        [VueQueryPlugin, { queryClient: new QueryClient({ defaultOptions: { queries: { retry: false } } }) }],
      ] as never,
      stubs: { RouterLink: { template: '<a><slot /></a>' } },
    },
  });
  await flushPromises();
  return w;
}
const tem = (w: Awaited<ReturnType<typeof montar>>, id: string) => w.find(`[data-testid="${id}"]`).exists();

afterEach(() => {
  vi.unstubAllGlobals();
  definirSessaoDaTela(null);
});

describe('telas do estoque pelo direito de quem abre', () => {
  it('sem falha nenhuma, a tela não mostra aviso de erro', async () => {
    for (const tela of [AtasEmpenhoTela, ConferenciaRecebimentoTela, RomaneiosTela]) {
      const w = await montar(tela, []);
      expect(tem(w, 'mensagem-erro')).toBe(false);
      w.unmount();
    }
  });

  it('ata e empenho: registrar e solicitar só para quem conduz a licitação', async () => {
    const so = await montar(AtasEmpenhoTela, ['suprimentos.licitacao.ler']);
    for (const id of ['arp-nova', 'ade-nova', 'scf-nova']) expect(tem(so, id), id).toBe(false);
    so.unmount();
    const com = await montar(AtasEmpenhoTela, [
      'suprimentos.licitacao.ler',
      'suprimentos.licitacao.conduzir',
    ]);
    for (const id of ['arp-nova', 'ade-nova', 'scf-nova']) expect(tem(com, id), id).toBe(true);
  });

  it('conferência do recebimento: o formulário só para quem registra a nota', async () => {
    const so = await montar(ConferenciaRecebimentoTela, ['suprimentos.nota.ler']);
    expect(tem(so, 'conf-form')).toBe(false);
    so.unmount();
    expect(tem(await montar(ConferenciaRecebimentoTela, ['suprimentos.nota.registrar']), 'conf-form')).toBe(
      true,
    );
  });

  it('romaneio: editar o motorista não pede o CPF de novo e não manda nome nem CPF', async () => {
    const painel = RESPOSTAS['/api/suprimentos/romaneios'] as Record<string, unknown>;
    painel['motoristas'] = [
      {
        id: 7,
        versao: 3,
        nome: 'Motorista Sintético',
        tipoVinculo: 'proprio',
        transportadora: null,
        numeroHabilitacao: '12345678900',
        categorias: ['b'],
        vencimentoHabilitacao: '2028-02-29',
        habilitacaoVencida: false,
        transportaControlado: false,
        situacao: 'ativo',
        motivoInativacao: null,
      },
    ];
    const w = await montar(RomaneiosTela, ['suprimentos.transferencia.enviar']);
    await w.find('[data-testid="romaneio-aba-motoristas"]').trigger('click');
    await w
      .findAll('button')
      .find((x) => x.text() === 'Editar')!
      .trigger('click');
    expect(w.find('[data-testid="mot-nome"]').attributes('disabled')).toBeDefined();
    expect(w.find('[data-testid="mot-gravar"]').attributes('disabled')).toBeUndefined();
    await w.find('[data-testid="romaneio-form-motorista"]').trigger('submit');
    await flushPromises();
    const envio = vi.mocked(fetch).mock.calls.find(([url]) => String(url).endsWith('/motoristas/7'));
    const corpo = JSON.parse(String(envio?.[1]?.body)) as Record<string, unknown>;
    expect(corpo).toMatchObject({ versao: 3, vencimentoHabilitacao: '2028-02-29' });
    expect(Object.keys(corpo)).not.toContain('cpf');
    expect(Object.keys(corpo)).not.toContain('nome');
    painel['motoristas'] = [];
  });

  it('romaneio: cadastro de motorista e veículo só para quem envia transferência', async () => {
    for (const [permissao, esperado] of [
      ['suprimentos.transferencia.ler', false],
      ['suprimentos.transferencia.enviar', true],
    ] as const) {
      const w = await montar(RomaneiosTela, [permissao]);
      for (const [aba, form] of [
        ['motoristas', 'romaneio-form-motorista'],
        ['veiculos', 'romaneio-form-veiculo'],
      ] as const) {
        await w.find(`[data-testid="romaneio-aba-${aba}"]`).trigger('click');
        expect(tem(w, form), `${permissao} ${form}`).toBe(esperado);
      }
      w.unmount();
    }
  });
});
