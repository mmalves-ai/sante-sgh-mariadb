// Desfazer o que a baixa manual fez (07-FIN): o pagamento e o recebimento lançados por engano se estornam com motivo, e
// o título a receber em aberto se cancela para a conta poder ser corrigida. Nada se apaga: a baixa fica "estornada", o
// movimento original fica no dia dele e um movimento contrário entra hoje na mesma conta bancária. A baixa que tem
// desfazer próprio (demonstrativo, encontro de contas, cartão, Pix, retorno do banco) segue pelo caminho dela.
import {
  type ContextoOperacao,
  definirOperacao,
  type Leitor,
  recusa,
  type ResultadoOperacao,
  type TxOperacao,
} from '@sgh/nucleo';
import { z } from 'zod';
import { acompanharGuiasDosTitulos, TABELAS_GUIA_DO_TITULO } from './guia-recolhimento-titulo.js';
import { exigirPeriodoAberto } from './periodo-propria.js';
import { reabrirRpasDosTitulos, TABELAS_RPA_DO_TITULO } from './rpa-do-titulo.js';

const id = z.number().int().positive();
const motivo = z.string().trim().min(5, 'Diga o motivo (ao menos 5 letras).').max(300);
export const esquemaEstornarPagamento = z.object({ baixa: id, motivo }).strict();
export const esquemaEstornarRecebimento = z.object({ recebimento: id, motivo }).strict();
export const esquemaCancelarTituloReceber = z.object({ titulo: id, motivo }).strict();

type Linha = Record<string, unknown>;
const n = (v: unknown) => Number(v ?? 0);
const r2 = (x: number) => Math.round(x * 100) / 100;
const hoje = () => new Intl.DateTimeFormat('en-CA', { timeZone: 'America/Sao_Paulo' }).format(new Date());
const dataIso = (v: unknown) => (v instanceof Date ? v.toISOString() : String(v ?? '')).slice(0, 10);

function sessao(ctx: ContextoOperacao): { est: number; usuario: number } {
  if (ctx.estabelecimento === null)
    throw recusa('sem-estabelecimento', 'Escolha o estabelecimento da sessão.');
  if (ctx.usuario === null)
    throw recusa(
      'sem-usuario',
      'Esta gravação fica no nome de quem a fez: entre com um usuário do hospital.',
    );
  return { est: ctx.estabelecimento, usuario: ctx.usuario };
}

/** O movimento contrário, hoje, na mesma conta; o crédito ou débito já conciliado com o extrato não se desfaz aqui. */
async function estornarMovimento(
  tx: TxOperacao,
  est: number,
  usuario: number,
  movimento: number,
  historico: string,
): Promise<number> {
  const [m] = await tx.consultarParaAtualizar<Linha>(
    `SELECT id, conta_bancaria_id, tipo_lancamento_bancario_id, natureza, numero_documento, valor, conciliado,
            natureza_financeira_id FROM movimento_bancario
      WHERE id = ? AND estabelecimento_id = ? AND situacao = 'ativo' AND excluido_em IS NULL`,
    [movimento, est],
    { teto: 1 },
  );
  if (!m) throw recusa('movimento-inexistente', 'O movimento da conta bancária desta baixa não está ativo.');
  if (n(m['conciliado']))
    throw recusa(
      'movimento-conciliado',
      'O movimento desta baixa já foi conciliado com o extrato do banco: o dinheiro passou pela conta e a baixa não se desfaz.',
    );
  const { contasDoEscopo } = await import('./operacoes.js');
  if (!(await contasDoEscopo(tx, est, usuario, 'movimentar')).includes(n(m['conta_bancaria_id'])))
    throw recusa('fora-do-escopo', 'A conta bancária desta baixa não está no seu escopo de contas.');
  return tx.incluir('movimento_bancario', {
    estabelecimento_id: est,
    conta_bancaria_id: m['conta_bancaria_id'],
    tipo_lancamento_bancario_id: m['tipo_lancamento_bancario_id'],
    natureza: m['natureza'] === 'debito' ? 'credito' : 'debito',
    tipo_origem: 'estorno',
    data_movimento: hoje(),
    numero_documento: m['numero_documento'] ?? null,
    historico: historico.slice(0, 300),
    valor: n(m['valor']),
    natureza_financeira_id: m['natureza_financeira_id'] ?? null,
    estornado_movimento_bancario_id: n(m['id']),
  });
}

const estornarPagamento = definirOperacao<z.infer<typeof esquemaEstornarPagamento>, ResultadoOperacao>({
  nome: 'financeiro.estornar_pagamento',
  tabelas: [
    'baixa_titulo',
    'movimento_bancario',
    'parcela_pagar',
    'titulo_pagar',
    ...TABELAS_GUIA_DO_TITULO,
    ...TABELAS_RPA_DO_TITULO,
  ],
  entrada: esquemaEstornarPagamento as never,
  async gravar(tx, e, ctx) {
    const { est, usuario } = sessao(ctx);
    await exigirPeriodoAberto(tx, est, hoje(), 'motivo');
    const [b] = await tx.consultarParaAtualizar<Linha>(
      `SELECT id, versao, situacao, parcela_pagar_id, forma_pagamento, movimento_bancario_id, valor_principal,
              valor_juros, valor_multa, valor_acrescimo, valor_desconto, valor_pago FROM baixa_titulo
        WHERE id = ? AND estabelecimento_id = ? AND excluido_em IS NULL`,
      [e.baixa, est],
      { teto: 1 },
    );
    if (!b) throw recusa('baixa-inexistente', 'O pagamento não existe neste estabelecimento.');
    if (b['situacao'] !== 'efetivada') throw recusa('baixa-estornada', 'Este pagamento já foi estornado.');
    if (
      ['compensacao', 'encontro_contas'].includes(String(b['forma_pagamento'])) ||
      !n(b['movimento_bancario_id'])
    )
      throw recusa(
        'baixa-de-outra-origem',
        'Esta baixa não saiu da conta bancária: desfaça pelo encontro de contas ou pelo adiantamento que a gerou.',
      );
    const [p] = await tx.consultarParaAtualizar<Linha>(
      `SELECT id, versao, titulo_pagar_id, saldo, valor_pago, valor_desconto, valor_juros, valor_multa, valor_acrescimo
         FROM parcela_pagar WHERE id = ? AND excluido_em IS NULL`,
      [n(b['parcela_pagar_id'])],
      { teto: 1 },
    );
    if (!p) throw recusa('titulo-inexistente', 'O título desta baixa não existe mais.');
    const texto = e.motivo.trim();
    await estornarMovimento(
      tx,
      est,
      usuario,
      n(b['movimento_bancario_id']),
      `Estorno do pagamento: ${texto}`,
    );
    await tx.alterar('baixa_titulo', n(b['id']), n(b['versao']), {
      situacao: 'estornada',
      estornado_em: new Date(),
      estornador_usuario_id: usuario,
      motivo_estorno: texto,
    });
    const outras = await tx.uma<Linha>(
      "SELECT COUNT(*) AS q FROM baixa_titulo WHERE parcela_pagar_id = ? AND situacao = 'efetivada' AND excluido_em IS NULL",
      [n(p['id'])],
    );
    const menos = (c: string) => Math.max(0, r2(n(p[c]) - n(b[c])));
    const saldo = r2(n(p['saldo']) + n(b['valor_principal']));
    await tx.alterar('parcela_pagar', n(p['id']), n(p['versao']), {
      valor_pago: menos('valor_pago'),
      valor_desconto: menos('valor_desconto'),
      valor_juros: menos('valor_juros'),
      valor_multa: menos('valor_multa'),
      valor_acrescimo: menos('valor_acrescimo'),
      saldo,
      situacao: n(outras?.['q']) > 0 ? 'parcial' : 'aberta',
      quitada_em: null,
    });
    const titulo = n(p['titulo_pagar_id']);
    const [t] = await tx.consultarParaAtualizar<Linha>(
      `SELECT t.versao, SUM(p.situacao IN ('paga','parcial')) AS pagas FROM titulo_pagar t
         JOIN parcela_pagar p ON p.titulo_pagar_id = t.id AND p.excluido_em IS NULL
        WHERE t.id = ? GROUP BY t.id, t.versao`,
      [titulo],
      { teto: 1 },
    );
    if (t)
      await tx.alterar('titulo_pagar', titulo, n(t['versao']), {
        situacao: n(t['pagas']) > 0 ? 'pago_parcial' : 'aberto',
      });
    await acompanharGuiasDosTitulos(tx, [titulo], usuario);
    await reabrirRpasDosTitulos(tx, est, [titulo]);
    return { baixa: e.baixa, parcela: n(p['id']), valor: n(b['valor_pago']), saldo };
  },
  alvo: (e) => ({ tabela: 'baixa_titulo', id: e.baixa }),
  trilha: (e) => ({ dados: null, motivo: e.motivo.trim() }),
  eventos: (_e, r) => [
    { tipo: 'financeiro.titulo_pagar.pagamento_estornado', carga: { parcela: n(r['parcela']) } },
  ],
});

const estornarRecebimento = definirOperacao<z.infer<typeof esquemaEstornarRecebimento>, ResultadoOperacao>({
  nome: 'financeiro.estornar_recebimento',
  tabelas: ['recebimento', 'movimento_bancario', 'parcela_receber', 'titulo_receber'],
  entrada: esquemaEstornarRecebimento as never,
  async gravar(tx, e, ctx) {
    const { est, usuario } = sessao(ctx);
    await exigirPeriodoAberto(tx, est, hoje(), 'motivo');
    const [r] = await tx.consultarParaAtualizar<Linha>(
      `SELECT id, versao, situacao, parcela_receber_id, meio_baixa, movimento_bancario_id, valor_recebido
         FROM recebimento WHERE id = ? AND estabelecimento_id = ? AND excluido_em IS NULL`,
      [e.recebimento, est],
      { teto: 1 },
    );
    if (!r) throw recusa('baixa-inexistente', 'O recebimento não existe neste estabelecimento.');
    if (r['situacao'] !== 'efetivado') throw recusa('baixa-estornada', 'Este recebimento já foi estornado.');
    if (r['meio_baixa'] !== 'manual' || !n(r['movimento_bancario_id']))
      throw recusa(
        'baixa-de-outra-origem',
        'Só a baixa manual se estorna aqui: a que veio do demonstrativo, do banco, do cartão, do Pix ou do encontro de contas se desfaz na tela de origem.',
      );
    const [p] = await tx.consultarParaAtualizar<Linha>(
      'SELECT id, versao, situacao, titulo_receber_id, saldo, valor_recebido FROM parcela_receber WHERE id = ? AND excluido_em IS NULL',
      [n(r['parcela_receber_id'])],
      { teto: 1 },
    );
    if (!p) throw recusa('titulo-inexistente', 'O título deste recebimento não existe mais.');
    const [t] = await tx.consultarParaAtualizar<Linha>(
      'SELECT id, versao, situacao, valor_recebido FROM titulo_receber WHERE id = ? AND excluido_em IS NULL',
      [n(p['titulo_receber_id'])],
      { teto: 1 },
    );
    if (!t) throw recusa('titulo-inexistente', 'O título deste recebimento não existe mais.');
    // O saldo já seguiu outro caminho (acordo, protesto, perda): reabrir a parcela aqui tiraria o valor desse caminho.
    if (t['situacao'] === 'renegociado' || p['situacao'] === 'renegociada')
      throw recusa(
        'titulo-renegociado',
        'O saldo deste título entrou num acordo: desfaça o acordo antes de estornar o recebimento.',
      );
    if (t['situacao'] === 'cancelado' || !['aberta', 'parcial', 'recebida'].includes(String(p['situacao'])))
      throw recusa(
        'parcela-encerrada',
        'O título deste recebimento está cancelado, em protesto ou baixado como perda: o recebimento não se estorna.',
      );
    const texto = e.motivo.trim();
    await estornarMovimento(
      tx,
      est,
      usuario,
      n(r['movimento_bancario_id']),
      `Estorno do recebimento: ${texto}`,
    );
    await tx.alterar('recebimento', n(r['id']), n(r['versao']), {
      situacao: 'estornado',
      estornado_em: new Date(),
      estorno_usuario_id: usuario,
      motivo_estorno: texto,
    });
    const valor = n(r['valor_recebido']);
    const naParcela = Math.max(0, r2(n(p['valor_recebido']) - valor));
    const noTitulo = Math.max(0, r2(n(t['valor_recebido']) - valor));
    const saldo = r2(n(p['saldo']) + valor);
    await tx.alterar('parcela_receber', n(p['id']), n(p['versao']), {
      valor_recebido: naParcela,
      saldo,
      situacao: naParcela > 0 ? 'parcial' : 'aberta',
      quitada_em: null,
    });
    await tx.alterar('titulo_receber', n(t['id']), n(t['versao']), {
      valor_recebido: noTitulo,
      situacao: noTitulo > 0 ? 'recebido_parcial' : 'aberto',
    });
    return { recebimento: e.recebimento, titulo: n(t['id']), titulos: 1, recebimentos: 1, valor, saldo };
  },
  alvo: (e) => ({ tabela: 'recebimento', id: e.recebimento }),
  trilha: (e) => ({ dados: null, motivo: e.motivo.trim() }),
  eventos: () => [
    { tipo: 'financeiro.titulo_receber.recebimento_estornado', carga: { titulos: 1, recebimentos: 1 } },
  ],
});

/** O que prende o título a outro documento: sem desfazer isso antes, cancelar deixaria cobrança sem título. */
const AMARRAS: readonly { readonly sql: string; readonly o: string }[] = [
  {
    sql: `SELECT 1 FROM boleto_parcela x JOIN boleto b ON b.id = x.boleto_id WHERE x.parcela_receber_id = ?
            AND x.excluido_em IS NULL AND b.excluido_em IS NULL AND b.situacao NOT IN ('cancelado','baixado')`,
    o: 'um boleto emitido',
  },
  {
    sql: "SELECT 1 FROM cobranca_pix WHERE parcela_receber_id = ? AND excluido_em IS NULL AND situacao IN ('ativa','concluida')",
    o: 'uma cobrança Pix ativa',
  },
  {
    sql: "SELECT 1 FROM operacao_cessao_recebivel_item WHERE parcela_receber_id = ? AND excluido_em IS NULL AND situacao = 'cedida'",
    o: 'uma cessão ou desconto no banco',
  },
  {
    sql: 'SELECT 1 FROM retencao_titulo WHERE parcela_receber_id = ? AND excluido_em IS NULL',
    o: 'uma retenção de tributo registrada',
  },
  {
    sql: `SELECT 1 FROM encontro_contas_item x JOIN encontro_contas c ON c.id = x.encontro_contas_id
           WHERE x.parcela_receber_id = ? AND x.excluido_em IS NULL AND c.situacao <> 'cancelado'`,
    o: 'um encontro de contas',
  },
  {
    sql: `SELECT 1 FROM titulo_renegociado x JOIN renegociacao r ON r.id = x.renegociacao_id
           WHERE x.parcela_receber_id = ? AND x.excluido_em IS NULL AND r.excluido_em IS NULL
             AND r.situacao <> 'cancelada'`,
    o: 'um acordo de renegociação',
  },
  {
    sql: `SELECT 1 FROM nota_servico s JOIN parcela_receber p ON p.titulo_receber_id = s.titulo_receber_id
           WHERE p.id = ? AND s.excluido_em IS NULL AND s.situacao NOT IN ('rejeitada','cancelada','substituida')`,
    o: 'uma nota fiscal de serviço',
  },
];

const cancelarTituloReceber = definirOperacao<
  z.infer<typeof esquemaCancelarTituloReceber>,
  ResultadoOperacao
>({
  nome: 'financeiro.cancelar_titulo_receber',
  tabelas: ['titulo_receber', 'parcela_receber'],
  entrada: esquemaCancelarTituloReceber as never,
  async gravar(tx, e, ctx) {
    const { est } = sessao(ctx);
    const [t] = await tx.consultarParaAtualizar<Linha>(
      `SELECT id, versao, numero, situacao, tipo_origem, valor_recebido, data_lancamento FROM titulo_receber
        WHERE id = ? AND estabelecimento_id = ? AND excluido_em IS NULL`,
      [e.titulo, est],
      { teto: 1 },
    );
    if (!t) throw recusa('titulo-inexistente', 'O título não existe.');
    if (t['situacao'] !== 'aberto' || n(t['valor_recebido']) > 0)
      throw recusa(
        'titulo-movimentado',
        'Só o título em aberto, sem recebimento, se cancela: estorne antes o que foi recebido.',
      );
    if (t['tipo_origem'] !== 'conta')
      throw recusa(
        'titulo-de-outra-origem',
        'Só o título gerado da conta do paciente se cancela aqui: os demais se desfazem na tela que os gerou.',
      );
    await exigirPeriodoAberto(tx, est, dataIso(t['data_lancamento']), 'titulo');
    const parcelas = await tx.consultarParaAtualizar<Linha>(
      'SELECT id, versao FROM parcela_receber WHERE titulo_receber_id = ? AND excluido_em IS NULL ORDER BY id',
      [e.titulo],
      { teto: 400 },
    );
    for (const p of parcelas)
      for (const a of AMARRAS)
        if (await tx.uma(`${a.sql} LIMIT 1`, [n(p['id'])]))
          throw recusa('titulo-amarrado', `O título tem ${a.o}: cancele ou desfaça isso antes.`);
    const glosa = await tx.uma(
      'SELECT 1 FROM glosa_titulo_receber WHERE titulo_receber_id = ? AND excluido_em IS NULL LIMIT 1',
      [e.titulo],
    );
    if (glosa)
      throw recusa('titulo-amarrado', 'O título tem glosa registrada e não pode mais ser cancelado.');
    const cancelado = { cancelado_em: new Date(), motivo_cancelamento: e.motivo.trim() };
    for (const p of parcelas)
      await tx.alterar('parcela_receber', n(p['id']), n(p['versao']), {
        situacao: 'cancelada',
        saldo: 0,
        cancelada_em: cancelado.cancelado_em,
        motivo_cancelamento: cancelado.motivo_cancelamento,
      });
    await tx.alterar('titulo_receber', e.titulo, n(t['versao']), { situacao: 'cancelado', ...cancelado });
    return { titulo: e.titulo, numero: String(t['numero']) };
  },
  alvo: (e) => ({ tabela: 'titulo_receber', id: e.titulo }),
  trilha: (e) => ({ dados: null, motivo: e.motivo.trim() }),
  eventos: (_e, r) => [{ tipo: 'financeiro.titulo_receber.cancelado', carga: { titulo: n(r['titulo']) } }],
});

export const OPERACOES_ESTORNO_BAIXA = {
  'financeiro.estornarPagamento': estornarPagamento,
  'financeiro.estornarRecebimento': estornarRecebimento,
  'financeiro.cancelarTituloReceber': cancelarTituloReceber,
} as const;

export interface BaixaDoTitulo {
  readonly id: number;
  readonly data: string;
  readonly valor: number;
  readonly situacao: 'efetivada' | 'estornada';
  readonly motivoEstorno: string | null;
  readonly usuario: string;
  /** A baixa manual com movimento na conta, ainda efetivada: a que esta tela pode estornar. */
  readonly estornavel: boolean;
}

const lida = (r: Linha): BaixaDoTitulo => ({
  id: n(r['id']),
  data: dataIso(r['data']),
  valor: n(r['valor']),
  situacao: String(r['situacao']).startsWith('estorn') ? 'estornada' : 'efetivada',
  motivoEstorno: r['motivo_estorno'] == null ? null : String(r['motivo_estorno']),
  usuario: String(r['usuario'] ?? ''),
  estornavel: Boolean(n(r['estornavel'])),
});

/** Os pagamentos da parcela a pagar (o id da tela é o da parcela), do mais recente ao mais antigo. */
export const pagamentosDaParcela = async (l: Leitor, est: number, parcela: number) =>
  (
    await l.consultar<Linha>(
      `SELECT b.id, b.data_pagamento AS data, b.valor_pago AS valor, b.situacao, b.motivo_estorno, u.login AS usuario,
              (b.situacao = 'efetivada' AND b.movimento_bancario_id IS NOT NULL
                AND b.forma_pagamento NOT IN ('compensacao','encontro_contas')) AS estornavel
         FROM baixa_titulo b LEFT JOIN usuario u ON u.id = b.criado_por
        WHERE b.parcela_pagar_id = ? AND b.estabelecimento_id = ? AND b.excluido_em IS NULL ORDER BY b.id DESC LIMIT 100`,
      [parcela, est],
    )
  ).map(lida);

export const recebimentosDoTitulo = async (l: Leitor, est: number, titulo: number) =>
  (
    await l.consultar<Linha>(
      `SELECT r.id, r.data_recebimento AS data, r.valor_recebido AS valor, r.situacao, r.motivo_estorno,
              u.login AS usuario, (r.situacao = 'efetivado' AND r.meio_baixa = 'manual'
                AND r.movimento_bancario_id IS NOT NULL) AS estornavel
         FROM recebimento r JOIN parcela_receber p ON p.id = r.parcela_receber_id
         LEFT JOIN usuario u ON u.id = r.criado_por
        WHERE p.titulo_receber_id = ? AND r.estabelecimento_id = ? AND r.excluido_em IS NULL
        ORDER BY r.id DESC LIMIT 100`,
      [titulo, est],
    )
  ).map(lida);
