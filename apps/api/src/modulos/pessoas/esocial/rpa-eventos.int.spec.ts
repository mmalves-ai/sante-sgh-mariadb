// P10 P02 (F3.7, 06-FAT linha 45) e P10-corr: os eventos do eSocial do autônomo pago por RPA do repasse contra o
// MariaDB real (cliente f22_o3), pela porta própria do eSocial: o RPA lido no estabelecimento da sessão (o de outro
// estabelecimento é nulo); o S-1200 na competência do RPA e a marca de informado (situação, instante, método) na MESMA
// transação (a transação que falha não deixa nem o evento nem a marca); o S-1210 só com o RPA pago (pago_em) e, gravado,
// resolve a pendência do pagamento desfeito (pendencia_esocial); a repetição não duplica: o evento em andamento do RPA
// é achado pela origem e pela referência (a regra do serviço o deixa de fora com a pendência evento-em-andamento).
// Massa sintética (RPA de série TST, XML de teste, nenhuma pessoa nova: usa um profissional existente do cliente de
// teste e só o id dele); o que o teste cria é apagado no fim (a trilha fica: é só de inclusão).
// P10-resto P02 e P10-resto-corr: o RPA que não é pago de novo tem o S-1210 excluído (S-3000): a exclusão gravada
// deixa a pendência 'aguardando_exclusao' (mudarPendenciaRpa) na MESMA transação do S-3000 (o CHECK aceita o valor
// novo); o aceite do S-3000 a resolve e a rejeição a devolve a 'retificar_s1210', na transação do retorno; a versão
// velha recusa; o RPA de outro estabelecimento é 404. Escrito, não rodado (rodada P10, trabalho leve).
// Rodar: vitest run --config apps/api/vitest.integracao.config.ts src/modulos/pessoas/esocial/rpa-eventos.int.spec.ts
import { randomInt } from 'node:crypto';
import { type ContextoNucleo, NucleoProprio } from '@sgh/nucleo';
import { afterAll, beforeAll, describe, expect, it } from 'vitest';
import { desligarMapaEstabelecimentos, ligarMapaEstabelecimentos } from '../../cadastro/contexto-nucleo.js';
import type { TrilhaDaGravacao } from '../../exames/public-api.js';
import type { NovoRegistroEvento } from './porta-esocial.js';
import { PortaEsocialPropria } from './porta-esocial-propria.js';
import { ORIGEM_RPA } from './servico-periodicos.js';

const CLIENTE = process.env['SGH_CLIENTE_TESTE']?.trim() || 'f22_o3';
const SEM_BANCO = process.env['SGH_NUCLEO_SEM_BANCO'] === '1';
const NUMERO = 900_000 + randomInt(90_000);
const LOGIN = 'p10.p02.rpa.teste';
const CORRELACAO = 'p10-p02-rpa-eventos';

let nucleo: NucleoProprio | null = null;
let porta: PortaEsocialPropria;
let est = 1;
let usuario: number | null = null;
let profissional = 0;
let rpa = 0;
const tiposCriados: number[] = [];
const eventos: number[] = [];
let seq = 0;

const contexto = (estabelecimento = est): ContextoNucleo => ({
  cliente: CLIENTE,
  estabelecimento,
  usuario,
  correlacao: CORRELACAO,
});
const trilha = (id: unknown): TrilhaDaGravacao =>
  ({
    estabelecimento: est,
    usuario,
    acao: 'operacao',
    entidade: 'evento_esocial',
    entidadeId: typeof id === 'number' ? id : null,
    correlacao: CORRELACAO,
  }) as unknown as TrilhaDaGravacao;

const banco = (sql: string, p: unknown[] = []) =>
  nucleo!.lerSomente({ cliente: CLIENTE, correlacao: `${CORRELACAO}-conferencia` }, (l) => l.uma(sql, p));

const evento = (tipo: 'S-1200' | 'S-1210' | 'S-3000', dataReferencia: string): NovoRegistroEvento => ({
  empresa: est,
  evento: tipo,
  grupo: 'periodico',
  operacao: null,
  idEsocial: `ID1112223330001812026${String(NUMERO).padStart(6, '0')}${String(++seq).padStart(5, '0')}`.slice(
    0,
    36,
  ),
  vinculo: null,
  origem: ORIGEM_RPA,
  referencia: rpa,
  dataReferencia,
  leiaute: 'v_S_01_03_00',
  xml: '<eSocial><evtRemun Id="sintetico"/></eSocial>',
  xmlCifrado: false,
  hashXml: 'b'.repeat(64),
  errosXsd: [],
  situacao: 'validado',
  eventoAnterior: null,
  por: 'SINT.TESTE',
});

beforeAll(async () => {
  if (SEM_BANCO) return;
  nucleo = new NucleoProprio();
  porta = new PortaEsocialPropria(nucleo);
  desligarMapaEstabelecimentos();
  await ligarMapaEstabelecimentos(CLIENTE, nucleo);
  await nucleo.escrever({ cliente: CLIENTE, correlacao: `${CORRELACAO}-preparo` }, async (e) => {
    const x = await e.uma('SELECT id FROM estabelecimento WHERE excluido_em IS NULL ORDER BY id LIMIT 1');
    if (!x) throw new Error('O cliente de teste não tem estabelecimento.');
    est = Number(x['id']);
    const u = await e.uma('SELECT id FROM usuario WHERE login = ?', [LOGIN]);
    usuario = u
      ? Number(u['id'])
      : await e.inserir(
          "INSERT INTO usuario (login, nome, tipo_conta, criado_em) VALUES (?, ?, 'servico', NOW(3))",
          [LOGIN, 'Usuário sintético do teste do RPA no eSocial'],
        );
    const p = await e.uma(
      `SELECT p.id FROM profissional p JOIN pessoa_fisica pf ON pf.id = p.pessoa_fisica_id
        WHERE p.excluido_em IS NULL ORDER BY p.id LIMIT 1`,
    );
    if (!p) throw new Error('O cliente de teste não tem profissional para o RPA sintético.');
    profissional = Number(p['id']);
    for (const [codigo, classe] of [
      ['S-1200', 'periodico'],
      ['S-1210', 'periodico'],
      ['S-3000', 'nao_periodico'],
    ] as const) {
      const t = await e.uma('SELECT id FROM tipo_evento_esocial WHERE codigo_esocial = ?', [codigo]);
      if (!t)
        tiposCriados.push(
          await e.inserir(
            `INSERT INTO tipo_evento_esocial (codigo_esocial, descricao, classe, versao_fonte, criado_em)
             VALUES (?, ?, ?, 'teste-p10-p02', NOW(3))`,
            [codigo, `Evento sintético ${codigo}`, classe],
          ),
        );
    }
    rpa = await e.inserir(
      `INSERT INTO rpa (estabelecimento_id, serie, numero, profissional_id, periodo_inicio, periodo_fim, competencia,
                        emitido_em, valor_bruto, valor_retencoes, valor_liquido, situacao, origem, criado_em)
       VALUES (?, 'TST', ?, ?, '2026-10-01', '2026-10-31', '2026-10-01', '2026-11-05', 5000, 850, 4150, 'emitido',
               'sistema', NOW(3))`,
      [est, NUMERO, profissional],
    );
  });
});

afterAll(async () => {
  if (!nucleo) return;
  await nucleo.escrever({ cliente: CLIENTE, correlacao: `${CORRELACAO}-limpeza` }, async (e) => {
    const ids = await e.consultar('SELECT id FROM evento_esocial WHERE entidade = ? AND entidade_id = ?', [
      ORIGEM_RPA,
      rpa,
    ]);
    const todos = [...new Set([...eventos, ...ids.map((x) => Number(x['id']))])];
    if (todos.length) {
      const em = todos.map(() => '?').join(',');
      await e.executar(`DELETE FROM retorno_esocial WHERE evento_esocial_id IN (${em})`, todos);
      // Ordem das FKs: o S-3000 (evento_retificado_id) sai antes do evento que ele exclui.
      await e.executar(
        `DELETE FROM evento_esocial WHERE id IN (${em}) AND evento_retificado_id IS NOT NULL`,
        todos,
      );
      await e.executar(`DELETE FROM evento_esocial WHERE id IN (${em})`, todos);
    }
    if (rpa) await e.executar('DELETE FROM rpa WHERE id = ?', [rpa]);
    if (tiposCriados.length)
      await e.executar(
        `DELETE FROM tipo_evento_esocial WHERE id IN (${tiposCriados.map(() => '?').join(',')})`,
        tiposCriados,
      );
  });
  desligarMapaEstabelecimentos();
  await nucleo.encerrar();
});

describe.skipIf(SEM_BANCO)('P10 P02: eventos do eSocial do RPA no MariaDB (cliente f22_o3)', () => {
  it('lê o RPA no estabelecimento da sessão; o de outro estabelecimento é nulo', async () => {
    const r = await porta.rpa(contexto(), rpa);
    expect(r).toMatchObject({
      id: rpa,
      empresa: est,
      situacao: 'emitido',
      competencia: '2026-10',
      bruto: 500_000,
      liquido: 415_000,
      pagoEm: null,
      enviadoEsocialEm: null,
      pendenciaEsocial: null,
    });
    expect(await porta.rpa(contexto(est + 1_000_000), rpa)).toBeNull();
  });

  it('a transação que falha não deixa nem o S-1200 nem a marca do RPA', async () => {
    const antes = await porta.rpa(contexto(), rpa);
    await expect(
      porta.gravarSgh(contexto(), trilha, async (g) => {
        await g.incluirEvento(evento('S-1200', '2026-10'));
        await g.marcarRpaInformado({ rpa, versao: antes!.versao, situacao: 'enviado_esocial' });
        throw new Error('falha sintética depois da marca');
      }),
      // O núcleo traduz o erro não previsto em erro-interno (não vaza o detalhe); a prova é a de baixo: nada ficou.
    ).rejects.toThrow(/Nada foi gravado/);
    const n = await banco('SELECT COUNT(*) AS n FROM evento_esocial WHERE entidade = ? AND entidade_id = ?', [
      ORIGEM_RPA,
      rpa,
    ]);
    expect(Number(n!['n'])).toBe(0);
    expect(await porta.rpa(contexto(), rpa)).toMatchObject({ situacao: 'emitido', enviadoEsocialEm: null });
  });

  it('S-1200 na competência do RPA e a marca de informado na mesma transação', async () => {
    const antes = await porta.rpa(contexto(), rpa);
    const id = await porta.gravarSgh(contexto(), trilha, async (g) => {
      const x = await g.incluirEvento(evento('S-1200', '2026-10'));
      await g.marcarRpaInformado({ rpa, versao: antes!.versao, situacao: 'enviado_esocial' });
      return x;
    });
    eventos.push(id);
    const ev = await banco(
      `SELECT e.entidade, e.entidade_id, e.estabelecimento_id, t.codigo_esocial
         FROM evento_esocial e JOIN tipo_evento_esocial t ON t.id = e.tipo_evento_esocial_id WHERE e.id = ?`,
      [id],
    );
    expect(ev).toMatchObject({ entidade: ORIGEM_RPA, codigo_esocial: 'S-1200' });
    expect(Number(ev!['entidade_id'])).toBe(rpa);
    expect(Number(ev!['estabelecimento_id'])).toBe(est);
    const r = await banco('SELECT situacao, metodo_envio, enviado_esocial_em, versao FROM rpa WHERE id = ?', [
      rpa,
    ]);
    expect(r).toMatchObject({ situacao: 'enviado_esocial', metodo_envio: 'esocial' });
    expect(r!['enviado_esocial_em']).not.toBeNull();
    expect(Number(r!['versao'])).toBe(antes!.versao + 1);
  });

  it('repetição sem duplicar: o S-1200 em andamento do RPA é achado pela origem e pela referência', async () => {
    const achados = await porta.eventos(contexto(), {
      empresa: est,
      eventos: ['S-1200', 'S-1210'],
      origem: ORIGEM_RPA,
      referencia: rpa,
    });
    expect(achados.map((x) => [x.evento, x.situacao])).toEqual([['S-1200', 'validado']]);
  });

  it('S-1210 só com o RPA pago; gravado, resolve a pendência do pagamento desfeito', async () => {
    // O RPA pago pela baixa que quitou o título, depois desfeito e pago de novo com o S-1210 anterior transmitido:
    // a pendência de retificar fica até o novo S-1210 (simulado aqui direto na linha: a regra é do domínio e do
    // financeiro, rpaAoReabrirTitulo e reabrirRpasDosTitulos).
    await nucleo!.escrever({ cliente: CLIENTE, correlacao: `${CORRELACAO}-pago` }, (e) =>
      e.executar(
        "UPDATE rpa SET situacao = 'pago', pago_em = '2026-11-10', pendencia_esocial = 'retificar_s1210', versao = versao + 1 WHERE id = ?",
        [rpa],
      ),
    );
    const pago = await porta.rpa(contexto(), rpa);
    expect(pago).toMatchObject({
      situacao: 'pago',
      pagoEm: '2026-11-10',
      pendenciaEsocial: 'retificar_s1210',
    });
    const id = await porta.gravarSgh(contexto(), trilha, async (g) => {
      const x = await g.incluirEvento(evento('S-1210', '2026-11'));
      await g.marcarRpaInformado({ rpa, versao: pago!.versao, situacao: 'pago', pagamentoInformado: true });
      return x;
    });
    eventos.push(id);
    const r = await banco('SELECT situacao, pago_em, pendencia_esocial FROM rpa WHERE id = ?', [rpa]);
    expect(r).toMatchObject({ situacao: 'pago', pendencia_esocial: null });
    expect(r!['pago_em']).not.toBeNull();
  });

  it('a marca com a versão velha recusa (concorrência) e não muda o RPA', async () => {
    await expect(
      porta.gravarSgh(contexto(), trilha, (g) =>
        g.marcarRpaInformado({ rpa, versao: 1, situacao: 'enviado_esocial' }),
      ),
    ).rejects.toThrow();
    expect(await porta.rpa(contexto(), rpa)).toMatchObject({ situacao: 'pago' });
  });

  it('P10-resto-corr: o S-3000 do S-1210 do RPA não pago de novo aguarda o aceite; só o aceite resolve a pendência', async () => {
    // O título reaberto depois do S-1210 aceito (rpaAoReabrirTitulo): o RPA volta a enviado_esocial com retificar.
    const s1210 = await banco(
      `SELECT e.id FROM evento_esocial e JOIN tipo_evento_esocial t ON t.id = e.tipo_evento_esocial_id
        WHERE e.entidade = ? AND e.entidade_id = ? AND t.codigo_esocial = 'S-1210' ORDER BY e.id DESC LIMIT 1`,
      [ORIGEM_RPA, rpa],
    );
    const alvo = Number(s1210!['id']);
    await nucleo!.escrever({ cliente: CLIENTE, correlacao: `${CORRELACAO}-reaberto` }, (e) =>
      e.executar(
        "UPDATE rpa SET situacao = 'enviado_esocial', pago_em = NULL, pendencia_esocial = 'retificar_s1210', versao = versao + 1 WHERE id = ?",
        [rpa],
      ),
    );
    const reaberto = await porta.rpa(contexto(), rpa);
    expect(reaberto).toMatchObject({ situacao: 'enviado_esocial', pendenciaEsocial: 'retificar_s1210' });
    const exclusao = (): NovoRegistroEvento => ({
      ...evento('S-3000', '2026-11'),
      grupo: 'nao-periodico',
      origem: 'exclusao',
      referencia: alvo,
      eventoAnterior: alvo,
      xml: '<eSocial><evtExclusao Id="sintetico"/></eSocial>',
    });

    // A transação que falha depois da resolução não deixa nem o S-3000 nem a pendência resolvida.
    await expect(
      porta.gravarSgh(contexto(), trilha, async (g) => {
        await g.incluirEvento(exclusao());
        await g.mudarPendenciaRpa({ rpa, versao: reaberto!.versao, pendencia: 'aguardando_exclusao' });
        throw new Error('falha sintética depois da resolução');
      }),
    ).rejects.toThrow(/Nada foi gravado/);
    expect(await porta.rpa(contexto(), rpa)).toMatchObject({ pendenciaEsocial: 'retificar_s1210' });

    // A versão velha recusa (concorrência); o RPA de outro estabelecimento é 404.
    await expect(
      porta.gravarSgh(contexto(), trilha, (g) =>
        g.mudarPendenciaRpa({ rpa, versao: 1, pendencia: 'aguardando_exclusao' }),
      ),
    ).rejects.toThrow();
    await expect(
      porta.gravarSgh(contexto(est + 1_000_000), trilha, (g) =>
        g.mudarPendenciaRpa({ rpa, versao: reaberto!.versao, pendencia: 'aguardando_exclusao' }),
      ),
    ).rejects.toThrow();

    const id = await porta.gravarSgh(contexto(), trilha, async (g) => {
      const x = await g.incluirEvento(exclusao());
      await g.mudarPendenciaRpa({ rpa, versao: reaberto!.versao, pendencia: 'aguardando_exclusao' });
      return x;
    });
    eventos.push(id);
    const ex = await banco(
      `SELECT e.tipo_operacao, e.evento_retificado_id, t.codigo_esocial
         FROM evento_esocial e JOIN tipo_evento_esocial t ON t.id = e.tipo_evento_esocial_id WHERE e.id = ?`,
      [id],
    );
    expect(ex).toMatchObject({ tipo_operacao: 'exclusao', codigo_esocial: 'S-3000' });
    expect(Number(ex!['evento_retificado_id'])).toBe(alvo);
    const r = await banco('SELECT situacao, pago_em, pendencia_esocial, versao FROM rpa WHERE id = ?', [rpa]);
    expect(r).toMatchObject({
      situacao: 'enviado_esocial',
      pago_em: null,
      pendencia_esocial: 'aguardando_exclusao',
    });
    expect(Number(r!['versao'])).toBe(reaberto!.versao + 1);

    // A rejeição do S-3000 devolve a pendência a retificar_s1210 na transação do retorno; o S-3000 novo, aceito, a
    // resolve. Valor fora do CHECK recusa.
    const retorno = async (aceito: boolean, pendencia: 'retificar_s1210' | null) => {
      const ev = (await porta.evento(contexto(), id))?.evento;
      const atual = (await porta.rpa(contexto(), rpa))!;
      await porta.gravarSgh(contexto(), trilha, async (g) => {
        await g.mudarSituacaoEvento({
          id: ev!.id,
          versao: ev!.versao,
          situacao: aceito ? 'aceito' : 'rejeitado',
          recibo: aceito ? '1.1.0000000000000000099' : null,
          retorno: { codigo: aceito ? '201' : '1010', descricao: aceito ? 'Sucesso' : 'Rejeição sintética' },
          por: 'SINT.TESTE',
        });
        await g.mudarPendenciaRpa({ rpa, versao: atual.versao, pendencia });
      });
    };
    await retorno(false, 'retificar_s1210');
    expect(await porta.rpa(contexto(), rpa)).toMatchObject({ pendenciaEsocial: 'retificar_s1210' });
    await expect(
      nucleo!.escrever({ cliente: CLIENTE, correlacao: `${CORRELACAO}-check` }, (e) =>
        e.executar("UPDATE rpa SET pendencia_esocial = 'qualquer' WHERE id = ?", [rpa]),
      ),
    ).rejects.toThrow();
    const atual = (await porta.rpa(contexto(), rpa))!;
    const id2 = await porta.gravarSgh(contexto(), trilha, async (g) => {
      const x = await g.incluirEvento(exclusao());
      await g.mudarPendenciaRpa({ rpa, versao: atual.versao, pendencia: 'aguardando_exclusao' });
      return x;
    });
    eventos.push(id2);
    expect(await porta.rpa(contexto(), rpa)).toMatchObject({ pendenciaEsocial: 'aguardando_exclusao' });
    const s3000 = await porta.evento(contexto(), id2);
    const depois = (await porta.rpa(contexto(), rpa))!;
    await porta.gravarSgh(contexto(), trilha, async (g) => {
      await g.mudarSituacaoEvento({
        id: id2,
        versao: s3000!.evento.versao,
        situacao: 'aceito',
        recibo: '1.1.0000000000000000098',
        retorno: { codigo: '201', descricao: 'Sucesso' },
        por: 'SINT.TESTE',
      });
      await g.mudarPendenciaRpa({ rpa, versao: depois.versao, pendencia: null });
    });
    expect(await porta.rpa(contexto(), rpa)).toMatchObject({ pendenciaEsocial: null });
  });
});
