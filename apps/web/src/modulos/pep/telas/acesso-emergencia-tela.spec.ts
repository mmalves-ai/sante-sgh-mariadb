// @vitest-environment jsdom
// Acesso de emergência ao prontuário: a recusa por falta de vínculo traz a oferta a quem tem a permissão, o diálogo usa a
// lista de motivos do hospital, a senha errada não abre nada e, aberto o acesso, o prontuário carrega na mesma tela.
// Dados SINTÉTICOS; o fetch é simulado.
import { criarI18n, instalarUi, resolverMarca } from '@sgh/ui';
import { QueryClient, VueQueryPlugin } from '@tanstack/vue-query';
import { flushPromises, mount } from '@vue/test-utils';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { type App, defineComponent, h } from 'vue';
import { createMemoryHistory, createRouter } from 'vue-router';
import { ErroApi } from '../../../casca/erros/problem-details.js';
import { definirSessaoDaTela } from '../../../casca/sessao/pode.js';
import { mensagensWeb } from '../../../i18n/pt-BR.js';
import ErroProntuario from '../componentes/ErroProntuario.vue';
import { useQuery } from '@tanstack/vue-query';

if (!window.matchMedia) {
  window.matchMedia = (consulta: string) =>
    ({
      matches: false,
      media: consulta,
      addEventListener: () => undefined,
      removeEventListener: () => undefined,
    }) as unknown as MediaQueryList;
}
globalThis.ResizeObserver ??= class {
  observe() {}
  unobserve() {}
  disconnect() {}
} as never;
const ui = { install: (app: App) => instalarUi(app, resolverMarca(undefined).pacote) };
const recusa = (quebraDeVidro: boolean) =>
  new ErroApi(
    {
      type: 'urn:sgh:problema:sem-vinculo',
      title: 'Sem vínculo assistencial com o paciente',
      status: 403,
      quebraDeVidro,
    } as never,
    403,
  );

/** Tela com duas leituras do paciente, recusadas até o acesso de emergência ser aberto. */
let aberto = false;
let oferta = true;
const Tela = defineComponent({
  setup() {
    const ler = (chave: string) =>
      useQuery({
        queryKey: [chave],
        queryFn: () => (aberto ? Promise.resolve('prontuário lido') : Promise.reject(recusa(oferta))),
        retry: false,
      });
    const a = ler('a');
    const b = ler('b');
    return () =>
      h('div', [
        a.isError.value ? h(ErroProntuario, { erro: a.error.value }) : h('p', a.data.value),
        b.isError.value ? h(ErroProntuario, { erro: b.error.value }) : null,
      ]);
  },
});
const enviados: Record<string, unknown>[] = [];
async function montar(permissoes: string[]) {
  aberto = false;
  enviados.length = 0;
  definirSessaoDaTela({ permissoes, escopos: undefined, perfil: undefined } as never);
  vi.stubGlobal(
    'fetch',
    vi.fn(async (url: string, o?: RequestInit) => {
      const json = (status: number, c: unknown) =>
        new Response(JSON.stringify(c), { status, headers: { 'content-type': 'application/json' } });
      if (String(url).endsWith('/motivos'))
        return json(200, { motivos: [{ codigo: 'do-hospital', descricao: 'Motivo do hospital' }] });
      const c = JSON.parse(String(o?.body)) as Record<string, unknown>;
      enviados.push(c);
      if (c['senha'] !== 'certa')
        return json(401, { type: 'urn:sgh:problema:reautenticacao-necessaria', title: 'x', status: 401 });
      aberto = true;
      return json(201, { id: '7', inicio: 'x', fim: 'y', alerta: 'enfileirado' });
    }),
  );
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [{ path: '/pep/paciente/:paciente', component: Tela }],
  });
  await router.push('/pep/paciente/42');
  const w = mount(Tela, {
    attachTo: document.body,
    global: {
      plugins: [ui, router, criarI18n(mensagensWeb), [VueQueryPlugin, { queryClient: new QueryClient() }]],
    },
  });
  await flushPromises();
  return w;
}
afterEach(() => {
  document.body.innerHTML = '';
  oferta = true;
  definirSessaoDaTela(null as never);
  vi.unstubAllGlobals();
});
const campo = (s: string) =>
  document.querySelector<HTMLInputElement>(`[data-testid="dialogo-quebra-vidro"] ${s}`)!;
function escrever(el: HTMLInputElement, v: string) {
  el.value = v;
  el.dispatchEvent(new Event('input', { bubbles: true }));
}

describe('acesso de emergência nas telas do prontuário', () => {
  it('uma oferta só; senha errada não abre; aberto, a tela carrega o prontuário', async () => {
    const w = await montar(['acesso.emergencia.solicitar']);
    expect(w.findAll('[data-testid="oferta-acesso-emergencia"]')).toHaveLength(1);
    await w.get('[data-testid="abrir-acesso-emergencia"]').trigger('click');
    await flushPromises();
    const combo = w.findComponent({ name: 'QuebraVidroDialogo' }).findComponent({ name: 'SanteSelecao' });
    expect(combo.props('opcoes')).toEqual([{ valor: 'do-hospital', rotulo: 'Motivo do hospital' }]);
    combo.vm.$emit('update:modelValue', 'do-hospital');
    escrever(campo('textarea'), 'Parada no corredor; atendimento imediato');
    escrever(campo('input[type="password"]'), 'errada');
    await flushPromises();
    const enviar = () =>
      document
        .querySelector('[data-testid="dialogo-quebra-vidro"]')!
        .dispatchEvent(new Event('submit', { bubbles: true, cancelable: true }));
    enviar();
    await flushPromises();
    expect(enviados).toHaveLength(1);
    expect(w.text()).not.toContain('prontuário lido');
    expect(campo('input[type="password"]').value).toBe('');
    escrever(campo('input[type="password"]'), 'certa');
    await flushPromises();
    enviar();
    await flushPromises();
    expect(enviados[1]).toEqual({
      idPaciente: 42,
      motivo: 'do-hospital',
      justificativa: 'Parada no corredor; atendimento imediato',
      senha: 'certa',
    });
    expect(w.text()).toContain('prontuário lido');
    expect(w.find('[data-testid="oferta-acesso-emergencia"]').exists()).toBe(false);
  });

  it('sem a permissão, ou quando o servidor não oferece: só a recusa', async () => {
    let w = await montar(['pep.prontuario.ler']);
    expect(w.find('[data-testid="mensagem-erro"]').exists()).toBe(true);
    expect(w.find('[data-testid="oferta-acesso-emergencia"]').exists()).toBe(false);
    w.unmount();
    oferta = false;
    w = await montar(['acesso.emergencia.solicitar']);
    expect(w.find('[data-testid="oferta-acesso-emergencia"]').exists()).toBe(false);
  });
});
