// Cadastro dos eventos de repasse (porta própria; sem banco do cliente, 503):
//   GET  /api/repasse/eventos       repasse.regra.ler
//   POST /api/repasse/eventos       repasse.regra.propor   { codigo, nome, natureza }
//   POST /api/repasse/eventos/:id   repasse.regra.propor   { versao, nome, ativo }
import {
  Body,
  Controller,
  Get,
  HttpCode,
  Inject,
  Optional,
  Param,
  ParseIntPipe,
  Post,
  Req,
} from '@nestjs/common';
import { AuditadoNoHandler, Permissao } from '../../autorizacao/decoradores.js';
import type { RequisicaoAutorizada } from '../../autorizacao/guarda.js';
import { ErroProblema } from '../../problema.filter.js';
import { problemaDoCadastro, sessaoDe } from '../cadastro/comum.js';
import { PORTA_EVENTO_REPASSE, type PortaEventoRepassePropria } from './evento-repasse-propria.js';

const AUDITORIA = 'executor: trilha na mesma transação do evento de repasse';

@Controller('repasse/eventos')
export class EventoRepasseController {
  constructor(
    @Optional() @Inject(PORTA_EVENTO_REPASSE) private readonly porta: PortaEventoRepassePropria | null = null,
  ) {}

  private async com<T>(
    req: RequisicaoAutorizada,
    fn: (p: PortaEventoRepassePropria, c: ReturnType<typeof sessaoDe>['porta']) => Promise<T>,
  ) {
    if (!this.porta) throw new ErroProblema('indisponivel', 503, 'Recurso sem banco próprio neste ambiente');
    return fn(this.porta, sessaoDe(req).porta).catch((e: unknown) => {
      throw problemaDoCadastro(e);
    });
  }

  @Get()
  @Permissao('repasse.regra.ler')
  listar(@Req() req: RequisicaoAutorizada) {
    return this.com(req, (p, c) => p.listar(c));
  }

  @Post()
  @AuditadoNoHandler(AUDITORIA)
  @HttpCode(201)
  @Permissao('repasse.regra.propor')
  incluir(@Req() req: RequisicaoAutorizada, @Body() corpo: unknown) {
    return this.com(req, (p, c) => p.incluir(c, corpo));
  }

  @Post(':id')
  @AuditadoNoHandler(AUDITORIA)
  @HttpCode(200)
  @Permissao('repasse.regra.propor')
  alterar(@Req() req: RequisicaoAutorizada, @Param('id', ParseIntPipe) id: number, @Body() corpo: unknown) {
    return this.com(req, (p, c) => p.alterar(c, id, corpo));
  }
}
