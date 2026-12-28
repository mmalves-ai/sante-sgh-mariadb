// Perfis de acesso e profissional da conta, sob /api/administracao/acesso (acesso.perfil.gerir):
//   GET  perfis-acesso                              a lista, os módulos e o que quem abriu pode fazer
//   GET  perfis-acesso/acoes?modulo=                as ações do módulo, com as que quem abriu tem (só elas se incluem)
//   GET  perfis-acesso/:id                          as ações do perfil
//   POST perfis-acesso | perfis-acesso/:id | perfis-acesso/:id/situacao   criar, alterar, inativar e reativar
//   GET  usuarios/:login/profissional[/candidatos]  o profissional da conta e a busca para ligar
//   POST usuarios/:login/profissional[/encerrar]    ligar e encerrar
// Toda gravação exige a senha de novo e grava a trilha na mesma transação. As regras são as do domínio.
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
  Query,
  Req,
} from '@nestjs/common';
import { esquemaLogin, EVENTOS_AUDITAVEIS, PERMISSOES_ACESSO } from '@sgh/contratos';
import {
  type AcaoGestao,
  acoesForaDoAlcance,
  conferirGestao,
  MENSAGEM_PERFIL_ACESSO,
  mensagemRecusaGestao,
} from '@sgh/dominio-acesso';
import { z } from 'zod';
import { Auditar, AuditadoNoHandler, Permissao } from '../../autorizacao/decoradores.js';
import type { RequisicaoAutorizada } from '../../autorizacao/guarda.js';
import { RESOLVEDOR_SESSAO, type ResolvedorSessao } from '../../autorizacao/resolvedor-sessao.js';
import { ErroProblema } from '../../problema.filter.js';
import type { ServicoSessao } from '../../sessao/servico-sessao.js';
import { SERVICO_SESSAO } from '../acesso/acesso.controller.js';
import { analisar, contextoOperacao, ctxDe, problema, reautenticado, sessaoDe } from './comum.js';
import {
  autorDaPlataforma,
  esquemaAlterarPerfilAcesso,
  esquemaCriarPerfilAcesso,
  esquemaSituacaoPerfilAcesso,
} from './operacoes-perfil-acesso-propria.js';
import { PERFIS_ACESSO, type PortaPerfisAcesso } from './perfis-acesso.js';

const senha = z.string().max(200).optional();
const corpoCriar = esquemaCriarPerfilAcesso.extend({ senha });
const corpoAlterar = esquemaAlterarPerfilAcesso.omit({ id: true }).extend({ senha });
const corpoSituacao = esquemaSituacaoPerfilAcesso.omit({ id: true }).extend({ senha });
const corpoLigar = z
  .object({ profissional: z.number().int().positive(), pessoaConferida: z.boolean().optional(), senha })
  .strict();
const corpoEncerrar = z
  .object({ motivo: z.string().trim().min(3, 'Informe o motivo.').max(500), senha })
  .strict();
const moduloDe = (codigo: string): string => codigo.split('.')[0] ?? '';
const GERIR = PERMISSOES_ACESSO.perfilGerir;
const TRILHA = 'executor: trilha de auditoria na mesma transação da operação';

@Controller('administracao/acesso')
export class PerfisAcessoController {
  constructor(
    @Inject(SERVICO_SESSAO) private readonly servico: ServicoSessao | null,
    @Inject(RESOLVEDOR_SESSAO) private readonly resolvedor: ResolvedorSessao,
    @Optional() @Inject(PERFIS_ACESSO) private readonly porta: PortaPerfisAcesso | null = null,
  ) {}

  private banco(): PortaPerfisAcesso {
    if (!this.porta) throw new ErroProblema('indisponivel', 503, 'Perfis de acesso indisponíveis agora');
    return this.porta;
  }

  /** O Auditor só consulta e ninguém muda o próprio acesso. */
  private segregacao(req: RequisicaoAutorizada, acao: AcaoGestao, alvo: string | null): void {
    const s = sessaoDe(req);
    const r = conferirGestao({ login: s.login, perfis: s.perfis }, acao, alvo);
    if (r)
      throw new ErroProblema('recusa-de-negocio', 409, 'Operação recusada', mensagemRecusaGestao(r, acao), {
        codigo: r,
      });
  }

  /** Ninguém dá a um perfil o que não tem: a mensagem nomeia as primeiras. */
  private async alcance(req: RequisicaoAutorizada, pedidas: readonly string[]): Promise<void> {
    const fora = acoesForaDoAlcance(pedidas, sessaoDe(req).permissoes, autorDaPlataforma());
    if (fora.length === 0) return;
    const nomes = new Map(
      (await this.banco().catalogo(ctxDe(req, 'perfis-acesso'))).map((a) => [a.codigo, a.descricao]),
    );
    const lista = fora.slice(0, 3).map((a) => `"${nomes.get(a) ?? a}"`);
    throw new ErroProblema(
      'recusa-de-negocio',
      409,
      'Operação recusada',
      `${MENSAGEM_PERFIL_ACESSO['acao-que-nao-tem']} Faltam a você: ${lista.join('; ')}${fora.length > 3 ? ` e mais ${fora.length - 3}` : ''}.`,
      { codigo: 'acao-que-nao-tem' },
    );
  }

  private async gravar(
    req: RequisicaoAutorizada,
    operacao: string,
    entrada: unknown,
    confirmacao: string | undefined,
  ): Promise<Record<string, unknown>> {
    const reaut = await reautenticado(this.servico, this.resolvedor, req, confirmacao);
    return this.banco()
      .executar(operacao, entrada, contextoOperacao(req, 'perfis-acesso', reaut))
      .catch((e: unknown) => problema(e));
  }

  /** O perfil vale para muitas pessoas: o estabelecimento inteiro recalcula a autorização. */
  private async recalcular(req: RequisicaoAutorizada): Promise<void> {
    const s = sessaoDe(req);
    await this.servico?.servicoAutorizacao?.invalidarEstabelecimento(s.rede, s.hospital);
  }

  @Get('perfis-acesso')
  @Permissao(GERIR)
  @Auditar(EVENTOS_AUDITAVEIS.grupoConsultado.codigo)
  async listar(@Req() req: RequisicaoAutorizada) {
    const c = ctxDe(req, 'perfis-acesso');
    const plataforma = autorDaPlataforma();
    const { perfis, unico } = await this.banco().listar(c);
    const modulos = new Map<string, number>();
    for (const a of await this.banco().catalogo(c))
      modulos.set(moduloDe(a.codigo), (modulos.get(moduloDe(a.codigo)) ?? 0) + 1);
    return {
      perfis: perfis.map((p) => ({
        ...p,
        podeAlterar: plataforma || (!p.administracao && (!p.deTodos || unico)),
      })),
      modulos: [...modulos].map(([modulo, total]) => ({ modulo, total })),
      podeParaTodos: plataforma,
    };
  }

  @Get('perfis-acesso/acoes')
  @Permissao(GERIR)
  @Auditar(EVENTOS_AUDITAVEIS.grupoConsultado.codigo)
  async acoes(@Req() req: RequisicaoAutorizada, @Query('modulo') modulo?: string) {
    const tenho = sessaoDe(req).permissoes;
    const plataforma = autorDaPlataforma();
    return (await this.banco().catalogo(ctxDe(req, 'perfis-acesso')))
      .filter((a) => moduloDe(a.codigo) === modulo)
      .map((a) => ({ ...a, tenho: plataforma || tenho.has(a.codigo) }));
  }

  @Get('perfis-acesso/:id')
  @Permissao(GERIR)
  @Auditar(EVENTOS_AUDITAVEIS.grupoConsultado.codigo)
  async detalhe(@Param('id', ParseIntPipe) id: number, @Req() req: RequisicaoAutorizada) {
    const c = ctxDe(req, 'perfis-acesso');
    const p = (await this.banco().listar(c)).perfis.find((x) => x.id === id);
    if (!p) throw new ErroProblema('nao-encontrado', 404, 'Perfil não encontrado');
    const acoes = await this.banco().acoesDoPerfil(c, id);
    // As que quem abriu não tem ficam no perfil, mas não vão para uma cópia feita por ele.
    const fora = acoesForaDoAlcance(acoes, sessaoDe(req).permissoes, autorDaPlataforma());
    return { ...p, acoes, foraDoAlcance: fora };
  }

  @Post('perfis-acesso')
  @HttpCode(201)
  @Permissao(GERIR)
  @AuditadoNoHandler(TRILHA)
  async criar(@Body() corpo: unknown, @Req() req: RequisicaoAutorizada): Promise<{ id: number }> {
    const { senha: s, ...e } = analisar(corpoCriar, corpo);
    this.segregacao(req, 'conceder-opcao', null);
    await this.alcance(req, e.acoes);
    const r = await this.gravar(req, 'acesso.criarPerfilAcesso', e, s);
    return { id: Number(r['id']) };
  }

  @Post('perfis-acesso/:id')
  @HttpCode(200)
  @Permissao(GERIR)
  @AuditadoNoHandler(TRILHA)
  async alterar(
    @Param('id', ParseIntPipe) id: number,
    @Body() corpo: unknown,
    @Req() req: RequisicaoAutorizada,
  ): Promise<{ id: number }> {
    const { senha: s, ...e } = analisar(corpoAlterar, corpo);
    this.segregacao(req, 'conceder-opcao', null);
    await this.alcance(req, e.incluir);
    await this.gravar(req, 'acesso.alterarPerfilAcesso', { ...e, id }, s);
    await this.recalcular(req);
    return { id };
  }

  @Post('perfis-acesso/:id/situacao')
  @HttpCode(200)
  @Permissao(GERIR)
  @AuditadoNoHandler(TRILHA)
  async situacao(
    @Param('id', ParseIntPipe) id: number,
    @Body() corpo: unknown,
    @Req() req: RequisicaoAutorizada,
  ): Promise<{ id: number }> {
    const { senha: s, ...e } = analisar(corpoSituacao, corpo);
    this.segregacao(req, 'revogar-opcao', null);
    await this.gravar(req, 'acesso.situacaoPerfilAcesso', { ...e, id }, s);
    await this.recalcular(req);
    return { id };
  }

  // ── Profissional da conta ─────────────────────────────────────────────────────────────────────

  private login(bruto: string): string {
    const r = esquemaLogin.safeParse(bruto);
    if (!r.success) throw new ErroProblema('entrada-invalida', 400, 'Login inválido');
    return r.data;
  }

  @Get('usuarios/:login/profissional')
  @Permissao(GERIR)
  @Auditar(EVENTOS_AUDITAVEIS.usuarioConsultado.codigo)
  async profissional(@Param('login') bruto: string, @Req() req: RequisicaoAutorizada) {
    const r = await this.banco().profissionalDaConta(ctxDe(req, 'perfis-acesso'), this.login(bruto));
    return { disponivel: r !== null, atual: r?.atual ?? null };
  }

  @Get('usuarios/:login/profissional/candidatos')
  @Permissao(GERIR)
  @Auditar(EVENTOS_AUDITAVEIS.usuarioConsultado.codigo)
  async candidatos(@Req() req: RequisicaoAutorizada, @Query('busca') busca?: string) {
    const b = String(busca ?? '')
      .trim()
      .slice(0, 80);
    return b.length < 2 ? [] : this.banco().candidatos(ctxDe(req, 'perfis-acesso'), b);
  }

  @Post('usuarios/:login/profissional')
  @HttpCode(200)
  @Permissao(GERIR)
  @AuditadoNoHandler(TRILHA)
  async ligar(
    @Param('login') bruto: string,
    @Body() corpo: unknown,
    @Req() req: RequisicaoAutorizada,
  ): Promise<{ login: string }> {
    const login = this.login(bruto);
    const p = analisar(corpoLigar, corpo);
    this.segregacao(req, 'alterar-escopo', login);
    await this.gravar(
      req,
      'acesso.ligarProfissionalUsuario',
      {
        login,
        profissional: p.profissional,
        ...(p.pessoaConferida ? { pessoaConferida: true } : {}),
      },
      p.senha,
    );
    await this.invalidarConta(req, login);
    return { login };
  }

  @Post('usuarios/:login/profissional/encerrar')
  @HttpCode(200)
  @Permissao(GERIR)
  @AuditadoNoHandler(TRILHA)
  async encerrar(
    @Param('login') bruto: string,
    @Body() corpo: unknown,
    @Req() req: RequisicaoAutorizada,
  ): Promise<{ login: string }> {
    const login = this.login(bruto);
    const p = analisar(corpoEncerrar, corpo);
    this.segregacao(req, 'alterar-escopo', login);
    await this.gravar(req, 'acesso.encerrarProfissionalUsuario', { login, motivo: p.motivo }, p.senha);
    await this.invalidarConta(req, login);
    return { login };
  }

  private async invalidarConta(req: RequisicaoAutorizada, login: string): Promise<void> {
    const s = sessaoDe(req);
    await this.servico?.servicoAutorizacao?.invalidar(s.rede, s.hospital, login);
  }
}
