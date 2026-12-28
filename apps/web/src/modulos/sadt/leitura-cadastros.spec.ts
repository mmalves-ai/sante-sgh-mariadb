// @vitest-environment jsdom
// Quem só consulta o diagnóstico continua lendo o conteúdo (procedimento operacional do exame e modelo de laudo), sem
// nenhum botão de gravar; e o conflito de versão no modelo de laudo relê a lista sem apagar o que foi digitado.
// Dados SINTÉTICOS; o fetch é simulado.
import { criarI18n, instalarUi, resolverMarca } from '@sgh/ui';
import { flushPromises, mount } from '@vue/test-utils';
import { afterEach, describe, expect, it, vi } from 'vitest';
import type { App } from 'vue';
import { definirSessaoDaTela } from '../../casca/sessao/pode.js';
import { mensagensWeb } from '../../i18n/pt-BR.js';
import ProcedimentosExame from './componentes/ProcedimentosExame.vue';
import LaudoModelosTela from './telas/LaudoModelosTela.vue';

if (!window.matchMedia) {
  window.matchMedia = (consulta: string) =>
    ({
      matches: false,
      media: consulta,
      addEventListener: () => undefined,
      removeEventListener: () => undefined,
    }) as unknown as MediaQueryList;
}
const ui = { install: (app: App) => instalarUi(app, resolverMarca(undefined).pacote) };
const global = () => ({
  plugins: [criarI18n(mensagensWeb as unknown as Record<string, unknown>), ui],
  stubs: { RouterLink: true },
});
const sessao = (...permissoes: string[]) => definirSessaoDaTela({ permissoes } as never);
const responder = (corpo: unknown, status = 200) =>
  new Response(JSON.stringify(corpo), {
    status,
    headers: { 'content-type': status === 200 ? 'application/json' : 'application/problem+json' },
  });

afterEach(() => {
  definirSessaoDaTela(null);
  vi.unstubAllGlobals();
});

describe('procedimento operacional do exame', () => {
  const pop = {
    id: 5,
    versao: 1,
    versaoDocumento: 1,
    codigoDocumento: 'POP-01',
    titulo: 'Glicose',
    metodologia: 'Método enzimático',
  };
  const montar = (situacao: string) =>
    mount(ProcedimentosExame, {
      props: { exameId: 900, procedimentos: [{ ...pop, situacao }] },
      global: global(),
    });

  it.each(['aprovado', 'rascunho', 'em_revisao'])(
    'quem só lê abre o documento %s e não vê como gravar',
    async (situacao) => {
      sessao('sadt.catalogo.ler');
      const w = montar(situacao);
      await w.get('[data-testid="abrir-procedimento"]').trigger('click');
      const texto = w.get<HTMLTextAreaElement>('textarea[name="metodologia"]').element;
      expect(texto.value).toBe('Método enzimático');
      for (const c of w.findAll('input, textarea')) expect(c.attributes()).toHaveProperty('disabled');
      expect(w.findAll('button').map((b) => b.text())).toEqual(['Abrir']);
    },
  );

  it('quem edita o catálogo abre o rascunho com os campos liberados', async () => {
    sessao('sadt.catalogo.ler', 'sadt.catalogo.editar');
    const w = montar('rascunho');
    await w.get('[data-testid="abrir-procedimento"]').trigger('click');
    expect(w.get('textarea[name="metodologia"]').attributes()).not.toHaveProperty('disabled');
    expect(w.find('[data-testid="salvar-procedimento"]').exists()).toBe(true);
  });
});

describe('modelos de laudo', () => {
  const modelo = (versao: number, texto: string) => ({
    id: 7,
    versao,
    codigo: 'ECO-N',
    nome: 'Ecocardiograma normal',
    tipo: 'normal',
    atalho: null,
    texto,
    ativo: true,
    exame: null,
    exameNome: null,
    setor: null,
    setorNome: null,
    pessoal: false,
  });
  const lista = (m: ReturnType<typeof modelo>) => ({
    itens: [m],
    exames: [],
    setores: [],
    temProfissional: true,
  });
  const valor = (w: ReturnType<typeof mount>) =>
    w.get<HTMLTextAreaElement>('[data-testid="modelo-texto"]').element.value;

  it('quem só lê abre o modelo e lê o texto, com a ficha travada', async () => {
    sessao('sadt.laudo.ler');
    vi.stubGlobal(
      'fetch',
      vi.fn(() => Promise.resolve(responder(lista(modelo(1, 'Texto do modelo.'))))),
    );
    const w = mount(LaudoModelosTela, { global: global() });
    await flushPromises();
    expect(w.find('[data-testid="modelo-ficha"]').exists()).toBe(false);
    const abrir = w.get('[data-testid="modelo-editar-7"]');
    expect(abrir.text()).toBe('Abrir');
    await abrir.trigger('click');
    expect(valor(w)).toBe('Texto do modelo.');
    for (const id of ['codigo', 'nome', 'atalho', 'texto'])
      expect(w.get(`[data-testid="modelo-${id}"]`).attributes()).toHaveProperty('readonly');
    expect(w.get('[data-testid="modelo-ativo"]').attributes()).toHaveProperty('disabled');
    for (const id of ['modelo-salvar', 'modelo-novo'])
      expect(w.find(`[data-testid="${id}"]`).exists()).toBe(false);
  });

  it('no conflito de versão, relê a lista, guarda o digitado e o modelo reaberto grava', async () => {
    sessao('sadt.laudo.ler', 'sadt.laudo.criar');
    let atual = modelo(1, 'Texto um.');
    const versoes: unknown[] = [];
    vi.stubGlobal(
      'fetch',
      vi.fn((_url: string, opcoes?: RequestInit) => {
        if ((opcoes?.method ?? 'GET') === 'GET') return Promise.resolve(responder(lista(atual)));
        const corpo = JSON.parse(String(opcoes?.body)) as { versao: number; texto: string };
        versoes.push(corpo.versao);
        if (corpo.versao !== atual.versao)
          return Promise.resolve(
            responder(
              { type: 'sgh:conflito', title: 'Conflito', status: 409, codigo: 'conflito-versao' },
              409,
            ),
          );
        atual = modelo(atual.versao + 1, corpo.texto);
        return Promise.resolve(responder({ id: 7, campos: [] }));
      }),
    );
    const w = mount(LaudoModelosTela, { global: global() });
    await flushPromises();
    await w.get('[data-testid="modelo-editar-7"]').trigger('click');
    atual = modelo(2, 'Texto da outra pessoa.');
    await w.get('[data-testid="modelo-texto"]').setValue('O que eu digitei.');
    await w.get('[data-testid="modelo-ficha"]').trigger('submit');
    await flushPromises();
    expect(w.get('[data-testid="modelo-conflito"]').text()).toContain('alterou este modelo');
    expect(w.text()).not.toContain('O exame foi alterado');
    expect(valor(w)).toBe('O que eu digitei.');

    await w.get('[data-testid="modelo-editar-7"]').trigger('click');
    expect(w.find('[data-testid="modelo-conflito"]').exists()).toBe(false);
    expect(valor(w)).toBe('Texto da outra pessoa.');
    await w.get('[data-testid="modelo-texto"]').setValue('Texto final.');
    await w.get('[data-testid="modelo-ficha"]').trigger('submit');
    await flushPromises();
    expect(versoes).toEqual([1, 2]);
    expect(w.get('[data-testid="modelo-mensagem"]').text()).toContain('Modelo gravado');
  });
});
