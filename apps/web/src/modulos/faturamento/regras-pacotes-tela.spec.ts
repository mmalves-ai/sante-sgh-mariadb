// @vitest-environment jsdom
// Regras de faturabilidade e pacotes: editar não apaga o que a tela não mostra (tipo de conta, códigos, situação), a
// gravação leva as versões lidas e, no conflito com outra pessoa, a lista é relida. Dados SINTÉTICOS; fetch simulado.
import { criarI18n, instalarUi, resolverMarca } from '@sgh/ui';
import { QueryClient, VueQueryPlugin } from '@tanstack/vue-query';
import { flushPromises, mount } from '@vue/test-utils';
import { afterEach, describe, expect, it, vi } from 'vitest';
import type { App } from 'vue';
import { createMemoryHistory, createRouter } from 'vue-router';
import { mensagensWeb } from '../../i18n/pt-BR.js';
import PacotesTela from './telas/PacotesTela.vue';
import RegrasTela from './telas/RegrasTela.vue';

window.matchMedia ??= ((media: string) => ({
  matches: false,
  media,
  addEventListener: () => undefined,
  removeEventListener: () => undefined,
})) as never;
// O combo (SanteSelecao) usa ResizeObserver, que o jsdom não tem.
(window as unknown as { ResizeObserver: unknown }).ResizeObserver ??= class {
  observe(): void {}
  unobserve(): void {}
  disconnect(): void {}
};
const montar = (tela: unknown) =>
  mount(tela as never, {
    global: {
      plugins: [
        createRouter({
          history: createMemoryHistory(),
          routes: [{ path: '/:p(.*)*', component: { template: '<div />' } }],
        }),
        criarI18n(mensagensWeb as unknown as Record<string, unknown>),
        { install: (app: App) => instalarUi(app, resolverMarca(undefined).pacote) },
        [VueQueryPlugin, { queryClient: new QueryClient({ defaultOptions: { queries: { retry: false } } }) }],
      ] as never,
    },
  });
const sel = (id: string) => `[data-testid="${id}"]`;
const json = (corpo: unknown, status = 200) =>
  new Response(JSON.stringify(corpo), {
    status,
    headers: { 'content-type': status === 200 ? 'application/json' : 'application/problem+json' },
  });

/** A API simulada: `lista(v)` é a resposta da leitura na versão v; com `conflito`, a 1ª gravação dá 409 e v passa a 2. */
function simular(caminho: string, lista: (v: number) => unknown, conflito = false) {
  const enviados: Record<string, unknown>[] = [];
  let versao = 1;
  let recusar = conflito;
  vi.stubGlobal(
    'fetch',
    vi.fn(async (url: string, init?: RequestInit) => {
      const u = String(url);
      if (u.includes('/gravacao'))
        return json({
          funcionalidades: {},
          operacoes: {
            editarRegra: { ligada: true, motivo: null },
            editarPacote: { ligada: true, motivo: null },
          },
        });
      if (u.includes('/apoio'))
        return json({
          hoje: '2026-12-28',
          escopo: [],
          situacoes: [],
          convenios: [{ codigo: 91, nome: 'Convênio sintético' }],
        });
      if (!u.includes(caminho)) return json({});
      if ((init?.method ?? 'GET') === 'GET') return json(lista(versao));
      enviados.push(JSON.parse(String(init?.body)) as Record<string, unknown>);
      if (recusar) {
        recusar = false;
        versao = 2;
        return json(
          { type: 'x', title: 'Conflito', status: 409, codigo: 'conflito-versao', detail: 'Releia.' },
          409,
        );
      }
      return json({ mensagem: 'Gravado.', repetida: false, ids: {}, avisos: [] });
    }),
  );
  return enviados;
}
const seletor = { tipoConta: 'I', grupos: ['sadt'], codigos: [82_080_001] };
const regras = (ativa: boolean) => (versao: number) => [
  {
    id: 7,
    versao,
    convenio: 91,
    nome: 'Regra sintética',
    exige: 'senha',
    seletor,
    bloqueiaFechamento: false,
    inicio: '2026-01-01',
    fim: null,
    ativa,
    autor: 'SINT.X',
  },
];
const pacotes = (v: number) => ({
  pacotes: [
    {
      id: 5,
      pacoteId: 3,
      versao: v,
      versaoPacote: v + 10,
      convenio: 91,
      codigo: 70_001,
      nome: 'Pacote sintético',
      valor: 1500,
      inicio: '2026-01-01',
      fim: null,
      ativo: true,
      itens: [{ codigo: 40_302_199, quantidade: 2 }],
    },
  ],
  orcamentosPadrao: [],
  orcamentoAntigo: 0,
});
const suspenso = (v: number) => {
  const l = pacotes(v);
  return { ...l, pacotes: l.pacotes.map((p) => ({ ...p, ativo: false })) };
};

afterEach(() => vi.unstubAllGlobals());

describe('regras de faturabilidade', () => {
  it('corrigir o nome mantém o tipo de conta, os códigos e a regra inativa', async () => {
    const enviados = simular('/regras', regras(false));
    const w = montar(RegrasTela);
    await flushPromises();
    await w.find(sel('reg-editar-7')).trigger('click');
    await w.find(sel('reg-nome')).setValue('Regra corrigida');
    await w.find('form').trigger('submit');
    await flushPromises();
    expect(enviados).toMatchObject([
      { id: 7, versao: 1, ativa: false, regra: { nome: 'Regra corrigida', seletor } },
    ]);
    w.unmount();
  });

  it('reativar mantém o seletor inteiro', async () => {
    const enviados = simular('/regras', regras(false));
    const w = montar(RegrasTela);
    await flushPromises();
    await w.find(sel('reg-alternar-7')).trigger('click');
    await flushPromises();
    expect(enviados).toMatchObject([{ id: 7, ativa: true, regra: { seletor } }]);
    w.unmount();
  });

  it('no conflito a lista é relida, e a nova tentativa vai com a versão atual', async () => {
    const enviados = simular('/regras', regras(true), true);
    const w = montar(RegrasTela);
    await flushPromises();
    for (let i = 0; i < 2; i += 1) {
      await w.find(sel('reg-alternar-7')).trigger('click');
      await flushPromises();
      expect(w.find(sel('recusa-faturamento')).exists()).toBe(i === 0);
    }
    expect(enviados.map((e) => e['versao'])).toEqual([1, 2]);
    w.unmount();
  });
});

describe('códigos da regra', () => {
  it('a lista mostra os códigos, a edição os troca, e código que não é número não é gravado', async () => {
    const enviados = simular('/regras', regras(true));
    const w = montar(RegrasTela);
    await flushPromises();
    expect(w.find(sel('reg-codigos-7')).text()).toBe('82080001');
    await w.find(sel('reg-editar-7')).trigger('click');
    await w.find('input#reg-codigos').setValue('123, abc');
    await w.find('form').trigger('submit');
    await flushPromises();
    expect(w.find(sel('reg-codigos-erro')).exists()).toBe(true);
    expect(enviados).toEqual([]);
    await w.find('input#reg-codigos').setValue('123, 456');
    await w.find('form').trigger('submit');
    await flushPromises();
    expect(enviados).toMatchObject([{ regra: { seletor: { tipoConta: 'I', codigos: [123, 456] } } }]);
    w.unmount();
  });
});

describe('pacotes', () => {
  it('leva a versão do acordo e a do pacote, e no conflito relê a lista', async () => {
    const enviados = simular('/pacotes', pacotes, true);
    const w = montar(PacotesTela);
    await flushPromises();
    for (let i = 0; i < 2; i += 1) {
      await w.find(sel('pac-editar-5')).trigger('click');
      await w.find('form').trigger('submit');
      await flushPromises();
      expect(w.find(sel('recusa-faturamento')).exists()).toBe(i === 0);
    }
    expect(enviados.map((e) => [e['versao'], e['versaoPacote']])).toEqual([
      [1, 11],
      [2, 12],
    ]);
    w.unmount();
  });

  it('corrigir um pacote suspenso não o reativa, e a lista mostra a situação', async () => {
    const enviados = simular('/pacotes', suspenso);
    const w = montar(PacotesTela);
    await flushPromises();
    expect(w.find(sel('pac-situacao-5')).text()).toBe('Suspenso');
    await w.find(sel('pac-editar-5')).trigger('click');
    await w.find('form').trigger('submit');
    await flushPromises();
    expect(enviados).toMatchObject([{ id: 5, ativo: false }]);
    w.unmount();
  });

  it('código já cadastrado traz o nome, os itens e a situação do pacote e avisa', async () => {
    simular('/pacotes', suspenso);
    const w = montar(PacotesTela);
    await flushPromises();
    expect(w.find(sel('pac-existente')).exists()).toBe(false);
    await w.find(sel('pac-cod')).setValue('70001');
    await w.find(sel('pac-cod')).trigger('change');
    expect(w.find(sel('pac-existente')).text()).toContain('Pacote sintético');
    expect((w.find(sel('pac-ativo')).element as HTMLInputElement).checked).toBe(false);
    const valores = w.findAll('form input').map((x) => (x.element as HTMLInputElement).value);
    expect(valores).toEqual(expect.arrayContaining(['Pacote sintético', '40302199']));
    w.unmount();
  });
});
