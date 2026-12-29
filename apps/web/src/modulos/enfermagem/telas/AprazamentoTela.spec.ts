// @vitest-environment jsdom
// Aprazamento: a proposta muda com o relógio. Na releitura da lista (volta à janela), a hora que o enfermeiro não
// mexeu acompanha a proposta nova; a hora que ele ajustou, a marcação e o motivo ficam.
import { criarI18n, instalarUi, resolverMarca } from '@sgh/ui';
import { QueryClient, VueQueryPlugin } from '@tanstack/vue-query';
import { flushPromises, mount } from '@vue/test-utils';
import { expect, it, vi } from 'vitest';
import { computed, ref, type App } from 'vue';
import { mensagensWeb } from '../../../i18n/pt-BR.js';

window.matchMedia ??= ((media: string) => ({
  matches: false,
  media,
  addEventListener: () => undefined,
  removeEventListener: () => undefined,
})) as unknown as typeof window.matchMedia;

const api = vi.hoisted(() => ({ ler: vi.fn(), confirmar: vi.fn() }));
vi.mock('../api-enfermagem.js', async (original) => ({
  ...(await original<object>()),
  lerAprazamento: api.ler,
  confirmarAprazamento: api.confirmar,
}));
vi.mock('../usar-enfermagem.js', () => ({
  usarEnfermagem: () => ({
    unidade: ref('U1'),
    escolherUnidade: () => undefined,
    opcoesUnidade: computed(() => []),
    gravacao: { data: ref({ categoria: 'enfermeiro' }) },
    pode: () => computed(() => true),
    motivoDe: () => computed(() => null),
  }),
}));
const { default: AprazamentoTela } = await import('./AprazamentoTela.vue');

const item = (horario: number, proposto: string) => ({
  horario,
  leito: '01',
  pacienteNome: 'Paciente sintético',
  descricao: 'Item sintético',
  previsto: '2026-12-10T18:30',
  proposto,
  motivoProposta: 'Horário-padrão',
  registrado: null,
});

it('a releitura atualiza a hora não mexida e guarda a ajustada', async () => {
  api.ler.mockResolvedValueOnce({
    itens: [item(1, '2026-12-10T18:00'), item(2, '2026-12-10T18:00')],
    motivo: null,
  });
  api.ler.mockResolvedValue({
    itens: [item(1, '2026-12-10T18:30'), item(2, '2026-12-10T18:30')],
    motivo: null,
  });
  api.confirmar.mockResolvedValue({ mensagem: 'ok' });
  const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  const w = mount(AprazamentoTela, {
    global: {
      plugins: [
        criarI18n(mensagensWeb as unknown as Record<string, unknown>),
        { install: (app: App) => instalarUi(app, resolverMarca(undefined).pacote) },
        [VueQueryPlugin, { queryClient }],
      ] as never,
      stubs: { SeletorUnidade: true },
    },
  });
  await flushPromises();
  await w.get('[data-testid="apr-marcar-1"]').setValue(true);
  await w.get('[data-testid="apr-marcar-2"]').setValue(true);
  await w.get('[data-testid="apr-hora-2"]').setValue('2026-12-10T19:00');
  await w.get('[data-testid="apr-motivo-2"]').setValue('Exame às 18h');
  await queryClient.invalidateQueries();
  await flushPromises();
  await w.get('[data-testid="apr-confirmar"]').trigger('click');
  await flushPromises();
  expect(api.confirmar.mock.calls[0]![0]).toEqual([
    {
      horario: 1,
      acao: 'aprazar',
      proposto: '2026-12-10T18:30',
      confirmado: '2026-12-10T18:30',
      motivo: null,
    },
    {
      horario: 2,
      acao: 'aprazar',
      proposto: '2026-12-10T18:30',
      confirmado: '2026-12-10T19:00',
      motivo: 'Exame às 18h',
    },
  ]);
});
