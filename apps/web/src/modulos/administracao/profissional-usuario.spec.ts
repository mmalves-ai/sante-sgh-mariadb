// @vitest-environment jsdom
// Ficha do usuário > "Profissional de saúde" (dados SINTÉTICOS): sem CPF para comparar, a ligação só segue com a
// confirmação de que é a mesma pessoa, e a senha é pedida de novo.
import { urnProblema } from '@sgh/contratos';
import { criarI18n, instalarUi, resolverMarca, SanteDialogoGravacao } from '@sgh/ui';
import { QueryClient, VueQueryPlugin } from '@tanstack/vue-query';
import { flushPromises, mount } from '@vue/test-utils';
import { expect, it, vi } from 'vitest';
import type { App } from 'vue';
import { ErroApi } from '../../casca/erros/problem-details.js';
import { mensagensWeb } from '../../i18n/pt-BR.js';
import * as api from './api-perfis-acesso.js';
import ProfissionalUsuario from './componentes/ProfissionalUsuario.vue';

vi.mock('./api-perfis-acesso.js', () => ({
  lerProfissionalDaConta: vi.fn(async () => ({ disponivel: true, atual: null })),
  buscarProfissionais: vi.fn(async () => [{ id: 9, nome: 'MÉDICA SINTETICA', registro: null, login: null }]),
  ligarProfissional: vi.fn(),
  encerrarProfissional: vi.fn(),
}));

it('a recusa por falta de CPF abre a confirmação; o segundo envio a leva', async () => {
  vi.useFakeTimers({ toFake: ['setTimeout', 'clearTimeout'] });
  const recusa = new ErroApi(
    {
      type: urnProblema('recusa-de-negocio'),
      title: 'Recusa',
      status: 409,
      detail: 'Falta o CPF em um dos dois cadastros.',
      codigo: 'pessoa-nao-conferida',
    } as never,
    409,
  );
  const w = mount(ProfissionalUsuario as never, {
    props: { login: 'SINT.RECEPCAO' } as never,
    global: {
      plugins: [
        criarI18n(mensagensWeb as unknown as Record<string, unknown>),
        { install: (app: App) => instalarUi(app, resolverMarca(undefined).pacote) },
        [VueQueryPlugin, { queryClient: new QueryClient({ defaultOptions: { queries: { retry: false } } }) }],
      ] as never,
      stubs: { SanteDialogoGravacao: true },
    },
  });
  await vi.advanceTimersByTimeAsync(50);
  const busca = w.get('[data-testid="prof-busca"]');
  await (busca.element.tagName === 'INPUT' ? busca : busca.get('input')).setValue('MEDICA');
  await vi.advanceTimersByTimeAsync(400);
  vi.useRealTimers();
  await flushPromises();
  await w.get('[data-testid="prof-ligar-9"]').trigger('click');
  const dialogo = w.getComponent(SanteDialogoGravacao);
  type Pedido = { alerta?: string; gravar: (x: { motivo: string; senha: string }) => unknown };
  const pedido = () => dialogo.props('pedido') as Pedido;
  expect(pedido().alerta).toBeUndefined();
  pedido().gravar({ motivo: '', senha: 's1' });
  expect(api.ligarProfissional).toHaveBeenLastCalledWith('SINT.RECEPCAO', 9, 's1', false);
  // O diálogo fecha e devolve a recusa, como o componente real faz.
  dialogo.vm.$emit('update:visivel', false);
  dialogo.vm.$emit('falha', recusa);
  await flushPromises();
  expect(dialogo.props('visivel')).toBe(true);
  expect(pedido().alerta).toContain('Falta o CPF');
  pedido().gravar({ motivo: '', senha: 's2' });
  expect(api.ligarProfissional).toHaveBeenLastCalledWith('SINT.RECEPCAO', 9, 's2', true);
  w.unmount();
});
