// @vitest-environment jsdom
// F3.2 (02-AGE linha 41, completar-12): a geração da grade mostra quais feriados e dias não úteis ficaram de fora e
// leva à manutenção do calendário (cadastro único) para quem pode consultá-lo. Dados SINTÉTICOS, API simulada.
import type { PreviaGrade } from '@sgh/contratos';
import { criarI18n, instalarUi, resolverMarca } from '@sgh/ui';
import { QueryClient, VueQueryPlugin } from '@tanstack/vue-query';
import { enableAutoUnmount, flushPromises, mount } from '@vue/test-utils';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { type App, defineComponent, h } from 'vue';
import { definirSessaoDaTela } from '../../casca/sessao/pode.js';
import { mensagensWeb } from '../../i18n/pt-BR.js';
import * as api from './api-agenda.js';
import GerarGradeTela from './telas/GerarGradeTela.vue';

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
const RouterLink = defineComponent({
  props: { to: { type: String, required: true } },
  setup:
    (p, { slots }) =>
    () =>
      h('a', { href: p.to }, slots.default?.()),
});
const montar = () =>
  mount(GerarGradeTela, {
    global: {
      plugins: [
        criarI18n(mensagensWeb as unknown as Record<string, unknown>),
        ui,
        [VueQueryPlugin, { queryClient: new QueryClient({ defaultOptions: { queries: { retry: false } } }) }],
      ] as never,
      stubs: { RouterLink },
    },
  });

const PREVIA: PreviaGrade = {
  agenda: {
    id: 901,
    nome: 'Agenda Sintética',
    crm: 1,
    procedimento: 'Consulta',
    profissional: null,
    duracao: '30',
    ativa: true,
    vigente: true,
  } as PreviaGrade['agenda'],
  de: '2027-04-19',
  ate: '2027-04-23',
  duracao: '30',
  horarios: 2,
  porDia: [{ data: '2027-04-20', dia: 'terça', horarios: ['0800', '0830'] }],
  pulados: {
    feriados: [
      { data: '2027-04-21', nome: 'Tiradentes' },
      { data: '2027-04-23', nome: 'Padroeiro Sintético' },
    ],
    bloqueados: 0,
    existentes: 0,
    cortadosHoje: 0,
  },
  escala: [],
  alertas: [],
  assinatura: 'x',
};

function simularApi(): void {
  vi.spyOn(api, 'lerOpcoes').mockResolvedValue({} as never);
  vi.spyOn(api, 'lerGravacao').mockResolvedValue({
    ligada: true,
    motivo: null,
    operacoes: { 'agenda.gerarGrade': { pode: true } },
  } as never);
  vi.spyOn(api, 'listarAgendas').mockResolvedValue({
    itens: [{ id: 901, nome: 'Agenda Sintética', ativa: true }],
  } as never);
  vi.spyOn(api, 'previaGrade').mockResolvedValue(PREVIA);
}

async function verPrevia(w: ReturnType<typeof montar>): Promise<void> {
  const sel = w.findAllComponents({ name: 'SanteSelecao' })[0] as unknown as {
    vm: { $emit: (e: string, v: string) => void };
  };
  sel.vm.$emit('update:modelValue', '901');
  await w.get('[data-testid="gerar-de"]').setValue('2027-04-19');
  await w.get('[data-testid="gerar-ate"]').setValue('2027-04-23');
  await flushPromises();
  await w.get('form').trigger('submit');
  await flushPromises();
}

afterEach(() => {
  vi.restoreAllMocks();
  definirSessaoDaTela(null);
  document.body.innerHTML = '';
});
enableAutoUnmount(afterEach);

describe('gerar grade: feriados e dias não úteis', () => {
  it('lista os feriados pulados e leva à manutenção do calendário', async () => {
    simularApi();
    definirSessaoDaTela({ permissoes: ['organizacao.estrutura.ler', 'agenda.gerarGrade'] } as never);
    const w = montar();
    await flushPromises();
    const atalho = w.get('[data-testid="gerar-calendario"] a');
    expect(atalho.attributes('href')).toBe('/cadastros/estrutura/calendario');
    expect(atalho.text()).toContain('feriados e dias não úteis');
    await verPrevia(w);
    expect(api.previaGrade).toHaveBeenCalledWith(
      expect.objectContaining({ agenda: 901, incluirFeriados: false }),
    );
    const lista = w.get('[data-testid="previa-feriados"]');
    expect(lista.get('[data-testid="previa-feriado-2027-04-21"]').text()).toContain('Tiradentes');
    expect(lista.get('[data-testid="previa-feriado-2027-04-23"]').text()).toContain('Padroeiro Sintético');
    expect(lista.text()).toContain('calendário de feriados');
  });

  it('sem permissão de consultar o calendário, não mostra o atalho; a lista dos pulados continua', async () => {
    simularApi();
    definirSessaoDaTela({ permissoes: ['agenda.gerarGrade'] } as never);
    const w = montar();
    await flushPromises();
    expect(w.find('[data-testid="gerar-calendario"]').exists()).toBe(false);
    await verPrevia(w);
    const lista = w.get('[data-testid="previa-feriados"]');
    expect(lista.findAll('li')).toHaveLength(2);
    expect(lista.text()).not.toContain('calendário de feriados');
  });

  it('sem feriado no período, a lista não aparece', async () => {
    simularApi();
    vi.spyOn(api, 'previaGrade').mockResolvedValue({
      ...PREVIA,
      pulados: { ...PREVIA.pulados, feriados: [] },
    });
    const w = montar();
    await flushPromises();
    await verPrevia(w);
    expect(w.find('[data-testid="previa-grade"]').exists()).toBe(true);
    expect(w.find('[data-testid="previa-feriados"]').exists()).toBe(false);
  });
});
