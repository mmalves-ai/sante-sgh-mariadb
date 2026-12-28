// @vitest-environment jsdom
// Revisão das telas do prontuário: os botões seguem a mesma permissão da API (seções e períodos do sumário de alta) e o
// exame de fora não descarta calado a linha fora do formato. Dados SINTÉTICOS; o fetch é simulado.
import { criarI18n, instalarUi, resolverMarca } from '@sgh/ui';
import { QueryClient, VueQueryPlugin } from '@tanstack/vue-query';
import { flushPromises, mount } from '@vue/test-utils';
import { afterEach, describe, expect, it, vi } from 'vitest';
import type { App } from 'vue';
import { definirSessaoDaTela } from '../../../casca/sessao/pode.js';
import { mensagensWeb } from '../../../i18n/pt-BR.js';
import AbaResultados from './abas/AbaResultados.vue';
import ProntuarioPacienteTela from './ProntuarioPacienteTela.vue';
import SumarioAltaSecoesTela from './SumarioAltaSecoesTela.vue';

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
const secao = (id: number, codigo: string, estabelecimento: number | null) => ({
  id,
  estabelecimento,
  codigo,
  descricao: codigo,
  tipoConteudo: 'texto_livre',
  tipoAtendimento: 'internacao',
  ordem: 1,
  obrigatorio: false,
  periodo: null,
  periodoConsulta: null,
  ativo: true,
  versao: 1,
});
const periodo = {
  id: 9,
  codigo: 'p9',
  descricao: 'Período sintético',
  atendimentoInteiro: false,
  horasRetroativas: 12,
  ordem: 0,
  ativo: true,
  versao: 1,
};
const enviados: { url: string; corpo: unknown }[] = [];
function simular() {
  enviados.length = 0;
  vi.stubGlobal(
    'fetch',
    vi.fn(async (alvo: string | URL | Request, opcoes?: RequestInit) => {
      const url = String(alvo instanceof Request ? alvo.url : alvo);
      if (opcoes?.method && opcoes.method !== 'GET')
        enviados.push({ url, corpo: JSON.parse(String(opcoes.body)) });
      const corpo = url.includes('/secoes')
        ? { itens: [secao(1, 'do-hospital', 1), secao(2, 'do-cliente', null)], vigentes: [] }
        : url.includes('/periodos')
          ? { itens: [periodo] }
          : url.endsWith('/resultados')
            ? {
                resultados: [],
                tendencias: [],
                pendentesCiencia: 0,
                ciencia: { pode: false, motivo: null },
                externo: { pode: true, motivo: null },
              }
            : url.endsWith('/cabecalho')
              ? { atendimentoAtual: null, categoria: 'medico', contexto: {} }
              : {};
      return new Response(JSON.stringify(corpo), { headers: { 'content-type': 'application/json' } });
    }),
  );
}
const montadas: { unmount(): void }[] = [];
async function montar(tela: unknown, props: object, permissoes: string[], stubs = {}) {
  definirSessaoDaTela({ permissoes, escopos: null } as never);
  simular();
  const w = mount(
    tela as never,
    {
      attachTo: document.body,
      props,
      global: {
        stubs,
        plugins: [
          criarI18n(mensagensWeb as unknown as Record<string, unknown>),
          ui,
          [
            VueQueryPlugin,
            { queryClient: new QueryClient({ defaultOptions: { queries: { retry: false } } }) },
          ],
        ],
      },
    } as never,
  );
  montadas.push(w);
  await flushPromises();
  return w;
}
afterEach(() => {
  for (const w of montadas.splice(0)) w.unmount();
  definirSessaoDaTela(null);
  vi.unstubAllGlobals();
});

describe('seções do sumário de alta: botões pela permissão da API', () => {
  const tem = (w: Awaited<ReturnType<typeof montar>>, id: string) =>
    w.findAll(`[data-testid="${id}"]`).length;

  it('quem só lê não vê botão de gravar nem linha nova', async () => {
    const w = await montar(SumarioAltaSecoesTela, {}, ['pep.admin.ler']);
    expect(tem(w, 'sec-linha-do-hospital')).toBe(1);
    expect([tem(w, 'sec-gravar'), tem(w, 'sec-nova'), tem(w, 'sec-periodo-gravar')]).toEqual([0, 0, 0]);
  });

  it('quem edita o estabelecimento não grava a seção do cliente nem os períodos', async () => {
    const w = await montar(SumarioAltaSecoesTela, {}, ['pep.admin.ler', 'pep.admin.editar']);
    expect(w.find('[data-testid="sec-linha-do-hospital"] [data-testid="sec-gravar"]').exists()).toBe(true);
    expect(w.find('[data-testid="sec-linha-do-cliente"] [data-testid="sec-gravar"]').exists()).toBe(false);
    expect([tem(w, 'sec-periodo-gravar'), tem(w, 'sec-so-consulta')]).toEqual([0, 1]);
  });

  it('quem configura o cliente grava tudo', async () => {
    const w = await montar(SumarioAltaSecoesTela, {}, [
      'pep.admin.ler',
      'pep.admin.editar',
      'pep.admin.cliente',
    ]);
    expect([tem(w, 'sec-gravar'), tem(w, 'sec-periodo-gravar')]).toEqual([3, 2]);
  });
});

describe('exame de fora: nenhuma linha se perde', () => {
  it('a linha fora do formato é apontada e nada é gravado; o resultado com "=" vai inteiro', async () => {
    const w = await montar(AbaResultados, { paciente: 1 }, [], {
      ComparativoResultados: true,
      ImagensPaciente: true,
    });
    const form = w.get('[data-testid="form-exame-externo"]');
    const itens = w.get('[data-testid="externo-itens"]');
    await form.get('input[required]').setValue('Hemograma');
    await form.get('input[type="datetime-local"]').setValue('2024-02-29T23:59');
    await itens.setValue('Glicose 90\nHemoglobina = 0,05');
    expect(w.get('[data-testid="externo-linhas"]').text()).toContain('Glicose 90');
    await form.trigger('submit');
    await flushPromises();
    expect(enviados).toEqual([]);
    await itens.setValue('Relação = A = B\nHemoglobina = 0,05');
    await form.trigger('submit');
    await flushPromises();
    expect(enviados).toHaveLength(1);
    expect(enviados[0]!.corpo).toMatchObject({
      itens: [
        { elemento: 'Relação', resultado: 'A = B', tipo: 'T' },
        { elemento: 'Hemoglobina', resultado: '0,05', tipo: 'N' },
      ],
    });
    expect((itens.element as HTMLTextAreaElement).value).toBe('');
  });
});

describe('pedir parecer: o botão pede as duas permissões do caminho', () => {
  // O pedido entra na fila (interconsulta) e é gravado como registro clínico (evolução): com uma só, a rota barra.
  const botao = async (permissoes: string[]) => {
    const w = await montar(ProntuarioPacienteTela, { paciente: '1' }, ['pep.prontuario.ler', ...permissoes], {
      SanteCabecalhoPaciente: true,
      PrecaucaoNoCabecalho: true,
      AvisoRedePaciente: true,
      NotasAlertaPaciente: true,
      AtalhoAnotacoesAdministrativas: true,
      AtalhoEquipeAssistencial: true,
      RouterLink: true,
      RouterView: true,
    });
    expect(w.find('.acoes').exists()).toBe(true);
    return w.find('[data-testid="pedir-parecer"]').exists();
  };

  it('só aparece para quem pede parecer e também registra evolução', async () => {
    expect(await botao(['pep.interconsulta.criar'])).toBe(false);
    expect(await botao(['pep.evolucao.criar'])).toBe(false);
    expect(await botao(['pep.interconsulta.criar', 'pep.evolucao.criar'])).toBe(true);
  });
});
