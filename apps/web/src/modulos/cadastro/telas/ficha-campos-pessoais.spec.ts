// @vitest-environment jsdom
// Campos pessoais da ficha do paciente (dados SINTÉTICOS, leituras simuladas): CNS, estado civil, nome do pai e
// identidade digitados no cadastro novo vão na gravação.
import { criarI18n, instalarUi, resolverMarca } from '@sgh/ui';
import { QueryClient, VueQueryPlugin } from '@tanstack/vue-query';
import { flushPromises, mount, type VueWrapper } from '@vue/test-utils';
import { expect, it, vi } from 'vitest';
import type { App } from 'vue';
import { createMemoryHistory, createRouter } from 'vue-router';
import { definirSessaoDaTela } from '../../../casca/sessao/pode.js';
import { mensagensWeb } from '../../../i18n/pt-BR.js';
import * as api from '../api-cadastro.js';
import * as vinculos from '../api-vinculos.js';
import FichaPacienteTela from './FichaPacienteTela.vue';

vi.mock('../api-cadastro.js', async (original) => ({
  ...(await original<typeof api>()),
  lerFicha: vi.fn(),
  candidatosPorCpf: vi.fn(async () => ({ candidatos: [], itens: [] })),
  lerEnderecoCep: vi.fn(async () => ({
    logradouro: 'RUA A',
    bairro: 'CENTRO',
    cidade: 'BARBACENA',
    uf: 'MG',
  })),
  lerGravacaoCadastro: vi.fn(async () => ({ cadastrar: { pode: true, motivo: null } })),
  cadastrarPaciente: vi.fn(async () => ({ idPaciente: 5 })),
}));
vi.mock('../api-vinculos.js', async (original) => ({
  ...(await original<typeof vinculos>()),
  lerOpcoes: vi.fn(async () => ({ estadosCivis: [{ id: 2, codigo: 'casado', descricao: 'Casado(a)' }] })),
}));
if (!window.matchMedia)
  window.matchMedia = (() => ({
    matches: false,
    addEventListener: () => undefined,
    removeEventListener: () => undefined,
  })) as never;

it('o cadastro novo leva CNS, nome do pai, estado civil e identidade', async () => {
  definirSessaoDaTela({
    permissoes: ['cadastro.paciente.ler', 'cadastro.paciente.criar', 'cadastro.paciente.editar'],
  } as never);
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [{ path: '/:p(.*)*', component: { template: '<div/>' } }],
  });
  const w = mount(FichaPacienteTela as never, {
    props: { id: 'novo' } as never,
    global: {
      plugins: [
        router,
        criarI18n(mensagensWeb as unknown as Record<string, unknown>),
        { install: (app: App) => instalarUi(app, resolverMarca(undefined).pacote) },
        [VueQueryPlugin, { queryClient: new QueryClient({ defaultOptions: { queries: { retry: false } } }) }],
      ] as never,
      stubs: { MunicipioSemCep: true },
    },
  });
  await flushPromises();
  // Campo da biblioteca recebe o valor pelo modelo; o campo simples, pela digitação.
  const campo = async (id: string, v: string) => {
    const seletor = `[data-testid="${id}"]`;
    const c = (w.findAllComponents(seletor) as unknown as VueWrapper[]).find(
      (x) => 'modelValue' in x.props(),
    );
    if (c) c.vm.$emit('update:modelValue', v);
    else await w.get(seletor).setValue(v);
    await flushPromises();
  };
  await campo('campo-nome', 'JOÃO SINTÉTICO');
  await campo('campo-nascimento', '1980-02-29');
  await campo('campo-sexo', 'M');
  await campo('campo-mae', 'MARIA SINTÉTICA');
  await campo('campo-cpf', '529.982.247-25');
  await campo('campo-naturalidade', 'BARBACENA');
  await campo('campo-uf-naturalidade', 'MG');
  await campo('campo-cep', '36200000');
  await w.get('[data-testid="campo-cep"]').trigger('blur');
  await flushPromises();
  await campo('campo-cns', '700 0000 0000 0005');
  await campo('campo-pai', 'JOSÉ SINTÉTICO');
  await campo('campo-estado-civil', '2');
  await campo('campo-identidade', 'MG-12.345.678');
  await w.get('[data-testid="form-paciente"]').trigger('submit');
  await flushPromises();
  await flushPromises();
  expect(vi.mocked(api.cadastrarPaciente).mock.calls[0]?.[0]).toMatchObject({
    cns: '700000000000005',
    nomePai: 'JOSÉ SINTÉTICO',
    estadoCivil: 2,
    identidade: 'MG-12.345.678',
  });
});
