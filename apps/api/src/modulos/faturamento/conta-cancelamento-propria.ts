// Cancelamento de uma conta sozinha pelo faturista (F3.7, 06-FAT linha 38, C1-135), só com o banco próprio. Até aqui a
// conta só era cancelada junto da entrada do paciente (cancelarContasDaEntrada). A regra (situação, lote vivo, motivo e
// justificativa) é do domínio (conferirCancelamentoConta); o cancelamento passa pela alçada do faturamento: consome,
// na mesma transação, o pedido fat_cancelamento_conta aprovado por outro usuário para o valor da conta.
import { conferirCancelamentoConta } from '@sgh/dominio-faturamento';
import { definirOperacao, recusa, type Executor } from '@sgh/nucleo';
import { z } from 'zod';
import { consumirAprovacaoAlcada } from './alcada-pedido-propria.js';

type Linha = Record<string, unknown>;
const n = (v: unknown) => Number(v ?? 0);

const esquemaCancelarConta = z
  .object({
    conta: z.number().int().positive(),
    motivo: z.number().int().positive(),
    justificativa: z.string().trim().max(250).optional(),
  })
  .strict();

export const opCancelarConta = definirOperacao({
  nome: 'faturamento.cancelar-conta',
  tabelas: ['conta_hospitalar', 'pedido_alcada_faturamento'],
  entrada: esquemaCancelarConta,
  async gravar(tx, e, ctx) {
    const est = ctx.estabelecimento;
    if (est === null || est === undefined)
      throw recusa('sem-estabelecimento', 'Escolha o estabelecimento da sessão.');
    const [c] = await tx.consultarParaAtualizar<Linha>(
      `SELECT id, versao, situacao, valor_total FROM conta_hospitalar
        WHERE id = ? AND estabelecimento_id = ? AND excluido_em IS NULL`,
      [e.conta, est],
    );
    if (!c)
      throw recusa('conta-inexistente', 'A conta não existe neste estabelecimento.', { campos: ['conta'] });
    const lote = await tx.uma<Linha>(
      `SELECT COUNT(*) AS n FROM lote_tiss_conta ltc JOIN lote_tiss lt ON lt.id = ltc.lote_tiss_id
        WHERE ltc.conta_hospitalar_id = ? AND ltc.excluido_em IS NULL AND lt.excluido_em IS NULL
          AND lt.situacao <> 'cancelado'`,
      [e.conta],
    );
    const motivo = await tx.uma<Linha>(
      'SELECT id, ativo, exige_justificativa FROM motivo_cancelamento_conta WHERE id = ?',
      [e.motivo],
    );
    const r = conferirCancelamentoConta({
      situacao: String(c['situacao'] ?? ''),
      emLoteAtivo: n(lote?.['n']) > 0,
      motivoAtivo: motivo ? Boolean(Number(motivo['ativo'])) : null,
      exigeJustificativa: motivo ? Boolean(Number(motivo['exige_justificativa'])) : false,
      justificativa: e.justificativa ?? '',
    });
    if (r) throw recusa(r.codigo, r.mensagem, r.campos ? { campos: [...r.campos] } : {});
    const pedido = await consumirAprovacaoAlcada(
      tx,
      est,
      'fat_cancelamento_conta',
      e.conta,
      n(c['valor_total']),
    );
    await tx.alterar('conta_hospitalar', e.conta, n(c['versao']), {
      situacao: 'cancelada',
      cancelada_em: new Date(),
      motivo_cancelamento_conta_id: e.motivo,
    });
    return { conta: e.conta, pedidoAlcada: pedido };
  },
  alvo: (e) => ({ tabela: 'conta_hospitalar', id: e.conta }),
  trilha: (e) => ({ dados: { motivo: e.motivo, justificativa: e.justificativa ?? null } }),
});

export const cancelarConta = async (
  executor: Executor,
  ctx: Parameters<Executor['executar']>[3],
  entrada: unknown,
) =>
  (await executor.executar(opCancelarConta as Parameters<Executor['executar']>[0], ctx.cliente, entrada, ctx))
    .resultado as Record<string, unknown>;
