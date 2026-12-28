// @vitest-environment jsdom
// Revisão das telas do prontuário: quem só consulta não vê o botão que a API recusaria, o formulário do estudo volta com
// o que já foi informado (enviar em branco apagaria o CAAE) e a tela que não achou o registro continua com título.
// Dados SINTÉTICOS; o fetch é simulado.
import { criarI18n, instalarUi, resolverMarca } from '@sgh/ui';
import { QueryClient, VueQueryPlugin } from '@tanstack/vue-query';
import { flushPromises, mount } from '@vue/test-utils';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import type { App, Component } from 'vue';
import { definirSessaoDaTela } from '../../../casca/sessao/pode.js';
import { mensagensWeb } from '../../../i18n/pt-BR.js';
import IndicesUtiTela from '../../enfermagem/telas/IndicesUtiTela.vue';
import ObstetriciaTela from '../../especialidades/telas/ObstetriciaTela.vue';
import AvisosClinicosRegrasTela from './AvisosClinicosRegrasTela.vue';
import ConfiguracaoSetorProntuarioTela from './ConfiguracaoSetorProntuarioTela.vue';
import EquipeAssistencialTela from './EquipeAssistencialTela.vue';
import PesquisaClinicaTela from './PesquisaClinicaTela.vue';

if (!window.matchMedia) {
  window.matchMedia = (consulta: string) =>
    ({
      matches: false,
      media: consulta,
      addEventListener: () => undefined,
      removeEventListener: () => undefined,
    }) as unknown as MediaQueryList;
}
vi.mock('vue-router', async (original) => ({
  ...(await original<typeof import('vue-router')>()),
  useRouter: () => ({ push: () => undefined }),
  useRoute: () => ({ query: {}, params: {} }),
}));
const ui = { install: (app: App) => instalarUi(app, resolverMarca(undefined).pacote) };
const estudo = {
  id: 7,
  codigo: 'EST-7',
  titulo: 'Estudo sintético',
  tituloResumido: null,
  numeroCaae: '12345678.9.0000.1234',
  registroEnsaio: null,
  fase: 'fase_3',
  situacao: 'aprovada',
  aprovacaoEticaEm: '2028-02-29',
  aprovadoComite: true,
  aprovadoDiretoria: false,
  inicio: '2028-02-29',
  fim: null,
  diasProcessamento: null,
  recruta: false,
  versao: 2,
  equipe: [],
  criterios: [],
  triagens: [],
  participantes: [],
};
const membro = {
  id: 1,
  profissional: 5,
  profissionalNome: 'Profissional sintético',
  funcao: 1,
  funcaoDescricao: 'Médico responsável',
  responsavelPrincipal: true,
  recebeNotificacao: true,
  inicio: '2026-12-31T08:05:00',
  fim: null,
  motivoSaida: null,
};
const enviados: { url: string; corpo: Record<string, unknown> }[] = [];
beforeEach(() => {
  enviados.length = 0;
  vi.stubGlobal(
    'fetch',
    vi.fn(async (alvo: string | URL | Request, opcoes?: RequestInit) => {
      const url = String(alvo instanceof Request ? alvo.url : alvo);
      const responder = (corpo: unknown, status = 200) =>
        new Response(JSON.stringify(corpo), { status, headers: { 'content-type': 'application/json' } });
      if (opcoes?.method && opcoes.method !== 'GET') {
        enviados.push({ url, corpo: JSON.parse(String(opcoes.body)) });
        return responder({ id: 1, versao: 3 });
      }
      if (url.includes('/avisos-clinicos/regras'))
        return responder({
          tipos: [],
          regras: [],
          recentes: [],
          opcoes: { setor: [], especialidade: [], categoria_profissional: [], perfil: [], usuario: [] },
        });
      if (url.includes('/prontuario-setor')) return responder({ itens: [], setores: [], padrao: null });
      if (url.includes('/equipe/atendimento/')) return responder({ membros: [membro] });
      if (url.includes('/equipe/padroes')) return responder({ itens: [], sugeridos: [] });
      if (url.includes('/equipe/funcoes')) return responder({ itens: [] });
      if (url.endsWith('/pesquisa/7')) return responder(estudo);
      if (url.endsWith('/pesquisa'))
        return responder({
          estudos: [
            {
              id: 7,
              codigo: 'EST-7',
              titulo: 'Estudo sintético',
              situacao: 'aprovada',
              fase: 'fase_3',
              numeroCaae: null,
              investigador: null,
              inicio: null,
              fim: null,
              versao: 2,
              participantes: 0,
              candidatos: 0,
            },
          ],
          triagemAutomatica: false,
        });
      if (url.includes('/uti/unidades')) return responder([]);
      return responder(
        { type: 'urn:sgh:problema:nao-encontrado', title: 'Não encontrado', status: 404 },
        404,
      );
    }),
  );
});
afterEach(() => {
  definirSessaoDaTela(null);
  vi.unstubAllGlobals();
});
async function montar(tela: Component, permissoes: string[], props: Record<string, unknown> = {}) {
  definirSessaoDaTela({ permissoes, escopos: undefined } as never);
  const w = mount(tela, {
    props,
    global: {
      plugins: [
        ui,
        criarI18n(mensagensWeb),
        [VueQueryPlugin, { queryClient: new QueryClient({ defaultOptions: { queries: { retry: false } } }) }],
      ],
      stubs: { RouterLink: true },
    },
  });
  await flushPromises();
  await flushPromises();
  return w;
}

describe('cadastros do prontuário: só consulta não vê o que a API recusa', () => {
  it('regras de aviso clínico', async () => {
    const so = await montar(AvisosClinicosRegrasTela, ['pep.admin.ler']);
    for (const x of ['avr-tipo-novo', 'avr-form', 'avr-emitir'])
      expect(so.find(`[data-testid="${x}"]`).exists(), x).toBe(false);
    expect(so.find('[data-testid="avr-so-consulta"]').exists()).toBe(true);
    const edita = await montar(AvisosClinicosRegrasTela, ['pep.admin.ler', 'pep.admin.editar']);
    for (const x of ['avr-tipo-novo', 'avr-form', 'avr-emitir'])
      expect(edita.find(`[data-testid="${x}"]`).exists(), x).toBe(true);
  });

  it('regras do prontuário por setor', async () => {
    const so = await montar(ConfiguracaoSetorProntuarioTela, ['pep.admin.ler']);
    expect(so.find('[data-testid="cfg-nova"]').exists()).toBe(false);
    expect(so.find('[data-testid="cfg-so-consulta"]').exists()).toBe(true);
    const edita = await montar(ConfiguracaoSetorProntuarioTela, ['pep.admin.ler', 'pep.admin.editar']);
    expect(edita.find('[data-testid="cfg-nova"]').exists()).toBe(true);
  });

  it('equipe do atendimento: incluir e encerrar só com a permissão da equipe, com a data em português', async () => {
    const so = await montar(EquipeAssistencialTela, ['pep.painel.ler'], { atendimento: '1' });
    expect(so.text()).toContain('31/12/2026 08:05');
    for (const x of ['equipe-incluir', 'equipe-sair-5', 'equipe-encerrar'])
      expect(so.find(`[data-testid="${x}"]`).exists(), x).toBe(false);
    const cuida = await montar(EquipeAssistencialTela, ['pep.painel.ler', 'pep.equipe.gerenciar'], {
      atendimento: '1',
    });
    for (const x of ['equipe-incluir', 'equipe-sair-5', 'equipe-encerrar'])
      expect(cuida.find(`[data-testid="${x}"]`).exists(), x).toBe(true);
  });
});

describe('pesquisa clínica', () => {
  const abrir = async (permissoes: string[]) => {
    const w = await montar(PesquisaClinicaTela, ['pep.pesquisa.ler', ...permissoes]);
    await w.find('[data-testid="pesquisa-abrir-7"]').trigger('click');
    await flushPromises();
    await flushPromises();
    return w;
  };

  it('cadastrar pede gerir e triar pede triar', async () => {
    const so = await abrir([]);
    expect(so.text()).toContain('29/02/2028');
    for (const x of ['pesquisa-novo', 'pesquisa-situacao', 'pesquisa-criterio', 'pesquisa-triar'])
      expect(so.find(`[data-testid="${x}"]`).exists(), x).toBe(false);
    const tria = await abrir(['pep.pesquisa.triar']);
    expect(tria.find('[data-testid="pesquisa-triar"]').exists()).toBe(true);
    expect(tria.find('[data-testid="pesquisa-novo"]').exists()).toBe(false);
  });

  it('mudar a situação leva o CAAE e a aprovação já informados', async () => {
    const w = await abrir(['pep.pesquisa.gerir']);
    await w.find('[data-testid="pesquisa-situacao"]').trigger('submit');
    await flushPromises();
    expect(enviados[0]?.corpo).toMatchObject({
      versao: 2,
      situacao: 'recrutando',
      numeroCaae: '12345678.9.0000.1234',
      aprovacaoEticaEm: '2028-02-29',
      aprovadoComite: true,
    });
  });

  it('valor mínimo apagado vai como não informado, e o decimal é aceito', async () => {
    const w = await abrir(['pep.pesquisa.gerir']);
    const form = w.find('[data-testid="pesquisa-criterio"]');
    const [, minimo, maximo] = form.findAll('input[type="number"]');
    expect(minimo?.attributes('step')).toBe('any');
    await minimo?.setValue('18.5');
    await maximo?.setValue('80');
    await maximo?.setValue('');
    await form.trigger('submit');
    await flushPromises();
    expect(enviados[0]?.corpo).toMatchObject({ valorMinimo: 18.5, valorMaximo: null });
  });
});

describe('estados sem dado', () => {
  it('internação que não existe: a tela mantém o título', async () => {
    const w = await montar(ObstetriciaTela, [], { reg: '1' });
    expect(w.find('h1').text()).toBe('Obstetrícia e neonatologia');
  });

  it('hospital sem unidade de internação: mensagem no lugar de "Carregando"', async () => {
    const w = await montar(IndicesUtiTela, ['pep.indiceUti.ler']);
    expect(w.find('[data-testid="ui-sem-unidade"]').exists()).toBe(true);
    expect(w.text()).not.toContain('Carregando');
  });
});
