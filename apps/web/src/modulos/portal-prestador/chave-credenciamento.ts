// P10 (08-SGO L113): a chave de idempotência do pedido público de credenciamento. Nasce quando o pedido entra na
// confirmação e é a mesma em toda nova tentativa do mesmo pedido (falha de rede, 429, "Voltar" e confirmar de novo);
// só os dados mudarem gera chave nova. Assim um reenvio não cria um segundo pedido na fila da operadora.
export interface ChaveDoPedido {
  readonly chave: string;
  /** Os dados do pedido serializados: a chave vale só para estes dados. */
  readonly assinatura: string;
}

/** 16 bytes aleatórios do gerador criptográfico em hex (32 caracteres); sem ele, falha (nunca um gerador previsível). */
export function aleatorioHex16(
  c: Pick<Crypto, 'getRandomValues'> | null = globalThis.crypto ?? null,
): string {
  if (!c?.getRandomValues) throw new Error('Gerador aleatório criptográfico indisponível neste navegador.');
  return Array.from(c.getRandomValues(new Uint8Array(16)), (b) => b.toString(16).padStart(2, '0')).join('');
}

let sequencia = 0;
export function novaChaveCredenciamento(): string {
  const aleatorio = globalThis.crypto?.randomUUID?.().replace(/-/g, '') ?? aleatorioHex16();
  return `p10.cred.${Date.now().toString(36)}.${(sequencia++).toString(36)}.${aleatorio}`.slice(0, 80);
}

/** A chave para estes dados: a atual quando os dados são os mesmos, uma nova quando mudaram (ou não havia). */
export function chaveParaOsDados(
  atual: ChaveDoPedido | null,
  assinatura: string,
  gerar: () => string = novaChaveCredenciamento,
): ChaveDoPedido {
  return atual && atual.assinatura === assinatura ? atual : { chave: gerar(), assinatura };
}
