// @vitest-environment jsdom
// P10 (08-SGO L113): a fila dos documentos exigidos enviados pelo portal, do lado da operadora. Só leitura vê e abre,
// sem aceitar nem recusar; quem edita aceita (sem motivo) e recusa com o motivo obrigatório; o documento já analisado
// não mostra a decisão (regra do domínio); a recusa de negócio mostra o motivo do servidor. Dados SINTÉTICOS; o fetch
// é simulado.
import { criarI18n, instalarUi, resolverMarca } from '@sgh/ui';
import { QueryClient, VueQueryPlugin } from '@tanstack/vue-query';
import { flushPromises, mount } from '@vue/test-utils';
import { afterEach, describe, expect, it, vi } from 'vitest';
import type { App } from 'vue';
import { definirSessaoDaTela } from '../../../../casca/sessao/pode.js';
import { mensagensWeb } from '../../../../i18n/pt-BR.js';
import { nomeSeguroDoArquivo, tipoQueAbreNoNavegador } from './arquivo-do-portal.js';
import DocumentosPortal from './DocumentosPortal.vue';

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
const ui = { install: (app: App) => instalarUi(app, resolverMarca(undefined).pacote) };
const montar = () =>
  mount(DocumentosPortal as never, {
    global: {
      plugins: [
        criarI18n(mensagensWeb as unknown as Record<string, unknown>),
        ui,
        [VueQueryPlugin, { queryClient: new QueryClient({ defaultOptions: { queries: { retry: false } } }) }],
      ] as never,
    },
  });
const doc = (id: number, situacao: string, mensagem: string | null = null) => ({
  id,
  regra: 5,
  regraDescricao: 'Alvará sanitário',
  nome: `alvara-sintetico-${id}.pdf`,
  hash: 'a'.repeat(64),
  situacao,
  recebidoEm: '2026-12-01T10:00:00',
  mensagem,
  prestador: 7,
  prestadorNome: 'Clínica Sintética',
  analisadoEm: null,
  versao: 1,
});
const resposta = (corpo: unknown, status = 200) =>
  new Response(JSON.stringify(corpo), {
    status,
    headers: { 'content-type': status >= 400 ? 'application/problem+json' : 'application/json' },
  });

afterEach(() => vi.unstubAllGlobals());

describe('DocumentosPortal', () => {
  it('só leitura: vê a fila e abre o arquivo, sem aceitar nem recusar', async () => {
    definirSessaoDaTela({ permissoes: ['operadora.prestador.ler'] } as never);
    const urls: string[] = [];
    vi.stubGlobal(
      'fetch',
      vi.fn(async (url: string) => {
        urls.push(url);
        if (url.endsWith('/documentos/1/arquivo'))
          return resposta({
            nome: 'alvara-sintetico-1.pdf',
            tipoMime: 'application/pdf',
            base64: btoa('%PDF-1.4'),
          });
        return resposta({ itens: [doc(1, 'recebido')] });
      }),
    );
    const abrir = vi.fn(() => null);
    vi.stubGlobal('open', abrir);
    URL.createObjectURL = vi.fn(() => 'blob:sintetico/1');
    URL.revokeObjectURL = vi.fn();
    const w = montar();
    await flushPromises();
    expect(urls[0]).toBe('/api/operadora/portal-prestador/documentos?situacao=recebido');
    const linha = w.get('[data-testid="pp-op-doc-1"]');
    expect(linha.text()).toContain('Alvará sanitário');
    expect(linha.text()).toContain('Clínica Sintética');
    expect(linha.text()).toContain('Recebido');
    expect(w.find('[data-testid="pp-op-doc-aceitar-1"]').exists()).toBe(false);
    expect(w.find('[data-testid="pp-op-doc-recusar-1"]').exists()).toBe(false);
    await w.get('[data-testid="pp-op-doc-abrir-1"]').trigger('click');
    await flushPromises();
    expect(urls).toContain('/api/operadora/portal-prestador/documentos/1/arquivo');
    expect(abrir).toHaveBeenCalledWith('blob:sintetico/1', '_blank', 'noopener');
    expect(w.get('[data-testid="pp-op-doc-link-1"]').attributes('href')).toBe('blob:sintetico/1');
  });

  it('quem edita aceita sem motivo e recusa com o motivo obrigatório; o analisado não tem decisão', async () => {
    definirSessaoDaTela({ permissoes: ['operadora.prestador.ler', 'operadora.prestador.editar'] } as never);
    const chamadas: { url: string; corpo: unknown }[] = [];
    vi.stubGlobal(
      'fetch',
      vi.fn(async (url: string, init?: RequestInit) => {
        if (init?.method === 'POST') {
          chamadas.push({ url, corpo: JSON.parse(String(init.body)) });
          return resposta({ id: 1, versao: 2, situacao: 'aceito' });
        }
        return resposta({ itens: [doc(1, 'recebido'), doc(2, 'validando'), doc(3, 'aceito')] });
      }),
    );
    const w = montar();
    await flushPromises();
    expect(w.find('[data-testid="pp-op-doc-aceitar-3"]').exists()).toBe(false);
    await w.get('[data-testid="pp-op-doc-aceitar-1"]').trigger('click');
    await flushPromises();
    expect(w.get('[data-testid="pp-op-doc-mensagem"]').text()).toContain('alvara-sintetico-1.pdf');
    await w.get('[data-testid="pp-op-doc-recusar-2"]').trigger('click');
    expect(w.get('[data-testid="pp-op-doc-confirmar-recusa"]').attributes('disabled')).toBeDefined();
    await w.get('#pp-op-doc-motivo').setValue('Documento ilegível');
    await w.get('[data-testid="pp-op-doc-confirmar-recusa"]').trigger('click');
    await flushPromises();
    expect(chamadas).toEqual([
      {
        url: '/api/operadora/portal-prestador/documentos/1/analise',
        corpo: { versao: 1, acao: 'aceitar', motivo: null },
      },
      {
        url: '/api/operadora/portal-prestador/documentos/2/analise',
        corpo: { versao: 1, acao: 'recusar', motivo: 'Documento ilegível' },
      },
    ]);
    expect(w.find('[data-testid="pp-op-doc-recusa"]').exists()).toBe(false);
  });

  it('a recusa de negócio do servidor mostra o motivo', async () => {
    definirSessaoDaTela({ permissoes: ['operadora.prestador.ler', 'operadora.prestador.editar'] } as never);
    vi.stubGlobal(
      'fetch',
      vi.fn(async (_url: string, init?: RequestInit) =>
        init?.method === 'POST'
          ? resposta(
              {
                type: 'about:blank',
                title: 'Conflito',
                status: 409,
                detail: 'Este documento já foi analisado.',
                codigo: 'documento-ja-analisado',
              },
              409,
            )
          : resposta({ itens: [doc(1, 'recebido')] }),
      ),
    );
    const w = montar();
    await flushPromises();
    await w.get('[data-testid="pp-op-doc-aceitar-1"]').trigger('click');
    await flushPromises();
    expect(w.get('[data-testid="pp-op-doc-erro"]').text().length).toBeGreaterThan(0);
    expect(w.get('[data-testid="pp-op-doc-erro"]').text()).not.toContain('HTTP');
  });
  it.each(['application/xml', 'text/html'])(
    'XSS armazenado: %s com script não abre numa aba; sai como download octet-stream com nome seguro',
    async (tipoMime) => {
      definirSessaoDaTela({ permissoes: ['operadora.prestador.ler'] } as never);
      vi.stubGlobal(
        'fetch',
        vi.fn(async (url: string) =>
          url.endsWith('/documentos/1/arquivo')
            ? resposta({
                nome: '../../evil<x>.xml',
                tipoMime,
                base64: btoa('<html xmlns="http://www.w3.org/1999/xhtml"><script>alert(1)</script></html>'),
              })
            : resposta({ itens: [doc(1, 'recebido')] }),
        ),
      );
      const abrir = vi.fn(() => null);
      vi.stubGlobal('open', abrir);
      const blobs: Blob[] = [];
      URL.createObjectURL = vi.fn((b: Blob) => {
        blobs.push(b);
        return 'blob:sintetico/x';
      }) as never;
      URL.revokeObjectURL = vi.fn();
      const baixados: { href: string; download: string }[] = [];
      const clicar = vi.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(function (
        this: HTMLAnchorElement,
      ) {
        baixados.push({ href: this.getAttribute('href') ?? '', download: this.download });
      });
      const w = montar();
      await flushPromises();
      await w.get('[data-testid="pp-op-doc-abrir-1"]').trigger('click');
      await flushPromises();
      expect(abrir).not.toHaveBeenCalled();
      expect(blobs[0]?.type).toBe('application/octet-stream');
      expect(baixados).toEqual([{ href: 'blob:sintetico/x', download: 'evil_x_.xml' }]);
      const link = w.get('[data-testid="pp-op-doc-link-1"]');
      expect(link.attributes('download')).toBe('evil_x_.xml');
      expect(link.attributes('target')).toBeUndefined();
      clicar.mockRestore();
    },
  );

  it('só PDF, PNG e JPEG abrem; o nome do download não leva caminho nem caractere reservado', () => {
    expect(tipoQueAbreNoNavegador('application/pdf')).toBe('application/pdf');
    expect(tipoQueAbreNoNavegador('IMAGE/PNG; q=1')).toBe('image/png');
    expect(tipoQueAbreNoNavegador('image/jpeg')).toBe('image/jpeg');
    for (const t of ['application/xml', 'text/html', 'image/svg+xml', 'application/xhtml+xml', '', null])
      expect(tipoQueAbreNoNavegador(t)).toBeNull();
    expect(nomeSeguroDoArquivo('C:\\x\\a"b.xml')).toBe('a_b.xml');
    expect(nomeSeguroDoArquivo('..')).toBe('documento');
  });
});
