// @vitest-environment jsdom
// Médicos solicitantes SUS: o solicitante é o médico do cadastro de profissionais. A tela diz onde incluir e corrigir, com
// o atalho só para quem abre o cadastro. Antes mostrava um cadastro vazio, "nenhum disponível para o seu perfil", a todos.
import { criarI18n, instalarUi, resolverMarca } from '@sgh/ui';
import { QueryClient, VueQueryPlugin } from '@tanstack/vue-query';
import { mount } from '@vue/test-utils';
import { afterEach, describe, expect, it } from 'vitest';
import type { App } from 'vue';
import { definirSessaoDaTela } from '../../casca/sessao/pode.js';
import { mensagensWeb } from '../../i18n/pt-BR.js';
import SolicitantesSusTela from './telas/SolicitantesSusTela.vue';

const entrarCom = (permissoes: string[]) => definirSessaoDaTela({ permissoes } as never);
afterEach(() => definirSessaoDaTela(null));

const montar = () =>
  mount(SolicitantesSusTela as never, {
    global: {
      plugins: [
        criarI18n(mensagensWeb as unknown as Record<string, unknown>),
        { install: (app: App) => instalarUi(app, resolverMarca(undefined).pacote) },
        [VueQueryPlugin, { queryClient: new QueryClient() }],
      ] as never,
      stubs: { RouterLink: { props: ['to'], template: '<a :href="to"><slot /></a>' } },
    },
  });

describe('médicos solicitantes SUS', () => {
  it('quem abre o cadastro de profissionais tem o atalho; a busca continua na tela', () => {
    entrarCom(['faturamento.susSolicitante.ler', 'cadastro.profissional.ler']);
    const w = montar();
    expect(w.get('[data-testid="solicitantes-abrir-cadastro"]').attributes('href')).toBe(
      '/cadastros/profissionais',
    );
    expect(w.find('[data-testid="solicitantes-geral"]').exists()).toBe(true);
    expect(w.text()).not.toContain('Nenhum cadastro disponível');
    w.unmount();
  });
  it('quem não abre lê a quem pedir, sem atalho que daria acesso negado', () => {
    entrarCom(['faturamento.susSolicitante.ler']);
    const w = montar();
    expect(w.find('[data-testid="solicitantes-abrir-cadastro"]').exists()).toBe(false);
    expect(w.get('[data-testid="solicitantes-onde-cadastrar"]').text()).toContain('peça a inclusão');
    w.unmount();
  });
  it('avisa que a AIH aceita o solicitante externo, com o atalho só para quem abre esse cadastro', () => {
    entrarCom(['faturamento.susSolicitante.ler', 'cadastro.solicitante.ler']);
    const com = montar();
    expect(com.get('[data-testid="solicitantes-externos"]').text()).toContain('AIH também aceita');
    expect(com.get('[data-testid="solicitantes-abrir-externos"]').attributes('href')).toBe(
      '/cadastros/solicitantes',
    );
    com.unmount();
    entrarCom(['faturamento.susSolicitante.ler']);
    const sem = montar();
    expect(sem.find('[data-testid="solicitantes-abrir-externos"]').exists()).toBe(false);
    expect(sem.get('[data-testid="solicitantes-externos"]').text()).toContain('peça a conferência');
    sem.unmount();
  });
});
