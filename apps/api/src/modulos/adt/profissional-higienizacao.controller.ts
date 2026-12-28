// Cadastro dos profissionais da limpeza (supervisão da higienização):
//   GET  /api/higienizacao/profissionais    os profissionais, os colaboradores e as empresas para escolher
//   POST /api/higienizacao/profissionais    inclui, altera, inativa ou reativa
import { Body, Controller, Get, HttpCode, Inject, Optional, Post, Req } from '@nestjs/common';
import { AuditadoNoHandler, Permissao } from '../../autorizacao/decoradores.js';
import type { RequisicaoAutorizada } from '../../autorizacao/guarda.js';
import { ErroProblema } from '../../problema.filter.js';
import { contextoOperacao, problemaDoCadastro, sessaoDe } from '../cadastro/comum.js';
import {
  PORTA_PROFISSIONAL_HIGIENIZACAO,
  type PortaProfissionalHigienizacao,
} from './profissional-higienizacao-propria.js';

@Controller('higienizacao/profissionais')
export class ProfissionalHigienizacaoController {
  constructor(
    @Optional()
    @Inject(PORTA_PROFISSIONAL_HIGIENIZACAO)
    private readonly porta: PortaProfissionalHigienizacao | null = null,
  ) {}

  private exigirPorta(): PortaProfissionalHigienizacao {
    if (!this.porta) throw new ErroProblema('indisponivel', 503, 'Recurso sem banco próprio neste ambiente');
    return this.porta;
  }

  @Get()
  @Permissao('hotelaria.limpeza.liberar')
  listar(@Req() req: RequisicaoAutorizada) {
    return this.exigirPorta().listar(sessaoDe(req).porta);
  }

  @Post()
  @HttpCode(200)
  @Permissao('hotelaria.limpeza.liberar')
  @AuditadoNoHandler('profissional da limpeza pelo executor (trilha na mesma transação)')
  gravar(@Body() corpo: unknown, @Req() req: RequisicaoAutorizada) {
    const s = sessaoDe(req);
    return this.exigirPorta()
      .gravar(s.porta, corpo ?? {}, contextoOperacao(s, 'hotelaria.gravarProfissional'))
      .catch((e: unknown) => {
        throw problemaDoCadastro(e);
      });
  }
}
