// @vitest-environment jsdom
// Lista de exames do setor: a realização aparece quando a API diz que o setor aceita (também em "Outros setores") e só
// grava depois de confirmados o paciente e o exame. Dados SINTÉTICOS; o fetch é simulado.
import type { Sessao } from '@sgh/contratos';
import { criarI18n, instalarUi, resolverMarca } from '@sgh/ui';
import { QueryClient, VueQueryPlugin } from '@tanstack/vue-query';
import { flushPromises, mount } from '@vue/test-utils';
import { afterEach, expect, it, vi } from 'vitest';
import type { App } from 'vue';
import { definirSessaoDaTela } from '../../casca/sessao/pode.js';
import { mensagensWeb } from '../../i18n/pt-BR.js';
import ExamesSadtTela from './telas/ExamesSadtTela.vue';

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

const exame = (id: number, nome: string, admiteRealizacao: boolean) => ({
  id,
  chave: { data: '2026-12-28', reg: 1, conta: 1, atend: 'E', ato: 42, exame: 'X', sequencia: 1 },
  versao: 'v1',
  paciente: { id, prontuario: id, nome, sexo: 'F', idadeAnos: 40, nascimento: '1986-01-01' },
  atendimento: { cabecalho: '1', reg: 1, tipo: 'E', unidade: null, leito: null },
  setor: 'outros',
  setorNome: 'Raio-X do térreo',
  ato: 42,
  atoRotulo: 'Outros exames de imagem',
  exame: { id: 9, codigo: 'RX', nome: 'Raio-X de tórax' },
  estado: 'solicitado',
  estadoRotulo: 'Solicitado',
  urgente: false,
  origem: 'pedidoProntuario',
  solicitante: 'Dra. Sintética',
  pedidoEm: '2026-12-28T10:00',
  previsaoColeta: null,
  realizadoEm: null,
  admiteRealizacao,
  material: null,
  recipiente: null,
  especialidade: null,
  amostra: null,
  critico: false,
});

it('a realização segue a resposta da API e só grava depois de confirmar paciente e exame', async () => {
  definirSessaoDaTela({ permissoes: ['sadt.lancamento.ler', 'sadt.lancamento.lancar'] } as unknown as Sessao);
  await montar(
    ExamesSadtTela,
    (url) =>
      url.startsWith('/api/sadt/exames')
        ? {
            data: '2026-12-28',
            itens: [exame(11, 'PACIENTE SINT UM', true), exame(12, 'PACIENTE SINT DOIS', false)],
            cortada: false,
            contagens: {},
          }
        : {},
    { mensagem: 'Realização registrada.', repetida: false, ids: {}, avisos: [] },
  );
  expect($('sadt-realizar-12')).toBeNull();
  expect($('sadt-exame-11')?.textContent).toContain('Raio-X do térreo');

  await clicar('sadt-realizar-11');
  expect(gravados).toEqual([]);
  expect($('sadt-confirmar-realizacao')?.textContent).toContain('PACIENTE SINT UM');
  expect($('sadt-confirmar-realizacao')?.textContent).toContain('Raio-X de tórax');
  await clicar('sadt-realizacao-voltar');
  expect(gravados).toEqual([]);

  await clicar('sadt-realizar-11');
  await clicar('sadt-realizacao-confirmar');
  expect(gravados).toMatchObject([
    { url: '/api/sadt/exames-pedidos/realizar', corpo: { exames: [{ id: 11, versao: 'v1' }] } },
  ]);
  expect($('sadt-mensagem')?.textContent).toContain('Realização registrada.');
});
