// sadt.registrarVisualizacaoPortal no banco do cliente (contrato de efeito, sem banco): pela porta própria, com o Executor
// trocado por um que roda a operação sobre uma transação falsa. Prova o que fica gravado na primeira abertura do laudo no
// portal (a marca da publicação e o acesso com a ação e o IP, sem somar a contagem de leituras) e as recusas: outra
// abertura (ja-visto, que o portal deixa seguir), publicação retirada, vencida, de outro estabelecimento ou inexistente.
import { ErroOperacao, type Operacao, type ResultadoOperacao } from '@sgh/nucleo';
import { describe, expect, it } from 'vitest';
import { OPERACOES_SADT_PENDENTES } from './operacoes.js';
import { PortaSadtPropria } from './porta-propria.js';

type Linha = Record<string, unknown>;

function montar(publicacoes: Linha[]) {
  const alteracoes: { tabela: string; id: number; versao: number; dados: Linha }[] = [];
  const inclusoes: { tabela: string; dados: Linha }[] = [];
  const tx = {
    async consultarParaAtualizar(_sql: string, p: unknown[]) {
      return publicacoes.filter((l) => l['id'] === p[0] && l['estabelecimento_id'] === p[1]);
    },
    async alterar(tabela: string, id: number, versao: number, dados: Linha) {
      alteracoes.push({ tabela, id, versao, dados });
      const l = publicacoes.find((x) => x['id'] === id)!;
      Object.assign(l, dados, { versao: versao + 1 });
    },
    async incluir(tabela: string, dados: Linha) {
      inclusoes.push({ tabela, dados });
      return inclusoes.length;
    },
  };
  const executor = {
    async executar<E, S extends ResultadoOperacao>(
      op: Operacao<E, S>,
      _cli: string,
      entrada: unknown,
      ctx: never,
    ) {
      const resultado = await op.gravar(tx as never, op.entrada.parse(entrada), ctx);
      return { resultado, repetida: false, trilha: null };
    },
  };
  const porta = new PortaSadtPropria({} as never, executor as never);
  const c = { cliente: 'cliente-teste', estabelecimento: 7 } as never;
  const ctx = { usuario: null, correlacao: 'portal-1', chaveIdempotencia: 'portal-1' } as never;
  return { porta, c, ctx, alteracoes, inclusoes };
}

const publicacao = (x: Linha = {}): Linha => ({
  id: 41,
  estabelecimento_id: 7,
  versao: 3,
  situacao: 'liberado',
  disponivel_ate: null,
  primeira_visualizacao_em: null,
  excluido_em: null,
  ...x,
});

async function erroDe(p: Promise<unknown>): Promise<ErroOperacao> {
  const e = await p.then(
    () => null,
    (x: unknown) => x,
  );
  expect(e).toBeInstanceOf(ErroOperacao);
  return e as ErroOperacao;
}

describe('sadt.registrarVisualizacaoPortal na porta própria', () => {
  it('fica ligada no banco (fora das pendentes) e a tela pode gravar', async () => {
    const { porta, c } = montar([]);
    expect(OPERACOES_SADT_PENDENTES['sadt.registrarVisualizacaoPortal']).toBeUndefined();
    expect(await porta.podeGravar(c, 'sadt.registrarVisualizacaoPortal')).toMatchObject({ pode: true });
  });

  it('a primeira abertura marca a publicação e grava o acesso com a ação e o IP, sem somar a contagem', async () => {
    const { porta, c, ctx, alteracoes, inclusoes } = montar([publicacao()]);
    const r = await porta.executar(
      c,
      'sadt.registrarVisualizacaoPortal',
      { liberacao: 41, ip: '10.0.0.9', acao: 'download' },
      ctx,
    );
    expect(r.resultado).toEqual({ liberacao: 41 });
    expect(alteracoes).toHaveLength(1);
    expect(alteracoes[0]).toMatchObject({ tabela: 'liberacao_resultado_portal', id: 41, versao: 3 });
    expect(Object.keys(alteracoes[0]!.dados)).toEqual(['primeira_visualizacao_em']);
    expect(alteracoes[0]!.dados['primeira_visualizacao_em']).toBeInstanceOf(Date);
    expect(inclusoes).toEqual([
      {
        tabela: 'acesso_resultado_portal',
        dados: expect.objectContaining({
          liberacao_resultado_portal_id: 41,
          operacao: 'inclusao',
          tipo_acesso: 'download',
          endereco_ip: '10.0.0.9',
          usuario_id: null,
        }),
      },
    ]);
  });

  it('a ação padrão é a visualização', async () => {
    const { porta, c, ctx, inclusoes } = montar([publicacao()]);
    await porta.executar(c, 'sadt.registrarVisualizacaoPortal', { liberacao: 41, ip: '10.0.0.9' }, ctx);
    expect(inclusoes[0]!.dados['tipo_acesso']).toBe('visualizacao');
  });

  it('outra abertura é recusada com ja-visto e não grava nada', async () => {
    const { porta, c, ctx, alteracoes, inclusoes } = montar([publicacao()]);
    const entrada = { liberacao: 41, ip: '10.0.0.9', acao: 'visualizacao' };
    await porta.executar(c, 'sadt.registrarVisualizacaoPortal', entrada, ctx);
    const e = await erroDe(porta.executar(c, 'sadt.registrarVisualizacaoPortal', entrada, ctx));
    expect(e.problema.codigo).toBe('ja-visto');
    expect(alteracoes).toHaveLength(1);
    expect(inclusoes).toHaveLength(1);
  });

  it.each([
    ['retirada', publicacao({ situacao: 'retirado' }), 'liberacao-substituida'],
    ['vencida', publicacao({ disponivel_ate: new Date(Date.now() - 60_000) }), 'liberacao-vencida'],
    ['excluída', publicacao({ excluido_em: new Date() }), 'liberacao-inexistente'],
    ['de outro estabelecimento', publicacao({ estabelecimento_id: 8 }), 'liberacao-inexistente'],
  ])('publicação %s: recusa sem gravar', async (_nome, l, codigo) => {
    const { porta, c, ctx, alteracoes, inclusoes } = montar([l]);
    const e = await erroDe(
      porta.executar(c, 'sadt.registrarVisualizacaoPortal', { liberacao: 41, ip: '10.0.0.9' }, ctx),
    );
    expect(e.problema.codigo).toBe(codigo);
    if (codigo === 'liberacao-inexistente') expect(e.problema.status).toBe(404);
    expect(alteracoes).toHaveLength(0);
    expect(inclusoes).toHaveLength(0);
  });

  it('o IP fora do contrato é recusado antes de gravar', async () => {
    const { porta, c, ctx, inclusoes } = montar([publicacao()]);
    await expect(
      porta.executar(c, 'sadt.registrarVisualizacaoPortal', { liberacao: 41, ip: 'x' }, ctx),
    ).rejects.toBeTruthy();
    expect(inclusoes).toHaveLength(0);
  });
});
