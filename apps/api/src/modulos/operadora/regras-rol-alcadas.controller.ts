// Rotas do cadastro das regras de cobertura do rol, das alçadas do autorizador e da ligação ao auditor (08-SGO L103,
// P10). Permissões em packages/contratos/src/permissoes/operadora.ts:
//   GET  operadora/regras-rol/procedimentos?termo=              operadora.regraRol.ler
//   GET  operadora/regras-rol/:op                               operadora.regraRol.ler
//   POST operadora/regras-rol/:op                               operadora.regraRol.editar      inclui a regra
//   POST operadora/regras-rol/regra/:id/encerrar                operadora.regraRol.editar      fim da vigência
//   GET  operadora/alcadas/usuarios?termo=                      operadora.auditor.designar
//   GET  operadora/alcadas/:op                                  operadora.auditor.designar     alçadas e auditores
//   POST operadora/alcadas/:op                                  operadora.auditor.designar     inclui a alçada
//   POST operadora/alcadas/alcada/:id/encerrar                  operadora.auditor.designar     fim da vigência
//   POST operadora/alcadas/auditor/:id/ligacao                  operadora.auditor.designar     liga a alçada ao auditor
// Cada gravação vai pela porta própria (Executor do núcleo), com a trilha_auditoria na mesma transação.
import { Body, Controller, Get, HttpCode, Inject, Param, Post, Query, Req } from '@nestjs/common';
import { SEXOS_REGRA_ROL, TIPOS_AUTORIZADOR } from '@sgh/dominio-operadora';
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
  type GravadoRol,
  PORTA_REGRAS_ROL_ALCADAS,
  type PortaRegrasRolAlcadasPropria,
} from './regras-rol-alcadas-propria.js';

const LER = 'operadora.regraRol.ler';
const EDITAR = 'operadora.regraRol.editar';
const ALCADA = 'operadora.auditor.designar';
const AUD =
  'operadora.regra-rol e operadora.alcada gravados com a trilha_auditoria na mesma transação (porta própria)';

const data = z.string().regex(/^\d{4}-\d{2}-\d{2}$/);
const id = z.number().int().positive();
const inteiroNulo = z.number().int().nonnegative().max(65535).nullable().default(null);
const esquemaRegra = z
  .object({
    procedimento: id,
    exigeAutorizacao: z.boolean().default(false),
    exigeAuditoria: z.boolean().default(false),
    exigePericia: z.boolean().default(false),
    exigeJunta: z.boolean().default(false),
    nivelAutorizacao: inteiroNulo,
    sexoPermitido: z.enum(SEXOS_REGRA_ROL).nullable().default(null),
    idadeMinima: inteiroNulo,
    idadeMaxima: inteiroNulo,
    quantidadeMaximaSolicitacao: inteiroNulo,
    quantidadeMaximaDia: inteiroNulo,
    quantidadeMaximaMes: inteiroNulo,
    quantidadeMaximaAno: inteiroNulo,
    intervaloMinimoDias: inteiroNulo,
    inicio: data,
    fim: data.nullable().default(null),
  })
  .strict();
const esquemaAlcada = z
  .object({
    usuario: id,
    nivel: z.number().int(),
    tipoAutorizador: z.enum(TIPOS_AUTORIZADOR),
    superior: id.nullable().default(null),
    valorLimite: z.number().nonnegative().max(1_000_000_000).nullable().default(null),
    autorizaGuia: z.boolean().default(false),
    autorizaProcedimento: z.boolean().default(false),
    autorizaProrrogacao: z.boolean().default(false),
    negaItem: z.boolean().default(false),
    inicio: data,
    fim: data.nullable().default(null),
  })
  .strict();
const esquemaEncerrar = z.object({ versao: z.number().int().positive(), fim: data }).strict();
const esquemaLigacao = z
  .object({
    versao: z.number().int().positive(),
    alcada: id.nullable(),
    limite: z.number().nonnegative().max(1_000_000_000).nullable().default(null),
  })
  .strict();
const termoDe = (v: unknown) => (typeof v === 'string' ? v.slice(0, 60) : '');

@Controller()
export class RegrasRolAlcadasController {
  constructor(@Inject(PORTA_REGRAS_ROL_ALCADAS) private readonly porta: PortaRegrasRolAlcadasPropria) {}

  private trilha(s: SessaoCadastro, evento: string, tabela: string) {
    return (r: GravadoRol) =>
      linhaTrilha(s, evento, evento.split('.').slice(0, 2).join('.'), evento, { tabela, id: String(r.id) });
  }
  private async ok<T>(p: Promise<T>): Promise<T> {
    return p.catch((e: unknown) => {
      throw problemaDoCadastro(e);
    });
  }

  @Get('operadora/regras-rol/procedimentos')
  @Permissao(LER)
  procedimentos(@Query('termo') termo: unknown, @Req() req: RequisicaoAutorizada) {
    return this.ok(this.porta.procedimentos(sessaoDe(req).porta, termoDe(termo)));
  }

  @Get('operadora/regras-rol/:op')
  @Permissao(LER)
  regras(@Param('op') op: string, @Req() req: RequisicaoAutorizada) {
    return this.ok(this.porta.regras(sessaoDe(req).porta, idDaRota(op)));
  }

  @Post('operadora/regras-rol/:op')
  @HttpCode(201)
  @Permissao(EDITAR)
  @AuditadoNoHandler(AUD)
  incluirRegra(@Param('op') op: string, @Body() b: unknown, @Req() req: RequisicaoAutorizada) {
    const s = sessaoDe(req);
    return this.ok(
      this.porta.incluirRegra(
        s.porta,
        idDaRota(op),
        corpo(esquemaRegra, b),
        this.trilha(s, 'operadora.regra-rol.incluida', 'regra_cobertura_rol'),
      ),
    );
  }

  @Post('operadora/regras-rol/regra/:id/encerrar')
  @HttpCode(200)
  @Permissao(EDITAR)
  @AuditadoNoHandler(AUD)
  encerrarRegra(@Param('id') idRegra: string, @Body() b: unknown, @Req() req: RequisicaoAutorizada) {
    const s = sessaoDe(req);
    return this.ok(
      this.porta.encerrarRegra(
        s.porta,
        idDaRota(idRegra),
        corpo(esquemaEncerrar, b),
        this.trilha(s, 'operadora.regra-rol.encerrada', 'regra_cobertura_rol'),
      ),
    );
  }

  @Get('operadora/alcadas/usuarios')
  @Permissao(ALCADA)
  usuarios(@Query('termo') termo: unknown, @Req() req: RequisicaoAutorizada) {
    return this.ok(this.porta.usuarios(sessaoDe(req).porta, termoDe(termo)));
  }

  @Get('operadora/alcadas/:op')
  @Permissao(ALCADA)
  alcadas(@Param('op') op: string, @Req() req: RequisicaoAutorizada) {
    return this.ok(this.porta.alcadas(sessaoDe(req).porta, idDaRota(op)));
  }

  @Post('operadora/alcadas/:op')
  @HttpCode(201)
  @Permissao(ALCADA)
  @AuditadoNoHandler(AUD)
  incluirAlcada(@Param('op') op: string, @Body() b: unknown, @Req() req: RequisicaoAutorizada) {
    const s = sessaoDe(req);
    return this.ok(
      this.porta.incluirAlcada(
        s.porta,
        idDaRota(op),
        corpo(esquemaAlcada, b),
        this.trilha(s, 'operadora.alcada.incluida', 'alcada_autorizador_plano'),
      ),
    );
  }

  @Post('operadora/alcadas/alcada/:id/encerrar')
  @HttpCode(200)
  @Permissao(ALCADA)
  @AuditadoNoHandler(AUD)
  encerrarAlcada(@Param('id') idAlcada: string, @Body() b: unknown, @Req() req: RequisicaoAutorizada) {
    const s = sessaoDe(req);
    return this.ok(
      this.porta.encerrarAlcada(
        s.porta,
        idDaRota(idAlcada),
        corpo(esquemaEncerrar, b),
        this.trilha(s, 'operadora.alcada.encerrada', 'alcada_autorizador_plano'),
      ),
    );
  }

  @Post('operadora/alcadas/auditor/:id/ligacao')
  @HttpCode(200)
  @Permissao(ALCADA)
  @AuditadoNoHandler(AUD)
  ligarAlcada(@Param('id') idAuditor: string, @Body() b: unknown, @Req() req: RequisicaoAutorizada) {
    const s = sessaoDe(req);
    return this.ok(
      this.porta.ligarAlcada(
        s.porta,
        idDaRota(idAuditor),
        corpo(esquemaLigacao, b),
        this.trilha(s, 'operadora.alcada.ligada-ao-auditor', 'auditor_plano'),
      ),
    );
  }
}
