// Cadastros comerciais (o que um hospital novo monta antes de faturar):
//   GET  /api/cadastros/convenios/:cod/acordos                              convenio.contrato.ler
//   POST /api/cadastros/convenios/:cod/acordos                              convenio.contrato.editar (daqui para baixo)
//   PUT  /api/cadastros/convenios/:cod/acordos/:id
//   POST /api/cadastros/convenios/:cod/acordos/:id/encerramento
//   POST /api/cadastros/convenios/:cod/acordos/:id/tabelas
//   POST /api/cadastros/convenios/:cod/acordos/:id/tabelas/:vigencia/encerramento
//   PUT  /api/cadastros/convenios/:cod/planos/:id/cobertura
//   GET  /api/precos/cadastro/tabelas | itens | tabelas/:id/precos          preco.tabela.ler
//   POST /api/precos/cadastro/tabelas | itens                               convenio.contrato.editar (daqui para baixo)
//   PUT  /api/precos/cadastro/tabelas/:id | itens/:id
//   POST /api/precos/cadastro/tabelas/:id/edicoes[/:edicao/encerramento]
//   POST /api/precos/cadastro/tabelas/:id/precos[/:preco/(vigencias|retirada|situacao)]
// Toda gravação leva a Idempotency-Key e passa pelo Executor. Convênio fora do escopo da sessão: 404, sem vazar.
import { Body, Controller, Get, HttpCode, Inject, Param, Post, Put, Query, Req } from '@nestjs/common';
import { type ContextoOperacao, type Executor, type Leitor, type NucleoProprio, recusa } from '@sgh/nucleo';
import { AuditadoNoHandler, Permissao } from '../../autorizacao/decoradores.js';
import type { RequisicaoAutorizada } from '../../autorizacao/guarda.js';
import { ErroProblema } from '../../problema.filter.js';
import {
  contextoOperacao,
  ctxDe,
  escopoConvenio,
  exigirNoEscopo,
  inteiro,
  paginaDe,
  problemaDoPreco,
} from './base.js';
import {
  acordosDoConvenio,
  donoDaTabela,
  itensFaturaveis,
  type NomeOperacaoComercial,
  OPERACOES_COMERCIAIS,
  precosDaTabela,
  tabelasDoCadastro,
} from './cadastro-comercial-propria.js';
import type { CtxPrecos } from './fonte.js';

export const SERVICO_COMERCIAL = Symbol('SERVICO_COMERCIAL');
const EXECUTOR = 'executor: trilha e autoria na mesma transação';

export class ServicoComercial {
  private readonly executor: Executor;
  constructor(private readonly nucleo: NucleoProprio) {
    this.executor = nucleo.criarExecutor({});
  }
  ler<T>(ctx: CtxPrecos, fn: (l: Leitor, est: number) => Promise<T>): Promise<T> {
    const est = ctx.estabelecimento;
    if (est === null)
      return Promise.reject(recusa('sem-estabelecimento', 'Escolha o estabelecimento da sessão.'));
    return this.nucleo.lerSomente(
      { cliente: ctx.cliente, estabelecimento: est, correlacao: ctx.correlacao },
      (l) => fn(l, est),
    );
  }
  async gravar(
    nome: NomeOperacaoComercial,
    ctx: ContextoOperacao,
    entrada: unknown,
  ): Promise<{ id: number }> {
    const op = OPERACOES_COMERCIAIS[nome] as unknown as Parameters<Executor['executar']>[0];
    return (await this.executor.executar(op, ctx.cliente, entrada, ctx)).resultado as { id: number };
  }
}

@Controller()
export class CadastroComercialController {
  constructor(@Inject(SERVICO_COMERCIAL) private readonly servico: ServicoComercial | null) {}

  private s(): ServicoComercial {
    if (!this.servico)
      throw new ErroProblema(
        'indisponivel',
        503,
        'Indisponível',
        'Os cadastros comerciais exigem o banco próprio do cliente.',
      );
    return this.servico;
  }
  private async rodar<T>(fn: () => Promise<T>): Promise<T> {
    try {
      return await fn();
    } catch (e) {
      throw problemaDoPreco(e);
    }
  }
  /** O convênio do caminho, dentro do escopo da sessão. */
  private conv(req: RequisicaoAutorizada, cod: string): number {
    const c = inteiro(cod, 'convênio');
    exigirNoEscopo(req, c);
    return c;
  }
  /** A tabela do caminho: existe para o hospital e o convênio dono dela está no escopo da sessão. */
  private async tab(req: RequisicaoAutorizada, bruto: string): Promise<number> {
    const t = inteiro(bruto, 'tabela');
    const dono = await this.s().ler(ctxDe(req, 'tabela-preco'), (l, est) => donoDaTabela(l, est, t));
    if (dono === undefined) throw new ErroProblema('nao-encontrado', 404, 'Tabela de preço não encontrada');
    if (dono !== null) exigirNoEscopo(req, dono);
    return t;
  }
  private gravar(req: RequisicaoAutorizada, nome: NomeOperacaoComercial, entrada: unknown) {
    return this.s().gravar(nome, contextoOperacao(req, 'cadastro-comercial'), entrada);
  }
  /** Convênio informado no corpo (dono da tabela): também dentro do escopo. */
  private donoNoEscopo(req: RequisicaoAutorizada, corpo: unknown): void {
    const c = (corpo as { convenioId?: unknown } | null)?.convenioId;
    if (typeof c === 'number') exigirNoEscopo(req, c);
  }

  @Get('cadastros/convenios/:cod/acordos')
  @Permissao('convenio.contrato.ler')
  acordos(@Param('cod') cod: string, @Req() req: RequisicaoAutorizada) {
    return this.rodar(async () => {
      const c = this.conv(req, cod);
      const r = await this.s().ler(ctxDe(req, 'acordos'), (l, est) => acordosDoConvenio(l, est, c));
      if (!r) throw new ErroProblema('nao-encontrado', 404, 'Convênio não encontrado');
      return r;
    });
  }

  @Post('cadastros/convenios/:cod/acordos')
  @HttpCode(201)
  @Permissao('convenio.contrato.editar')
  @AuditadoNoHandler(EXECUTOR)
  incluirContrato(@Param('cod') cod: string, @Body() dados: unknown, @Req() req: RequisicaoAutorizada) {
    return this.rodar(async () =>
      this.gravar(req, 'contrato.incluir', { fonteId: this.conv(req, cod), dados }),
    );
  }

  @Put('cadastros/convenios/:cod/acordos/:id')
  @HttpCode(200)
  @Permissao('convenio.contrato.editar')
  @AuditadoNoHandler(EXECUTOR)
  alterarContrato(
    @Param('cod') cod: string,
    @Param('id') id: string,
    @Body() dados: unknown,
    @Req() req: RequisicaoAutorizada,
  ) {
    return this.rodar(async () =>
      this.gravar(req, 'contrato.alterar', {
        fonteId: this.conv(req, cod),
        id: inteiro(id, 'contrato'),
        dados,
      }),
    );
  }

  @Post('cadastros/convenios/:cod/acordos/:id/encerramento')
  @HttpCode(200)
  @Permissao('convenio.contrato.editar')
  @AuditadoNoHandler(EXECUTOR)
  encerrarContrato(
    @Param('cod') cod: string,
    @Param('id') id: string,
    @Body() dados: unknown,
    @Req() req: RequisicaoAutorizada,
  ) {
    return this.rodar(async () =>
      this.gravar(req, 'contrato.encerrar', {
        fonteId: this.conv(req, cod),
        id: inteiro(id, 'contrato'),
        dados,
      }),
    );
  }

  @Post('cadastros/convenios/:cod/acordos/:id/tabelas')
  @HttpCode(201)
  @Permissao('convenio.contrato.editar')
  @AuditadoNoHandler(EXECUTOR)
  incluirTabelaDoContrato(
    @Param('cod') cod: string,
    @Param('id') id: string,
    @Body() dados: unknown,
    @Req() req: RequisicaoAutorizada,
  ) {
    return this.rodar(async () =>
      this.gravar(req, 'contrato.tabela.incluir', {
        fonteId: this.conv(req, cod),
        id: inteiro(id, 'contrato'),
        dados,
      }),
    );
  }

  @Post('cadastros/convenios/:cod/acordos/:id/tabelas/:vigencia/encerramento')
  @HttpCode(200)
  @Permissao('convenio.contrato.editar')
  @AuditadoNoHandler(EXECUTOR)
  encerrarTabelaDoContrato(
    @Param('cod') cod: string,
    @Param('id') id: string,
    @Param('vigencia') vigencia: string,
    @Body() dados: unknown,
    @Req() req: RequisicaoAutorizada,
  ) {
    return this.rodar(async () =>
      this.gravar(req, 'contrato.tabela.encerrar', {
        fonteId: this.conv(req, cod),
        id: inteiro(id, 'contrato'),
        vigenciaId: inteiro(vigencia, 'vigência'),
        dados,
      }),
    );
  }

  @Put('cadastros/convenios/:cod/planos/:id/cobertura')
  @HttpCode(200)
  @Permissao('convenio.contrato.editar')
  @AuditadoNoHandler(EXECUTOR)
  coberturaDoPlano(
    @Param('cod') cod: string,
    @Param('id') id: string,
    @Body() dados: unknown,
    @Req() req: RequisicaoAutorizada,
  ) {
    return this.rodar(async () =>
      this.gravar(req, 'plano.cobertura', {
        fonteId: this.conv(req, cod),
        id: inteiro(id, 'plano'),
        dados,
      }),
    );
  }

  @Get('precos/cadastro/tabelas')
  @Permissao('preco.tabela.ler')
  tabelas(@Req() req: RequisicaoAutorizada) {
    const escopo = escopoConvenio(req)?.map(Number) ?? null;
    return this.rodar(() =>
      this.s().ler(ctxDe(req, 'tabelas-preco'), (l, est) => tabelasDoCadastro(l, est, escopo)),
    );
  }

  @Post('precos/cadastro/tabelas')
  @HttpCode(201)
  @Permissao('convenio.contrato.editar')
  @AuditadoNoHandler(EXECUTOR)
  incluirTabela(@Body() dados: unknown, @Req() req: RequisicaoAutorizada) {
    return this.rodar(async () => {
      this.donoNoEscopo(req, dados);
      return this.gravar(req, 'tabela.incluir', dados);
    });
  }

  @Put('precos/cadastro/tabelas/:id')
  @HttpCode(200)
  @Permissao('convenio.contrato.editar')
  @AuditadoNoHandler(EXECUTOR)
  alterarTabela(@Param('id') id: string, @Body() dados: unknown, @Req() req: RequisicaoAutorizada) {
    return this.rodar(async () => {
      this.donoNoEscopo(req, dados);
      return this.gravar(req, 'tabela.alterar', { id: await this.tab(req, id), dados });
    });
  }

  @Post('precos/cadastro/tabelas/:id/edicoes')
  @HttpCode(201)
  @Permissao('convenio.contrato.editar')
  @AuditadoNoHandler(EXECUTOR)
  incluirEdicao(@Param('id') id: string, @Body() dados: unknown, @Req() req: RequisicaoAutorizada) {
    return this.rodar(async () =>
      this.gravar(req, 'tabela.edicao.incluir', { id: await this.tab(req, id), dados }),
    );
  }

  @Post('precos/cadastro/tabelas/:id/edicoes/:edicao/encerramento')
  @HttpCode(200)
  @Permissao('convenio.contrato.editar')
  @AuditadoNoHandler(EXECUTOR)
  encerrarEdicao(
    @Param('id') id: string,
    @Param('edicao') edicao: string,
    @Body() dados: unknown,
    @Req() req: RequisicaoAutorizada,
  ) {
    return this.rodar(async () =>
      this.gravar(req, 'tabela.edicao.encerrar', {
        id: await this.tab(req, id),
        edicaoId: inteiro(edicao, 'edição'),
        dados,
      }),
    );
  }

  @Get('precos/cadastro/itens')
  @Permissao('preco.tabela.ler')
  itens(@Query() q: Record<string, string>, @Req() req: RequisicaoAutorizada) {
    const p = { ...paginaDe(q, 100), busca: (q['busca'] ?? '').slice(0, 60) };
    return this.rodar(() => this.s().ler(ctxDe(req, 'itens-faturaveis'), (l) => itensFaturaveis(l, p)));
  }

  @Post('precos/cadastro/itens')
  @HttpCode(201)
  @Permissao('convenio.contrato.editar')
  @AuditadoNoHandler(EXECUTOR)
  incluirItem(@Body() dados: unknown, @Req() req: RequisicaoAutorizada) {
    return this.rodar(async () => this.gravar(req, 'item.incluir', dados));
  }

  @Put('precos/cadastro/itens/:id')
  @HttpCode(200)
  @Permissao('convenio.contrato.editar')
  @AuditadoNoHandler(EXECUTOR)
  alterarItem(@Param('id') id: string, @Body() dados: unknown, @Req() req: RequisicaoAutorizada) {
    return this.rodar(async () => this.gravar(req, 'item.alterar', { id: inteiro(id, 'item'), dados }));
  }

  @Get('precos/cadastro/tabelas/:id/precos')
  @Permissao('preco.tabela.ler')
  precos(@Param('id') id: string, @Query() q: Record<string, string>, @Req() req: RequisicaoAutorizada) {
    const p = { ...paginaDe(q, 100), busca: (q['busca'] ?? '').slice(0, 60) };
    return this.rodar(async () => {
      const t = await this.tab(req, id);
      return this.s().ler(ctxDe(req, 'precos-tabela'), (l) => precosDaTabela(l, t, p));
    });
  }

  @Post('precos/cadastro/tabelas/:id/precos')
  @HttpCode(201)
  @Permissao('convenio.contrato.editar')
  @AuditadoNoHandler(EXECUTOR)
  incluirPreco(@Param('id') id: string, @Body() dados: unknown, @Req() req: RequisicaoAutorizada) {
    return this.rodar(async () => this.gravar(req, 'preco.incluir', { id: await this.tab(req, id), dados }));
  }

  @Post('precos/cadastro/tabelas/:id/precos/:preco/vigencias')
  @HttpCode(201)
  @Permissao('convenio.contrato.editar')
  @AuditadoNoHandler(EXECUTOR)
  vigencia(
    @Param('id') id: string,
    @Param('preco') preco: string,
    @Body() dados: unknown,
    @Req() req: RequisicaoAutorizada,
  ) {
    return this.rodar(() => this.doPreco(req, 'preco.vigencia', id, preco, dados));
  }

  @Post('precos/cadastro/tabelas/:id/precos/:preco/retirada')
  @HttpCode(200)
  @Permissao('convenio.contrato.editar')
  @AuditadoNoHandler(EXECUTOR)
  retirada(
    @Param('id') id: string,
    @Param('preco') preco: string,
    @Body() dados: unknown,
    @Req() req: RequisicaoAutorizada,
  ) {
    return this.rodar(() => this.doPreco(req, 'preco.retirar', id, preco, dados));
  }

  @Post('precos/cadastro/tabelas/:id/precos/:preco/situacao')
  @HttpCode(200)
  @Permissao('convenio.contrato.editar')
  @AuditadoNoHandler(EXECUTOR)
  situacao(
    @Param('id') id: string,
    @Param('preco') preco: string,
    @Body() dados: unknown,
    @Req() req: RequisicaoAutorizada,
  ) {
    return this.rodar(() => this.doPreco(req, 'preco.situacao', id, preco, dados));
  }
  private async doPreco(
    req: RequisicaoAutorizada,
    nome: NomeOperacaoComercial,
    id: string,
    preco: string,
    dados: unknown,
  ) {
    return this.gravar(req, nome, { id: await this.tab(req, id), precoId: inteiro(preco, 'preço'), dados });
  }
}
