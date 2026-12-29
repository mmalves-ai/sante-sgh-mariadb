// @vitest-environment jsdom
// Depois das 21 h de Brasília o dia em UTC já é o seguinte: o prontuário usa o dia do estabelecimento. Dados SINTÉTICOS.
import { criarI18n, instalarUi, resolverMarca } from '@sgh/ui';
import { QueryClient, VueQueryPlugin } from '@tanstack/vue-query';
import { flushPromises, mount } from '@vue/test-utils';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import type { App } from 'vue';
import { definirSessaoDaTela } from '../../../casca/sessao/pode.js';
import { mensagensWeb } from '../../../i18n/pt-BR.js';
import AbaProblemas from './abas/AbaProblemas.vue';
import HorariosPadraoTela from './HorariosPadraoTela.vue';
import PadroesPrescricaoTela from './PadroesPrescricaoTela.vue';
import PlanoCuidadoTela from './PlanoCuidadoTela.vue';

const { mudarProblema } = vi.hoisted(() => ({ mudarProblema: vi.fn(async () => ({ problema: 1 })) }));
const acao = { pode: true, motivo: null };
vi.mock('../api-documentos.js', async (original) => ({
  ...(await original<object>()),
  mudarProblema,
  lerProblemas: async () => ({
    problemas: [
      { id: 7, descricao: 'Problema sintético', cid: null, tipo: 'problema', situacao: 'ativo', versoes: 1 },
    ],
    criar: acao,
  }),
}));
vi.mock('../api-plano-cuidado.js', async (original) => ({
  ...(await original<object>()),
  lerPlanosCuidado: async () => ({ planos: [], podeEscrever: true }),
}));
vi.mock('../api-prescricao.js', async (original) => ({
  ...(await original<object>()),
  lerHorariosPadrao: async () => ({ regras: [], blocos: [], unidades: [], porClasse: [] }),
  lerDominiosPrescricao: async () => ({}),
}));
vi.mock('../api-padroes-prescricao.js', async (original) => ({
  ...(await original<object>()),
  listarReceitasPadrao: async () => [],
}));

window.matchMedia ??= ((media: string) => ({
  matches: false,
  media,
  addEventListener: () => undefined,
  removeEventListener: () => undefined,
})) as never;
const ui = { install: (app: App) => instalarUi(app, resolverMarca(undefined).pacote) };
const montar = async (tela: unknown, props: object) => {
  const w = mount(tela as never, {
    props: props as never,
    global: {
      plugins: [
        criarI18n(mensagensWeb as unknown as Record<string, unknown>),
        ui,
        [VueQueryPlugin, { queryClient: new QueryClient({ defaultOptions: { queries: { retry: false } } }) }],
      ] as never,
      stubs: { RouterLink: { template: '<a><slot /></a>' }, GrupoDominiosTela: true },
    },
  });
  await flushPromises();
  return w;
};
const datas = (w: Awaited<ReturnType<typeof montar>>) =>
  w
    .findAll('input[type="date"]')
    .map((i) => (i.element as HTMLInputElement).value)
    .filter(Boolean);

beforeEach(() => {
  vi.useFakeTimers({ toFake: ['Date'], now: new Date('2026-12-28T01:30:00Z') }); // 27/12, 22h30 em Brasília
  vi.stubGlobal(
    'fetch',
    vi.fn(async () => new Response('[]', { status: 200 })),
  );
  definirSessaoDaTela({
    permissoes: ['pep.gradeHorario.editar', 'pep.evolucao.criar'],
  } as never);
});
afterEach(() => {
  vi.useRealTimers();
  vi.unstubAllGlobals();
  definirSessaoDaTela(null);
});

describe('dia do estabelecimento no prontuário, às 22h30', () => {
  it('resolver o problema grava o fim de hoje, não de amanhã', async () => {
    const w = await montar(AbaProblemas, { paciente: 1, atendimento: null });
    await w
      .findAll('button')
      .find((b) => b.text() === 'Resolver')!
      .trigger('click');
    await flushPromises();
    expect(mudarProblema).toHaveBeenCalledWith(1, 7, expect.objectContaining({ fim: '2026-12-27' }));
    w.unmount();
  });
  it.each([
    ['plano de cuidado', PlanoCuidadoTela, { paciente: '1' }],
    ['horários padrão', HorariosPadraoTela, {}],
    ['receitas prontas', PadroesPrescricaoTela, { secao: 'receitas' }],
  ])('%s abre com a data de hoje', async (_, tela, props) => {
    const w = await montar(tela, props);
    if (w.find('[data-testid="padrao-novo"]').exists())
      await w.get('[data-testid="padrao-novo"]').trigger('click');
    expect(datas(w)).toEqual(['2026-12-27']);
    w.unmount();
  });
});
