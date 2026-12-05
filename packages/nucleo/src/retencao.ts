// Retenção das escritas de uma requisição (C2-011, paciente com acesso restrito): quem chama abre a retenção e roda o
// trabalho dentro dela; toda escrita confirmada (escreverTransacao) que acontecer ali vai para UMA conexão por banco,
// numa transação só, cada escrita no seu SAVEPOINT (erro na escrita volta só a ela, como hoje). Nada é confirmado até
// quem abriu decidir: `confirmar` grava tudo, `desfazer` não deixa nada. As leituras feitas depois da primeira escrita
// usam a mesma conexão (enxergam o que a requisição gravou). `foraDaRetencao` roda algo que não pode ser desfeito
// junto (a trilha da tentativa negada). Fechada a retenção, as escritas voltam ao caminho comum.
// Ao confirmar, os bancos fora do padrão do cliente vão primeiro e o do cliente por último; se um banco já confirmou e
// outro falha, a recusa é ErroGravacaoIncompleta (honesta: parte ficou). Os avisos registrados com `aoConfirmar` só
// disparam depois da confirmação final (desfeita, não disparam).
import { AsyncLocalStorage } from 'node:async_hooks';
import { erroDeConexao } from './erros.js';
import { FORMATO_BANCO_CLIENTE } from './pool.js';
import type { ConexaoBanco, Escritor, FonteConexoes } from './transacao.js';

interface Retida {
  readonly conexao: ConexaoBanco;
  fila: Promise<unknown>;
  quebrada: boolean;
}

/** Uma escrita numa transação própria do banco (confirma sozinha, fora da retenção). */
export type EscritaPropria<E> = <T>(fn: (e: E) => Promise<T>) => Promise<T>;

/** A fila das escritas aninhadas dentro de uma escrita (um nível por escrita e banco). */
interface Nivel {
  fila: Promise<unknown>;
}

interface Marca {
  readonly retencao: RetencaoEscritas;
  /**
   * Bancos em que esta cadeia assíncrona já está dentro de uma escrita, com a fila das escritas aninhadas nela: a
   * aninhada não espera a fila de fora (seria impasse), mas as aninhadas irmãs (Promise.all) entram uma de cada vez.
   */
  readonly dentro: ReadonlyMap<string, Nivel>;
}

/** Um banco já confirmou e outro falhou: parte da gravação ficou (a mensagem diz isso, sem fingir que nada ficou). */
export class ErroGravacaoIncompleta extends Error {
  constructor(
    readonly confirmados: readonly string[],
    readonly falhos: readonly string[],
    readonly causa: unknown,
  ) {
    super(`Gravação incompleta: confirmada em ${confirmados.length} banco(s) e não em ${falhos.length}.`);
    this.name = 'ErroGravacaoIncompleta';
  }
}

const contexto = new AsyncLocalStorage<Marca | null>();

export class RetencaoEscritas {
  private readonly conexoes = new Map<string, Retida>();
  private estado: 'aberta' | 'confirmada' | 'desfeita' = 'aberta';
  private seq = 0;
  private readonly pendentes = new Map<string, Promise<Retida>>();
  private readonly avisos: (() => void)[] = [];
  private readonly proprias = new Map<string, { banco: string; escrita: EscritaPropria<Escritor> }>();

  get aberta(): boolean {
    return this.estado === 'aberta';
  }

  /** Bancos com escrita retida (para os testes e o log). */
  bancos(): string[] {
    return [...this.conexoes.keys()];
  }

  /** Roda `fn` (e tudo o que ela encadear) com as escritas retidas. */
  rodar<T>(fn: () => T): T {
    return contexto.run({ retencao: this, dentro: new Map() }, fn);
  }

  /** A escrita confirmada de `fonte`, retida: SAVEPOINT na transação da conexão retida do banco. */
  async escrever<T>(
    fonte: FonteConexoes,
    fn: (c: ConexaoBanco) => Promise<T>,
    propria?: EscritaPropria<Escritor>,
  ): Promise<T> {
    if (propria) this.proprias.set(fonte.cliente, { banco: fonte.banco, escrita: propria });
    const marca = contexto.getStore();
    const aninhada = marca?.retencao === this && marca.dentro.has(fonte.banco);
    const corpo = async (): Promise<T> => {
      if (!this.aberta) throw new Error('Retenção de escritas já fechada.');
      const r = await this.retida(fonte);
      if (r.quebrada) throw new Error('Retenção de escritas sem conexão.');
      const ponto = `sgh_retida_${++this.seq}`;
      await r.conexao.consultar(`SAVEPOINT ${ponto}`, []);
      try {
        const dentro = new Map(marca?.retencao === this ? marca.dentro : []).set(fonte.banco, {
          fila: Promise.resolve(),
        });
        const v = await contexto.run({ retencao: this, dentro }, () => fn(r.conexao));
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
    // Uma escrita de cada vez por banco e por nível: savepoints intercalados se desfariam uns aos outros. A aninhada
    // entra na fila do nível da escrita que a contém (não na de fora, que espera por ela).
    const fila: { fila: Promise<unknown> } = aninhada
      ? marca.dentro.get(fonte.banco)!
      : await this.retida(fonte);
    const vez = fila.fila.then(corpo, corpo);
    fila.fila = vez.catch(() => undefined);
    return vez;
  }

  /**
   * Dentro de uma escrita retida do banco do cliente, a escrita numa transação própria (numeradores); fora dela, null.
   */
  escritaPropria(cliente: string): EscritaPropria<Escritor> | null {
    const p = this.proprias.get(cliente);
    const marca = contexto.getStore();
    return p && this.aberta && marca?.retencao === this && marca.dentro.has(p.banco) ? p.escrita : null;
  }

  /** Aviso a disparar só depois da confirmação final (desfeita, é descartado). Fechada, dispara já. */
  aoConfirmar(aviso: () => void): void {
    if (this.estado === 'aberta') this.avisos.push(aviso);
    else if (this.estado === 'confirmada') aviso();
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
    try {
      await this.fechar((c) => c.confirmar(), true);
    } catch (erro) {
      // Nada confirmado: conta como desfeita (avisos descartados). Parte confirmada: segue 'confirmada', sem aviso.
      if (!(erro instanceof ErroGravacaoIncompleta)) this.estado = 'desfeita';
      throw erro;
    }
    for (const a of this.avisos.splice(0))
      try {
        a();
      } catch {
        // O aviso é um empurrão (o relay também varre): falha nele não desfaz a gravação.
      }
  }

  /** Desfaz tudo o que foi retido (idempotente). */
  async desfazer(): Promise<void> {
    if (!this.aberta) return;
    this.estado = 'desfeita';
    this.avisos.length = 0;
    await this.fechar((c) => c.desfazer(), false);
  }

  /**
   * Fecha as conexões. Ao confirmar: os outros bancos primeiro e o do cliente por último; a primeira falha desfaz os
   * que ainda não confirmaram; se algum já confirmou, ErroGravacaoIncompleta.
   */
  private async fechar(acao: (c: ConexaoBanco) => Promise<void>, confirmando: boolean): Promise<void> {
    await Promise.allSettled([...this.conexoes.values()].map((r) => r.fila));
    const ordem = [...this.conexoes.entries()].sort(
      ([a], [b]) => Number(FORMATO_BANCO_CLIENTE.test(a)) - Number(FORMATO_BANCO_CLIENTE.test(b)),
    );
    let primeiro: unknown = null;
    const confirmados: string[] = [];
    const falhos: string[] = [];
    for (const [banco, r] of ordem) {
      let descartar = r.quebrada;
      try {
        if (!r.quebrada && primeiro === null) {
          await acao(r.conexao);
          if (confirmando) confirmados.push(banco);
        } else {
          if (confirmando) falhos.push(banco);
          await r.conexao.desfazer().catch(() => {
            descartar = true;
          });
        }
      } catch (erro) {
        descartar = true;
        primeiro ??= erro;
        if (confirmando) falhos.push(banco);
        await r.conexao.desfazer().catch(() => undefined);
      } finally {
        await r.conexao.devolver(descartar).catch(() => undefined);
      }
    }
    this.conexoes.clear();
    if (primeiro === null) return;
    if (confirmando) this.avisos.length = 0;
    if (confirmados.length > 0) throw new ErroGravacaoIncompleta(confirmados, falhos, primeiro);
    throw primeiro;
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
