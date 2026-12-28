// @vitest-environment jsdom
// Acesso de emergência ao prontuário: a recusa por falta de vínculo traz a oferta a quem tem a permissão, o diálogo usa a
// lista de motivos do hospital, a senha errada não abre nada e, aberto o acesso, o prontuário carrega na mesma tela.
// Dados SINTÉTICOS; o fetch é simulado.
import { criarI18n, instalarUi, resolverMarca } from '@sgh/ui';
import { QueryClient, VueQueryPlugin } from '@tanstack/vue-query';
import { enableAutoUnmount, flushPromises, mount } from '@vue/test-utils';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { type App, type Component, defineComponent, h, ref } from 'vue';
import { createMemoryHistory, createRouter, RouterView } from 'vue-router';
import { ErroApi } from '../../../casca/erros/problem-details.js';
import { definirSessaoDaTela } from '../../../casca/sessao/pode.js';
import { CHAVE_SESSAO } from '../../../casca/sessao/sessao.js';
import { mensagensWeb } from '../../../i18n/pt-BR.js';
import ErroProntuario from '../componentes/ErroProntuario.vue';
import RegistroClinicoTela from './RegistroClinicoTela.vue';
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
/** Tela em que a recusa veio da GRAVAÇÃO: o erro fica na tela, como nas telas de notas, plano de cuidado e outras. */
const TelaGrava = defineComponent({
  setup() {
    const erro = ref<unknown>(recusa(true));
    const outro = ref<unknown>(recusa(true));
    return () =>
      h('div', [
        h(ErroProntuario, { erro: erro.value }),
        h(ErroProntuario, { erro: outro.value }),
        h('button', { 'data-testid': 'gravar', onClick: () => (erro.value = recusa(true)) }),
      ]);
  },
});
const enviados: Record<string, unknown>[] = [];
/** Respostas do prontuário por rota (método e caminho), para as telas de verdade. */
let rotas: (metodo: string, url: string, corpo: Record<string, unknown>) => [number, unknown] | null = () =>
  null;
let cliente: QueryClient;
async function montar(permissoes: string[], tela: Component = Tela, endereco = '/pep/paciente/42') {
  aberto = false;
  enviados.length = 0;
  const sessao = {
    permissoes,
    rede: 'teste',
    estabelecimentos: [],
    estabelecimentoAtivo: 'h1',
    usuario: { id: '1', login: 'SINT.MEDICO' },
  } as never;
  definirSessaoDaTela(sessao);
  vi.stubGlobal(
    'fetch',
    vi.fn(async (url: string, o?: RequestInit) => {
      const json = (status: number, c: unknown) =>
        new Response(JSON.stringify(c), { status, headers: { 'content-type': 'application/json' } });
      if (String(url).endsWith('/motivos'))
        return json(200, { motivos: [{ codigo: 'do-hospital', descricao: 'Motivo do hospital' }] });
      const c = JSON.parse(String(o?.body ?? '{}')) as Record<string, unknown>;
      const r = rotas(o?.method ?? 'GET', String(url), c);
      if (r) return json(...r);
      enviados.push(c);
      if (c['senha'] !== 'certa')
        return json(401, { type: 'urn:sgh:problema:reautenticacao-necessaria', title: 'x', status: 401 });
      aberto = true;
      return json(201, {
        id: '7',
        inicio: '2026-12-28T12:00:00.000Z',
        fim: '2026-12-28T13:00:00.000Z',
        alerta: 'enfileirado',
      });
    }),
  );
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: '/pep/paciente/:paciente', component: tela },
      { path: '/pep/:paciente/registro/:modelo', component: tela, props: true },
      { path: '/:resto(.*)*', component: { render: () => null } },
    ],
  });
  await router.push(endereco);
  cliente = new QueryClient();
  cliente.setQueryData(CHAVE_SESSAO, sessao);
  const w = mount(RouterView, {
    attachTo: document.body,
    global: {
      plugins: [ui, router, criarI18n(mensagensWeb), [VueQueryPlugin, { queryClient: cliente }]],
    },
  });
  await flushPromises();
  return w;
}
// O vitest roda os afterEach do último para o primeiro: a tela sai antes de o documento ser esvaziado.
afterEach(() => {
  document.body.innerHTML = '';
  oferta = true;
  rotas = () => null;
  definirSessaoDaTela(null as never);
  vi.unstubAllGlobals();
});
enableAutoUnmount(afterEach);
const campo = (s: string) =>
  document.querySelector<HTMLInputElement>(`[data-testid="dialogo-quebra-vidro"] ${s}`)!;
function escrever(el: HTMLInputElement, v: string) {
  el.value = v;
  el.dispatchEvent(new Event('input', { bubbles: true }));
}

/** Preenche o diálogo com a senha certa e envia. */
async function abrirAcesso(w: Awaited<ReturnType<typeof montar>>) {
  await w.get('[data-testid="abrir-acesso-emergencia"]').trigger('click');
  await flushPromises();
  w.findComponent({ name: 'QuebraVidroDialogo' })
    .findComponent({ name: 'SanteSelecao' })
    .vm.$emit('update:modelValue', 'do-hospital');
  escrever(campo('textarea'), 'Parada no corredor; atendimento imediato');
  escrever(campo('input[type="password"]'), 'certa');
  await flushPromises();
  document
    .querySelector('[data-testid="dialogo-quebra-vidro"]')!
    .dispatchEvent(new Event('submit', { bubbles: true, cancelable: true }));
  await flushPromises();
  await flushPromises();
}

describe('acesso de emergência nas telas do prontuário', () => {
  it('recusa de gravação: aberto o acesso, a oferta sai de todas e a tela confirma; recusa nova oferece de novo', async () => {
    const w = await montar(['acesso.emergencia.solicitar'], TelaGrava);
    await abrirAcesso(w);
    expect(enviados).toHaveLength(1);
    expect(w.find('[data-testid="oferta-acesso-emergencia"]').exists()).toBe(false);
    expect(w.find('[data-testid="mensagem-erro"]').exists()).toBe(false);
    const hora = new Date('2026-12-28T13:00:00.000Z').toLocaleTimeString('pt-BR', {
      hour: '2-digit',
      minute: '2-digit',
    });
    expect(w.get('[data-testid="acesso-emergencia-aberto"]').text()).toContain(`aberto até ${hora}`);
    await w.get('[data-testid="gravar"]').trigger('click');
    expect(w.findAll('[data-testid="oferta-acesso-emergencia"]')).toHaveLength(1);
  });

  it('evolução em digitação: o acesso vence, é aberto de novo e o texto e o rascunho continuam', async () => {
    let vencido = false;
    let minuto = 10;
    let leituras = 0;
    const salvos: Record<string, unknown>[] = [];
    const negado = {
      type: 'urn:sgh:problema:sem-vinculo',
      title: 'Sem vínculo assistencial com o paciente',
      status: 403,
      quebraDeVidro: true,
    };
    const modelo = {
      id: 5,
      codigo: 'EVO',
      nome: 'Evolução',
      situacao: 'liberado',
      motivo: null,
      usoRecente: 0,
    };
    rotas = (metodo, url, corpo) => {
      if (!url.includes('/api/pep/registro/42/')) return null;
      if (vencido && !aberto) return [403, negado];
      if (url.endsWith('/modelos')) return [200, [modelo]];
      if (metodo === 'POST' && url.endsWith('/rascunho')) {
        salvos.push(corpo);
        return [200, { rascunho: 77, versao: `v${salvos.length}` }];
      }
      leituras += 1;
      return [
        200,
        {
          modelo,
          impressao: 'i',
          campos: [],
          preenchidos: [],
          rascunhos: [],
          rascunho: null,
          atendimentos: [
            { id: 9, numero: 9, tipo: 'internacao', entrada: null, unidade: null, leito: null, aberto: true },
          ],
          toleranciaRetroativoMin: 15,
          // O relógio do estabelecimento anda a cada leitura.
          agora: `2026-12-28T10:${minuto++}`,
          gravacao: { pode: true, motivo: null },
          avisos: [],
        },
      ];
    };
    const w = await montar(['acesso.emergencia.solicitar'], RegistroClinicoTela, '/pep/42/registro/EVO');
    const digitar = async (texto: string) => {
      w.findComponent({ name: 'FormRenderer' }).vm.$emit('atualizar', 31, { tipo: 'texto', texto });
      await flushPromises();
    };
    const respostas = () => w.findComponent({ name: 'FormRenderer' }).props('respostas');
    await digitar('Paciente estável, sem queixas');
    await w.get('[data-testid="salvar-rascunho"]').trigger('click');
    await flushPromises();
    expect(salvos).toHaveLength(1);
    await digitar('Paciente estável, sem queixas; mantida a conduta');
    vencido = true;
    await w.get('[data-testid="salvar-rascunho"]').trigger('click');
    await flushPromises();
    expect(w.findAll('[data-testid="oferta-acesso-emergencia"]')).toHaveLength(1);
    await abrirAcesso(w);
    expect(w.find('[data-testid="acesso-emergencia-aberto"]').exists()).toBe(true);
    // A releitura do formulário (a volta à janela faz a mesma) não apaga a digitação.
    const antes = leituras;
    await cliente.refetchQueries({ queryKey: ['pep', 'reg', 'form'] });
    await flushPromises();
    expect(leituras).toBe(antes + 1);
    expect(respostas()).toMatchObject({
      31: { valor: { texto: 'Paciente estável, sem queixas; mantida a conduta' } },
    });
    await w.get('[data-testid="salvar-rascunho"]').trigger('click');
    await flushPromises();
    expect(salvos).toHaveLength(2);
    expect(salvos[1]).toMatchObject({ rascunho: { id: 77, versao: 'v1' } });
    expect(w.find('[data-testid="acesso-emergencia-aberto"]').exists()).toBe(false);
  });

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
    oferta = false;
    w = await montar(['acesso.emergencia.solicitar']);
    expect(w.find('[data-testid="oferta-acesso-emergencia"]').exists()).toBe(false);
  });
});
