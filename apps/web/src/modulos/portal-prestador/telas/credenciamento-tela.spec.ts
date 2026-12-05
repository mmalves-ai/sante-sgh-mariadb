// @vitest-environment jsdom
// P10 (08-SGO L113): "Pedir credenciamento", tela pública. Na confirmação o formulário fica travado (fieldset
// desabilitado) e o pedido leva a chave de idempotência gerada ao entrar na confirmação: a nova tentativa depois de uma
// falha reenvia com a MESMA chave; dados mudados geram chave nova. Os botões usam @acionar. Dados SINTÉTICOS; a API do
// portal é simulada.
import { criarI18n, instalarUi, resolverMarca, SanteSelecao } from '@sgh/ui';
import { flushPromises, mount } from '@vue/test-utils';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { type App, nextTick } from 'vue';
import { mensagensWeb } from '../../../i18n/pt-BR.js';
import { chaveParaOsDados } from '../chave-credenciamento.js';
import PortalPrestadorCredenciamentoTela from './PortalPrestadorCredenciamentoTela.vue';

const api = vi.hoisted(() => ({ pedir: vi.fn(), apoio: vi.fn() }));
vi.mock('../api-portal-prestador.js', () => ({
  apoioCredenciamentoPublico: api.apoio,
  pedirCredenciamentoPublico: api.pedir,
}));
vi.mock('vue-router', async (original) => ({
  ...(await original<typeof import('vue-router')>()),
  useRoute: () => ({ query: { estabelecimento: 'h1' }, params: {} }),
}));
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
if (!('ResizeObserver' in window)) {
  (window as unknown as { ResizeObserver: unknown }).ResizeObserver = class {
    observe(): void {}
    unobserve(): void {}
    disconnect(): void {}
  };
}

const apoio = {
  tiposPrestador: [
    { id: 1, descricao: 'Médico', natureza: 'fisica' },
    { id: 2, descricao: 'Clínica', natureza: 'juridica' },
  ],
  conselhos: [{ id: 10, sigla: 'CRM', descricao: 'Conselho de Medicina', porUf: true }],
  ufs: [{ id: 35, sigla: 'SP' }],
  especialidades: [{ id: 100, descricao: 'Cardiologia', conselho: 10 }],
};
// CNPJ sintético com dígito válido.
const CNPJ = '11222333000181';
const ui = { install: (app: App) => instalarUi(app, resolverMarca(undefined).pacote) };
const montar = () =>
  mount(PortalPrestadorCredenciamentoTela as never, {
    attachTo: document.body,
    global: {
      plugins: [criarI18n(mensagensWeb as unknown as Record<string, unknown>), ui] as never,
    },
  });
type Tela = ReturnType<typeof montar>;
async function escolher(w: Tela, testid: string, valor: unknown): Promise<void> {
  const s = w
    .findAllComponents(SanteSelecao)
    .find((c) => c.attributes('data-testid') === testid || c.find(`[data-testid="${testid}"]`).exists());
  if (!s) throw new Error(`seleção ${testid} ausente`);
  s.vm.$emit('update:modelValue', valor);
  await nextTick();
}
async function preencher(w: Tela): Promise<void> {
  await escolher(w, 'pp-cred-pessoa', 'juridica');
  await w.get('#pp-cred-nome').setValue('Clínica Sintética');
  await w.get('#pp-cred-documento').setValue(CNPJ);
  await w.get('#pp-cred-email').setValue('clinica@exemplo.test');
  await w.get('#pp-cred-cnes').setValue('1234567');
  await escolher(w, 'pp-cred-tipo', 2);
}
const confirmar = async (w: Tela) => {
  await w.get('[data-testid="pp-cred-enviar"]').trigger('click');
  await flushPromises();
};

afterEach(() => {
  api.pedir.mockReset();
  api.apoio.mockReset();
  document.body.innerHTML = '';
});

describe('PortalPrestadorCredenciamentoTela', () => {
  it('a confirmação trava os campos; nova tentativa reenvia com a mesma chave; dados mudados, chave nova', async () => {
    api.apoio.mockResolvedValue(apoio);
    api.pedir
      .mockRejectedValueOnce(new TypeError('Failed to fetch'))
      .mockResolvedValueOnce({ ok: true, numero: '1', mensagem: 'Pedido recebido.' });
    const w = montar();
    await flushPromises();
    await preencher(w);
    await w.get('form').trigger('submit');
    await flushPromises();
    expect(w.find('[data-testid="pp-cred-confirmacao"]').exists()).toBe(true);
    // Campos travados enquanto se confirma.
    const campos = w.get('[data-testid="pp-cred-campos"]');
    expect(campos.attributes('disabled')).toBeDefined();
    expect((w.get('#pp-cred-email').element as HTMLInputElement).matches(':disabled')).toBe(true);

    await confirmar(w); // falha de rede: continua na confirmação
    expect(w.find('[data-testid="pp-cred-falha"]').exists()).toBe(true);
    expect(w.find('[data-testid="pp-cred-confirmacao"]').exists()).toBe(true);
    await confirmar(w); // nova tentativa
    expect(api.pedir).toHaveBeenCalledTimes(2);
    const [h1, e1, k1] = api.pedir.mock.calls[0] as [string, unknown, string];
    const [, e2, k2] = api.pedir.mock.calls[1] as [string, unknown, string];
    expect(h1).toBe('h1');
    expect(k1).toMatch(/^p10\.cred\./);
    expect(k2).toBe(k1);
    expect(e2).toEqual(e1);
    expect(w.get('[data-testid="pp-cred-recebido"]').text()).toBe('Pedido recebido.');
  });

  it('"Voltar" e confirmar de novo sem mudar nada: mesma chave; mudar um dado sai da confirmação e troca a chave', async () => {
    api.apoio.mockResolvedValue(apoio);
    api.pedir.mockRejectedValue(new TypeError('Failed to fetch'));
    const w = montar();
    await flushPromises();
    await preencher(w);
    await w.get('form').trigger('submit');
    await flushPromises();
    await confirmar(w);
    // Voltar (botão com @acionar) e revisar de novo, sem mudança.
    const voltar = w.findAll('.acoes button').find((b) => b.attributes('data-testid') !== 'pp-cred-enviar');
    await voltar!.trigger('click');
    await nextTick();
    expect(w.find('[data-testid="pp-cred-confirmacao"]').exists()).toBe(false);
    await w.get('form').trigger('submit');
    await flushPromises();
    await confirmar(w);
    // Mudança nos dados com a confirmação aberta: sai da confirmação.
    w.get('[data-testid="pp-cred-campos"]').element.removeAttribute('disabled');
    await w.get('#pp-cred-email').setValue('outra@exemplo.test');
    await flushPromises();
    expect(w.find('[data-testid="pp-cred-confirmacao"]').exists()).toBe(false);
    await w.get('form').trigger('submit');
    await flushPromises();
    await confirmar(w);
    const chaves = api.pedir.mock.calls.map((c) => c[2] as string);
    expect(chaves).toHaveLength(3);
    expect(chaves[1]).toBe(chaves[0]);
    expect(chaves[2]).not.toBe(chaves[0]);
  });

  it('chaveParaOsDados: a mesma para os mesmos dados, nova quando mudam', () => {
    let n = 0;
    const gerar = () => `k${++n}`;
    const a = chaveParaOsDados(null, 'x', gerar);
    expect(a).toEqual({ chave: 'k1', assinatura: 'x' });
    expect(chaveParaOsDados(a, 'x', gerar)).toBe(a);
    expect(chaveParaOsDados(a, 'y', gerar)).toEqual({ chave: 'k2', assinatura: 'y' });
  });
});
