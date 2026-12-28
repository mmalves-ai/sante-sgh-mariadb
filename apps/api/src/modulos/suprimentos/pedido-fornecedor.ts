// De quem é cada item do pedido de compra: depois da escolha na cotação, o item é comprado da proposta vencedora, que pode
// ser de outro fornecedor que não o primeiro convidado (o que o pedido guarda). A nota e a conferência do recebimento
// aceitam a entrega de quem venceu os itens, e cada fornecedor responde só pelos itens dele, no preço dele.
import type { Leitor } from '@sgh/nucleo';

export interface FornecedoresDoPedido {
  /** Item → fornecedor vencedor → preço unitário da proposta (só os itens já escolhidos). */
  readonly vencedores: ReadonlyMap<number, ReadonlyMap<number, number>>;
  /** O fornecedor do próprio pedido: vale para o item ainda sem escolha (ou pedido sem cotação). */
  readonly doPedido: number | null;
}

export async function fornecedoresDoPedido(
  l: Leitor,
  pedido: number,
  doPedido: number | null,
): Promise<FornecedoresDoPedido> {
  const linhas = await l.consultar<Record<string, unknown>>(
    `SELECT ci.insumo_id, cf.empresa_fornecedora_id, cri.valor_unitario
       FROM pedido_compra p
       JOIN cotacao_item ci ON ci.cotacao_id = p.cotacao_id AND ci.excluido_em IS NULL
       JOIN cotacao_resposta_item cri ON cri.cotacao_item_id = ci.id AND cri.excluido_em IS NULL AND cri.vencedor = TRUE
       JOIN cotacao_fornecedor cf ON cf.id = cri.cotacao_fornecedor_id AND cf.excluido_em IS NULL
      WHERE p.id = ?`,
    [pedido],
  );
  const vencedores = new Map<number, Map<number, number>>();
  for (const r of linhas) {
    const item = Number(r['insumo_id']);
    const m = vencedores.get(item) ?? new Map<number, number>();
    m.set(Number(r['empresa_fornecedora_id']), Number(r['valor_unitario']));
    vencedores.set(item, m);
  }
  return { vencedores, doPedido };
}

/** De quem o item é comprado: os vencedores ou, sem escolha, o fornecedor do pedido. */
export function fornecedoresDoItem(p: FornecedoresDoPedido, item: number): number[] {
  const v = p.vencedores.get(item);
  return v ? [...v.keys()] : p.doPedido === null ? [] : [p.doPedido];
}

/** O item é comprado deste fornecedor? */
export function itemDoFornecedor(p: FornecedoresDoPedido, item: number, fornecedor: number): boolean {
  return fornecedoresDoItem(p, item).includes(fornecedor);
}

/** O fornecedor entrega alguma coisa neste pedido? */
export function fornecedorDoPedido(
  p: FornecedoresDoPedido,
  itensDoPedido: readonly number[],
  fornecedor: number,
): boolean {
  return itensDoPedido.some((i) => itemDoFornecedor(p, i, fornecedor));
}

/** O fornecedor que venceu todos os itens, quando é um só (null: há item sem escolha ou mais de um vencedor). */
export function vencedorUnico(p: FornecedoresDoPedido, itensDoPedido: readonly number[]): number | null {
  const todos = new Set<number>();
  for (const i of itensDoPedido) {
    const v = p.vencedores.get(i);
    if (!v) return null;
    for (const f of v.keys()) todos.add(f);
  }
  return todos.size === 1 ? [...todos][0]! : null;
}
