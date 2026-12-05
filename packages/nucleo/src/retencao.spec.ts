// Retenção das escritas de uma requisição (C2-011): nada confirma até quem abriu decidir; desfeita, nada fica; a
// escrita fora da retenção (trilha da tentativa negada) confirma sozinha.
import { describe, expect, it } from 'vitest';
import { BancoDuble, CONFIG_TESTE } from './duble-banco.spec-util.js';
import { abrirRetencao, foraDaRetencao, retencaoAtual } from './retencao.js';
import { escreverTransacao, lerSomente } from './transacao.js';

const CTX = { cliente: 'teste_duble', estabelecimento: null, usuario: null, correlacao: 'c-1' };

describe('retenção das escritas', () => {
  it('duas escritas na mesma conexão, cada uma num SAVEPOINT; nada confirmado antes de confirmar', async () => {
    const banco = new BancoDuble();
    const fonte = banco.fonte();
    const r = abrirRetencao();
    const ids = await r.rodar(async () => {
      const a = await escreverTransacao(fonte, CONFIG_TESTE, CTX, (e) =>
        e.inserir('INSERT INTO a VALUES (1)'),
      );
      const lido = await lerSomente(fonte, CONFIG_TESTE, CTX, (l) => l.consultar('SELECT id FROM a'));
      const b = await escreverTransacao(fonte, CONFIG_TESTE, CTX, (e) =>
        e.inserir('INSERT INTO b VALUES (2)'),
      );
      return { a, b, lido };
    });
    expect(ids.a).toBeGreaterThan(0);
    expect(banco.estados).toEqual(['iniciar']);
    expect(banco.que(/SAVEPOINT/).map((c) => c.sql)).toEqual([
      'SAVEPOINT sgh_retida_1',
      'RELEASE SAVEPOINT sgh_retida_1',
      'SAVEPOINT sgh_retida_2',
      'RELEASE SAVEPOINT sgh_retida_2',
    ]);
    await r.confirmar();
    expect(banco.estados).toEqual(['iniciar', 'confirmar', 'devolver']);
    expect(r.aberta).toBe(false);
  });

  it('desfazer: nada confirmado, conexão devolvida; escrita fora da retenção confirma sozinha', async () => {
    const banco = new BancoDuble();
    const fonte = banco.fonte();
    const r = abrirRetencao();
    await r.rodar(async () => {
      await escreverTransacao(fonte, CONFIG_TESTE, CTX, (e) => e.executar('UPDATE a SET b = 1'));
      await foraDaRetencao(() =>
        escreverTransacao(fonte, CONFIG_TESTE, CTX, (e) => e.inserir('INSERT INTO trilha VALUES (1)')),
      );
      expect(retencaoAtual()).toBe(r);
    });
    await r.desfazer();
    expect(banco.estados).toEqual(['iniciar', 'iniciar', 'confirmar', 'devolver', 'desfazer', 'devolver']);
    expect(banco.estados.filter((x) => x === 'confirmar')).toHaveLength(1);
  });

  it('erro numa escrita volta só ao SAVEPOINT dela e relança; a retenção segue', async () => {
    const banco = new BancoDuble().quando(/UPDATE x/, () => {
      throw new Error('recusa do domínio');
    });
    const fonte = banco.fonte();
    const r = abrirRetencao();
    await r.rodar(async () => {
      await expect(
        escreverTransacao(fonte, CONFIG_TESTE, CTX, (e) => e.executar('UPDATE x SET y = 1')),
      ).rejects.toThrow('recusa do domínio');
    });
    expect(banco.que(/ROLLBACK TO SAVEPOINT/)).toHaveLength(1);
    await r.confirmar();
    expect(banco.estados).toEqual(['iniciar', 'confirmar', 'devolver']);
  });

  it('escritas concorrentes entram na fila; escrita aninhada não espera; confirmar=false não é retido', async () => {
    const banco = new BancoDuble();
    const fonte = banco.fonte();
    const r = abrirRetencao();
    await r.rodar(async () => {
      await Promise.all([
        escreverTransacao(fonte, CONFIG_TESTE, CTX, (e) => e.executar('UPDATE a SET b = 1')),
        escreverTransacao(fonte, CONFIG_TESTE, CTX, (e) =>
          escreverTransacao(fonte, CONFIG_TESTE, CTX, (e2) => e2.executar('UPDATE c SET d = 1')).then(() =>
            e.executar('UPDATE a SET b = 2'),
          ),
        ),
      ]);
      await escreverTransacao(fonte, CONFIG_TESTE, CTX, (e) => e.executar('UPDATE z SET w = 1'), false);
    });
    const sp = banco.que(/SAVEPOINT/).map((c) => c.sql);
    expect(sp).toEqual([
      'SAVEPOINT sgh_retida_1',
      'RELEASE SAVEPOINT sgh_retida_1',
      'SAVEPOINT sgh_retida_2',
      'SAVEPOINT sgh_retida_3',
      'RELEASE SAVEPOINT sgh_retida_3',
      'RELEASE SAVEPOINT sgh_retida_2',
    ]);
    await r.desfazer();
    expect(banco.estados.filter((x) => x === 'confirmar')).toHaveLength(0);
  });

  it('fechada, a escrita volta ao caminho comum', async () => {
    const banco = new BancoDuble();
    const r = abrirRetencao();
    await r.rodar(async () => {
      await r.confirmar();
      expect(retencaoAtual()).toBeNull();
      await escreverTransacao(banco.fonte(), CONFIG_TESTE, CTX, (e) => e.executar('UPDATE a SET b = 1'));
    });
    expect(banco.estados).toEqual(['iniciar', 'confirmar', 'devolver']);
  });
});
