// C2-074 (08-SGO linha 113, F7): o portal do prestador além da autorização e das contas.
// Lado do prestador (sessão do portal conferida no handler, CSRF nas gravações; o prestador e a conta saem da sessão,
// nunca da tela):
//   GET  /api/portal-prestador/avisos                      os avisos que valem para ele agora (recorte pelo domínio)
//   GET  /api/portal-prestador/documentos-exigidos         as regras de documento do tipo e da natureza dele, com o
//                                                          último envio de cada uma (C2-074)
//   POST /api/portal-prestador/documentos                  o envio do documento exigido (conferido pela regra, na porta
//                                                          de arquivos; arquivo_enviado_prestador tipo 'documento')
//   GET  /api/portal-prestador/pedidos-cadastro            os pedidos dele, com a decisão e o motivo
//   POST /api/portal-prestador/pedidos-cadastro            o pedido de alteração do próprio cadastro
//   POST /api/portal-prestador/pedidos-cadastro/:id/cancelar  o cancelamento do pedido dele ainda não decidido
// Lado da operadora (usuário interno, permissão da rede credenciada):
//   GET  /api/operadora/portal-prestador/pedidos?situacao   a fila dos pedidos
//   POST /api/operadora/portal-prestador/pedidos/:id/decisao  analisar, aprovar ou recusar com motivo
//   GET  /api/operadora/portal-prestador/avisos ; POST (publicar) ; POST :id/retirar (inativa, nunca apaga)
//   GET  /api/operadora/portal-prestador/regras-arquivo ; POST (incluir) ; POST :id/inativar
// P10:
//   GET  /api/portal-prestador/:hospital/credenciamento/apoio  o catálogo do pedido público (tipos de prestador,
//                                                          conselhos, UF e especialidades; sem sessão, limite por origem)
//   POST /api/portal-prestador/:hospital/credenciamento    o pedido público de credenciamento (sem sessão; limite de
//                                                          taxa por origem no serviço do portal)
//   GET  /api/operadora/portal-prestador/documentos?situacao   a fila dos documentos exigidos enviados pelo portal
//   GET  /api/operadora/portal-prestador/documentos/:id/arquivo o conteúdo do documento para a análise
//   POST /api/operadora/portal-prestador/documentos/:id/analise aceitar ou recusar com motivo (decidido não volta)
import { createHash } from 'node:crypto';
import {
  Body,
  Controller,
  Get,
  Header,
  HttpCode,
  Inject,
  Optional,
  Param,
  Post,
  Query,
  Req,
} from '@nestjs/common';
import {
  CABECALHO_CSRF_PORTAL_PRESTADOR,
  CHAVE_OPERADORA_PORTAL_PRESTADOR,
  COOKIE_CSRF_PORTAL_PRESTADOR,
  COOKIE_PORTAL_PRESTADOR,
  COOKIE_PORTAL_PRESTADOR_DEV,
  EVENTOS_AUDITAVEIS,
} from '@sgh/contratos';
import {
  avisosDoPrestador,
  conferirDocumentoDoPortal,
  documentosPendentes,
  regrasDoPrestador,
  ACOES_ANALISE_DOCUMENTO,
  SITUACOES_PEDIDO_WEB_PRESTADOR,
  TIPOS_AVISO_PORTAL,
} from '@sgh/dominio-operadora';
import { recusa } from '@sgh/nucleo';
import { z } from 'zod';
import { AuditadoNoHandler, Permissao, Publica } from '../../autorizacao/decoradores.js';
import type { RequisicaoAutorizada } from '../../autorizacao/guarda.js';
import { CONFIGURACAO, type Configuracao } from '../../configuracao.js';
import { ErroProblema } from '../../problema.filter.js';
import { lerCookie } from '../../sessao/cookies.js';
import { linhaTrilha, problemaDoCadastro, type SessaoCadastro, sessaoDe } from '../cadastro/comum.js';
import type { ContextoPorta } from '../cadastro/porta.js';
import {
  CACHE_CONFIG,
  type CacheConfig,
  FONTE_CONFIGURACAO,
  type FonteConfiguracao,
} from '../config/public-api.js';
import { corpo } from '../exames/public-api.js';
import { ServicoSituacaoOperadora } from './aplicacao/situacao.js';
import {
  PORTA_PORTAL_PRESTADOR_PEDIDOS,
  type PortaPortalPrestadorPedidosPropria,
} from './portal-prestador-pedidos-propria.js';
import {
  SERVICO_PORTAL_PRESTADOR,
  type ServicoPortalPrestador,
  type SessaoPortalPrestadorInterna,
} from './portal-prestador-servico.js';

const E = EVENTOS_AUDITAVEIS;
const RECURSO = 'operadora.portal-prestador.pedidos';
const PERM_LER = 'operadora.prestador.ler';
const PERM_EDITAR = 'operadora.prestador.editar';
const SEM_PREFIXO = new Set(['dev', 'ci']);

export const ROTAS_PORTAL_PRESTADOR_PEDIDOS = {
  avisosPortal: 'portal-prestador/avisos',
  documentosPortal: 'portal-prestador/documentos-exigidos',
  enviarDocumentoPortal: 'portal-prestador/documentos',
  pedidosPortal: 'portal-prestador/pedidos-cadastro',
  cancelarPortal: 'portal-prestador/pedidos-cadastro/:id/cancelar',
  pedidos: 'operadora/portal-prestador/pedidos',
  decisao: 'operadora/portal-prestador/pedidos/:id/decisao',
  avisos: 'operadora/portal-prestador/avisos',
  retirarAviso: 'operadora/portal-prestador/avisos/:id/retirar',
  regras: 'operadora/portal-prestador/regras-arquivo',
  inativarRegra: 'operadora/portal-prestador/regras-arquivo/:id/inativar',
  credenciamentoPublico: 'portal-prestador/:hospital/credenciamento',
  apoioCredenciamentoPublico: 'portal-prestador/:hospital/credenciamento/apoio',
  documentos: 'operadora/portal-prestador/documentos',
  arquivoDocumento: 'operadora/portal-prestador/documentos/:id/arquivo',
  analiseDocumento: 'operadora/portal-prestador/documentos/:id/analise',
} as const;
const R = ROTAS_PORTAL_PRESTADOR_PEDIDOS;

const opc = <T extends z.ZodTypeAny>(t: T) => t.nullable().default(null);
const esquemaPedidoPortal = z
  .object({
    tipo: z.enum(['alteracao_cadastral', 'endereco', 'especialidade', 'qualificacao']),
    nome: z.string().trim().min(1).max(150),
    nomeFantasia: opc(z.string().trim().max(150)),
    cpf: opc(z.string().regex(/^[\d.-]{11,14}$/)),
    cnpj: opc(z.string().regex(/^[\d./-]{14,18}$/)),
    conselho: z
      .object({
        classe: opc(z.number().int().positive()),
        numero: opc(z.string().trim().max(20)),
        uf: opc(z.number().int().positive()),
      })
      .strict()
      .default({ classe: null, numero: null, uf: null }),
    cnes: opc(z.string().regex(/^\d{1,7}$/)),
    banco: z
      .object({
        banco: opc(z.number().int().positive()),
        agencia: opc(z.string().trim().max(10)),
        conta: opc(z.string().trim().max(20)),
      })
      .strict()
      .default({ banco: null, agencia: null, conta: null }),
    telefone: opc(z.string().trim().max(20)),
    email: opc(z.string().trim().max(254)),
    cep: opc(z.string().regex(/^\d{1,8}$/)),
    detalhes: opc(z.record(z.string(), z.unknown())),
  })
  .strict();
/** C2-074: o documento exigido em base64 (até ~15 MB; o teto fino é o da regra, conferido no domínio). */
const esquemaDocumentoPortal = z
  .object({
    regra: z.number().int().positive(),
    nome: z.string().trim().min(1).max(255),
    arquivo: z
      .string()
      .min(1)
      .max(20_000_000)
      .regex(/^[A-Za-z0-9+/=\s]+$/),
  })
  .strict();
const esquemaVersao = z.object({ versao: z.number().int().positive() }).strict();
/** P10: o pedido público de credenciamento: os dados do pedido mais a natureza e o tipo de prestador pretendido. */
const esquemaCredenciamento = esquemaPedidoPortal
  .omit({ tipo: true, detalhes: true })
  .extend({
    pessoa: z.enum(['fisica', 'juridica']),
    tipoPrestador: opc(z.number().int().positive()),
    email: z.string().trim().min(3).max(254),
    especialidades: z.array(z.number().int().positive()).max(20).default([]),
    /** A chave que a tela gera ao abrir a confirmação e repete nas novas tentativas (o mesmo pedido volta). */
    chaveIdempotencia: z
      .string()
      .regex(/^[A-Za-z0-9._-]{16,80}$/)
      .optional(),
  })
  .strict();
const esquemaAnaliseDocumento = z
  .object({
    versao: z.number().int().positive(),
    acao: z.enum(ACOES_ANALISE_DOCUMENTO),
    motivo: opc(z.string().trim().max(500)),
  })
  .strict();
const esquemaFiltroDocumentos = z
  .object({ situacao: z.enum(['recebido', 'validando', 'aceito', 'rejeitado', 'processado']).optional() })
  .strict();
const hospitalDaRota = (h: string): string => {
  if (!/^[a-z0-9]{1,10}$/.test(h))
    throw new ErroProblema('nao-encontrado', 404, 'Estabelecimento não encontrado');
  return h;
};
const esquemaDecisao = z
  .object({
    versao: z.number().int().positive(),
    acao: z.enum(['analisar', 'aprovar', 'recusar']),
    motivo: opc(z.string().trim().max(500)),
  })
  .strict();
const esquemaFiltro = z.object({ situacao: z.enum(SITUACOES_PEDIDO_WEB_PRESTADOR).optional() }).strict();
const instante = z.string().regex(/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}(:\d{2})?$/);
const esquemaAviso = z
  .object({
    tipo: z.enum(TIPOS_AVISO_PORTAL),
    titulo: z.string().trim().min(1).max(200),
    conteudo: z.string().trim().min(1).max(10_000),
    link: opc(z.string().trim().max(500)),
    exibirDe: instante,
    exibirAte: opc(instante),
    tipoPrestador: opc(z.number().int().positive()),
    prestador: opc(z.number().int().positive()),
    destaque: z.boolean().default(false),
  })
  .strict();
const esquemaRegra = z
  .object({
    operadora: z.number().int().positive(),
    tipoPrestador: opc(z.number().int().positive()),
    natureza: opc(z.enum(['fisica', 'juridica'])),
    descricao: z.string().trim().min(1).max(150),
    obrigatorio: z.boolean(),
    extensoes: opc(z.string().regex(/^[a-z0-9]{1,10}(,\s*[a-z0-9]{1,10})*$/i)),
    tamanhoMaximoKb: opc(z.number().int().positive().max(1_048_576)),
  })
  .strict();

interface Req {
  readonly headers: Record<string, string | string[] | undefined>;
  readonly ip?: string;
}
const um = (v: string | string[] | undefined): string | null =>
  Array.isArray(v) ? (v[0] ?? null) : (v ?? null);
const idRota = (v: string): number => {
  if (!/^[1-9]\d{0,17}$/.test(v)) throw new ErroProblema('nao-encontrado', 404, 'Não encontrado');
  return Number(v);
};
const so = (v: string | null) => (v ? v.replace(/\D/g, '') : null);
const pad = (v: string | null, n: number) => (v ? v.padStart(n, '0') : null);

@Controller()
export class PortalPrestadorPedidosController {
  private readonly situacoes: ServicoSituacaoOperadora;

  constructor(
    @Inject(CONFIGURACAO) private readonly configuracao: Configuracao,
    @Inject(SERVICO_PORTAL_PRESTADOR) private readonly portal: ServicoPortalPrestador,
    @Inject(PORTA_PORTAL_PRESTADOR_PEDIDOS) private readonly porta: PortaPortalPrestadorPedidosPropria,
    @Optional() @Inject(FONTE_CONFIGURACAO) fonte: FonteConfiguracao | null = null,
    @Optional() @Inject(CACHE_CONFIG) cache: CacheConfig | null = null,
  ) {
    this.situacoes = new ServicoSituacaoOperadora(fonte, cache);
  }

  // ── Sessão do portal ────────────────────────────────────────────────────────────────────────

  private async sessaoPortal(req: Req, escrita = false): Promise<SessaoPortalPrestadorInterna> {
    const nome = SEM_PREFIXO.has(this.configuracao.ambiente)
      ? COOKIE_PORTAL_PRESTADOR_DEV
      : COOKIE_PORTAL_PRESTADOR;
    const cookies = um(req.headers['cookie']) ?? undefined;
    const s = this.portal.sessao(
      lerCookie(cookies, nome),
      escrita
        ? {
            cookie: lerCookie(cookies, COOKIE_CSRF_PORTAL_PRESTADOR),
            cabecalho: um(req.headers[CABECALHO_CSRF_PORTAL_PRESTADOR]),
          }
        : undefined,
    );
    await this.portal.exigirContaComChave(s, CHAVE_OPERADORA_PORTAL_PRESTADOR);
    return s;
  }

  private ip(req: Req): string {
    return (req.ip ?? 'desconhecido').slice(0, 50);
  }

  private async prestadorDa(s: SessaoPortalPrestadorInterna) {
    const p = await this.porta.prestador(this.portal.contextoDe(s), s.prestador);
    if (!p) throw new ErroProblema('nao-encontrado', 404, 'Prestador não encontrado');
    return p;
  }

  @Get(R.avisosPortal)
  @Header('cache-control', 'no-store')
  @Publica('os avisos à rede que valem para o prestador da sessão do portal (conferida no handler)')
  async avisosPortal(@Req() req: Req) {
    const s = await this.sessaoPortal(req);
    const c = this.portal.contextoDe(s);
    const [p, avisos, agora] = await Promise.all([
      this.prestadorDa(s),
      this.porta.avisos(c),
      this.porta.agora(c),
    ]);
    return {
      itens: avisosDoPrestador(avisos, { prestador: p.id, tipoPrestador: p.tipoPrestador }, agora).map(
        (a) => ({
          id: a.id,
          tipo: a.tipo,
          titulo: a.titulo,
          conteudo: a.conteudo,
          link: a.link,
          exibirDe: a.exibirDe,
          destaque: a.destaque,
        }),
      ),
    };
  }

  @Get(R.documentosPortal)
  @Header('cache-control', 'no-store')
  @Publica(
    'os documentos exigidos do prestador da sessão do portal pela regra da operadora (conferida no handler)',
  )
  async documentosPortal(@Req() req: Req) {
    const s = await this.sessaoPortal(req);
    const c = this.portal.contextoDe(s);
    const [p, regras, enviados] = await Promise.all([
      this.prestadorDa(s),
      this.porta.regras(c, s.operadora),
      this.porta.documentosEnviados(c, s.prestador),
    ]);
    const valem = regrasDoPrestador(regras, { tipoPrestador: p.tipoPrestador, natureza: p.pessoa });
    // O último envio de cada regra (a lista vem do mais novo); o rejeitado não conta como enviado.
    const ultimo = new Map<number, (typeof enviados)[number]>();
    for (const d of enviados) if (d.regra !== null && !ultimo.has(d.regra)) ultimo.set(d.regra, d);
    const aceitos = new Set([...ultimo].filter(([, d]) => d.situacao !== 'rejeitado').map(([r]) => r));
    return {
      itens: valem.map((r) => {
        const d = ultimo.get(r.id);
        return {
          id: r.id,
          descricao: r.descricao,
          obrigatorio: r.obrigatorio,
          extensoes: r.extensoes,
          tamanhoMaximoKb: r.tamanhoMaximoKb,
          enviado: d
            ? { id: d.id, nome: d.nome, situacao: d.situacao, recebidoEm: d.recebidoEm, mensagem: d.mensagem }
            : null,
        };
      }),
      pendentes: documentosPendentes(valem, aceitos).map((r) => r.id),
    };
  }

  @Post(R.enviarDocumentoPortal)
  @HttpCode(200)
  @Header('cache-control', 'no-store')
  @Publica(
    'o envio do documento exigido pelo prestador da sessão do portal (sessão e CSRF conferidos no handler)',
  )
  @AuditadoNoHandler(
    'o documento (arquivo_enviado_prestador) com a trilha na mesma transação (operadora.portal.documento-enviado)',
  )
  async enviarDocumento(@Body() b: unknown, @Req() req: Req) {
    const s = await this.sessaoPortal(req, true);
    const e = corpo(esquemaDocumentoPortal, b);
    const c = this.portal.contextoDe(s);
    const conteudo = new Uint8Array(Buffer.from(e.arquivo.replace(/\s+/g, ''), 'base64'));
    const sha256 = createHash('sha256').update(conteudo).digest('hex');
    const [p, regras, enviados] = await Promise.all([
      this.prestadorDa(s),
      this.porta.regras(c, s.operadora),
      this.porta.documentosEnviados(c, s.prestador),
    ]);
    // A regra, a extensão, o tamanho, o nome e o conteúdo repetido: tudo antes de qualquer escrita.
    const x = conferirDocumentoDoPortal(
      regras,
      { tipoPrestador: p.tipoPrestador, natureza: p.pessoa },
      {
        regra: e.regra,
        nome: e.nome,
        bytes: conteudo.byteLength,
        hashJaEnviado: enviados.some((d) => d.hash === sha256),
      },
    );
    if (!x.regra || x.problemas.length) {
      const q = x.problemas[0];
      throw problemaDoCadastro(
        recusa(
          q?.codigo ?? 'documento-recusado',
          `Documento recusado: ${x.problemas.map((y) => y.codigo).join(', ')}.`,
          q?.campo ? { campos: [q.campo] } : {},
        ),
      );
    }
    const guardado = await this.porta
      .guardarDocumento(c, { conteudo, nome: e.nome })
      .catch((err: unknown) => {
        throw problemaDoCadastro(err);
      });
    const r = await this.porta
      .registrarDocumento(
        c,
        {
          prestador: s.prestador,
          contaPortal: s.acesso,
          regra: x.regra.id,
          arquivo: guardado.id,
          nome: e.nome,
          sha256,
        },
        (y) =>
          this.portal.linhaDoPortal(
            s,
            E.operadoraPortalDocumentoEnviado.codigo,
            String(y.id),
            'sucesso',
            this.ip(req),
            'arquivo_enviado_prestador',
          ),
      )
      .catch(async (err: unknown) => {
        if (!guardado.reaproveitado)
          await this.porta.descartarDocumento(c, guardado.id).catch(() => undefined);
        throw problemaDoCadastro(err);
      });
    await this.porta.fixarGuardaDocumento(c, guardado.id);
    return {
      ok: true,
      ...r,
      mensagem: `Documento "${x.regra.descricao}" recebido. A operadora vai analisar e responder aqui.`,
    };
  }

  @Get(R.pedidosPortal)
  @Header('cache-control', 'no-store')
  @Publica('os pedidos de alteração do prestador da sessão do portal (só os dele)')
  async pedidosPortal(@Req() req: Req) {
    const s = await this.sessaoPortal(req);
    const itens = await this.porta.pedidos(this.portal.contextoDe(s), { prestador: s.prestador });
    // O portal não recebe os detalhes internos da análise nem a conta da operadora.
    return {
      itens: itens.map((p) => {
        const x: { -readonly [K in keyof typeof p]?: (typeof p)[K] } = { ...p };
        delete x.detalhes;
        delete x.conta;
        return x;
      }),
    };
  }

  @Post(R.pedidosPortal)
  @HttpCode(200)
  @Header('cache-control', 'no-store')
  @Publica('o pedido de alteração do próprio cadastro (sessão e CSRF do portal conferidos no handler)')
  @AuditadoNoHandler(
    'o pedido (pedido_web_prestador) com a trilha na mesma transação (operadora.portal.pedido-enviado)',
  )
  async enviarPedido(@Body() b: unknown, @Req() req: Req) {
    const s = await this.sessaoPortal(req, true);
    const e = corpo(esquemaPedidoPortal, b);
    const p = await this.prestadorDa(s);
    const r = await this.porta
      .registrarPedido(
        this.portal.contextoDe(s),
        {
          ...e,
          prestador: s.prestador,
          conta: s.acesso,
          pessoa: p.pessoa,
          tipoPrestador: p.tipoPrestador,
          cpf: p.pessoa === 'fisica' ? (so(e.cpf) ?? p.cpf) : null,
          cnpj: p.pessoa === 'juridica' ? (so(e.cnpj) ?? p.cnpj) : null,
          cnes: pad(e.cnes, 7),
          cep: pad(e.cep, 8),
        },
        (x) =>
          this.portal.linhaDoPortal(
            s,
            E.operadoraPortalPedidoEnviado.codigo,
            String(x.id),
            'sucesso',
            this.ip(req),
            'pedido_web_prestador',
          ),
      )
      .catch((x: unknown) => {
        throw problemaDoCadastro(x);
      });
    return {
      ok: true,
      ...r,
      mensagem: `Pedido ${r.numero} recebido. A operadora vai analisar e responder aqui.`,
    };
  }

  @Post(R.cancelarPortal)
  @HttpCode(200)
  @Header('cache-control', 'no-store')
  @Publica(
    'o cancelamento do pedido do próprio prestador ainda não decidido (sessão e CSRF conferidos no handler)',
  )
  @AuditadoNoHandler(
    'a situação do pedido com a trilha na mesma transação (operadora.portal.pedido-decidido)',
  )
  async cancelarPedido(@Param('id') id: string, @Body() b: unknown, @Req() req: Req) {
    const s = await this.sessaoPortal(req, true);
    const n = idRota(id);
    const e = corpo(esquemaVersao, b);
    return this.porta
      .decidirPedido(
        this.portal.contextoDe(s),
        { id: n, versao: e.versao, acao: 'cancelar', motivo: null, analista: null, dono: s.prestador },
        (x) =>
          this.portal.linhaDoPortal(
            s,
            E.operadoraPortalPedidoDecidido.codigo,
            String(x.id),
            'sucesso',
            this.ip(req),
            'pedido_web_prestador',
          ),
      )
      .catch((x: unknown) => {
        throw problemaDoCadastro(x);
      });
  }

  @Get(R.apoioCredenciamentoPublico)
  @Header('cache-control', 'no-store')
  @Publica(
    'o catálogo do pedido público de credenciamento (tipos de prestador, conselhos, UF e especialidades; sem sessão; chave do portal e limite por origem no serviço)',
  )
  apoioCredenciamento(@Param('hospital') hospital: string, @Req() req: Req) {
    return this.portal
      .leituraPublica(hospitalDaRota(hospital), this.ip(req), (c) => this.porta.apoioCredenciamento(c))
      .catch((x: unknown) => {
        if (x instanceof ErroProblema) throw x;
        throw problemaDoCadastro(x);
      });
  }

  @Post(R.credenciamentoPublico)
  @HttpCode(200)
  @Header('cache-control', 'no-store')
  @Publica(
    'o pedido de credenciamento de quem ainda não é da rede (sem sessão; chave do portal e limite de taxa por origem e por documento no serviço; a resposta não revela se o documento já existe)',
  )
  @AuditadoNoHandler(
    'o pedido de credenciamento (pedido_web_prestador) com a trilha na mesma transação (operadora.portal.pedido-enviado)',
  )
  async pedirCredenciamento(@Param('hospital') hospital: string, @Body() b: unknown, @Req() req: Req) {
    const h = hospitalDaRota(hospital);
    const e = corpo(esquemaCredenciamento, b);
    const documento = e.pessoa === 'fisica' ? so(e.cpf) : so(e.cnpj);
    const chave = e.chaveIdempotencia ?? null;
    const r = await this.portal
      .pedidoPublico(
        h,
        this.ip(req),
        documento,
        E.operadoraPortalPedidoEnviado.codigo,
        (c, trilha) =>
          this.porta.registrarCredenciamento(
            c,
            {
              ...e,
              cpf: e.pessoa === 'fisica' ? so(e.cpf) : null,
              cnpj: e.pessoa === 'juridica' ? so(e.cnpj) : null,
              cnes: pad(e.cnes, 7),
              cep: pad(e.cep, 8),
              detalhes: null,
              chaveIdempotencia: chave,
            },
            (x) => trilha(String(x.id), 'pedido_web_prestador'),
          ),
        {
          novo: (x) => !x.repetido,
          ...(chave === null
            ? {}
            : {
                jaRecebido: async (c: ContextoPorta) => {
                  const ja = await this.porta.credenciamentoPorChave(c, chave);
                  return ja ? { ...ja, repetido: true } : null;
                },
              }),
        },
      )
      .catch((x: unknown) => {
        if (x instanceof ErroProblema) throw x;
        throw problemaDoCadastro(x);
      });
    return {
      ok: true,
      numero: r.numero,
      mensagem: `Pedido de credenciamento ${r.numero} recebido. A operadora vai analisar e responder pelo e-mail informado.`,
    };
  }

  // ── Lado da operadora ───────────────────────────────────────────────────────────────────────

  private async exigir(req: RequisicaoAutorizada): Promise<SessaoCadastro> {
    const s = sessaoDe(req);
    await this.situacoes.exigir(
      { rede: s.rede, hospital: s.hospital, login: s.login, setor: req.sgh?.sessao.unidadeAtiva ?? null },
      CHAVE_OPERADORA_PORTAL_PRESTADOR,
    );
    return s;
  }

  private linha(s: SessaoCadastro, evento: string, operacao: string, tabela: string) {
    return (r: { id: number }) => linhaTrilha(s, evento, RECURSO, operacao, { tabela, id: String(r.id) });
  }

  private falha = (x: unknown): never => {
    throw problemaDoCadastro(x);
  };

  @Get(R.pedidos)
  @Permissao(PERM_LER)
  async pedidos(@Query() q: Record<string, string | undefined>, @Req() req: RequisicaoAutorizada) {
    const f = esquemaFiltro.safeParse(q ?? {});
    if (!f.success)
      throw new ErroProblema('entrada-invalida', 400, 'Parâmetros inválidos', 'Filtro inválido.');
    const s = await this.exigir(req);
    return {
      itens: await this.porta
        .pedidos(s.porta, f.data.situacao ? { situacao: f.data.situacao } : {})
        .catch(this.falha),
    };
  }

  @Post(R.decisao)
  @HttpCode(200)
  @Permissao(PERM_EDITAR)
  @AuditadoNoHandler('a decisão do pedido (pedido_web_prestador) com a trilha na mesma transação')
  async decidir(@Param('id') id: string, @Body() b: unknown, @Req() req: RequisicaoAutorizada) {
    const n = idRota(id);
    const e = corpo(esquemaDecisao, b);
    const s = await this.exigir(req);
    return this.porta
      .decidirPedido(
        s.porta,
        { id: n, versao: e.versao, acao: e.acao, motivo: e.motivo, analista: s.porta.usuario ?? null },
        this.linha(
          s,
          E.operadoraPortalPedidoDecidido.codigo,
          'operadora.portal-prestador.pedido.decidir',
          'pedido_web_prestador',
        ),
      )
      .catch(this.falha);
  }

  @Get(R.documentos)
  @Permissao(PERM_LER)
  async documentos(@Query() q: Record<string, string | undefined>, @Req() req: RequisicaoAutorizada) {
    const f = esquemaFiltroDocumentos.safeParse(q ?? {});
    if (!f.success)
      throw new ErroProblema('entrada-invalida', 400, 'Parâmetros inválidos', 'Filtro inválido.');
    const s = await this.exigir(req);
    return { itens: await this.porta.documentosDaFila(s.porta, f.data.situacao ?? null).catch(this.falha) };
  }

  @Get(R.arquivoDocumento)
  @Permissao(PERM_LER)
  @Header('cache-control', 'no-store')
  async arquivoDocumento(@Param('id') id: string, @Req() req: RequisicaoAutorizada) {
    const n = idRota(id);
    const s = await this.exigir(req);
    const a = await this.porta.conteudoDoDocumento(s.porta, n).catch(this.falha);
    if (!a) throw new ErroProblema('nao-encontrado', 404, 'Documento não encontrado');
    return { nome: a.nome, tipoMime: a.tipoMime, base64: a.conteudo.toString('base64') };
  }

  @Post(R.analiseDocumento)
  @HttpCode(200)
  @Permissao(PERM_EDITAR)
  @AuditadoNoHandler('a análise do documento (arquivo_enviado_prestador) com a trilha na mesma transação')
  async analisarDocumento(@Param('id') id: string, @Body() b: unknown, @Req() req: RequisicaoAutorizada) {
    const n = idRota(id);
    const e = corpo(esquemaAnaliseDocumento, b);
    const s = await this.exigir(req);
    return this.porta
      .analisarDocumento(
        s.porta,
        { id: n, versao: e.versao, acao: e.acao, motivo: e.motivo, analista: s.porta.usuario ?? null },
        this.linha(
          s,
          E.operadoraPortalDocumentoAnalisado.codigo,
          'operadora.portal-prestador.documento.analisar',
          'arquivo_enviado_prestador',
        ),
      )
      .catch(this.falha);
  }

  @Get(R.avisos)
  @Permissao(PERM_LER)
  async avisos(@Req() req: RequisicaoAutorizada) {
    const s = await this.exigir(req);
    return { itens: await this.porta.avisos(s.porta).catch(this.falha) };
  }

  @Post(R.avisos)
  @HttpCode(200)
  @Permissao(PERM_EDITAR)
  @AuditadoNoHandler('o aviso (aviso_portal_prestador) com a trilha na mesma transação')
  async publicar(@Body() b: unknown, @Req() req: RequisicaoAutorizada) {
    const e = corpo(esquemaAviso, b);
    const s = await this.exigir(req);
    return this.porta
      .publicarAviso(
        s.porta,
        { ...e, documento: null },
        this.linha(
          s,
          E.operadoraPortalAvisoPublicado.codigo,
          'operadora.portal-prestador.aviso.publicar',
          'aviso_portal_prestador',
        ),
      )
      .catch(this.falha);
  }

  @Post(R.retirarAviso)
  @HttpCode(200)
  @Permissao(PERM_EDITAR)
  @AuditadoNoHandler('a retirada do aviso (inativado, nunca apagado) com a trilha na mesma transação')
  async retirar(@Param('id') id: string, @Body() b: unknown, @Req() req: RequisicaoAutorizada) {
    const n = idRota(id);
    const e = corpo(esquemaVersao, b);
    const s = await this.exigir(req);
    return this.porta
      .retirarAviso(
        s.porta,
        { id: n, versao: e.versao },
        this.linha(
          s,
          E.operadoraPortalAvisoPublicado.codigo,
          'operadora.portal-prestador.aviso.retirar',
          'aviso_portal_prestador',
        ),
      )
      .catch(this.falha);
  }

  @Get(R.regras)
  @Permissao(PERM_LER)
  async regras(@Query('operadora') operadora: string | undefined, @Req() req: RequisicaoAutorizada) {
    const s = await this.exigir(req);
    return { itens: await this.porta.regras(s.porta, idRota(operadora ?? '')).catch(this.falha) };
  }

  @Post(R.regras)
  @HttpCode(200)
  @Permissao(PERM_EDITAR)
  @AuditadoNoHandler('a regra de arquivo (regra_arquivo_prestador) com a trilha na mesma transação')
  async incluirRegra(@Body() b: unknown, @Req() req: RequisicaoAutorizada) {
    const e = corpo(esquemaRegra, b);
    const s = await this.exigir(req);
    return this.porta
      .incluirRegra(
        s.porta,
        e,
        this.linha(
          s,
          E.operadoraPortalRegraArquivo.codigo,
          'operadora.portal-prestador.regra.incluir',
          'regra_arquivo_prestador',
        ),
      )
      .catch(this.falha);
  }

  @Post(R.inativarRegra)
  @HttpCode(200)
  @Permissao(PERM_EDITAR)
  @AuditadoNoHandler('a inativação da regra (nunca apagada) com a trilha na mesma transação')
  async inativarRegra(@Param('id') id: string, @Body() b: unknown, @Req() req: RequisicaoAutorizada) {
    const n = idRota(id);
    const e = corpo(esquemaVersao, b);
    const s = await this.exigir(req);
    return this.porta
      .inativarRegra(
        s.porta,
        { id: n, versao: e.versao },
        this.linha(
          s,
          E.operadoraPortalRegraArquivo.codigo,
          'operadora.portal-prestador.regra.inativar',
          'regra_arquivo_prestador',
        ),
      )
      .catch(this.falha);
  }
}
