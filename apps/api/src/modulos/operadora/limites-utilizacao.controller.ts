// Rotas do limite de utilização por período (P10-08, 08-SGO L98, C2-116): o cadastro do limite do produto, do
// contrato ou do prestador; o saldo do beneficiário; a avaliação de um evento e o registro do consumo (a autorização e
// a conta médica recebida chamam o consumo com o escopo do evento). Permissões em permissoes/operadora.ts:
//   GET  operadora/limites-utilizacao/:op/opcoes                      operadora.beneficiario.ler
//   GET  operadora/limites-utilizacao/:op?produto=&contrato=          operadora.beneficiario.ler
//   POST operadora/limites-utilizacao/:op                             operadora.beneficiario.editar   inclui o limite
//   POST operadora/limites-utilizacao/limite/:id/encerrar             operadora.beneficiario.editar   fim da vigência
//   GET  operadora/limites-utilizacao-saldo/:beneficiario?data=       operadora.beneficiario.ler
//   POST operadora/limites-utilizacao-avaliacao                       operadora.autorizacao.ler       sem gravar
//   POST operadora/limites-utilizacao-consumo                         operadora.autorizacao.registrar grava o consumo
// Cada gravação vai pela porta própria (Executor do núcleo), com a trilha_auditoria na mesma transação.
import { hojeNoFuso } from '../exames/relogio.js';
import { Body, Controller, Get, HttpCode, Inject, Param, Post, Query, Req } from '@nestjs/common';
import { ABRANGENCIAS_LIMITE, ACOES_EXCEDENTE, UNIDADES_PERIODO_LIMITE } from '@sgh/dominio-operadora';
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
import { corpo } from '../exames/public-api.js';
import {
  type Gravado,
  PORTA_LIMITES_UTILIZACAO,
  type PortaLimitesUtilizacaoPropria,
} from './limites-utilizacao-propria.js';

const LER = 'operadora.beneficiario.ler';
const EDITAR = 'operadora.beneficiario.editar';
const AVALIAR = 'operadora.autorizacao.ler';
const CONSUMIR = 'operadora.autorizacao.registrar';
const AUD = 'operadora.limite-utilizacao.gravado com a trilha_auditoria na mesma transação (porta própria)';

const data = z.string().regex(/^\d{4}-\d{2}-\d{2}$/);
const id = z.number().int().positive();
const idNulo = id.nullable().default(null);
const positivo = z.number().positive().max(1_000_000_000).nullable().default(null);
const naoNegativo = z.number().nonnegative().max(1_000_000_000);

export const esquemaLimite = z
  .object({
    abrangencia: z.enum(ABRANGENCIAS_LIMITE as unknown as [string, ...string[]]),
    procedimento: idNulo,
    grupo: idNulo,
    especialidade: idNulo,
    grupoCarencia: idNulo,
    produto: idNulo,
    contrato: idNulo,
    prestador: idNulo,
    tipo: z.enum(['quantidade', 'valor']),
    quantidadeMaxima: positivo,
    valorMaximo: positivo,
    periodoQuantidade: z.number().int().min(1).max(999),
    periodoUnidade: z.enum(UNIDADES_PERIODO_LIMITE as unknown as [string, ...string[]]),
    consideraMesAtendimento: z.boolean().default(false),
    reiniciaAniversarioContrato: z.boolean().default(false),
    consideraPrestador: z.boolean().default(false),
    nivelAcumulo: z.number().int().positive().nullable().default(null),
    acaoExcedente: z.enum(ACOES_EXCEDENTE as unknown as [string, ...string[]]),
    inicio: data,
    fim: data.nullable().default(null),
  })
  .strict();
const esquemaEncerrar = z.object({ versao: z.number().int().positive(), fim: data }).strict();
const camposEvento = {
  beneficiario: id,
  data,
  procedimento: idNulo,
  grupo: idNulo,
  especialidade: idNulo,
  grupoCarencia: idNulo,
  prestador: idNulo,
  quantidade: naoNegativo,
  valor: naoNegativo,
};
export const esquemaEvento = z.object(camposEvento).strict();
export const esquemaConsumo = z
  .object({
    ...camposEvento,
    descricao: z.string().min(1).max(150),
    guiaContaRecebida: idNulo,
    pedidoAutorizacao: idNulo,
  })
  .strict();
const idDaConsulta = (v: unknown) => (typeof v === 'string' && /^\d+$/.test(v) ? Number(v) : null);

@Controller()
export class LimitesUtilizacaoController {
  constructor(@Inject(PORTA_LIMITES_UTILIZACAO) private readonly porta: PortaLimitesUtilizacaoPropria) {}

  private trilha(s: SessaoCadastro, evento: string, tabela: string) {
    return (r: Gravado) =>
      linhaTrilha(s, evento, 'operadora.limite-utilizacao', evento, { tabela, id: String(r.id) });
  }
  private async ok<T>(p: () => Promise<T>): Promise<T> {
    try {
      return await p();
    } catch (e) {
      throw problemaDoCadastro(e);
    }
  }

  @Get('operadora/limites-utilizacao/:op/opcoes')
  @Permissao(LER)
  opcoes(@Param('op') op: string, @Req() req: RequisicaoAutorizada) {
    return this.ok(() => this.porta.opcoes(sessaoDe(req).porta, idDaRota(op)));
  }

  @Get('operadora/limites-utilizacao/:op')
  @Permissao(LER)
  limites(
    @Param('op') op: string,
    @Query('produto') produto: unknown,
    @Query('contrato') contrato: unknown,
    @Req() req: RequisicaoAutorizada,
  ) {
    return this.ok(() =>
      this.porta.limites(sessaoDe(req).porta, idDaRota(op), {
        produto: idDaConsulta(produto),
        contrato: idDaConsulta(contrato),
      }),
    );
  }

  @Post('operadora/limites-utilizacao/:op')
  @HttpCode(201)
  @Permissao(EDITAR)
  @AuditadoNoHandler(AUD)
  incluir(@Param('op') op: string, @Body() b: unknown, @Req() req: RequisicaoAutorizada) {
    const s = sessaoDe(req);
    const x = corpo(esquemaLimite, b);
    return this.ok(() =>
      this.porta.incluir(
        s.porta,
        idDaRota(op),
        { ...x, plano: x.produto } as Parameters<PortaLimitesUtilizacaoPropria['incluir']>[2],
        this.trilha(s, 'operadora.limite-utilizacao.incluido', 'limite_utilizacao_periodo'),
      ),
    );
  }

  @Post('operadora/limites-utilizacao/limite/:id/encerrar')
  @HttpCode(200)
  @Permissao(EDITAR)
  @AuditadoNoHandler(AUD)
  encerrar(@Param('id') idLimite: string, @Body() b: unknown, @Req() req: RequisicaoAutorizada) {
    const s = sessaoDe(req);
    return this.ok(() =>
      this.porta.encerrar(
        s.porta,
        idDaRota(idLimite),
        corpo(esquemaEncerrar, b),
        this.trilha(s, 'operadora.limite-utilizacao.encerrado', 'limite_utilizacao_periodo'),
      ),
    );
  }

  @Get('operadora/limites-utilizacao-saldo/:beneficiario')
  @Permissao(LER)
  saldo(
    @Param('beneficiario') benef: string,
    @Query('data') dataSaldo: unknown,
    @Req() req: RequisicaoAutorizada,
  ) {
    const d = typeof dataSaldo === 'string' && dataSaldo ? dataSaldo : hojeNoFuso();
    return this.ok(() => this.porta.saldo(sessaoDe(req).porta, idDaRota(benef), d));
  }

  @Post('operadora/limites-utilizacao-avaliacao')
  @HttpCode(200)
  @Permissao(AVALIAR)
  @AuditadoNoHandler('avaliação do evento contra o limite: só leitura, nada é gravado')
  avaliar(@Body() b: unknown, @Req() req: RequisicaoAutorizada) {
    return this.ok(() => this.porta.avaliar(sessaoDe(req).porta, corpo(esquemaEvento, b)));
  }

  @Post('operadora/limites-utilizacao-consumo')
  @HttpCode(201)
  @Permissao(CONSUMIR)
  @AuditadoNoHandler(AUD)
  consumir(@Body() b: unknown, @Req() req: RequisicaoAutorizada) {
    const s = sessaoDe(req);
    return this.ok(() =>
      this.porta.consumir(
        s.porta,
        corpo(esquemaConsumo, b),
        this.trilha(s, 'operadora.limite-utilizacao.consumido', 'beneficiario_plano'),
      ),
    );
  }
}
