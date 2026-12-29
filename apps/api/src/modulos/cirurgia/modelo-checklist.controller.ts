// Modelo do checklist de cirurgia segura:
//   GET  /api/cirurgia/modelo-checklist    o modelo que vale (o de fábrica, sem nenhum gravado) e as versões
//   POST /api/cirurgia/modelo-checklist    grava uma versão nova e encerra a anterior
import { Body, Controller, Get, HttpCode, Inject, Optional, Post, Req } from '@nestjs/common';
import { AuditadoNoHandler, Permissao } from '../../autorizacao/decoradores.js';
import type { RequisicaoAutorizada } from '../../autorizacao/guarda.js';
import { ErroProblema } from '../../problema.filter.js';
import { contextoOperacao, problemaDoCadastro, sessaoDe } from '../cadastro/comum.js';
import { PORTA_MODELO_CHECKLIST, type PortaModeloChecklistPropria } from './modelo-checklist-propria.js';

@Controller('cirurgia/modelo-checklist')
export class ModeloChecklistController {
  constructor(
    @Optional()
    @Inject(PORTA_MODELO_CHECKLIST)
    private readonly porta: PortaModeloChecklistPropria | null = null,
  ) {}

  private exigirPorta(): PortaModeloChecklistPropria {
    if (!this.porta) throw new ErroProblema('indisponivel', 503, 'Recurso sem banco próprio neste ambiente');
    return this.porta;
  }

  @Get()
  @Permissao('cirurgia.sala.ler')
  cadastro(@Req() req: RequisicaoAutorizada) {
    return this.exigirPorta().cadastro(sessaoDe(req).porta);
  }

  @Post()
  @HttpCode(200)
  @Permissao('cirurgia.sala.editar')
  @AuditadoNoHandler('cirurgia.modelo-checklist.gravar pelo executor (trilha na mesma transação)')
  gravar(@Body() corpo: unknown, @Req() req: RequisicaoAutorizada) {
    const s = sessaoDe(req);
    return this.exigirPorta()
      .gravar(s.porta, corpo ?? {}, contextoOperacao(s, 'cirurgia.gravarModeloChecklist'))
      .catch((e: unknown) => {
        throw problemaDoCadastro(e);
      });
  }
}
