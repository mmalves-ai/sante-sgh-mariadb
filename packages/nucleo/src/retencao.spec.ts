// Retenção das escritas de uma requisição (C2-011): nada confirma até quem abriu decidir; desfeita, nada fica (o
// número de negócio inclusive); a escrita fora da retenção (trilha da tentativa negada) confirma sozinha; nenhuma
// escrita retida pede uma 2ª conexão ao pool.
import { describe, expect, it, vi } from 'vitest';
import { BancoDuble, CONFIG_TESTE } from './duble-banco.spec-util.js';
import { abrirRetencao, ErroGravacaoIncompleta, foraDaRetencao, retencaoAtual } from './retencao.js';
import { proximoNumero } from './sequencia.js';
import type { ConexaoBanco, FonteConexoes } from './transacao.js';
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

  it('o numerador roda na conexão retida, na mesma transação (sem 2ª conexão); desfeita, nada confirma', async () => {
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
    // Só a retida aberta: o numerador não pediu outra conexão nem confirmou sozinho.
    expect(banco.estados).toEqual(['iniciar']);
    await r.desfazer();
    expect(banco.estados).toEqual(['iniciar', 'desfazer', 'devolver']);
  });

  it('pool limitado (teto N): N gravações retidas concorrentes que numeram confirmam todas, sem esgotar a espera', async () => {
    const N = 4;
    const pool = new PoolLimitado(N, 200);
    const fonte = pool.fonte();
    const numeros = await Promise.all(
      Array.from({ length: N }, async (_, i) => {
        const r = abrirRetencao();
        const n = await r.rodar(() =>
          escreverTransacao(fonte, CONFIG_TESTE, CTX, async (e) => {
            await e.executar(`UPDATE a SET b = ${i}`);
            const num = await proximoNumero(e, 'conta', null, { usuario: null, agora: new Date(0) });
            await e.inserir(`INSERT INTO conta VALUES (${i})`);
            return num.valor;
          }),
        );
        await r.confirmar();
        return n;
      }),
    );
    expect([...numeros].sort((a, b) => a - b)).toEqual([7, 8, 9, 10]);
    expect(pool.esgotadas).toBe(0);
    expect(pool.maxEmUso).toBeLessThanOrEqual(N);
    expect(pool.emUso).toBe(0);
    expect(pool.devolvidas).toBe(N);
    expect(pool.proximo).toBe(11);
  });

  it('pool de UMA conexão: a gravação retida que numera não espera por outra conexão', async () => {
    const pool = new PoolLimitado(1, 200);
    const r = abrirRetencao();
    await r.rodar(() =>
      escreverTransacao(pool.fonte(), CONFIG_TESTE, CTX, (e) =>
        proximoNumero(e, 'conta', null, { usuario: null, agora: new Date(0) }),
      ),
    );
    await r.confirmar();
    expect(pool.esgotadas).toBe(0);
    expect(pool.proximo).toBe(8);
  });

  it('gravação que numera e depois falha: nada confirmado e o número não é consumido (sem lacuna)', async () => {
    const pool = new PoolLimitado(2, 200);
    const fonte = pool.fonte();
    const r = abrirRetencao();
    await r.rodar(async () => {
      await expect(
        escreverTransacao(fonte, CONFIG_TESTE, CTX, async (e) => {
          await proximoNumero(e, 'conta', null, { usuario: null, agora: new Date(0) });
          throw new Error('recusa do domínio depois de numerar');
        }),
      ).rejects.toThrow('depois de numerar');
    });
    await r.desfazer();
    expect(pool.confirmacoes).toBe(0);
    expect(pool.proximo).toBe(7);
    // O próximo a numerar recebe o mesmo 7.
    const r2 = abrirRetencao();
    const n = await r2.rodar(() =>
      escreverTransacao(fonte, CONFIG_TESTE, CTX, (e) =>
        proximoNumero(e, 'conta', null, { usuario: null, agora: new Date(0) }),
      ),
    );
    await r2.confirmar();
    expect(n.valor).toBe(7);
    expect(pool.emUso).toBe(0);
  });

  it('negação: a trilha fora da retenção roda depois do desfazer, com a conexão retida já devolvida (pool de 1)', async () => {
    const pool = new PoolLimitado(1, 200);
    const fonte = pool.fonte();
    const r = abrirRetencao();
    await r.rodar(async () => {
      await escreverTransacao(fonte, CONFIG_TESTE, CTX, (e) => e.executar('UPDATE prontuario SET x = 1'));
      expect(pool.emUso).toBe(1);
      // Como o interceptador: primeiro desfaz, depois a trilha (ainda dentro da cadeia da requisição).
      await r.desfazer();
      expect(pool.emUso).toBe(0);
      await foraDaRetencao(() =>
        escreverTransacao(fonte, CONFIG_TESTE, CTX, (e) => e.inserir('INSERT INTO trilha VALUES (1)')),
      );
    });
    expect(pool.esgotadas).toBe(0);
    expect(pool.confirmacoes).toBe(1);
    expect(pool.emUso).toBe(0);
  });

  it('corrida: escrita em curso que quebra a conexão durante o confirmar → recusa, nada confirmado', async () => {
    let soltar!: () => void;
    const segura = new Promise<void>((ok) => (soltar = ok));
    const cli = new BancoDuble().quando(/UPDATE lento/, async () => {
      await segura;
      throw Object.assign(new Error('socket'), { code: 'ER_SOCKET_UNEXPECTED_CLOSE', fatal: true });
    });
    const outro = new BancoDuble();
    const fonteOutro: FonteConexoes = {
      cliente: 'teste_duble',
      banco: 'plataforma',
      obter: async () => outro.conexao(),
    };
    const r = abrirRetencao();
    const aviso = vi.fn();
    r.aoConfirmar(aviso);
    let emCurso!: Promise<unknown>;
    await r.rodar(async () => {
      await escreverTransacao(fonteOutro, CONFIG_TESTE, CTX, (e) => e.executar('UPDATE p SET q = 1'));
      emCurso = escreverTransacao(cli.fonte(), CONFIG_TESTE, CTX, (e) =>
        e.executar('UPDATE lento SET y = 1'),
      ).catch((e: unknown) => e);
      await new Promise((ok) => setTimeout(ok, 0));
    });
    const confirmando = r.confirmar().catch((e: unknown) => e);
    await new Promise((ok) => setTimeout(ok, 0));
    soltar();
    const erro = await confirmando;
    await emCurso;
    expect(erro).toBeInstanceOf(Error);
    expect(erro).not.toBeInstanceOf(ErroGravacaoIncompleta);
    expect((erro as Error).message).toMatch(/sem conexão: nada foi confirmado/);
    expect(cli.estados).toEqual(['iniciar', 'desfazer', 'descartar']);
    expect(outro.estados).toEqual(['iniciar', 'desfazer', 'devolver']);
    expect(aviso).not.toHaveBeenCalled();
    expect(r.aberta).toBe(false);
  });
});

/**
 * Pool dublê com teto de conexões (espera limitada, como o tetoPorBanco) e a linha da sequência com trava e
 * transação: o SELECT ... FOR UPDATE trava a linha até o fim da transação; o UPDATE só vale no COMMIT.
 */
class PoolLimitado {
  emUso = 0;
  maxEmUso = 0;
  esgotadas = 0;
  devolvidas = 0;
  confirmacoes = 0;
  proximo = 7;
  private readonly espera: (() => void)[] = [];
  private dono: object | null = null;
  private readonly fila: (() => void)[] = [];

  private readonly teto: number;
  private readonly esperaMs: number;

  constructor(teto: number, esperaMs: number) {
    this.teto = teto;
    this.esperaMs = esperaMs;
  }

  fonte(): FonteConexoes {
    return { cliente: 'teste_duble', banco: 'cliente_teste_duble', obter: () => this.obter() };
  }

  private async obter() {
    if (this.emUso >= this.teto)
      await new Promise<void>((ok, falha) => {
        const t = setTimeout(() => {
          this.esgotadas++;
          this.espera.splice(this.espera.indexOf(vez), 1);
          falha(new Error('espera do pool esgotada'));
        }, this.esperaMs);
        const vez = () => {
          clearTimeout(t);
          ok();
        };
        this.espera.push(vez);
      });
    this.emUso++;
    this.maxEmUso = Math.max(this.maxEmUso, this.emUso);
    return this.conexao();
  }

  private travar(quem: object): Promise<void> {
    if (this.dono === null || this.dono === quem) {
      this.dono = quem;
      return Promise.resolve();
    }
    return new Promise((ok) =>
      this.fila.push(() => {
        this.dono = quem;
        ok();
      }),
    );
  }

  private soltar(quem: object): void {
    if (this.dono !== quem) return;
    this.dono = null;
    this.fila.shift()?.();
  }

  private conexao(): ConexaoBanco {
    const eu = {};
    let pendente = 0;
    const fim = () => {
      pendente = 0;
      this.soltar(eu);
    };
    return {
      consultar: async (sql) => {
        if (/FROM sequencia_negocio/.test(sql)) {
          await this.travar(eu);
          return [
            {
              id: 1,
              prefixo: null,
              proximo_valor: this.proximo + pendente,
              incremento: 1,
              valor_maximo: null,
              ativo: 1,
            },
          ];
        }
        if (/UPDATE sequencia_negocio/.test(sql)) pendente++;
        if (/^ROLLBACK TO SAVEPOINT/.test(sql)) pendente = 0; // cada teste numera uma vez por savepoint
        if (/^\s*INSERT\b/i.test(sql)) return { affectedRows: 1, insertId: 1 };
        return { affectedRows: 1, insertId: 0 };
      },
      iniciar: async () => undefined,
      iniciarSomenteLeitura: async () => undefined,
      confirmar: async () => {
        this.confirmacoes++;
        this.proximo += pendente;
        fim();
      },
      desfazer: async () => fim(),
      devolver: async () => {
        this.emUso--;
        this.devolvidas++;
        this.espera.shift()?.();
      },
    };
  }
}
