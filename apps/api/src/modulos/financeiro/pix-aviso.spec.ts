// C2-045: o aviso do prestador Pix sem sessão. Prova a falha fechada da autenticação (borda, segredo do cofre, modo
// da central), o contexto de gravação pelos parâmetros da entrada `pix` (nada presumido) e a rota pública que leva o
// aviso ao executor com a conta de integração. Massa SINTÉTICA, sem banco.
import { Reflector } from '@nestjs/core';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { CHAVE_PUBLICA } from '../../autorizacao/decoradores.js';
import type { ModoDaIntegracao } from '../integracao/externas/servico.js';
import { autorizarAvisoPix, chaveIdempotenciaDoAviso, segredoConfere } from './pix-aviso.js';
import { PixAvisoController } from './pix-aviso.controller.js';

const PARAMS = { 'estabelecimento-aviso': '7', 'usuario-aviso': '42' };

function central(
  modo: 'real' | 'simulador',
  segredo: string | null,
  parametros: Record<string, string> = PARAMS,
) {
  const falhas: string[] = [];
  let consultas = 0;
  const m: ModoDaIntegracao = {
    integracao: 'pix',
    modo,
    neutralizado: false,
    parametros,
    credencial: async (c) => (modo === 'real' && c === 'segredo-aviso' ? segredo : null),
    registrarFalha: async (x) => {
      falhas.push(x);
    },
  };
  return {
    falhas,
    get consultas() {
      return consultas;
    },
    consultar: async () => {
      consultas += 1;
      return m;
    },
  };
}

const pedido = (o: Partial<Parameters<typeof autorizarAvisoPix>[0]> = {}) => ({
  ambiente: 'producao',
  segredoRecebido: 's3gr3do-sintetico',
  certificadoBorda: 'impressao-sintetica',
  segredoSimulado: null,
  ...o,
});

describe('autorização do aviso Pix (C2-045)', () => {
  it('em produção, sem o certificado conferido na borda, recusa sem consultar a central', async () => {
    const c = central('real', 's3gr3do-sintetico');
    const r = await autorizarAvisoPix(pedido({ certificadoBorda: null }), c.consultar);
    expect(r).toMatchObject({ ok: false, status: 401, codigo: 'aviso-sem-certificado' });
    expect(c.consultas).toBe(0);
  });

  it('em produção, com a central fora do real, o aviso não existe', async () => {
    const r = await autorizarAvisoPix(pedido(), central('simulador', null).consultar);
    expect(r).toMatchObject({ ok: false, status: 404 });
  });

  it('em produção, sem o segredo no cofre, falha fechada e registra na central', async () => {
    const r = await autorizarAvisoPix(pedido(), central('real', null).consultar);
    expect(r).toMatchObject({ ok: false, status: 503, codigo: 'aviso-sem-segredo', registrar: true });
  });

  it('em produção, segredo ausente ou diferente recusa com 401', async () => {
    const c = central('real', 's3gr3do-sintetico');
    expect(await autorizarAvisoPix(pedido({ segredoRecebido: null }), c.consultar)).toMatchObject({
      status: 401,
      codigo: 'aviso-segredo',
    });
    expect(await autorizarAvisoPix(pedido({ segredoRecebido: 'outro' }), c.consultar)).toMatchObject({
      status: 401,
    });
  });

  it('em produção, borda e segredo certos dão o contexto dos parâmetros da entrada pix', async () => {
    const r = await autorizarAvisoPix(pedido(), central('real', 's3gr3do-sintetico').consultar);
    expect(r).toEqual({ ok: true, estabelecimento: 7, usuario: 42 });
  });

  it('sem o estabelecimento ou a conta de integração, nada é presumido: 503 e falha registrada', async () => {
    for (const parametros of [
      { 'usuario-aviso': '42' },
      { 'estabelecimento-aviso': '7', 'usuario-aviso': '0' },
    ]) {
      const r = await autorizarAvisoPix(pedido(), central('real', 's3gr3do-sintetico', parametros).consultar);
      expect(r).toMatchObject({ ok: false, status: 503, codigo: 'aviso-sem-contexto', registrar: true });
    }
  });

  it('fora de produção, sem o segredo do ambiente, a rota não existe; com ele, confere e não pede borda', async () => {
    const c = central('simulador', null);
    expect(await autorizarAvisoPix(pedido({ ambiente: 'dev' }), c.consultar)).toMatchObject({ status: 404 });
    const certo = pedido({ ambiente: 'dev', certificadoBorda: null, segredoSimulado: 's3gr3do-sintetico' });
    expect(await autorizarAvisoPix(certo, c.consultar)).toEqual({
      ok: true,
      estabelecimento: 7,
      usuario: 42,
    });
    expect(await autorizarAvisoPix({ ...certo, segredoRecebido: 'errado' }, c.consultar)).toMatchObject({
      status: 401,
    });
  });

  it('o segredo compara em tempo constante e o vazio nunca confere', () => {
    expect(segredoConfere('abc', 'abc')).toBe(true);
    expect(segredoConfere('abc', 'abcd')).toBe(false);
    expect(segredoConfere('', '')).toBe(false);
  });

  it('o reenvio do mesmo aviso cai na mesma chave de idempotência (formato aceito pelo executor)', () => {
    const corpo = { pix: [{ endToEndId: 'E0000000020261201000000000000001', valor: '10.00' }] };
    const k = chaveIdempotenciaDoAviso(corpo);
    expect(k).toBe(chaveIdempotenciaDoAviso(structuredClone(corpo)));
    expect(k).not.toBe(chaveIdempotenciaDoAviso({ pix: [] }));
    expect(k).toMatch(/^[A-Za-z0-9._:-]{8,80}$/);
  });
});

describe('rota pública POST /api/financeiro/pix/webhook/pix (C2-045)', () => {
  const ambienteAntes = process.env['AMBIENTE'];
  afterEach(() => {
    if (ambienteAntes === undefined) delete process.env['AMBIENTE'];
    else process.env['AMBIENTE'] = ambienteAntes;
  });

  function montar(segredoCofre: string | null, parametros: Record<string, string> = PARAMS) {
    process.env['AMBIENTE'] = 'producao';
    const executar = vi.fn(async () => ({
      resultado: {
        recebidos: 1,
        baixados: 1,
        paraDevolucao: 0,
        repetidos: 0,
        naoLocalizados: 0,
        recebimentos: '9',
      },
      repetida: false,
    }));
    const nucleo = { criarExecutor: () => ({ executar }) } as never;
    const ctl = new PixAvisoController(nucleo, 'cli-sintetico');
    const c = central('real', segredoCofre, parametros);
    ctl.consultarCentral = c.consultar;
    return { ctl, executar, c };
  }
  const cabecalhos = { 'x-aviso-pix-certificado': 'impressao-sintetica' };
  const corpo = { pix: [{ endToEndId: 'E0000000020261201000000000000001', valor: '10.00' }] };

  it('é pública por decisão explícita (sem sessão, sem CSRF, sem permissão de tela)', () => {
    const motivo = new Reflector().get<string>(CHAVE_PUBLICA, PixAvisoController.prototype.aviso);
    expect(motivo).toMatch(/TLS mútuo/);
  });

  it('grava pelo executor com o estabelecimento e a conta de integração da central e devolve só contagens', async () => {
    const { ctl, executar } = montar('s3gr3do-sintetico');
    const r = await ctl.aviso(corpo, 's3gr3do-sintetico', cabecalhos);
    expect(r).toEqual({ recebidos: 1, baixados: 1, paraDevolucao: 0, repetidos: 0, naoLocalizados: 0 });
    expect(executar).toHaveBeenCalledTimes(1);
    const [, cliente, entrada, ctx] = executar.mock.calls[0] as unknown as [
      unknown,
      string,
      unknown,
      Record<string, unknown>,
    ];
    expect(cliente).toBe('cli-sintetico');
    expect(entrada).toEqual({ notificacao: corpo });
    expect(ctx).toMatchObject({
      cliente: 'cli-sintetico',
      estabelecimento: 7,
      usuario: 42,
      chaveIdempotencia: chaveIdempotenciaDoAviso(corpo),
    });
  });

  it('o segredo também vale pelo cabeçalho próprio', async () => {
    const { ctl, executar } = montar('s3gr3do-sintetico');
    await ctl.aviso(corpo, undefined, { ...cabecalhos, 'x-aviso-pix-segredo': 's3gr3do-sintetico' });
    expect(executar).toHaveBeenCalledTimes(1);
  });

  it('AMBIENTE ausente: falha fechada com 404, mesmo com o segredo simulado definido, sem consultar a central', async () => {
    const simuladoAntes = process.env['PIX_AVISO_SEGREDO_SIMULADO'];
    delete process.env['AMBIENTE'];
    process.env['PIX_AVISO_SEGREDO_SIMULADO'] = 's3gr3do-sintetico';
    try {
      const executar = vi.fn();
      const ctl = new PixAvisoController({ criarExecutor: () => ({ executar }) } as never, 'cli-sintetico');
      const consultar = vi.fn();
      ctl.consultarCentral = consultar as never;
      await expect(ctl.aviso(corpo, 's3gr3do-sintetico', {})).rejects.toMatchObject({ status: 404 });
      expect(consultar).not.toHaveBeenCalled();
      expect(executar).not.toHaveBeenCalled();
    } finally {
      if (simuladoAntes === undefined) delete process.env['PIX_AVISO_SEGREDO_SIMULADO'];
      else process.env['PIX_AVISO_SEGREDO_SIMULADO'] = simuladoAntes;
    }
  });

  it('segredo errado: 401 e nada gravado', async () => {
    const { ctl, executar } = montar('s3gr3do-sintetico');
    await expect(ctl.aviso(corpo, 'errado', cabecalhos)).rejects.toMatchObject({ status: 401 });
    expect(executar).not.toHaveBeenCalled();
  });

  it('sem a conta de integração: 503, nada gravado e a falha vai para a central', async () => {
    const { ctl, executar, c } = montar('s3gr3do-sintetico', { 'estabelecimento-aviso': '7' });
    await expect(ctl.aviso(corpo, 's3gr3do-sintetico', cabecalhos)).rejects.toMatchObject({ status: 503 });
    expect(executar).not.toHaveBeenCalled();
    expect(c.falhas).toHaveLength(1);
  });
});
