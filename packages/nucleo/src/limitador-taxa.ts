// P10: o limitador de taxa genérico do produto, em memória por processo, com janela deslizante (o registro dos instantes
// de cada chave dentro da janela). Serve às rotas públicas (credenciamento do prestador, entradas dos portais): a chave
// é o que se quer limitar (origem, resumo do documento), nunca um dado pessoal em claro. Memória limitada sem abrir a
// porta: no teto de chaves, as expiradas saem e, se ainda faltar espaço, a chave NOVA é recusada (falha fechada) até
// alguma expirar. Nunca se despeja chave viva: despejar zeraria a contagem de quem está no limite (bastaria inundar o
// limitador com chaves novas para liberar a origem barrada).
export interface RegraLimiteTaxa {
  /** Quantas tentativas valem dentro da janela. */
  readonly maximo: number;
  /** O tamanho da janela, em milissegundos. */
  readonly janelaMs: number;
}

export class LimitadorTaxa {
  private readonly marcas = new Map<string, number[]>();

  private readonly regra: RegraLimiteTaxa;
  private readonly agora: () => number;
  private readonly tetoChaves: number;

  constructor(regra: RegraLimiteTaxa, agora: () => number = () => Date.now(), tetoChaves = 10_000) {
    this.regra = regra;
    this.agora = agora;
    this.tetoChaves = tetoChaves;
    if (!(regra.maximo >= 1) || !(regra.janelaMs >= 1)) throw new Error('Regra de limite de taxa inválida.');
  }

  private vivas(chave: string, t: number): number[] {
    return (this.marcas.get(chave) ?? []).filter((x) => t - x < this.regra.janelaMs);
  }

  /** A chave já guardada ou com lugar no teto (as expiradas saem antes de recusar a chave nova). */
  private cabe(chave: string, t: number): boolean {
    if (this.marcas.has(chave) || this.marcas.size < this.tetoChaves) return true;
    for (const [k, v] of this.marcas) if (v.every((x) => t - x >= this.regra.janelaMs)) this.marcas.delete(k);
    return this.marcas.size < this.tetoChaves;
  }

  /** A chave ainda cabe na janela (não conta a tentativa). Chave nova sem lugar no teto: falso (falha fechada). */
  livre(chave: string): boolean {
    const t = this.agora();
    return this.cabe(chave, t) && this.vivas(chave, t).length < this.regra.maximo;
  }

  /** Conta uma tentativa da chave (use depois de `livre` de todas as chaves do pedido). Sem lugar, não guarda. */
  contar(chave: string): void {
    const t = this.agora();
    if (!this.cabe(chave, t)) return;
    const l = this.vivas(chave, t);
    l.push(t);
    this.marcas.delete(chave);
    this.marcas.set(chave, l);
  }

  /** Confere e conta numa operação: falso quando passou do limite (aí nada é contado). */
  tentar(chave: string): boolean {
    if (!this.livre(chave)) return false;
    this.contar(chave);
    return true;
  }

  /**
   * Reserva uma tentativa da chave antes de uma operação assíncrona: confere e conta na mesma volta síncrona, para que
   * pedidos simultâneos não furem o teto (conferir antes do `await` e contar depois deixa todos passarem). Devolve a
   * marca da reserva (para `liberar` quando a operação não deve contar) ou nulo quando passou do limite.
   */
  reservar(chave: string): number | null {
    if (!this.livre(chave)) return null;
    const t = this.agora();
    this.contar(chave);
    return t;
  }

  /** Desfaz uma reserva (a operação foi recusada ou não deve contar): tira uma marca igual à devolvida por `reservar`. */
  liberar(chave: string, marca: number): void {
    const l = this.marcas.get(chave);
    if (!l) return;
    const i = l.lastIndexOf(marca);
    if (i < 0) return;
    l.splice(i, 1);
    if (l.length === 0) this.marcas.delete(chave);
  }

  /** Quantos milissegundos até a próxima tentativa caber (0 quando já cabe). */
  esperaMs(chave: string): number {
    const t = this.agora();
    if (!this.cabe(chave, t)) return this.regra.janelaMs;
    const l = this.vivas(chave, t);
    if (l.length < this.regra.maximo) return 0;
    return Math.max(0, (l[l.length - this.regra.maximo] ?? t) + this.regra.janelaMs - t);
  }

  /** Quantas chaves estão guardadas (para a medição de memória e os testes). */
  get tamanho(): number {
    return this.marcas.size;
  }
}
