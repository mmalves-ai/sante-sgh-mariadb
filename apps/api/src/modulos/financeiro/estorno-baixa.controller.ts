// Desfazer a baixa manual e cancelar o título da conta (07-FIN), com motivo, trilha e movimento contrário na conta.
//   GET  /api/financeiro/estornos/pagar/:parcela            pagamentos da parcela (o id da tela é o da parcela)
//   GET  /api/financeiro/estornos/receber/:titulo           recebimentos do título
//   POST /api/financeiro/estornos/pagar/:baixa              { motivo }
//   POST /api/financeiro/estornos/receber/:recebimento      { motivo }
//   POST /api/financeiro/estornos/titulo-receber/:id/cancelar  { motivo }
import { Body, Controller, Get, HttpCode, Inject, Optional, Param, Post, Req } from '@nestjs/common';
import type { ResultadoFinanceiro } from '@sgh/contratos';
import type { Executor, Leitor, NucleoProprio } from '@sgh/nucleo';
import { AuditadoNoHandler, Permissao } from '../../autorizacao/decoradores.js';
import type { RequisicaoAutorizada } from '../../autorizacao/guarda.js';
import { ErroProblema } from '../../problema.filter.js';
import { contextoOperacao, problemaDoCadastro, sessaoDe } from '../cadastro/comum.js';
import { corpo } from '../exames/public-api.js';
import {
  esquemaCancelarTituloReceber,
  esquemaEstornarPagamento,
  esquemaEstornarRecebimento,
  OPERACOES_ESTORNO_BAIXA,
  pagamentosDaParcela,
  recebimentosDoTitulo,
} from './estorno-baixa-propria.js';
import { NUCLEO_PERIODO_FINANCEIRO } from './periodo.controller.js';
import { resultadoFin } from './servico.js';

const reais = (v: unknown) =>
  `R$ ${Number(v ?? 0).toLocaleString('pt-BR', { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;

function idDaRota(v: string): number {
  const n = Number(v);
  if (!Number.isInteger(n) || n <= 0)
    throw new ErroProblema('entrada-invalida', 400, 'Identificador inválido');
  return n;
}
const com = (b: unknown, extra: Record<string, unknown>) => ({ ...((b ?? {}) as object), ...extra });

@Controller('financeiro/estornos')
export class EstornoBaixaController {
  private readonly executor: Executor | null;

  constructor(
    @Optional() @Inject(NUCLEO_PERIODO_FINANCEIRO) private readonly nucleo: NucleoProprio | null = null,
  ) {
    this.executor = nucleo ? nucleo.criarExecutor() : null;
  }

  private ler<T>(req: RequisicaoAutorizada, fn: (l: Leitor, est: number) => Promise<T>): Promise<T> {
    const s = sessaoDe(req);
    const est = s.porta.estabelecimento;
    if (!this.nucleo) throw new ErroProblema('indisponivel', 503, 'Banco do cliente indisponível');
    if (est === null) throw new ErroProblema('entrada-invalida', 409, 'Escolha o estabelecimento da sessão');
    return this.nucleo
      .lerSomente({ ...s.porta, correlacao: (s.porta.correlacao || 'financeiro').slice(0, 64) }, (l) =>
        fn(l, est),
      )
      .catch((e: unknown) => {
        throw problemaDoCadastro(e);
      });
  }

  private async gravar(
    req: RequisicaoAutorizada,
    op: keyof typeof OPERACOES_ESTORNO_BAIXA,
    entrada: unknown,
    mensagem: (r: Record<string, unknown>) => string,
  ): Promise<ResultadoFinanceiro> {
    if (!this.executor) throw new ErroProblema('indisponivel', 503, 'Banco do cliente indisponível');
    const s = sessaoDe(req);
    const r = await this.executor
      .executar(OPERACOES_ESTORNO_BAIXA[op] as never, s.porta.cliente, entrada, contextoOperacao(s, op))
      .catch((e: unknown) => {
        throw problemaDoCadastro(e);
      });
    const res = r.resultado as Record<string, unknown>;
    return resultadoFin(mensagem(res), r.repetida, res);
  }

  @Get('pagar/:parcela')
  @Permissao('financeiro.tituloPagar.ler')
  pagamentos(@Param('parcela') parcela: string, @Req() req: RequisicaoAutorizada) {
    const p = idDaRota(parcela);
    return this.ler(req, (l, est) => pagamentosDaParcela(l, est, p));
  }

  @Get('receber/:titulo')
  @Permissao('financeiro.tituloReceber.ler')
  recebimentos(@Param('titulo') titulo: string, @Req() req: RequisicaoAutorizada) {
    const t = idDaRota(titulo);
    return this.ler(req, (l, est) => recebimentosDoTitulo(l, est, t));
  }

  @Post('pagar/:baixa')
  @HttpCode(200)
  @Permissao('financeiro.tituloPagar.baixar')
  @AuditadoNoHandler('financeiro.estornarPagamento pelo executor (trilha na mesma transação)')
  estornarPagamento(@Param('baixa') baixa: string, @Body() b: unknown, @Req() req: RequisicaoAutorizada) {
    const e = corpo(esquemaEstornarPagamento, com(b, { baixa: idDaRota(baixa) }));
    return this.gravar(
      req,
      'financeiro.estornarPagamento',
      e,
      (r) => `Pagamento de ${reais(r['valor'])} estornado: o título volta a dever ${reais(r['saldo'])}.`,
    );
  }

  @Post('receber/:recebimento')
  @HttpCode(200)
  @Permissao('financeiro.tituloReceber.baixarManual')
  @AuditadoNoHandler('financeiro.estornarRecebimento pelo executor (trilha na mesma transação)')
  estornarRecebimento(
    @Param('recebimento') id: string,
    @Body() b: unknown,
    @Req() req: RequisicaoAutorizada,
  ) {
    const e = corpo(esquemaEstornarRecebimento, com(b, { recebimento: idDaRota(id) }));
    return this.gravar(
      req,
      'financeiro.estornarRecebimento',
      e,
      (r) =>
        `Recebimento de ${reais(r['valor'])} estornado: o título volta a ter ${reais(r['saldo'])} a receber.`,
    );
  }

  @Post('titulo-receber/:id/cancelar')
  @HttpCode(200)
  @Permissao('financeiro.tituloReceber.criar')
  @AuditadoNoHandler('financeiro.cancelarTituloReceber pelo executor (trilha na mesma transação)')
  cancelar(@Param('id') id: string, @Body() b: unknown, @Req() req: RequisicaoAutorizada) {
    const e = corpo(esquemaCancelarTituloReceber, com(b, { titulo: idDaRota(id) }));
    return this.gravar(
      req,
      'financeiro.cancelarTituloReceber',
      e,
      () => 'Título cancelado: a conta do paciente pode ser reaberta ou cobrada de novo.',
    );
  }
}
