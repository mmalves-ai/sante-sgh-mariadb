// P10 P04: o quadro dos aparelhos do paciente para o push (lista pelo final do identificador e revoga com o motivo de
// cada aparelho, só com a permissão de enviar mensagem).
import type { Sessao } from '@sgh/contratos';
import { criarI18n, instalarUi, resolverMarca } from '@sgh/ui';
import { QueryClient, VueQueryPlugin } from '@tanstack/vue-query';
import { flushPromises, mount } from '@vue/test-utils';
import type { App } from 'vue';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { definirSessaoDaTela } from '../../casca/sessao/pode.js';
import { mensagensWeb } from '../../i18n/pt-BR.js';

const chamadas = vi.hoisted(() => ({ revogar: [] as [number, string][] }));
vi.mock('./api-comunicacao.js', () => ({
  aparelhosDoPaciente: vi.fn(async () => ({
    itens: [
      {
        id: 7,
        identificadorFinal: 'ab1234',
        plataforma: 'android',
        aceitaComunicacao: true,
        principal: false,
        cadastradoEm: '2026-12-01T12:00:00.000Z',
        revogadoEm: null,
        motivoRevogacao: null,
      },
      {
        id: 8,
        identificadorFinal: 'cd5678',
        plataforma: 'web',
        aceitaComunicacao: true,
        principal: false,
        cadastradoEm: '2026-11-25T12:00:00.000Z',
        revogadoEm: null,
        motivoRevogacao: null,
      },
      {
        id: 3,
        identificadorFinal: 'zz9999',
        plataforma: 'ios',
        aceitaComunicacao: true,
        principal: false,
        cadastradoEm: '2026-11-01T12:00:00.000Z',
        revogadoEm: '2026-11-20T12:00:00.000Z',
        motivoRevogacao: 'Troca de aparelho',
      },
    ],
  })),
  revogarAparelho: vi.fn(async (id: number, motivo: string) => {
    chamadas.revogar.push([id, motivo]);
    return { id };
  }),
}));

import Painel from './componentes/AparelhosPacientePainel.vue';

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

const LER = 'integracao.mensagem.ler';
const ENVIAR = 'integracao.mensagem.enviar';

const montar = (pacienteId: number | null, permissoes: string[] = [LER, ENVIAR]) => {
  definirSessaoDaTela({ permissoes } as unknown as Sessao);
  return mount(Painel, {
    props: { pacienteId },
    attachTo: document.body,
    global: {
      plugins: [
        criarI18n(mensagensWeb as unknown as Record<string, unknown>),
        { install: (app: App) => instalarUi(app, resolverMarca(undefined).pacote) },
        [VueQueryPlugin, { queryClient: new QueryClient({ defaultOptions: { queries: { retry: false } } }) }],
      ],
    },
  });
};

beforeEach(() => {
  chamadas.revogar.length = 0;
});
afterEach(() => {
  definirSessaoDaTela(null);
  document.body.innerHTML = '';
});

describe('AparelhosPacientePainel (push)', () => {
  it('sem paciente, não mostra nada', async () => {
    const w = montar(null);
    await flushPromises();
    expect(w.find('[data-testid="mensagens-aparelhos"]').exists()).toBe(false);
  });

  it('lista ativos e revogados e revoga só com o motivo da própria linha', async () => {
    const w = montar(5);
    await flushPromises();
    const linhas = w.findAll('[data-testid="mensagens-aparelho"]');
    expect(linhas).toHaveLength(3);
    expect(linhas[0]!.text()).toContain('ab1234');
    expect(linhas[0]!.text()).toContain('Ativo');
    expect(linhas[2]!.text()).toContain('Revogado: Troca de aparelho');
    expect(linhas[2]!.find('button').exists()).toBe(false);
    const botao0 = linhas[0]!.find('button');
    const botao1 = linhas[1]!.find('button');
    expect(botao0.attributes('disabled')).toBeDefined();
    expect(botao1.attributes('disabled')).toBeDefined();
    // O motivo digitado na primeira linha não habilita nem preenche a segunda.
    await linhas[0]!.find('input').setValue('Paciente pediu');
    expect(botao0.attributes('disabled')).toBeUndefined();
    expect(botao1.attributes('disabled')).toBeDefined();
    expect((linhas[1]!.find('input').element as HTMLInputElement).value).toBe('');
    await botao0.trigger('click');
    await flushPromises();
    expect(chamadas.revogar).toEqual([[7, 'Paciente pediu']]);
    expect(w.find('[role="status"]').text()).toBe('Aparelho revogado.');
  });

  it('sem a permissão de enviar mensagem, só lista: nem campo de motivo nem botão Revogar', async () => {
    const w = montar(5, [LER]);
    await flushPromises();
    const linhas = w.findAll('[data-testid="mensagens-aparelho"]');
    expect(linhas).toHaveLength(3);
    expect(w.find('[data-testid="mensagens-aparelhos"] button').exists()).toBe(false);
    expect(w.find('[data-testid="mensagens-aparelhos"] input').exists()).toBe(false);
  });
});
