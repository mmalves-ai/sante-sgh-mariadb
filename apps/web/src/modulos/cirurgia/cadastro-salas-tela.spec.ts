// @vitest-environment jsdom
// Cadastro das salas: a sala ligada a um setor depois inativado mostra o setor (marcado como inativo) e grava com ele; o
// setor inativo não é oferecido à sala nova. Dados SINTÉTICOS; o fetch é simulado.
import type { Sessao } from '@sgh/contratos';
import { criarI18n, instalarUi, resolverMarca } from '@sgh/ui';
import { QueryClient, VueQueryPlugin } from '@tanstack/vue-query';
import { flushPromises, mount } from '@vue/test-utils';
import { afterEach, expect, it, vi } from 'vitest';
import type { App } from 'vue';
import { definirSessaoDaTela } from '../../casca/sessao/pode.js';
import { mensagensWeb } from '../../i18n/pt-BR.js';
import CadastroDeSalas from './componentes/CadastroDeSalas.vue';

window.matchMedia ??= ((media: string) => ({
  matches: false,
  media,
  addEventListener: () => undefined,
  removeEventListener: () => undefined,
})) as never;

const ui = { install: (app: App) => instalarUi(app, resolverMarca(undefined).pacote) };
const gravados: { url: string; corpo: unknown }[] = [];
let montada: { unmount: () => void } | null = null;
const $ = (id: string) => document.querySelector<HTMLElement>(`[data-testid="${id}"]`);

async function montar(componente: unknown, ler: (url: string) => unknown, resposta: unknown) {
  vi.stubGlobal(
    'fetch',
    vi.fn(async (url: string, init?: RequestInit) => {
      if (init?.method && init.method !== 'GET')
        gravados.push({ url: String(url), corpo: JSON.parse(String(init.body)) });
      return new Response(JSON.stringify(init?.method === 'POST' ? resposta : ler(String(url))), {
        status: 200,
        headers: { 'content-type': 'application/json' },
      });
    }),
  );
  montada = mount(componente as never, {
    attachTo: document.body,
    global: {
      plugins: [
        criarI18n(mensagensWeb as unknown as Record<string, unknown>),
        ui,
        [VueQueryPlugin, { queryClient: new QueryClient({ defaultOptions: { queries: { retry: false } } }) }],
      ] as never,
      stubs: { RouterLink: true },
    },
  });
  await flushPromises();
}
async function clicar(id: string) {
  const el = $(id);
  const b = (el?.tagName === 'BUTTON' ? el : el?.querySelector('button')) as HTMLButtonElement | null;
  if (!b) throw new Error(`botão ${id} ausente`);
  b.click();
  await flushPromises();
}
afterEach(() => {
  montada?.unmount();
  document.body.innerHTML = '';
  gravados.length = 0;
  definirSessaoDaTela(null);
  vi.unstubAllGlobals();
});

it('a sala com setor inativo continua alterável, e a sala nova não o recebe', async () => {
  definirSessaoDaTela({ permissoes: ['cirurgia.sala.editar'] } as unknown as Sessao);
  await montar(
    CadastroDeSalas,
    () => ({
      salas: [
        {
          id: 1,
          versao: 3,
          codigo: 'S1',
          nome: 'Sala 1',
          nomeCurto: null,
          unidade: 5,
          unidadeNome: 'Centro cirúrgico',
          centroCusto: null,
          setor: 7,
          preparoMinutos: 20,
          situacao: 'ativa',
        },
      ],
      unidades: [{ id: 5, nome: 'Centro cirúrgico' }],
      centrosCusto: [],
      setores: [
        { id: 7, nome: 'Bloco antigo', ativo: false },
        { id: 8, nome: 'Bloco novo', ativo: true },
      ],
    }),
    { sala: 1, repetida: false },
  );
  const setor = () => $('cad-sala-setor')?.textContent ?? '';
  expect(setor()).not.toContain('Bloco antigo');
  await clicar('cad-sala-1');
  expect(setor()).toContain('Bloco antigo (inativo)');
  document.querySelector('form')!.dispatchEvent(new Event('submit', { cancelable: true }));
  await flushPromises();
  expect(gravados).toMatchObject([{ corpo: { id: 1, versao: 3, setor: 7 } }]);
});
