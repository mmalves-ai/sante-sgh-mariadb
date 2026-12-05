// P10: o limitador de taxa genérico do produto, em memória por processo, com janela deslizante (o registro dos instantes
// de cada chave dentro da janela). Serve às rotas públicas (credenciamento do prestador, entradas dos portais): a chave
// é o que se quer limitar (origem, resumo do documento), nunca um dado pessoal em claro. Memória limitada: passando do
// teto de chaves, as expiradas saem e, se ainda faltar espaço, as mais antigas (ordem de inserção do Map).
export interface RegraLimiteTaxa {
  /** Quantas tentativas valem dentro da janela. */
  readonly maximo: number;
  /** O tamanho da janela, em milissegundos. */
  readonly janelaMs: number;
}

export class LimitadorTaxa {
  private readonly marcas = new Map<string, number[]>();

  constructor(
    private readonly regra: RegraLimiteTaxa,
    private readonly agora: () => number = () => Date.now(),
    private readonly tetoChaves = 10_000,
  ) {
    if (!(regra.maximo >= 1) || !(regra.janelaMs >= 1)) throw new Error('Regra de limite de taxa inválida.');
  }

  private vivas(chave: string, t: number): number[] {
    return (this.marcas.get(chave) ?? []).filter((x) => t - x < this.regra.janelaMs);
  }

  /** A chave ainda cabe na janela (não conta a tentativa). */
  livre(chave: string): boolean {
    return this.vivas(chave, this.agora()).length < this.regra.maximo;
  }

  /** Conta uma tentativa da chave (use depois de `livre` de todas as chaves do pedido). */
  contar(chave: string): void {
    const t = this.agora();
    const l = this.vivas(chave, t);
    l.push(t);
    this.marcas.delete(chave);
    this.marcas.set(chave, l);
    this.podar(t);
  }

  /** Confere e conta numa operação: falso quando passou do limite (aí nada é contado). */
  tentar(chave: string): boolean {
    if (!this.livre(chave)) return false;
    this.contar(chave);
    return true;
  }

  /** Quantos milissegundos até a próxima tentativa caber (0 quando já cabe). */
  esperaMs(chave: string): number {
    const t = this.agora();
    const l = this.vivas(chave, t);
    if (l.length < this.regra.maximo) return 0;
    return Math.max(0, (l[l.length - this.regra.maximo] ?? t) + this.regra.janelaMs - t);
  }

  /** Quantas chaves estão guardadas (para a medição de memória e os testes). */
  get tamanho(): number {
    return this.marcas.size;
  }

  private podar(t: number): void {
    if (this.marcas.size <= this.tetoChaves) return;
    for (const [k, v] of this.marcas) if (v.every((x) => t - x >= this.regra.janelaMs)) this.marcas.delete(k);
    for (const k of this.marcas.keys()) {
      if (this.marcas.size <= this.tetoChaves) break;
      this.marcas.delete(k);
    }
  }
}
