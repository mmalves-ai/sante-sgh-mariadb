// Filtro comum do paciente com acesso restrito (F8, 02-CAD linha 10): quais rotas passam, de onde sai o paciente e o
// desfecho (segue, 403 com a oferta da quebra de vidro e a trilha, 503 sem decisão).
import { readdirSync, readFileSync } from 'node:fs';
import { join } from 'node:path';
import { fileURLToPath } from 'node:url';
import type { ExecutionContext } from '@nestjs/common';
import { escreverTransacao, lerConfiguracaoNucleo, type RetencaoEscritas, retencaoAtual } from '@sgh/nucleo';
import { from, lastValueFrom, of } from 'rxjs';
import { describe, expect, it, vi } from 'vitest';
import type { AcessoRestritoProprio, DecisaoRestrito } from './acesso-restrito-proprio.js';
import {
  alvoDaRequisicao,
  CHAVES_ALVO,
  caminhoClinico,
  InterceptadorAcessoRestrito,
  RESOLVEDORES_DE_ROTA,
} from './acesso-restrito.interceptor.js';
import { SEM_PACIENTE_DE_ROTA } from './resolvedores/index.js';

describe('rotas clínicas e alvo da requisição', () => {
  it('passa pelos módulos clínicos (inclusive internacoes, documentos-internacao e /api/api/sadt) e não pelos demais', () => {
    for (const u of [
      '/api/pep/7/evolucoes',
      '/api/enfermagem/sae/3',
      '/api/sadt?paciente=1',
      '/api/api/sadt/catalogo/1',
      '/api/internacao',
      '/api/internacoes/5',
      '/api/documentos-internacao/internacao/5',
      '/api/cirurgia/x',
      '/api/farmacia/y',
      '/api/nutricao/z',
      '/api/servico-social/fila',
      '/api/servico-social/registros/3/adendo',
    ])
      expect(caminhoClinico(u)).toBe(true);
    for (const u of [
      '/api/cadastros/pacientes/1',
      '/api/pepx/1',
      '/api/faturamento/contas',
      '/api/api/faturamento',
    ])
      expect(caminhoClinico(u)).toBe(false);
  });
  it('paciente direto (inclusive :p) antes do recurso; consulta; atendimento e demais recursos', () => {
    expect(alvoDaRequisicao({ params: { paciente: '12' }, query: { paciente: '99' } })).toEqual({
      paciente: 12,
      recurso: null,
    });
    expect(alvoDaRequisicao({ params: { p: '7', tipo: 'evolucao', id: '3' } })).toEqual({
      paciente: 7,
      recurso: null,
    });
    expect(alvoDaRequisicao({ params: {}, query: { idPaciente: '5' } })).toEqual({
      paciente: 5,
      recurso: null,
    });
    expect(alvoDaRequisicao({ params: { atendimento: '8' } })).toEqual({
      paciente: null,
      recurso: { tipo: 'atendimento', id: 8 },
    });
    expect(alvoDaRequisicao({ params: { atd: '8' } }).recurso).toEqual({ tipo: 'atendimento', id: 8 });
    expect(alvoDaRequisicao({ params: { int: '2' } }).recurso).toEqual({ tipo: 'internacao', id: 2 });
    expect(alvoDaRequisicao({ params: { agenda: '3' } }).recurso).toEqual({
      tipo: 'agendamento-cirurgico',
      id: 3,
    });
    expect(alvoDaRequisicao({ params: { ato: '4' } }).recurso).toEqual({ tipo: 'ato-cirurgico', id: 4 });
    expect(alvoDaRequisicao({ params: { paciente: 'abc' } })).toEqual({ paciente: null, recurso: null });
  });
  it('resolvedor declarado da rota: o :reg de internacoes é a internação; o :id de outra rota não é nada', () => {
    expect(alvoDaRequisicao({ rota: '/api/internacoes/:reg/alta', params: { reg: '6' } }).recurso).toEqual({
      tipo: 'internacao',
      id: 6,
    });
    expect(alvoDaRequisicao({ rota: '/api/cirurgia/agendamentos/:id', params: { id: '6' } }).recurso).toEqual(
      {
        tipo: 'agendamento-cirurgico',
        id: 6,
      },
    );
    expect(alvoDaRequisicao({ rota: '/api/nutricao/:reg', params: { reg: '6' } })).toEqual({
      paciente: null,
      recurso: null,
    });
  });
  it('o paciente direto não descarta o recurso da rota: os dois vêm juntos (consulta ou corpo)', () => {
    expect(
      alvoDaRequisicao({
        rota: '/api/sadt/resultados/:id',
        method: 'POST',
        params: { id: '6' },
        query: { paciente: '99' },
      }),
    ).toEqual({ paciente: 99, recurso: { tipo: 'exame-item', id: 6 } });
    expect(
      alvoDaRequisicao({ method: 'PUT', params: { atendimento: '8' }, body: { idPaciente: 3 } }),
    ).toEqual({ paciente: 3, recurso: { tipo: 'atendimento', id: 8 } });
    expect(
      alvoDaRequisicao({ rota: '/api/servico-social/registros/:id/adendo', params: { id: '2' } }).recurso,
    ).toEqual({ tipo: 'registro-social', id: 2 });
  });
  it('gravação: o paciente ou o atendimento no corpo; leitura ignora o corpo', () => {
    expect(alvoDaRequisicao({ method: 'POST', params: {}, body: { pacienteId: 9, texto: 'x' } })).toEqual({
      paciente: 9,
      recurso: null,
    });
    expect(alvoDaRequisicao({ method: 'PUT', params: {}, body: { atendimento: '10' } }).recurso).toEqual({
      tipo: 'atendimento',
      id: 10,
    });
    expect(alvoDaRequisicao({ method: 'GET', params: {}, body: { paciente: 9 } })).toEqual({
      paciente: null,
      recurso: null,
    });
  });
});

// Varredura das rotas registradas nos módulos clínicos (fonte dos controllers): todo prefixo clínico coberto, todo
// parâmetro com cara de paciente resolvido e a lista das rotas por id genérico sem resolvedor só diminui.
const RAIZ = fileURLToPath(new URL('..', import.meta.url));
const PASTAS = ['pep', 'enfermagem', 'sadt', 'internacao', 'cirurgia', 'farmacia', 'nutricao', 'adt'];
function rotasClinicas(): { arquivo: string; prefixo: string; rota: string; params: string[] }[] {
  const out: { arquivo: string; prefixo: string; rota: string; params: string[] }[] = [];
  const andar = (d: string): string[] =>
    readdirSync(d, { withFileTypes: true }).flatMap((e) =>
      e.isDirectory() ? andar(join(d, e.name)) : e.name.endsWith('.controller.ts') ? [join(d, e.name)] : [],
    );
  for (const pasta of PASTAS)
    for (const arq of andar(join(RAIZ, pasta))) {
      const src = readFileSync(arq, 'utf8');
      let prefixo = '';
      for (const m of src.matchAll(/@(Controller|Get|Post|Put|Patch|Delete)\(\s*(?:'([^']*)')?/g)) {
        if (m[1] === 'Controller') {
          prefixo = m[2] ?? '';
          out.push({ arquivo: arq, prefixo, rota: '', params: [] });
          continue;
        }
        const rota = `/${['api', prefixo, m[2] ?? '']
          .map((x) => x.replace(/^\/+|\/+$/g, ''))
          .filter(Boolean)
          .join('/')}`;
        out.push({
          arquivo: arq,
          prefixo,
          rota,
          params: [...rota.matchAll(/:([A-Za-z]+)/g)].map((x) => x[1]!),
        });
      }
    }
  return out;
}
const AREA_CLINICA =
  /^(?:api\/)?(?:pep|enfermagem|sadt|internac|documentos-internacao|cirurgia|farmacia|nutricao|servico-social)/;
// Rotas clínicas com só um id genérico (:id, :reg, :item...) sem resolvedor nem "sem paciente" com motivo: 378 em
// 25/11/2026, 0 depois da C2-011 fase 2 (05/12/2026, registro cadastro/resolvedores). Rota nova nasce com resolvedor.
const PENDENTES_TETO = 0;

describe('cobertura das rotas clínicas registradas', () => {
  const rotas = rotasClinicas();
  it('todo prefixo de controller de área clínica passa pelo filtro', () => {
    const fora = rotas
      .filter((r) => !r.rota && AREA_CLINICA.test(r.prefixo))
      .filter((r) => !caminhoClinico(`/api/${r.prefixo}`))
      .map((r) => r.prefixo);
    expect(fora).toEqual([]);
  });
  it('parâmetro com cara de paciente ou recurso clínico sempre resolvido; pendentes só diminuem', () => {
    const clinicas = rotas.filter((r) => r.rota && caminhoClinico(r.rota));
    expect(clinicas.length).toBeGreaterThan(300);
    const resolvida = (r: { rota: string; params: string[] }) =>
      r.params.some((p) => p in CHAVES_ALVO) ||
      RESOLVEDORES_DE_ROTA.some((x) => x.rota.test(r.rota) && r.params.includes(x.param));
    const suspeita = /^(?:p|pac|paciente.*|atd|atend.*|int|internac.*|agenda|ato|prontuario|prescricao)$/i;
    const semResolver = clinicas.filter((r) => !resolvida(r) && r.params.some((p) => suspeita.test(p)));
    expect(semResolver.map((r) => r.rota)).toEqual([]);
    // As rotas /:p/ do prontuário (cabeçalho, linha do tempo, documentos, alergias, exportar) estão cobertas.
    for (const sufixo of ['cabecalho', 'linha-do-tempo', 'exportar'])
      expect(clinicas.some((r) => r.rota.includes(`/:p/${sufixo}`) && resolvida(r))).toBe(true);
    // As rotas sem dado de paciente do registro (com motivo, conferido no spec do registro) contam como tratadas.
    const semPaciente = (r: { rota: string }) => SEM_PACIENTE_DE_ROTA.some((x) => x.rota.test(r.rota));
    const pendentes = clinicas.filter((r) => r.params.length && !resolvida(r) && !semPaciente(r));
    console.info(`rotas clínicas: ${clinicas.length}; com id genérico sem resolvedor: ${pendentes.length}`);
    expect(pendentes.length).toBeLessThanOrEqual(PENDENTES_TETO);
  });
});

function contexto(url: string, params: Record<string, string>, extra: Record<string, unknown> = {}) {
  const req = {
    method: 'GET',
    originalUrl: url,
    url,
    params,
    query: {},
    headers: {},
    sgh: {
      sessao: { estabelecimentoAtivo: 'h1', rede: 'r', usuario: { id: '3', login: 'ana', ator: 'cliente' } },
    },
    ...extra,
  };
  return {
    getType: () => 'http',
    switchToHttp: () => ({ getRequest: () => req }),
  } as unknown as ExecutionContext;
}
const porta = (d: DecisaoRestrito | Error, paciente: number | null = 4) =>
  ({
    decidir: vi.fn(() => (d instanceof Error ? Promise.reject(d) : Promise.resolve(d))),
    pacienteDoRecurso: vi.fn(() => Promise.resolve(paciente)),
  }) as unknown as AcessoRestritoProprio;
const proximo = { handle: () => of('dado') };
const rodar = (i: InterceptadorAcessoRestrito, ctx: ExecutionContext) =>
  lastValueFrom(i.intercept(ctx, proximo)).then(
    (v) => ({ ok: v }),
    (e: { status?: number; tipo?: string; extensoes?: unknown; getStatus?: () => number }) => ({
      status: e.status ?? e.getStatus?.(),
      erro: e,
    }),
  );

describe('InterceptadorAcessoRestrito', () => {
  it('sem marca ou liberado, segue', async () => {
    expect(
      await rodar(
        new InterceptadorAcessoRestrito(porta({ desfecho: 'livre', marcas: [] })),
        contexto('/api/pep/4', { paciente: '4' }),
      ),
    ).toEqual({
      ok: 'dado',
    });
    expect(
      await rodar(
        new InterceptadorAcessoRestrito(porta({ desfecho: 'atende', marcas: [1] })),
        contexto('/api/pep/4', { paciente: '4' }),
      ),
    ).toEqual({
      ok: 'dado',
    });
  });
  it('não liberado: 403 paciente-restrito e a tentativa na trilha', async () => {
    const trilha = { registrar: vi.fn(() => Promise.resolve()) };
    const p = porta({ desfecho: 'quebra-de-vidro', marcas: [9] });
    const r = await rodar(
      new InterceptadorAcessoRestrito(p, trilha as never),
      contexto('/api/enfermagem/sae/8', { atendimento: '8' }),
    );
    expect(r).toMatchObject({ status: 403 });
    expect((p.pacienteDoRecurso as ReturnType<typeof vi.fn>).mock.calls[0]).toEqual(['atendimento', 8]);
    expect(trilha.registrar).toHaveBeenCalledWith(
      expect.objectContaining({
        resultado: 'falha',
        paciente: 4,
        chaveNaturalAlvo: 'paciente-restrito:quebra-de-vidro',
      }),
    );
  });
  it('sem decisão (banco fora): 503, nada mostrado; rota não clínica nem consulta', async () => {
    expect(
      await rodar(
        new InterceptadorAcessoRestrito(porta(new Error('x'))),
        contexto('/api/pep/4', { paciente: '4' }),
      ),
    ).toMatchObject({
      status: 503,
    });
    const p = porta(new Error('x'));
    expect(
      await rodar(
        new InterceptadorAcessoRestrito(p),
        contexto('/api/cadastros/pacientes/4', { paciente: '4' }),
      ),
    ).toEqual({
      ok: 'dado',
    });
    expect(p.decidir).not.toHaveBeenCalled();
  });
  it('depois do método: o paciente que a rota declarou (sghAlvo) é conferido; negado, a resposta não sai', async () => {
    const req: Record<string, unknown> = {};
    const ctx = contexto('/api/enfermagem/lesoes/77', { id: '77' }, req);
    const r0 = ctx.switchToHttp().getRequest() as Record<string, unknown>;
    const p = porta({ desfecho: 'quebra-de-vidro', marcas: [9] });
    const i = new InterceptadorAcessoRestrito(p);
    const r = await lastValueFrom(
      i.intercept(ctx, {
        handle: () => {
          r0['sghAlvo'] = { paciente: 4, tabelaAlvo: 'lesao' };
          return of('dado sigiloso');
        },
      }),
    ).then(
      (v) => ({ ok: v }),
      (e: { status?: number; getStatus?: () => number }) => ({ status: e.status ?? e.getStatus?.() }),
    );
    expect(r).toEqual({ status: 403 });
    expect((p.decidir as ReturnType<typeof vi.fn>).mock.calls[0]?.[0]).toMatchObject({ paciente: 4 });
  });
  it('gravação com o paciente no corpo passa pela decisão antes do método', async () => {
    const p = porta({ desfecho: 'negado', marcas: [9] });
    let gravou = false;
    const r = await lastValueFrom(
      new InterceptadorAcessoRestrito(p).intercept(
        contexto('/api/pep/evolucoes', {}, { method: 'POST', body: { paciente: 4, texto: 'x' } }),
        {
          handle: () => {
            gravou = true;
            return of('ok');
          },
        },
      ),
    ).then(
      (v) => ({ ok: v }),
      (e: { status?: number; getStatus?: () => number }) => ({ status: e.status ?? e.getStatus?.() }),
    );
    expect(r).toEqual({ status: 403 });
    expect(gravou).toBe(false);
  });
});

// C2-011: a gravação por id genérico sem resolvedor roda com as escritas retidas; a conferência do paciente declarado
// (sghAlvo) decide se a transação confirma ou é desfeita. Banco dublê: registra iniciar/confirmar/desfazer.
describe('gravação por id genérico: escritas retidas até a conferência do paciente', () => {
  const banco = () => {
    const estados: string[] = [];
    const comandos: string[] = [];
    const conexao = {
      consultar: async (sql: string) => {
        comandos.push(sql);
        return /^\s*INSERT/i.test(sql) ? { affectedRows: 1, insertId: 50 } : { affectedRows: 1, insertId: 0 };
      },
      iniciar: async () => void estados.push('iniciar'),
      iniciarSomenteLeitura: async () => void estados.push('somente-leitura'),
      confirmar: async () => void estados.push('confirmar'),
      desfazer: async () => void estados.push('desfazer'),
      devolver: async () => void estados.push('devolver'),
    };
    const fonte = { cliente: 'teste_duble', banco: 'cliente_teste_duble', obter: async () => conexao };
    const gravar = (sql: string) =>
      escreverTransacao(
        fonte,
        lerConfiguracaoNucleo({ MARIADB_SENHA: 'x' }),
        { cliente: 'teste_duble', estabelecimento: null, usuario: null, correlacao: 'c' },
        (e) => e.executar(sql),
      );
    return { estados, comandos, gravar };
  };
  const rodarGravacao = (
    p: AcessoRestritoProprio,
    trilha: { registrar: ReturnType<typeof vi.fn> } | null,
    b: ReturnType<typeof banco>,
    metodo = 'POST',
    declarar: number | null = 4,
  ) => {
    const ctx = contexto(
      '/api/enfermagem/registros/77',
      { id: '77' },
      { method: metodo, body: { texto: 'x' } },
    );
    const req = ctx.switchToHttp().getRequest() as Record<string, unknown>;
    return lastValueFrom(
      new InterceptadorAcessoRestrito(p, (trilha ?? undefined) as never).intercept(ctx, {
        handle: () =>
          from(
            b.gravar('UPDATE registro_enfermagem SET texto = 1 WHERE id = 77').then(() => {
              if (declarar !== null)
                req['sghAlvo'] = { paciente: declarar, tabelaAlvo: 'registro_enfermagem' };
              return 'gravado';
            }),
          ),
      }),
    ).then(
      (v) => ({ ok: v }),
      (e: { status?: number; getStatus?: () => number }) => ({ status: e.status ?? e.getStatus?.() }),
    );
  };

  it('negada: a escrita é desfeita (nada confirmado), 403 e a trilha da tentativa gravada fora da retenção', async () => {
    const b = banco();
    const fora: (RetencaoEscritas | null)[] = [];
    const trilha = {
      registrar: vi.fn(async () => {
        fora.push(retencaoAtual());
        b.estados.push('trilha');
      }),
    };
    const r = await rodarGravacao(porta({ desfecho: 'negado', marcas: [9] }), trilha, b);
    expect(r).toEqual({ status: 403 });
    expect(b.comandos.some((c) => c.startsWith('UPDATE registro_enfermagem'))).toBe(true);
    expect(b.estados).toEqual(['iniciar', 'desfazer', 'devolver', 'trilha']);
    expect(b.estados).not.toContain('confirmar');
    expect(fora).toEqual([null]);
    expect(trilha.registrar).toHaveBeenCalledWith(
      expect.objectContaining({
        resultado: 'falha',
        paciente: 4,
        chaveNaturalAlvo: 'paciente-restrito:negado',
      }),
    );
  });

  it('autorizado: grava normalmente (confirma uma vez) e a resposta sai', async () => {
    for (const desfecho of ['livre', 'atende', 'liberado'] as const) {
      const b = banco();
      const r = await rodarGravacao(porta({ desfecho, marcas: [] } as DecisaoRestrito), null, b);
      expect(r).toEqual({ ok: 'gravado' });
      expect(b.estados).toEqual(['iniciar', 'confirmar', 'devolver']);
    }
  });

  it('sem paciente declarado: confirma como antes; erro do método desfaz o retido', async () => {
    const b = banco();
    expect(await rodarGravacao(porta({ desfecho: 'negado', marcas: [9] }), null, b, 'PUT', null)).toEqual({
      ok: 'gravado',
    });
    expect(b.estados).toEqual(['iniciar', 'confirmar', 'devolver']);
    const b2 = banco();
    const ctx = contexto('/api/nutricao/prescricoes/5', { id: '5' }, { method: 'DELETE' });
    const r = await lastValueFrom(
      new InterceptadorAcessoRestrito(porta({ desfecho: 'livre', marcas: [] })).intercept(ctx, {
        handle: () =>
          from(
            b2
              .gravar('DELETE FROM prescricao_nutricao WHERE id = 5')
              .then(() => Promise.reject(new Error('x'))),
          ),
      }),
    ).catch((e: Error) => e.message);
    expect(r).toBe('x');
    expect(b2.estados).toEqual(['iniciar', 'desfazer', 'devolver']);
  });

  it('sem decisão (banco fora) depois da gravação: 503 e nada confirmado', async () => {
    const b = banco();
    const r = await rodarGravacao(porta(new Error('fora')), null, b);
    expect(r).toEqual({ status: 503 });
    expect(b.estados).not.toContain('confirmar');
    expect(b.estados).toContain('desfazer');
  });

  it('leitura segue como hoje: nada retido, a escrita (se houver) confirma no caminho comum', async () => {
    const b = banco();
    const ctx = contexto('/api/enfermagem/registros/77', { id: '77' });
    const req = ctx.switchToHttp().getRequest() as Record<string, unknown>;
    const r = await lastValueFrom(
      new InterceptadorAcessoRestrito(porta({ desfecho: 'negado', marcas: [9] })).intercept(ctx, {
        handle: () =>
          from(
            b.gravar('UPDATE leitura_registrada SET n = 1').then(() => {
              req['sghAlvo'] = { paciente: 4 };
              return 'dado';
            }),
          ),
      }),
    ).catch((e: { status?: number }) => ({ status: e.status }));
    expect(r).toEqual({ status: 403 });
    expect(b.estados).toEqual(['iniciar', 'confirmar', 'devolver']);
  });

  it('paciente conferido antes do método (no corpo) e negado: recusa antes de gravar, nada aberto', async () => {
    const b = banco();
    const ctx = contexto('/api/pep/evolucoes', {}, { method: 'POST', body: { paciente: 4 } });
    const r = await lastValueFrom(
      new InterceptadorAcessoRestrito(porta({ desfecho: 'negado', marcas: [9] })).intercept(ctx, {
        handle: () => from(b.gravar('INSERT INTO evolucao VALUES (1)')),
      }),
    ).catch((e: { status?: number }) => ({ status: e.status }));
    expect(r).toEqual({ status: 403 });
    expect(b.estados).toEqual([]);
  });

  it('paciente conferido antes, autorizado: grava e confirma uma vez', async () => {
    const b = banco();
    const p = porta({ desfecho: 'livre', marcas: [] });
    const ctx = contexto('/api/pep/evolucoes', {}, { method: 'POST', body: { paciente: 4 } });
    const req = ctx.switchToHttp().getRequest() as Record<string, unknown>;
    const r = await lastValueFrom(
      new InterceptadorAcessoRestrito(p).intercept(ctx, {
        handle: () =>
          from(
            b.gravar('INSERT INTO evolucao VALUES (1)').then(() => {
              req['sghAlvo'] = { paciente: 4 };
              return 'gravado';
            }),
          ),
      }),
    );
    expect(r).toBe('gravado');
    expect(b.estados).toEqual(['iniciar', 'confirmar', 'devolver']);
    // O mesmo paciente antes e depois: uma decisão só.
    expect(p.decidir).toHaveBeenCalledTimes(1);
  });

  it('paciente conferido antes e outro declarado depois (negado): a escrita também é retida e desfeita', async () => {
    const b = banco();
    const p = {
      decidir: vi.fn(({ paciente }: { paciente: number }) =>
        Promise.resolve(
          paciente === 4 ? { desfecho: 'livre', marcas: [] } : { desfecho: 'negado', marcas: [9] },
        ),
      ),
      pacienteDoRecurso: vi.fn(),
    } as unknown as AcessoRestritoProprio;
    const ctx = contexto('/api/pep/evolucoes', {}, { method: 'POST', body: { paciente: 4 } });
    const req = ctx.switchToHttp().getRequest() as Record<string, unknown>;
    const r = await lastValueFrom(
      new InterceptadorAcessoRestrito(p).intercept(ctx, {
        handle: () =>
          from(
            b.gravar('INSERT INTO evolucao VALUES (1)').then(() => {
              req['sghAlvo'] = { paciente: 5 };
              return 'gravado';
            }),
          ),
      }),
    ).catch((e: { status?: number }) => ({ status: e.status }));
    expect(r).toEqual({ status: 403 });
    expect(b.estados).toEqual(['iniciar', 'desfazer', 'devolver']);
  });

  it('confirmação que falha depois de outro banco confirmado: 500 "gravação incompleta" e a trilha', async () => {
    const estados: string[] = [];
    const conexao = (banco: string, falhar: boolean) => ({
      consultar: async () => ({ affectedRows: 1, insertId: 0 }),
      iniciar: async () => void estados.push(`iniciar ${banco}`),
      iniciarSomenteLeitura: async () => undefined,
      confirmar: async () => {
        estados.push(`confirmar ${banco}`);
        if (falhar) throw new Error('queda');
      },
      desfazer: async () => void estados.push(`desfazer ${banco}`),
      devolver: async () => undefined,
    });
    const cfg = lerConfiguracaoNucleo({ MARIADB_SENHA: 'x' });
    const gravar = (banco: string, falhar: boolean) =>
      escreverTransacao(
        { cliente: 'teste_duble', banco, obter: async () => conexao(banco, falhar) },
        cfg,
        { cliente: 'teste_duble', estabelecimento: null, usuario: null, correlacao: 'c' },
        (e) => e.executar('UPDATE x SET y = 1'),
      );
    const trilha = { registrar: vi.fn(async () => ({ id: '1' })) };
    const ctx = contexto('/api/enfermagem/registros/77', { id: '77' }, { method: 'PUT', body: {} });
    const r = await lastValueFrom(
      new InterceptadorAcessoRestrito(porta({ desfecho: 'livre', marcas: [] }), trilha as never).intercept(
        ctx,
        { handle: () => from(gravar('cliente_teste_duble', true).then(() => gravar('plataforma', false))) },
      ),
    ).catch((e: { status?: number; titulo?: string }) => ({ status: e.status, titulo: e.titulo }));
    expect(r).toEqual({ status: 500, titulo: 'Gravação incompleta' });
    expect(estados.filter((x) => x.startsWith('confirmar'))).toEqual([
      'confirmar plataforma',
      'confirmar cliente_teste_duble',
    ]);
    expect(trilha.registrar).toHaveBeenCalledWith(
      expect.objectContaining({ evento: 'acesso.gravacao.incompleta', resultado: 'falha' }),
    );
  });
});

describe('paciente direto e recurso da rota juntos: os dois conferidos', () => {
  const rotaResultado = (extra: Record<string, unknown>) =>
    contexto(
      '/api/sadt/resultados/6',
      { id: '6' },
      { route: { path: '/api/sadt/resultados/:id' }, ...extra },
    );
  const portaPor = (negados: number[], doRecurso: number | null) =>
    ({
      decidir: vi.fn(({ paciente }: { paciente: number }) =>
        Promise.resolve(
          negados.includes(paciente)
            ? { desfecho: 'negado', marcas: [9] }
            : { desfecho: 'livre', marcas: [] },
        ),
      ),
      pacienteDoRecurso: vi.fn(() => Promise.resolve(doRecurso)),
    }) as unknown as AcessoRestritoProprio;
  const gravarCom = (p: AcessoRestritoProprio, ctx: ExecutionContext, trilha: unknown = undefined) => {
    let gravou = false;
    return lastValueFrom(
      new InterceptadorAcessoRestrito(p, trilha as never).intercept(ctx, {
        handle: () => {
          gravou = true;
          return of('gravado');
        },
      }),
    ).then(
      (v) => ({ ok: v, gravou }),
      (e: { status?: number; extras?: { codigo?: string } }) => ({
        status: e.status,
        codigo: e.extras?.codigo,
        gravou,
      }),
    );
  };

  it('?paciente=<não marcado> num POST do resultado de um paciente marcado: 403 e nada gravado', async () => {
    const p = portaPor([4], 4);
    const r = await gravarCom(p, rotaResultado({ method: 'POST', query: { paciente: '99' }, body: {} }));
    expect(r).toMatchObject({ status: 403, gravou: false });
    expect(p.pacienteDoRecurso).toHaveBeenCalledWith('exame-item', 6);
    expect((p.decidir as ReturnType<typeof vi.fn>).mock.calls.map((c) => c[0].paciente).sort()).toEqual([
      4, 99,
    ]);
  });

  it('o paciente direto negado também barra, mesmo com o recurso liberado', async () => {
    const r = await gravarCom(
      portaPor([99], 4),
      rotaResultado({ method: 'POST', query: {}, body: { paciente: 99 } }),
    );
    expect(r).toMatchObject({ status: 403, gravou: false });
  });

  it('os dois liberados mas diferentes: 409 paciente-divergente na gravação, com a trilha; nada gravado', async () => {
    const trilha = { registrar: vi.fn(() => Promise.resolve()) };
    const r = await gravarCom(
      portaPor([], 4),
      rotaResultado({ method: 'POST', query: { paciente: '99' }, body: {} }),
      trilha,
    );
    expect(r).toEqual({ status: 409, codigo: 'paciente-divergente', gravou: false });
    expect(trilha.registrar).toHaveBeenCalledWith(
      expect.objectContaining({
        resultado: 'falha',
        idAlvo: '6',
        chaveNaturalAlvo: 'paciente-divergente:exame-item',
      }),
    );
  });

  it('o mesmo paciente direto e no recurso: uma decisão só e grava; leitura com os dois liberados segue', async () => {
    const p = portaPor([], 4);
    expect(await gravarCom(p, rotaResultado({ method: 'POST', query: {}, body: { paciente: 4 } }))).toEqual({
      ok: 'gravado',
      gravou: true,
    });
    expect(p.decidir).toHaveBeenCalledTimes(1);
    expect(await gravarCom(portaPor([], 4), rotaResultado({ query: { paciente: '99' } }))).toEqual({
      ok: 'gravado',
      gravou: true,
    });
  });

  it('recurso sem paciente (null): confere só o paciente direto', async () => {
    const p = portaPor([], null);
    expect(
      await gravarCom(p, rotaResultado({ method: 'POST', query: { paciente: '99' }, body: {} })),
    ).toEqual({ ok: 'gravado', gravou: true });
    expect(p.decidir).toHaveBeenCalledTimes(1);
  });
});
