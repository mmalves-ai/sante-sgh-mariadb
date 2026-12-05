// P10-08a (08-SGO L98, C2-116): a coparticipação e a franquia lançadas ao beneficiário a partir da conta médica analisada.
//   GET  /api/operadora/contas/:id/coparticipacao   os lançamentos já feitos da conta     (operadora.cobranca.ler)
//   POST /api/operadora/contas/:id/coparticipacao   lança e consome o limite de utilização (operadora.cobranca.gerar)
// O lançamento é idempotente pela conta: a análise repetida não lança de novo (chave do evento única no banco). Depois do
// lançamento, cada guia consome o limite de utilização pela porta do limite (idempotente pela guia); o excedente com
// ação de bloqueio não desfaz o lançamento (o atendimento já foi prestado): volta como aviso para a auditoria.
import { Body, Controller, Get, HttpCode, Inject, Optional, Param, Post, Req } from '@nestjs/common';
import { CHAVE_OPERADORA_COBRANCA, EVENTOS_AUDITAVEIS } from '@sgh/contratos';
import { consumosDaConta } from '@sgh/dominio-operadora';
import { ErroOperacao } from '@sgh/nucleo';
import { z } from 'zod';
import { AuditadoNoHandler, Permissao } from '../../autorizacao/decoradores.js';
import type { RequisicaoAutorizada } from '../../autorizacao/guarda.js';
import {
  idDaRota,
  linhaTrilha,
  problemaDoCadastro,
  type SessaoCadastro,
  sessaoDe,
} from '../cadastro/comum.js';
import {
  CACHE_CONFIG,
  type CacheConfig,
  FONTE_CONFIGURACAO,
  type FonteConfiguracao,
} from '../config/public-api.js';
import { corpo } from '../exames/public-api.js';
import { ServicoSituacaoOperadora } from './aplicacao/situacao.js';
import { contextoGravacao } from './contexto-gravacao.js';
import {
  PORTA_COPARTICIPACAO_CONTA,
  type PortaCoparticipacaoContaPropria,
  type ResultadoLancamentoConta,
} from './coparticipacao-conta-propria.js';
import {
  PORTA_LIMITES_UTILIZACAO,
  type PortaLimitesUtilizacaoPropria,
} from './limites-utilizacao-propria.js';

const LER = 'operadora.cobranca.ler';
const GERAR = 'operadora.cobranca.gerar';
const RECURSO = 'operadora.cobranca';
const OPERACAO = 'operadora.lancarCoparticipacaoDaConta';

export const esquemaLancarDaConta = z
  .object({
    competencia: z.string().regex(/^\d{4}-(0[1-9]|1[0-2])$/),
    vencimento: z.string().regex(/^\d{4}-\d{2}-\d{2}$/),
  })
  .strict();

export interface ResultadoCoparticipacaoConta {
  ok: true;
  id: number;
  mensagem: string;
  lancados: ResultadoLancamentoConta['lancados'];
  jaLancados: number;
  semRegra: number;
  ignorados: ResultadoLancamentoConta['ignorados'];
  limites: {
    guia: number;
    situacao: 'consumido' | 'repetido' | 'excedido' | 'nao-apurado';
    motivo: string | null;
  }[];
  avisos: string[];
}

const brl = (v: number) => `R$ ${v.toFixed(2).replace('.', ',')}`;

/** A mensagem do lançamento da conta (o que entrou, o que já estava, o que não tinha regra). */
export function mensagemDoLancamento(
  r: Pick<ResultadoLancamentoConta, 'lancados' | 'jaLancados' | 'semRegra'>,
): string {
  const cobrados = r.lancados.filter((x) => x.cobrado > 0);
  const total = cobrados.reduce((s, x) => s + Math.round(x.cobrado * 100), 0) / 100;
  const partes = [
    cobrados.length
      ? `${cobrados.length} cobrança(s) lançada(s) ao beneficiário, total ${brl(total)}.`
      : 'Nenhuma cobrança nova ao beneficiário.',
  ];
  if (r.jaLancados) partes.push(`${r.jaLancados} evento(s) já lançado(s) antes.`);
  if (r.semRegra) partes.push(`${r.semRegra} evento(s) sem regra de coparticipação ou franquia.`);
  return partes.join(' ');
}

@Controller()
export class CoparticipacaoContaController {
  private readonly situacoes: ServicoSituacaoOperadora;

  constructor(
    @Inject(PORTA_COPARTICIPACAO_CONTA) private readonly porta: PortaCoparticipacaoContaPropria,
    @Optional()
    @Inject(PORTA_LIMITES_UTILIZACAO)
    private readonly limites: PortaLimitesUtilizacaoPropria | null = null,
    @Optional() @Inject(FONTE_CONFIGURACAO) fonte: FonteConfiguracao | null = null,
    @Optional() @Inject(CACHE_CONFIG) cache: CacheConfig | null = null,
  ) {
    this.situacoes = new ServicoSituacaoOperadora(fonte, cache);
  }

  private exigirFatia(s: SessaoCadastro): Promise<void> {
    return this.situacoes.exigir(
      { rede: s.rede, hospital: s.hospital, login: s.login, setor: s.req.sgh?.sessao.unidadeAtiva ?? null },
      CHAVE_OPERADORA_COBRANCA,
    );
  }

  @Get('operadora/contas/:id/coparticipacao')
  @Permissao(LER)
  async lancamentos(@Param('id') id: string, @Req() req: RequisicaoAutorizada) {
    const s = sessaoDe(req);
    await this.exigirFatia(s);
    try {
      return await this.porta.lancamentos(s.porta, idDaRota(id));
    } catch (e) {
      throw problemaDoCadastro(e);
    }
  }

  @Post('operadora/contas/:id/coparticipacao')
  @HttpCode(200)
  @Permissao(GERAR)
  @AuditadoNoHandler(
    'operadora.lancarCoparticipacaoDaConta (fatura_plano, fatura_plano_item e lancamento_coparticipacao) com a trilha_auditoria na mesma transação; o consumo do limite pela porta do limite',
  )
  async lancar(
    @Param('id') id: string,
    @Body() b: unknown,
    @Req() req: RequisicaoAutorizada,
  ): Promise<ResultadoCoparticipacaoConta> {
    const conta = idDaRota(id);
    const e = corpo(esquemaLancarDaConta, b);
    const s = sessaoDe(req);
    await this.exigirFatia(s);
    let r: ResultadoLancamentoConta;
    try {
      r = await this.porta.lancarDaConta(
        contextoGravacao(s, OPERACAO),
        { conta, competencia: e.competencia, vencimento: e.vencimento, por: s.login },
        (x) =>
          linhaTrilha(s, EVENTOS_AUDITAVEIS.operadoraCobrancaGerada.codigo, RECURSO, OPERACAO, {
            tabela: 'lote_conta_recebida',
            id: String(x.id),
            chave: `conta:${conta};competencia:${e.competencia};lancados:${x.lancados.length}`,
          }),
      );
    } catch (err) {
      throw problemaDoCadastro(err);
    }
    const limites: ResultadoCoparticipacaoConta['limites'] = [];
    const avisos: string[] = [];
    for (const c of consumosDaConta(r.guias, r.itens)) {
      if (!this.limites) {
        limites.push({ guia: c.guiaContaRecebida, situacao: 'nao-apurado', motivo: 'porta-indisponivel' });
        continue;
      }
      try {
        const x = await this.limites.consumir(s.porta, c, (g) =>
          linhaTrilha(
            s,
            EVENTOS_AUDITAVEIS.operadoraCobrancaGerada.codigo,
            RECURSO,
            'operadora.limite-utilizacao.consumir',
            {
              tabela: 'beneficiario_plano',
              id: String(g.id),
              chave: `guia:${c.guiaContaRecebida}`,
            },
          ),
        );
        const excedido = x.limites.some((l) => l.situacao === 'excedido');
        limites.push({
          guia: c.guiaContaRecebida,
          situacao: x.repetido ? 'repetido' : excedido ? 'excedido' : 'consumido',
          motivo: excedido ? (x.acao ?? null) : null,
        });
        if (excedido)
          avisos.push(
            `A guia ${c.descricao.replace(/^Conta médica, guia /, '')} passou do limite de utilização (${x.acao}).`,
          );
      } catch (err) {
        // A recusa de negócio (excedente com bloqueio, consumo divergente) não desfaz a cobrança já lançada: fica para a
        // auditoria. Outra falha (banco, rede) sobe como erro.
        if (!(err instanceof ErroOperacao) || err.problema.status !== 409) throw problemaDoCadastro(err);
        const codigo = String(err.problema['codigo'] ?? 'recusa');
        limites.push({ guia: c.guiaContaRecebida, situacao: 'excedido', motivo: codigo.slice(0, 80) });
        avisos.push(
          `O limite de utilização da guia ${c.guiaContaRecebida} não foi consumido: ${err.problema.detail}`,
        );
      }
    }
    for (const l of r.lancados)
      if (l.limitadoPor)
        avisos.push(
          `${l.tipo === 'franquia' ? 'Franquia' : 'Coparticipação'} da guia ${l.guia} limitada (${l.limitadoPor}): lançado ${brl(l.cobrado)}.`,
        );
    return {
      ok: true,
      id: conta,
      mensagem: mensagemDoLancamento(r),
      lancados: r.lancados,
      jaLancados: r.jaLancados,
      semRegra: r.semRegra,
      ignorados: r.ignorados,
      limites,
      avisos,
    };
  }
}
