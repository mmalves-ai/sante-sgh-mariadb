// Retenção das escritas de uma requisição (C2-011, paciente com acesso restrito): quem chama abre a retenção e roda o
// trabalho dentro dela; toda escrita confirmada (escreverTransacao) que acontecer ali vai para UMA conexão por banco,
// numa transação só, cada escrita no seu SAVEPOINT (erro na escrita volta só a ela, como hoje). Nada é confirmado até
// quem abriu decidir: `confirmar` grava tudo, `desfazer` não deixa nada. As leituras feitas depois da primeira escrita
// usam a mesma conexão (enxergam o que a requisição gravou). `foraDaRetencao` roda algo que não pode ser desfeito
// junto (a trilha da tentativa negada). Fechada a retenção, as escritas voltam ao caminho comum.
import { AsyncLocalStorage } from 'node:async_hooks';
import { erroDeConexao } from './erros.js';
import type { ConexaoBanco, FonteConexoes } from './transacao.js';

interface Retida {
  readonly conexao: ConexaoBanco;
  fila: Promise<unknown>;
  quebrada: boolean;
}

interface Marca {
  readonly retencao: RetencaoEscritas;
  /** Bancos em que esta cadeia assíncrona já está dentro de uma escrita (escrita aninhada não espera a fila). */
  readonly dentro: ReadonlySet<string>;
}

const contexto = new AsyncLocalStorage<Marca | null>();

export class RetencaoEscritas {
  private readonly conexoes = new Map<string, Retida>();
  private estado: 'aberta' | 'confirmada' | 'desfeita' = 'aberta';
  private seq = 0;
  private readonly pendentes = new Map<string, Promise<Retida>>();

  get aberta(): boolean {
    return this.estado === 'aberta';
  }

  /** Bancos com escrita retida (para os testes e o log). */
  bancos(): string[] {
    return [...this.conexoes.keys()];
  }

  /** Roda `fn` (e tudo o que ela encadear) com as escritas retidas. */
  rodar<T>(fn: () => T): T {
    return contexto.run({ retencao: this, dentro: new Set() }, fn);
  }

  /** A escrita confirmada de `fonte`, retida: SAVEPOINT na transação da conexão retida do banco. */
  async escrever<T>(fonte: FonteConexoes, fn: (c: ConexaoBanco) => Promise<T>): Promise<T> {
    const marca = contexto.getStore();
    const aninhada = marca?.retencao === this && marca.dentro.has(fonte.banco);
    const corpo = async (): Promise<T> => {
      if (!this.aberta) throw new Error('Retenção de escritas já fechada.');
      const r = await this.retida(fonte);
      if (r.quebrada) throw new Error('Retenção de escritas sem conexão.');
      const ponto = `sgh_retida_${++this.seq}`;
      await r.conexao.consultar(`SAVEPOINT ${ponto}`, []);
      try {
        const v = await contexto.run(
          { retencao: this, dentro: new Set([...(marca?.dentro ?? []), fonte.banco]) },
          () => fn(r.conexao),
        );
        await r.conexao.consultar(`RELEASE SAVEPOINT ${ponto}`, []);
        return v;
      } catch (erro) {
        if (erroDeConexao(erro)) r.quebrada = true;
        else
          await r.conexao.consultar(`ROLLBACK TO SAVEPOINT ${ponto}`, []).catch(() => {
            r.quebrada = true;
          });
        throw erro;
      }
    };
    if (aninhada) return corpo();
    // Uma escrita de cada vez por banco: savepoints intercalados se desfariam uns aos outros.
    const r = await this.retida(fonte);
    const vez = r.fila.then(corpo, corpo);
    r.fila = vez.catch(() => undefined);
    return vez;
  }

  /** A conexão retida do banco, se já houve escrita nele (as leituras seguintes vão por ela). */
  conexaoDe(banco: string): ConexaoBanco | null {
    const r = this.conexoes.get(banco);
    return this.aberta && r && !r.quebrada ? r.conexao : null;
  }

  private retida(fonte: FonteConexoes): Promise<Retida> {
    const ja = this.conexoes.get(fonte.banco);
    if (ja) return Promise.resolve(ja);
    let p = this.pendentes.get(fonte.banco);
    if (!p) {
      p = (async () => {
        const conexao = await fonte.obter();
        try {
          await conexao.iniciar();
        } catch (erro) {
          await conexao.devolver(true).catch(() => undefined);
          throw erro;
        }
        if (!this.aberta) {
          await conexao.desfazer().catch(() => undefined);
          await conexao.devolver(false).catch(() => undefined);
          throw new Error('Retenção de escritas já fechada.');
        }
        const r: Retida = { conexao, fila: Promise.resolve(), quebrada: false };
        this.conexoes.set(fonte.banco, r);
        return r;
      })().finally(() => this.pendentes.delete(fonte.banco));
      this.pendentes.set(fonte.banco, p);
    }
    return p;
  }

  /** Confirma tudo o que foi retido. Conexão quebrada: desfaz o resto e recusa (nada parcial fica). */
  async confirmar(): Promise<void> {
    if (!this.aberta) throw new Error('Retenção de escritas já fechada.');
    if ([...this.conexoes.values()].some((r) => r.quebrada)) {
      await this.desfazer();
      throw new Error('Retenção de escritas sem conexão: nada foi confirmado.');
    }
    this.estado = 'confirmada';
    await this.fechar((c) => c.confirmar());
  }

  /** Desfaz tudo o que foi retido (idempotente). */
  async desfazer(): Promise<void> {
    if (!this.aberta) return;
    this.estado = 'desfeita';
    await this.fechar((c) => c.desfazer());
  }

  private async fechar(acao: (c: ConexaoBanco) => Promise<void>): Promise<void> {
    await Promise.allSettled([...this.conexoes.values()].map((r) => r.fila));
    let primeiro: unknown = null;
    for (const r of this.conexoes.values()) {
      let descartar = r.quebrada;
      try {
        if (!r.quebrada) await acao(r.conexao);
        else await r.conexao.desfazer().catch(() => undefined);
      } catch (erro) {
        descartar = true;
        primeiro ??= erro;
        await r.conexao.desfazer().catch(() => undefined);
      } finally {
        await r.conexao.devolver(descartar).catch(() => undefined);
      }
    }
    this.conexoes.clear();
    if (primeiro) throw primeiro;
  }
}

/** Abre uma retenção (quem abre fecha: confirmar ou desfazer). */
export function abrirRetencao(): RetencaoEscritas {
  return new RetencaoEscritas();
}

/** A retenção aberta da cadeia assíncrona em curso, ou null. */
export function retencaoAtual(): RetencaoEscritas | null {
  const m = contexto.getStore();
  return m && m.retencao.aberta ? m.retencao : null;
}

/** Roda `fn` fora de qualquer retenção (a escrita confirma sozinha, como fora da requisição retida). */
export function foraDaRetencao<T>(fn: () => T): T {
  return contexto.run(null, fn);
}
