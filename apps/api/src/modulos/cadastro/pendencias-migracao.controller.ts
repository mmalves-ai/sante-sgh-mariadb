// Pendências de cadastro da migração (Cadastros > Pacientes > Pendências da migração), decisão 77:
//   GET  /api/cadastros/pendencias-migracao?regra=cns_invalido&pagina=1&tamanho=50
//   POST /api/cadastros/pendencias-migracao/:id/nao-se-aplica { motivo }
// As pendências que a carga publicou no banco do cliente (pendencia_cadastro_migracao) e que o hospital corrige na
// ficha do paciente (CNS e CPF inválidos) ou marca como "não se aplica", com motivo. A leitura é da porta do
// @sgh/persistencia, paginada no servidor; a marcação passa pelo executor (trilha na mesma transação). A trilha leva
// só a regra, o id e a situação, nunca o motivo nem dado do paciente (LGPD). Senha não é pedida (não é crítica).
import { randomUUID } from 'node:crypto';
import { Body, Controller, Get, HttpCode, Inject, Param, Post, Query, Req } from '@nestjs/common';
import {
  esquemaConsultaPendenciasCadastro,
  esquemaNaoSeAplicaPendencia,
  type PaginaPendenciasCadastro,
  type RespostaNaoSeAplicaPendencia,
} from '@sgh/contratos';
import { errosNaoSeAplica } from '@sgh/dominio-cadastro';
import { definirOperacao, ErroOperacao, type Executor, type Leitor, recusa } from '@sgh/nucleo';
import {
  type ContextoTratarPendencia,
  ErroPendenciaMemoria,
  lerPendenciaParaTratar,
  listarPendenciasCadastro,
  type PortaPendenciasCadastro,
  TABELA_PENDENCIA_CADASTRO,
} from '@sgh/persistencia';
import { z } from 'zod';
import { AuditadoNoHandler, Auditar, Permissao } from '../../autorizacao/decoradores.js';
import type { RequisicaoAutorizada } from '../../autorizacao/guarda.js';
import { ErroProblema } from '../../problema.filter.js';
import { idDaRota, problemaDoCadastro, sessaoDe } from './comum.js';

export const PENDENCIAS_MIGRACAO = Symbol('PENDENCIAS_MIGRACAO');

/** O que a porta própria usa do NucleoProprio (os testes trocam). */
export interface NucleoPendencias {
  lerSomente<T>(
    contexto: { readonly cliente: string; readonly correlacao: string },
    fn: (l: Leitor) => Promise<T>,
  ): Promise<T>;
  criarExecutor(): Executor;
}

const MENSAGENS: Record<string, string> = {
  'pendencia-nao-aberta': 'A pendência já foi tratada.',
  'motivo-obrigatorio': 'Escreva o motivo (ao menos 3 letras).',
  'motivo-longo': 'O motivo tem no máximo 500 letras.',
};

/** Operação "não se aplica": regra do domínio sobre a pendência travada; trilha sem o motivo nem dado de pessoa. */
export const opNaoSeAplica = definirOperacao({
  nome: 'cadastro.pendencia-migracao.nao-se-aplica',
  tabelas: [TABELA_PENDENCIA_CADASTRO],
  entrada: z.object({ id: z.number().int().positive(), motivo: z.string().max(500) }).strict(),
  acao: 'alteracao',
  async gravar(tx, e, ctx) {
    const p = await lerPendenciaParaTratar(tx, e.id);
    if (!p)
      throw new ErroOperacao(404, 'pendencia-inexistente', 'Não encontrado', 'Pendência não encontrada.');
    const erros = errosNaoSeAplica(p.situacao, e.motivo);
    if (erros.length)
      throw recusa(erros[0]!, erros.map((x) => MENSAGENS[x] ?? x).join(' '), { campos: ['motivo'] });
    await tx.alterar(TABELA_PENDENCIA_CADASTRO, e.id, p.versao, {
      situacao: 'nao_se_aplica',
      motivo: e.motivo.trim(),
      resolvido_em: new Date(),
      resolvido_por: ctx.usuario,
    });
    return { id: e.id };
  },
  alvo: (e) => ({ tabela: TABELA_PENDENCIA_CADASTRO, id: e.id }),
  trilha: () => ({ dados: { situacao: 'nao_se_aplica' } }),
});

/** Porta sobre o banco do cliente: leitura somente leitura e a marcação pelo executor. */
export class PendenciasMigracaoPropria implements PortaPendenciasCadastro {
  private executor: Executor | null = null;

  constructor(
    private readonly nucleo: NucleoPendencias,
    private readonly cliente: string,
  ) {}

  listar(c: Parameters<PortaPendenciasCadastro['listar']>[0]): Promise<PaginaPendenciasCadastro> {
    return this.nucleo.lerSomente({ cliente: this.cliente, correlacao: 'pendencias-migracao' }, (l) =>
      listarPendenciasCadastro(l, c),
    );
  }

  async naoSeAplica(id: number, motivo: string, c: ContextoTratarPendencia): Promise<void> {
    this.executor ??= this.nucleo.criarExecutor();
    await this.executor.executar(
      opNaoSeAplica,
      this.cliente,
      { id, motivo },
      {
        cliente: this.cliente,
        estabelecimento: c.estabelecimento,
        usuario: c.usuario,
        correlacao: c.correlacao.slice(0, 64) || 'pendencias-migracao',
        chaveIdempotencia: `direta:${randomUUID()}`,
      },
    );
  }
}

const indisponivel = () =>
  new ErroProblema(
    'indisponivel',
    503,
    'Indisponível',
    'As pendências da migração só existem sobre o banco do cliente.',
  );

@Controller('cadastros')
export class PendenciasMigracaoController {
  constructor(@Inject(PENDENCIAS_MIGRACAO) private readonly p: PortaPendenciasCadastro | null) {}

  @Get('pendencias-migracao')
  @Permissao('cadastro.pendenciaMigracao.ler')
  @Auditar('cadastro.pendenciaMigracao.listada')
  async listar(
    @Query() q: Record<string, string>,
    @Req() req: RequisicaoAutorizada,
  ): Promise<PaginaPendenciasCadastro> {
    if (!this.p) throw indisponivel();
    const c = esquemaConsultaPendenciasCadastro.safeParse(q);
    if (!c.success)
      throw new ErroProblema('entrada-invalida', 400, 'Dados inválidos', 'Confira a regra e a página.');
    try {
      const r = await this.p.listar(c.data);
      req.sghAlvo = {
        tabelaAlvo: 'paciente',
        chaveNaturalAlvo: `pendencias:${r.regra};p:${r.pagina};n:${r.itens.length}`,
      };
      return r;
    } catch (e) {
      throw problemaDoCadastro(e);
    }
  }

  @Post('pendencias-migracao/:id/nao-se-aplica')
  @HttpCode(200)
  @Permissao('cadastro.pendenciaMigracao.tratar')
  @AuditadoNoHandler('executor: trilha na mesma transação')
  async naoSeAplica(
    @Param('id') id: string,
    @Body() corpo: unknown,
    @Req() req: RequisicaoAutorizada,
  ): Promise<RespostaNaoSeAplicaPendencia> {
    if (!this.p) throw indisponivel();
    const n = idDaRota(id);
    const b = esquemaNaoSeAplicaPendencia.safeParse(corpo);
    if (!b.success)
      throw new ErroProblema('entrada-invalida', 400, 'Dados inválidos', MENSAGENS['motivo-obrigatorio'], {
        campos: ['motivo'],
      });
    const s = sessaoDe(req);
    try {
      await this.p.naoSeAplica(n, b.data.motivo, {
        usuario: s.porta.usuario,
        estabelecimento: s.porta.estabelecimento,
        correlacao: s.porta.correlacao,
      });
    } catch (e) {
      if (e instanceof ErroPendenciaMemoria)
        throw e.status === 404
          ? new ErroProblema('nao-encontrado', 404, 'Registro não encontrado')
          : new ErroProblema('recusa-de-negocio', 409, 'Recusado', MENSAGENS[e.codigo] ?? e.codigo);
      throw problemaDoCadastro(e);
    }
    return { id: n, situacao: 'nao_se_aplica' };
  }
}
