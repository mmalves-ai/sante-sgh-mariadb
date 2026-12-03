// C2-045 (07-FIN linha 90): o aviso do prestador Pix, sem sessão.
//   POST /api/financeiro/pix/webhook/pix   corpo do webhook da API Pix ({ pix: [...] })
// A URL cadastrada no prestador é .../api/financeiro/pix/webhook?segredo=... (a API Pix acrescenta /pix). A
// autenticação (TLS mútuo conferido na borda + segredo do cofre) e o contexto de gravação (estabelecimento e conta de
// integração da entrada `pix` da central) estão em pix-aviso.ts. A gravação é a mesma operação do retorno manual
// (financeiro.processarRetornoPix), pelo executor do @sgh/nucleo: trilha, outbox e idempotência na mesma transação,
// com a conta de integração como autora. A resposta leva só contagens.
import { Body, Controller, Headers, HttpCode, Inject, Optional, Post, Query } from '@nestjs/common';
import type { Executor, NucleoProprio } from '@sgh/nucleo';
import { randomUUID } from 'node:crypto';
import { AuditadoNoHandler, Publica } from '../../autorizacao/decoradores.js';
import { ErroProblema } from '../../problema.filter.js';
import { problemaDoCadastro } from '../cadastro/comum.js';
import { type ModoDaIntegracao, modoDaIntegracao } from '../integracao/externas/servico.js';
import { operacoesCobrancaPix } from './cobranca-pix-propria.js';
import { NUCLEO_PERIODO_FINANCEIRO } from './periodo.controller.js';
import {
  autorizarAvisoPix,
  CABECALHO_CERTIFICADO_BORDA,
  CABECALHO_SEGREDO,
  chaveIdempotenciaDoAviso,
} from './pix-aviso.js';
import { INTEGRACAO_PIX, ProvedorPixDaCentral } from './pix-provedor.js';

/** O cliente que este processo atende (configuracao.clientePadrao): sem sessão, é dele que o aviso trata. */
export const CLIENTE_AVISO_PIX = Symbol('CLIENTE_AVISO_PIX');

const TIPO_POR_STATUS = { 401: 'nao-autenticado', 404: 'nao-encontrado', 503: 'indisponivel' } as const;
const umValor = (v: string | string[] | undefined): string | null =>
  (Array.isArray(v) ? v[0] : v)?.slice(0, 512) ?? null;

@Controller('financeiro/pix/webhook')
export class PixAvisoController {
  private readonly executor: Executor | null;
  private readonly ambiente: string;
  private readonly operacoes: ReturnType<typeof operacoesCobrancaPix>;
  /** O helper único da central (decisão 53); o teste troca. */
  consultarCentral: (id: string) => Promise<ModoDaIntegracao> = modoDaIntegracao;

  constructor(
    @Optional() @Inject(NUCLEO_PERIODO_FINANCEIRO) nucleo: NucleoProprio | null = null,
    @Optional() @Inject(CLIENTE_AVISO_PIX) private readonly cliente: string | null = null,
  ) {
    // Falha fechada (C2-045-c): sem AMBIENTE declarado a rota pública recusa tudo (404), em vez de supor 'dev' e
    // aceitar o segredo simulado numa produção mal configurada.
    this.ambiente = (process.env['AMBIENTE'] ?? '').trim();
    this.executor = nucleo ? nucleo.criarExecutor() : null;
    this.operacoes = operacoesCobrancaPix(new ProvedorPixDaCentral(this.ambiente || 'dev'));
  }

  @Post('pix')
  @HttpCode(200)
  @Publica('aviso do prestador Pix: TLS mútuo conferido na borda e segredo do cofre (C2-045, falha fechada)')
  @AuditadoNoHandler(
    'financeiro.processarRetornoPix pelo executor, com a conta de integração (trilha na mesma transação)',
  )
  async aviso(
    @Body() corpo: unknown,
    @Query('segredo') segredoNaUrl: string | undefined,
    @Headers() cabecalhos: Record<string, string | string[] | undefined>,
  ): Promise<Record<string, number>> {
    if (!this.ambiente)
      throw new ErroProblema(
        'nao-encontrado',
        404,
        'Aviso Pix indisponível',
        'ambiente não declarado (AMBIENTE)',
      );
    let central: ModoDaIntegracao | null = null;
    const r = await autorizarAvisoPix(
      {
        ambiente: this.ambiente,
        segredoRecebido: umValor(cabecalhos[CABECALHO_SEGREDO]) ?? segredoNaUrl?.slice(0, 512) ?? null,
        certificadoBorda: umValor(cabecalhos[CABECALHO_CERTIFICADO_BORDA]),
        segredoSimulado:
          this.ambiente === 'producao' ? null : (process.env['PIX_AVISO_SEGREDO_SIMULADO'] ?? null),
      },
      async () => (central = await this.consultarCentral(INTEGRACAO_PIX)),
    );
    if (!r.ok) {
      if (r.registrar && central) await (central as ModoDaIntegracao).registrarFalha(r.motivo);
      throw new ErroProblema(TIPO_POR_STATUS[r.status], r.status, 'Aviso Pix recusado', r.motivo);
    }
    if (!this.executor || !this.cliente)
      throw new ErroProblema('indisponivel', 503, 'Banco do cliente indisponível');
    const feito = await this.executor
      .executar(
        this.operacoes['financeiro.processarRetornoPix'] as never,
        this.cliente,
        { notificacao: corpo },
        {
          cliente: this.cliente,
          estabelecimento: r.estabelecimento,
          usuario: r.usuario,
          correlacao: `pix-aviso-${randomUUID()}`.slice(0, 64),
          chaveIdempotencia: chaveIdempotenciaDoAviso(corpo),
        },
      )
      .catch((e: unknown) => {
        throw problemaDoCadastro(e);
      });
    const res = feito.resultado as Record<string, unknown>;
    const n = (k: string) => Number(res[k] ?? 0);
    return {
      recebidos: n('recebidos'),
      baixados: n('baixados'),
      paraDevolucao: n('paraDevolucao'),
      repetidos: n('repetidos'),
      naoLocalizados: n('naoLocalizados'),
    };
  }
}
