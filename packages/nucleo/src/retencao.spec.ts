// Retenção das escritas de uma requisição (C2-011): nada confirma até quem abriu decidir; desfeita, nada fica; a
// escrita fora da retenção (trilha da tentativa negada) confirma sozinha.
import { describe, expect, it, vi } from 'vitest';
import { BancoDuble, CONFIG_TESTE } from './duble-banco.spec-util.js';
import { abrirRetencao, ErroGravacaoIncompleta, foraDaRetencao, retencaoAtual } from './retencao.js';
import { proximoNumero } from './sequencia.js';
import type { FonteConexoes } from './transacao.js';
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

  it('escritas aninhadas concorrentes (Promise.all) entram na fila do nível: savepoints nunca intercalam', async () => {
    const banco = new BancoDuble();
    const fonte = banco.fonte();
    const r = abrirRetencao();
    const lenta = () => new Promise((ok) => setTimeout(ok, 5));
    await r.rodar(() =>
      escreverTransacao(fonte, CONFIG_TESTE, CTX, () =>
        Promise.all([
          escreverTransacao(fonte, CONFIG_TESTE, CTX, async (e) => {
            await lenta();
            await e.executar('UPDATE a SET b = 1');
          }),
          escreverTransacao(fonte, CONFIG_TESTE, CTX, (e) => e.executar('UPDATE c SET d = 1')),
        ]),
      ),
    );
    expect(banco.que(/SAVEPOINT/).map((c) => c.sql)).toEqual([
      'SAVEPOINT sgh_retida_1',
      'SAVEPOINT sgh_retida_2',
      'RELEASE SAVEPOINT sgh_retida_2',
      'SAVEPOINT sgh_retida_3',
      'RELEASE SAVEPOINT sgh_retida_3',
      'RELEASE SAVEPOINT sgh_retida_1',
    ]);
    await r.confirmar();
  });

  it('confirma o banco do cliente por último; outro banco já confirmado e o do cliente falha: gravação incompleta', async () => {
    const ordem: string[] = [];
    const comFalha = (b: BancoDuble, banco: string, falhar: boolean): FonteConexoes => ({
      cliente: 'teste_duble',
      banco,
      obter: async () => {
        const c = b.conexao();
        return {
          ...c,
          confirmar: async () => {
            ordem.push(banco);
            if (falhar) throw new Error('queda no COMMIT');
          },
        };
      },
    });
    const cli = comFalha(new BancoDuble(), 'cliente_teste_duble', true);
    const outro = comFalha(new BancoDuble(), 'plataforma', false);
    const r = abrirRetencao();
    const aviso = vi.fn();
    r.aoConfirmar(aviso);
    await r.rodar(async () => {
      await escreverTransacao(cli, CONFIG_TESTE, CTX, (e) => e.executar('UPDATE a SET b = 1'));
      await escreverTransacao(outro, CONFIG_TESTE, CTX, (e) => e.executar('UPDATE p SET q = 1'));
    });
    const erro = await r.confirmar().catch((e: unknown) => e);
    expect(ordem).toEqual(['plataforma', 'cliente_teste_duble']);
    expect(erro).toBeInstanceOf(ErroGravacaoIncompleta);
    expect((erro as ErroGravacaoIncompleta).confirmados).toEqual(['plataforma']);
    expect((erro as ErroGravacaoIncompleta).falhos).toEqual(['cliente_teste_duble']);
    expect(aviso).not.toHaveBeenCalled();
  });

  it('o numerador roda numa transação própria, confirmada na hora (a trava não dura a requisição)', async () => {
    const banco = new BancoDuble().quando(/FROM sequencia_negocio/, () => [
      { id: 1, prefixo: 'N-', proximo_valor: 7, incremento: 1, valor_maximo: null, ativo: 1 },
    ]);
    const fonte = banco.fonte();
    const r = abrirRetencao();
    const n = await r.rodar(() =>
      escreverTransacao(fonte, CONFIG_TESTE, CTX, async (e) => {
        await e.executar('UPDATE a SET b = 1');
        return proximoNumero(e, 'conta', null, { usuario: null, agora: new Date(0) });
      }),
    );
    expect(n.formatado).toBe('N-7');
    // retida aberta (iniciar) + a transação própria do numerador (iniciar, confirmar, devolver).
    expect(banco.estados).toEqual(['iniciar', 'iniciar', 'confirmar', 'devolver']);
    await r.desfazer();
    expect(banco.estados.slice(-2)).toEqual(['desfazer', 'devolver']);
  });
});
