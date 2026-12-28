// @vitest-environment jsdom
// Guarda do prontuário: o botão "movimentar" segue a permissão da rota que ele chama. O descarte (operação que encerra
// a guarda) exige same.movimento.excluir; os demais movimentos, same.movimento.criar. Dados SINTÉTICOS; fetch simulado.
import { criarI18n, instalarUi, resolverMarca, SanteSelecao } from '@sgh/ui';
import { QueryClient, VueQueryPlugin } from '@tanstack/vue-query';
import { flushPromises, mount } from '@vue/test-utils';
import { afterEach, describe, expect, it, vi } from 'vitest';
import type { App } from 'vue';
import { definirSessaoDaTela } from '../../../casca/sessao/pode.js';
import { mensagensWeb } from '../../../i18n/pt-BR.js';
import SameGuardaTela from './SameGuardaTela.vue';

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

const operacao = (codigo: string, tipo: string, encerraGuarda: boolean) => ({
  codigo,
  descricao: codigo,
  tipo,
  sentido: 'saida',
  exigeDestino: false,
  exigePrevisaoRetorno: false,
  encerraGuarda,
});
const volume = {
  id: 7,
  numero: 1,
  matricula: null,
  tipoDocumento: { id: 1, descricao: 'Prontuário' },
  atendimento: null,
  situacao: 'arquivado',
  noLocal: true,
  local: { id: 1, caminho: 'Sala 1' },
  posicao: { linha: null, coluna: null },
  ondeEsta: 'Sala 1',
  previsaoRetorno: null,
  retornoAtrasado: false,
  extraviadoEm: null,
  guardaExterna: null,
  guardaDesde: null,
  prazoGuardaAnos: 20,
  versao: 1,
  movimentos: [],
};
const respostas: readonly (readonly [string, unknown])[] = [
  ['/operacoes', { itens: [operacao('SAIDA', 'saida', false), operacao('DESCARTE', 'descarte', true)] }],
  ['/apoio', { locais: [], setores: [], tiposDocumento: [] }],
  ['/deliberacoes', { itens: [] }],
  ['/busca', { paciente: 3, volume: 7 }],
  ['/pacientes/3/volumes', { itens: [volume] }],
];

afterEach(() => {
  vi.unstubAllGlobals();
  definirSessaoDaTela(null);
});

/** Em quais operações o botão aparece para quem tem estas permissões. */
async function botaoEm(permissoes: string[]): Promise<{ saida: boolean; descarte: boolean }> {
  vi.stubGlobal(
    'fetch',
    vi.fn(async (url: string) => {
      const corpo = respostas.find(([rota]) => String(url).includes(`/guarda${rota}`))?.[1];
      return new Response(JSON.stringify(corpo ?? {}), {
        status: corpo ? 200 : 404,
        headers: { 'content-type': 'application/json' },
      });
    }),
  );
  definirSessaoDaTela({ permissoes } as never);
  const w = mount(SameGuardaTela as never, {
    global: {
      plugins: [
        criarI18n(mensagensWeb as unknown as Record<string, unknown>),
        ui,
        [VueQueryPlugin, { queryClient: new QueryClient({ defaultOptions: { queries: { retry: false } } }) }],
      ] as never,
      stubs: { RouterLink: { template: '<a><slot /></a>' } },
    },
  });
  await w.find('form').trigger('submit');
  await flushPromises();
  await flushPromises();
  const comOperacao = async (codigo: string) => {
    const selecao = w
      .findAllComponents(SanteSelecao)
      .find((s) => (s.props() as { opcoes: { valor: string }[] }).opcoes.some((o) => o.valor === codigo));
    selecao!.vm.$emit('update:modelValue', codigo);
    await flushPromises();
    return w.find('[data-testid="guarda-movimentar"]').exists();
  };
  const r = { saida: await comOperacao('SAIDA'), descarte: await comOperacao('DESCARTE') };
  w.unmount();
  return r;
}

describe('o botão de movimentar o volume segue a permissão da rota', () => {
  it('só com criar: movimenta, mas não descarta', async () => {
    expect(await botaoEm(['same.movimento.ler', 'same.movimento.criar'])).toEqual({
      saida: true,
      descarte: false,
    });
  });
  it('só com excluir: descarta, mas não movimenta', async () => {
    expect(await botaoEm(['same.movimento.ler', 'same.movimento.excluir'])).toEqual({
      saida: false,
      descarte: true,
    });
  });
  it('só consulta: nenhum dos dois', async () => {
    expect(await botaoEm(['same.movimento.ler'])).toEqual({ saida: false, descarte: false });
  });
});
