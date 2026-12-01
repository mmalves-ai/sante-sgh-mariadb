// @vitest-environment jsdom
// C3-004 (F3.5, 05-SADT linha 13): o lote da bancada vai ao equipamento do laboratório. O combo mostra só as interfaces
// ativas que enviam lista de trabalho; o envio leva os exames a processar e a repetir (sem os processados) pela rota
// POST /api/sadt/interfaces-equipamento/:id/pedidos; o exame sem código no equipamento é avisado pelo nome; sem
// interface elegível, o aviso manda cadastrar; sem permissão de ler as interfaces, o bloco some. Dados SINTÉTICOS; o
// fetch é simulado.
import { criarI18n, instalarUi, resolverMarca } from '@sgh/ui';
import { QueryClient, VueQueryPlugin } from '@tanstack/vue-query';
import { flushPromises, mount, type VueWrapper } from '@vue/test-utils';
import { afterEach, describe, expect, it, vi } from 'vitest';
import type { App } from 'vue';
import { mensagensWeb } from '../../../i18n/pt-BR.js';
import type { LoteDeTrabalho } from '../api-lote-trabalho.js';
import { examesAEnviar, interfacesQueEnviam, nomesSemDePara } from '../envio-equipamento.js';
import EnvioEquipamentoLote from './EnvioEquipamentoLote.vue';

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

interface Pedido {
  metodo: string;
  url: string;
  corpo: Record<string, unknown> | null;
}
function simular(responder: (p: Pedido) => { status: number; corpo: unknown } | undefined): Pedido[] {
  const pedidos: Pedido[] = [];
  vi.stubGlobal(
    'fetch',
    vi.fn(async (url: string, init?: RequestInit) => {
      const p: Pedido = {
        metodo: init?.method ?? 'GET',
        url: String(url),
        corpo: init?.body ? (JSON.parse(String(init.body)) as Record<string, unknown>) : null,
      };
      pedidos.push(p);
      const r = responder(p) ?? { status: 404, corpo: { type: 'nao-encontrado', title: 'x', status: 404 } };
      return new Response(JSON.stringify(r.corpo), {
        status: r.status,
        headers: { 'content-type': r.status >= 400 ? 'application/problem+json' : 'application/json' },
      });
    }),
  );
  return pedidos;
}
const ui = { install: (app: App) => instalarUi(app, resolverMarca(undefined).pacote) };
const montados: { unmount: () => void }[] = [];
afterEach(() => {
  for (const w of montados.splice(0)) w.unmount();
  vi.unstubAllGlobals();
  document.body.innerHTML = '';
});

const item = (exame: number, nome: string, situacao: LoteDeTrabalho['itens'][number]['situacao']) => ({
  id: 900 + exame,
  exame,
  sequencia: exame,
  posicaoSuporte: null,
  situacao,
  motivo: null,
  exameNome: nome,
  paciente: 'PACIENTE SINTETICO',
  amostra: `AM-${exame}`,
  urgente: false,
});
const LOTE: LoteDeTrabalho = {
  id: 61,
  numero: 'LT-8',
  bancada: 71,
  bancadaNome: 'BANCADA SINTETICA',
  data: '2026-03-15',
  situacao: 'aberto',
  analista: null,
  analistaNome: null,
  abertoEm: '2026-03-15T12:00:00.000Z',
  fechadoEm: null,
  impressoEm: null,
  itens: [
    item(11, 'POTASSIO SINTETICO', 'pendente'),
    item(12, 'SODIO SINTETICO', 'repetir'),
    item(13, 'UREIA SINTETICA', 'processado'),
  ],
} as LoteDeTrabalho;

const interfaceSint = (id: number, extra: Record<string, unknown> = {}) => ({
  id,
  versao: 1,
  codigo: `INT-${id}`,
  descricao: `INTERFACE SINTETICA ${id}`,
  modelo: 11,
  modeloNome: 'MODELO SINTETICO',
  protocolo: 'astm',
  sentido: 'bidirecional',
  host: null,
  porta: null,
  caminhoEnvio: null,
  caminhoRetorno: null,
  enviaListaTrabalho: true,
  recebeResultado: true,
  importaComoLiberado: false,
  revisaAutomaticamente: false,
  assinaAutomaticamente: false,
  bloqueiaLaudo: false,
  ativo: true,
  temCredencial: false,
  equipamento: null,
  examesComCodigo: 1,
  analitosComCodigo: 0,
  pedidosNaFila: 0,
  resultadosComErro: 0,
  ultimoResultadoEm: null,
  ...extra,
});

async function montar(lote: LoteDeTrabalho = LOTE): Promise<VueWrapper> {
  const w = mount(EnvioEquipamentoLote as never, {
    attachTo: document.body,
    props: { lote } as never,
    global: {
      plugins: [
        criarI18n(mensagensWeb as unknown as Record<string, unknown>),
        ui,
        [VueQueryPlugin, { queryClient: new QueryClient() }],
      ] as never,
    },
  });
  montados.push(w);
  await flushPromises();
  return w;
}
async function selecionar(w: VueWrapper, testid: string, v: unknown): Promise<void> {
  const c = w.findAllComponents({ name: 'SanteSelecao' }).find((x) => x.attributes('data-testid') === testid);
  if (!c) throw new Error(`sem a seleção ${testid}`);
  c.vm.$emit('update:modelValue', v);
  await flushPromises();
}
const botao = (w: VueWrapper) => w.find('[data-testid="lote-equipamento-enviar"]');
const desabilitado = (w: VueWrapper) => botao(w).attributes('disabled') !== undefined;

describe('regras de tela do envio ao equipamento', () => {
  it('o combo leva só as interfaces ativas que enviam lista de trabalho', () => {
    const lista = [
      interfaceSint(1),
      interfaceSint(2, { ativo: false }),
      interfaceSint(3, { enviaListaTrabalho: false }),
      interfaceSint(4, { equipamento: { descricao: 'ANALISADOR SINTETICO' } }),
    ] as never;
    expect(interfacesQueEnviam(lista)).toEqual([
      { valor: 1, rotulo: 'INT-1 · INTERFACE SINTETICA 1' },
      { valor: 4, rotulo: 'INT-4 · INTERFACE SINTETICA 4 (ANALISADOR SINTETICO)' },
    ]);
  });
  it('vão os exames a processar e a repetir, sem o processado e sem repetir o id', () => {
    expect(examesAEnviar([...LOTE.itens, item(11, 'POTASSIO SINTETICO', 'pendente')])).toEqual([11, 12]);
    expect(nomesSemDePara(LOTE.itens, [12])).toEqual(['SODIO SINTETICO']);
  });
});

describe('EnvioEquipamentoLote', () => {
  it('envia os exames do lote pela rota de pedidos e avisa o que ficou sem código', async () => {
    const pedidos = simular((p) => {
      if (p.metodo === 'GET')
        return { status: 200, corpo: [interfaceSint(5), interfaceSint(6, { ativo: false })] };
      if (p.url.endsWith('/api/sadt/interfaces-equipamento/5/pedidos'))
        return { status: 200, corpo: { mensagens: [701], enviados: 1, semDePara: [12] } };
      return undefined;
    });
    const w = await montar();
    expect(w.find('[data-testid="lote-equipamento"]').exists()).toBe(true);
    expect(desabilitado(w)).toBe(true);
    await selecionar(w, 'lote-equipamento-interface', 5);
    expect(desabilitado(w)).toBe(false);
    await botao(w).trigger('click');
    await flushPromises();
    const post = pedidos.find((p) => p.metodo === 'POST');
    expect(post?.url).toBe('/api/sadt/interfaces-equipamento/5/pedidos');
    expect(post?.corpo).toEqual({ itens: [11, 12] });
    expect(w.find('[data-testid="lote-equipamento-mensagem"]').text()).toContain('LT-8');
    expect(w.find('[data-testid="lote-equipamento-aviso"]').text()).toContain('SODIO SINTETICO');
  });
  it('sem interface que envia lista de trabalho, avisa para cadastrar e não oferece o botão', async () => {
    simular(() => ({ status: 200, corpo: [interfaceSint(7, { enviaListaTrabalho: false })] }));
    const w = await montar();
    expect(w.find('[data-testid="lote-equipamento-nenhuma"]').exists()).toBe(true);
    expect(botao(w).exists()).toBe(false);
  });
  it('lote sem exame a processar deixa o botão desabilitado', async () => {
    simular(() => ({ status: 200, corpo: [interfaceSint(5)] }));
    const w = await montar({ ...LOTE, itens: [item(13, 'UREIA SINTETICA', 'processado')] } as LoteDeTrabalho);
    await selecionar(w, 'lote-equipamento-interface', 5);
    expect(desabilitado(w)).toBe(true);
  });
  it('sem permissão de ler as interfaces, o bloco não aparece', async () => {
    simular(() => ({ status: 403, corpo: { type: 'proibido', title: 'x', status: 403 } }));
    const w = await montar();
    expect(w.find('[data-testid="lote-equipamento"]').exists()).toBe(false);
  });
});
