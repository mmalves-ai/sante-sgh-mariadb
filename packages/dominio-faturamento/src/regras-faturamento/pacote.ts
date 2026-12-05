// Pacote (ficha do M30, regra 10; Anexo A; cap-06b §6.5): a conta por pacote tem o total do pacote (menor que a soma dos
// itens); o item fica incluso no pacote, excluído (cobrado fora) ou fora de pacote; as marcas de sentido ainda em aberto
// ficam "a confirmar" (DP-46.5). A conta pacote é conferida contra o pacote vigente do contrato sem mudar o cálculo.
// As regras e as legendas recebem só a palavra: a leitura da marca gravada é da porta (marcas-conta.ts da API).

/**
 * A marca de pacote da conta, em palavras (a leitura da porta converte a marca gravada): sem pacote, conta por pacote,
 * marca vista mas de sentido "a confirmar" (DP-46.5) e marca desconhecida (nunca vista).
 */
export const PACOTES_CONTA = ['sem-pacote', 'por-pacote', 'a-confirmar', 'desconhecido'] as const;
export type PacoteConta = (typeof PACOTES_CONTA)[number];

/** A marca de pacote do item, em palavras: fora do pacote, incluso, excluído (cobrado à parte) ou "a confirmar". */
export const PACOTES_ITEM = ['fora', 'incluso', 'excluido', 'a-confirmar'] as const;
export type PacoteItem = (typeof PACOTES_ITEM)[number];

export interface LegendaCodigo {
  readonly rotulo: string;
  readonly aConfirmar: boolean;
}

/** Legenda da marca de pacote da conta (recebe a palavra, nunca a marca gravada). */
export function legendaPacoteConta(pacote: PacoteConta): LegendaCodigo {
  switch (pacote) {
    case 'sem-pacote':
      return { rotulo: 'Sem pacote', aConfirmar: false };
    case 'por-pacote':
      return { rotulo: 'Conta por pacote', aConfirmar: false };
    case 'a-confirmar':
      return { rotulo: 'Pacote (a confirmar)', aConfirmar: true };
    case 'desconhecido':
      return { rotulo: 'Marca de pacote desconhecida (a confirmar)', aConfirmar: true };
  }
}

/** Legenda da marca de pacote do item (recebe a palavra, nunca a marca gravada). */
export function legendaPacoteItem(pacote: PacoteItem): LegendaCodigo {
  switch (pacote) {
    case 'fora':
      return { rotulo: 'Fora de pacote', aConfirmar: false };
    case 'incluso':
      return { rotulo: 'Incluso no pacote', aConfirmar: false };
    case 'excluido':
      return { rotulo: 'Excluído do pacote (cobrado à parte)', aConfirmar: false };
    case 'a-confirmar':
      return { rotulo: 'Marca de pacote (a confirmar)', aConfirmar: true };
  }
}

export const ehContaPacote = (pacote: PacoteConta): boolean => pacote === 'por-pacote';

export interface PacoteVigente {
  readonly valor: number;
  /** Códigos (procedimento ou item) incluídos no pacote. */
  readonly inclusos: readonly number[];
}

export interface ConferenciaPacote {
  readonly confere: boolean;
  readonly avisos: readonly string[];
}

/** Confere a conta pacote: o total contra o valor do pacote; item incluso fora do pacote e excluído dentro viram aviso. */
export function conferirContaPacote(
  conta: { readonly totalConta: number },
  itens: readonly { readonly codigo: number; readonly pacote: PacoteItem }[],
  pacote: PacoteVigente | null,
): ConferenciaPacote {
  if (!pacote)
    return { confere: false, avisos: ['Nenhum pacote vigente cadastrado para conferir esta conta.'] };
  const avisos: string[] = [];
  if (Math.abs(conta.totalConta - pacote.valor) > 0.005)
    avisos.push(`O total da conta difere do valor do pacote (${pacote.valor.toFixed(2)}).`);
  const inclusos = new Set(pacote.inclusos);
  for (const i of itens) {
    const p = i.pacote;
    if (inclusos.has(i.codigo) && p !== 'incluso')
      avisos.push(`O item ${i.codigo} é do pacote e foi cobrado à parte.`);
    if (!inclusos.has(i.codigo) && p === 'incluso')
      avisos.push(`O item ${i.codigo} está marcado como incluso, mas não é do pacote.`);
  }
  return { confere: avisos.length === 0, avisos };
}
