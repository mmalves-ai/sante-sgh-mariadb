// Caráter do atendimento da conta (decisão 72), para o faturista informar o que a migração deixou vazio:
//   GET  /api/faturamento/contas/:id/carater-atendimento
//   POST /api/faturamento/contas/:id/carater-atendimento { codigo }
// A gravação é a do executor (trilha com o código na mesma transação); só preenche o caráter NULL, nunca o troca.
import { Body, Controller, Get, HttpCode, Inject, Param, Post, Req } from '@nestjs/common';
import {
  type CaraterAtendimentoConta,
  esquemaInformarCaraterAtendimento,
  type RespostaInformarCarater,
} from '@sgh/contratos';
import { AuditadoNoHandler, Permissao } from '../../autorizacao/decoradores.js';
import type { RequisicaoAutorizada } from '../../autorizacao/guarda.js';
import { ErroProblema } from '../../problema.filter.js';
import { idDaRota, problemaDoCadastro, sessaoDe } from '../cadastro/comum.js';
import {
  CARATER_ATENDIMENTO,
  ErroCaraterMemoria,
  MENSAGENS_CARATER,
  type PortaCaraterAtendimento,
} from './carater-atendimento.js';

const indisponivel = () =>
  new ErroProblema(
    'indisponivel',
    503,
    'Indisponível',
    'O caráter do atendimento só existe sobre o banco do cliente.',
  );
const naoEncontrada = () => new ErroProblema('nao-encontrado', 404, 'Registro não encontrado');

@Controller('faturamento/contas')
export class CaraterAtendimentoController {
  constructor(@Inject(CARATER_ATENDIMENTO) private readonly p: PortaCaraterAtendimento | null) {}

  @Get(':id/carater-atendimento')
  @Permissao('faturamento.conta.ler')
  async ler(@Param('id') id: string, @Req() req: RequisicaoAutorizada): Promise<CaraterAtendimentoConta> {
    if (!this.p) throw indisponivel();
    const n = idDaRota(id);
    const est = sessaoDe(req).porta.estabelecimento;
    if (est === null) throw naoEncontrada();
    const r = await this.p.ler(n, est);
    if (!r) throw naoEncontrada();
    return r;
  }

  @Post(':id/carater-atendimento')
  @HttpCode(200)
  @Permissao('faturamento.item.lancar')
  @AuditadoNoHandler('executor: trilha na mesma transação')
  async informar(
    @Param('id') id: string,
    @Body() corpo: unknown,
    @Req() req: RequisicaoAutorizada,
  ): Promise<RespostaInformarCarater> {
    if (!this.p) throw indisponivel();
    const n = idDaRota(id);
    const b = esquemaInformarCaraterAtendimento.safeParse(corpo);
    if (!b.success)
      throw new ErroProblema(
        'entrada-invalida',
        400,
        'Dados inválidos',
        MENSAGENS_CARATER['carater-invalido'],
        {
          campos: ['codigo'],
        },
      );
    const s = sessaoDe(req);
    try {
      return await this.p.informar(n, b.data.codigo, {
        usuario: s.porta.usuario,
        estabelecimento: s.porta.estabelecimento,
        correlacao: s.porta.correlacao,
      });
    } catch (e) {
      if (e instanceof ErroCaraterMemoria)
        throw e.status === 404
          ? naoEncontrada()
          : new ErroProblema('recusa-de-negocio', 409, 'Recusado', MENSAGENS_CARATER[e.codigo]);
      throw problemaDoCadastro(e);
    }
  }
}
