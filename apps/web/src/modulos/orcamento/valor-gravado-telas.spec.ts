// @vitest-environment jsdom
// O valor gravado com casas decimais volta igual ao abrir para alterar e gravar sem mexer: 1,125 não vira 1125. Dados
// SINTÉTICOS; o fetch é simulado.
import { criarI18n, instalarUi, resolverMarca } from '@sgh/ui';
import { QueryClient, VueQueryPlugin } from '@tanstack/vue-query';
import { flushPromises, mount } from '@vue/test-utils';
import { afterEach, expect, it, vi } from 'vitest';
import type { App, Component } from 'vue';
import { mensagensWeb } from '../../i18n/pt-BR.js';
import ControleOrcamentarioTela from './ControleOrcamentarioTela.vue';
import ProjetosResultadoTela from './ProjetosResultadoTela.vue';

vi.mock('../../casca/sessao/pode.js', () => ({ pode: () => true }));

window.matchMedia ??= (media: string) =>
  ({
    matches: false,
    media,
    addEventListener: () => undefined,
    removeEventListener: () => undefined,
  }) as unknown as MediaQueryList;

const ui = { install: (app: App) => instalarUi(app, resolverMarca(undefined).pacote) };
const montar = (tela: Component) =>
  mount(tela as never, {
    attachTo: document.body,
    global: {
      plugins: [
        criarI18n(mensagensWeb as unknown as Record<string, unknown>),
        ui,
        [VueQueryPlugin, { queryClient: new QueryClient({ defaultOptions: { queries: { retry: false } } }) }],
      ] as never,
      stubs: { RouterLink: { template: '<a><slot /></a>' } },
    },
  });

/** Responde a leitura por endereço e guarda o corpo da gravação. */
function simular(leituras: Record<string, unknown>) {
  const gravados: Record<string, unknown>[] = [];
  vi.stubGlobal(
    'fetch',
    vi.fn(async (url: string, init?: RequestInit) => {
      if ((init?.method ?? 'GET') !== 'GET') gravados.push(JSON.parse(String(init?.body)));
      const corpo = (init?.method ?? 'GET') === 'GET' ? leituras[String(url)] : { id: 7 };
      return new Response(JSON.stringify(corpo), { headers: { 'content-type': 'application/json' } });
    }),
  );
  return gravados;
}
afterEach(() => {
  vi.unstubAllGlobals();
  document.body.innerHTML = '';
});

it('projeto: abrir para alterar e gravar mantém quantidade, percentual e valores com casas decimais', async () => {
  const resumo = {
    id: 7,
    versao: 2,
    codigo: 'P7',
    descricao: 'Projeto sintético',
    tipo: 'obra',
    situacao: 'planejado',
    verba: 5000.5,
    inicioPrevisto: null,
    fimPrevisto: null,
  };
  const gravados = simular({
    '/api/financeiro/projetos': {
      projetos: [{ ...resumo, despesa: 0, receita: 0, estourado: false }],
      centros: [{ id: 11, nome: 'UTI sintética' }],
      insumos: [],
    },
    '/api/financeiro/projetos/7': {
      ...resumo,
      inicioEfetivo: null,
      fimEfetivo: null,
      centroResultado: null,
      convenio: null,
      etapas: [
        {
          id: 1,
          sequencia: 1,
          descricao: 'Etapa sintética',
          centroCusto: null,
          centroNome: null,
          inicioPrevisto: null,
          fimPrevisto: null,
          valorPrevisto: 1200.5,
          valorRealizado: 0,
          percentualConcluido: 12.125,
          situacao: 'planejada',
        },
      ],
      centros: [{ centroCusto: 11, nome: 'UTI sintética', percentual: 33.125 }],
      produtos: [{ insumo: null, servico: 'Serviço', nome: null, quantidade: 1.125, valorPrevisto: 10.25 }],
      apropriacoes: [],
      resultado: {
        orcado: 0,
        despesa: 0,
        receita: 0,
        resultado: 0,
        saldoVerba: 0,
        percentualConsumido: null,
        estourado: false,
        etapas: [],
        semEtapa: 0,
        centros: [],
      },
    },
  });
  const w = montar(ProjetosResultadoTela);
  await flushPromises();
  await w.get('[data-testid="prj-abrir-P7"]').trigger('click');
  await flushPromises();
  await w.get('[data-testid="prj-editar"]').trigger('click');
  expect((w.get('[data-testid="prj-produto-0-quantidade"]').element as HTMLInputElement).value).toBe('1,125');
  await w.get('[data-testid="prj-gravar"]').trigger('click');
  await flushPromises();
  expect(gravados).toHaveLength(1);
  expect(gravados[0]).toMatchObject({
    verba: 5000.5,
    etapas: [{ valorPrevisto: 1200.5, percentualConcluido: 12.125 }],
    centros: [{ centroCusto: 11, percentual: 33.125 }],
    produtos: [{ quantidade: 1.125, valorPrevisto: 10.25 }],
  });
  w.unmount();
});

it('controle orçamentário: a tolerância da regra com três casas volta igual', async () => {
  const gravados = simular({
    '/api/financeiro/controle-orcamentario': {
      regras: [
        {
          id: 3,
          versao: 1,
          acao: 'alertar',
          tipoDocumento: 'todos',
          planoOrcamentario: null,
          versaoOrcamento: null,
          centroCusto: null,
          contaOrcamentaria: null,
          naturezaFinanceira: null,
          tolerancia: 2.125,
          periodo: 'mensal',
          prioridade: 1,
          vigenciaInicio: '2026-01-01',
          vigenciaFim: null,
          ativo: true,
        },
      ],
      excecoes: [],
      reservas: [],
      linhas: [],
      documentos: [],
      contas: [],
      centros: [],
      naturezas: [],
      planos: [],
      usuario: null,
    },
  });
  const w = montar(ControleOrcamentarioTela);
  await flushPromises();
  await w.get('[data-testid="ctl-aba-regras"]').trigger('click');
  await w.get('[data-testid="ctl-regra-editar-3"]').trigger('click');
  await w.get('[data-testid="ctl-regra-gravar"]').trigger('click');
  await flushPromises();
  expect(gravados).toHaveLength(1);
  expect(gravados[0]).toMatchObject({ tolerancia: 2.125 });
  w.unmount();
});
