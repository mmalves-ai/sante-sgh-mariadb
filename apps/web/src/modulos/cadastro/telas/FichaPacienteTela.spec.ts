// @vitest-environment jsdom
// Endereço da ficha do paciente (dados SINTÉTICOS, leituras simuladas): o município escolhido vale só para o CEP em que
// foi pedido, e o CEP novo do cadastro leva junto a rua e o bairro que a tela mostra.
import { criarI18n, instalarUi, resolverMarca } from '@sgh/ui';
import { QueryClient, VueQueryPlugin } from '@tanstack/vue-query';
import { flushPromises, mount, type VueWrapper } from '@vue/test-utils';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import type { App } from 'vue';
import { createMemoryHistory, createRouter } from 'vue-router';
import { definirSessaoDaTela } from '../../../casca/sessao/pode.js';
import { mensagensWeb } from '../../../i18n/pt-BR.js';
import * as api from '../api-cadastro.js';
import MunicipioSemCep from '../componentes/MunicipioSemCep.vue';
import FichaPacienteTela from './FichaPacienteTela.vue';

vi.mock('../api-cadastro.js', async (original) => ({
  ...(await original<typeof api>()),
  lerFicha: vi.fn(),
  lerEnderecoCep: vi.fn(),
  alterarPaciente: vi.fn(async () => ({ idPaciente: 5 })),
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

const FICHA = {
  id: 5,
  versao: '1',
  prontuario: 5,
  ativo: true,
  permissoes: { lerHistorico: false, editar: true },
  gravacao: { alterar: true, motivo: null },
  identificacao: {
    nome: 'PACIENTE SINTETICO',
    nascimento: '1980-02-29',
    sexo: 'F',
    naturalidade: 'BELO HORIZONTE',
    ufNaturalidade: 'MG',
  },
  filiacao: {},
  documentos: { mascarados: true },
  endereco: { cep: '30000000', logradouro: 'RUA A', numero: 1, bairro: 'CENTRO' },
  contatos: {},
  responsavel: {},
  estrangeiro: {},
  carteirinhas: [],
  clinicoLegado: {},
  cadastro: { em: null, alteradoEm: null },
};

async function abrir(): Promise<VueWrapper> {
  definirSessaoDaTela({ permissoes: ['cadastro.paciente.ler', 'cadastro.paciente.editar'] } as never);
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [{ path: '/:p(.*)*', component: { template: '<div/>' } }],
  });
  const w = mount(FichaPacienteTela as never, {
    props: { id: '5' } as never,
    global: {
      plugins: [
        router,
        criarI18n(mensagensWeb as unknown as Record<string, unknown>),
        { install: (app: App) => instalarUi(app, resolverMarca(undefined).pacote) },
        [VueQueryPlugin, { queryClient: new QueryClient({ defaultOptions: { queries: { retry: false } } }) }],
      ] as never,
      stubs: {
        MunicipioSemCep: true,
        ConsentimentosPaciente: true,
        DemografiaPaciente: true,
        VinculosPaciente: true,
        ContaPortalPaciente: true,
      },
    },
  });
  await flushPromises();
  await w.get('[data-testid="botao-editar"]').trigger('click');
  await flushPromises();
  return w;
}
async function digitarCep(w: VueWrapper, cep: string): Promise<void> {
  const raiz = w.get('[data-testid="campo-cep"]');
  const campo = raiz.element.tagName === 'INPUT' ? raiz : raiz.get('input');
  await campo.setValue(cep);
  await campo.trigger('blur');
  await flushPromises();
}
async function salvar(w: VueWrapper): Promise<void> {
  await w.get('[data-testid="form-paciente"]').trigger('submit');
  await flushPromises();
}

describe('FichaPacienteTela: endereço', () => {
  beforeEach(() => {
    vi.mocked(api.lerFicha).mockResolvedValue(FICHA as never);
    vi.mocked(api.alterarPaciente).mockClear();
  });

  it('o município escolhido para um CEP não vale para outro; sair do mesmo CEP não o apaga', async () => {
    vi.mocked(api.lerEnderecoCep).mockResolvedValue(null);
    const w = await abrir();
    await digitarCep(w, '00000002');
    w.getComponent(MunicipioSemCep).vm.$emit('update:modelValue', 77);
    await digitarCep(w, '00000002');
    expect(w.getComponent(MunicipioSemCep).props('modelValue')).toBe(77);
    await digitarCep(w, '00000003');
    expect(w.getComponent(MunicipioSemCep).props('modelValue')).toBeNull();
    await salvar(w);
    expect(w.get('[data-testid="recusa-paciente"]').text()).toMatch(/escolha o município/);
    expect(api.alterarPaciente).not.toHaveBeenCalled();
    w.getComponent(MunicipioSemCep).vm.$emit('update:modelValue', 88);
    await salvar(w);
    expect(vi.mocked(api.alterarPaciente).mock.calls[0]?.[2]).toEqual({
      cep: '00000003',
      municipioEndereco: 88,
    });
    w.unmount();
  });

  it('CEP do cadastro: a rua e o bairro que a tela mostra vão junto, mesmo iguais aos de antes', async () => {
    vi.mocked(api.lerEnderecoCep).mockResolvedValue({
      cep: '30000001',
      logradouro: 'RUA A',
      bairro: 'CENTRO',
      cidade: 'BELO HORIZONTE',
      uf: 'MG',
    } as never);
    const w = await abrir();
    await digitarCep(w, '30000001');
    await salvar(w);
    expect(vi.mocked(api.alterarPaciente).mock.calls[0]?.[2]).toEqual({
      cep: '30000001',
      logradouro: 'RUA A',
      bairro: 'CENTRO',
    });
    w.unmount();
  });
});
