// Cadastro das salas cirúrgicas:
//   GET  /api/cirurgia/cadastro-salas    todas as salas (também as inativas), as unidades e os centros de custo
//   POST /api/cirurgia/cadastro-salas    inclui ou altera uma sala (situação ativa, interditada ou inativa)
import { Body, Controller, Get, HttpCode, Inject, Optional, Post, Req } from '@nestjs/common';
import { AuditadoNoHandler, Permissao } from '../../autorizacao/decoradores.js';
import type { RequisicaoAutorizada } from '../../autorizacao/guarda.js';
import { ErroProblema } from '../../problema.filter.js';
import { contextoOperacao, problemaDoCadastro, sessaoDe } from '../cadastro/comum.js';
import { PORTA_SALA_CIRURGICA, type PortaSalaCirurgicaPropria } from './sala-cirurgica-propria.js';

@Controller('cirurgia/cadastro-salas')
export class SalaCirurgicaController {
  constructor(
    @Optional()
    @Inject(PORTA_SALA_CIRURGICA)
    private readonly porta: PortaSalaCirurgicaPropria | null = null,
  ) {}

  private exigirPorta(): PortaSalaCirurgicaPropria {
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
  @AuditadoNoHandler('cirurgia.sala.gravar pelo executor (trilha na mesma transação)')
  gravar(@Body() corpo: unknown, @Req() req: RequisicaoAutorizada) {
    const s = sessaoDe(req);
    return this.exigirPorta()
      .gravar(s.porta, corpo ?? {}, contextoOperacao(s, 'cirurgia.gravarSala'))
      .catch((e: unknown) => {
        throw problemaDoCadastro(e);
      });
  }
}
