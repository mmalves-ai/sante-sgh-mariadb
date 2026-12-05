// P10 (08-SGO L113): a chave de idempotência do pedido público de credenciamento. Nasce quando o pedido entra na
// confirmação e é a mesma em toda nova tentativa do mesmo pedido (falha de rede, 429, "Voltar" e confirmar de novo);
// só os dados mudarem gera chave nova. Assim um reenvio não cria um segundo pedido na fila da operadora.
export interface ChaveDoPedido {
  readonly chave: string;
  /** Os dados do pedido serializados: a chave vale só para estes dados. */
  readonly assinatura: string;
}

let sequencia = 0;
export function novaChaveCredenciamento(): string {
  const aleatorio =
    globalThis.crypto?.randomUUID?.().replace(/-/g, '') ??
    `${Math.random().toString(36).slice(2)}${Math.random().toString(36).slice(2)}`;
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
