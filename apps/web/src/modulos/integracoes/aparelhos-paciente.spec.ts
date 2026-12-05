// P10 P04: o quadro dos aparelhos do paciente para o push (lista pelo final do identificador e revoga com o motivo).
import { criarI18n } from '@sgh/ui';
import { QueryClient, VueQueryPlugin } from '@tanstack/vue-query';
import { flushPromises, mount } from '@vue/test-utils';
import { describe, expect, it, vi } from 'vitest';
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

const montar = (pacienteId: number | null) =>
  mount(Painel, {
    props: { pacienteId },
    global: {
      plugins: [
        criarI18n(mensagensWeb as unknown as Record<string, unknown>),
        [VueQueryPlugin, { queryClient: new QueryClient({ defaultOptions: { queries: { retry: false } } }) }],
      ],
    },
  });

describe('AparelhosPacientePainel (push)', () => {
  it('sem paciente, não mostra nada', async () => {
    const w = montar(null);
    await flushPromises();
    expect(w.find('[data-testid="mensagens-aparelhos"]').exists()).toBe(false);
  });

  it('lista ativos e revogados e revoga só com o motivo', async () => {
    const w = montar(5);
    await flushPromises();
    const linhas = w.findAll('[data-testid="mensagens-aparelho"]');
    expect(linhas).toHaveLength(2);
    expect(linhas[0]!.text()).toContain('ab1234');
    expect(linhas[0]!.text()).toContain('Ativo');
    expect(linhas[1]!.text()).toContain('Revogado: Troca de aparelho');
    expect(linhas[1]!.find('button').exists()).toBe(false);
    const botao = linhas[0]!.find('button');
    expect(botao.attributes('disabled')).toBeDefined();
    await linhas[0]!.find('input').setValue('Paciente pediu');
    await botao.trigger('click');
    await flushPromises();
    expect(chamadas.revogar).toEqual([[7, 'Paciente pediu']]);
    expect(w.find('[role="status"]').text()).toBe('Aparelho revogado.');
  });
});
