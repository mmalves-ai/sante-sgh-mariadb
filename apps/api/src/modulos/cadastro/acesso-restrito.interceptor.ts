// Filtro comum do paciente com acesso restrito (F8, 02-CAD linha 10) nas leituras e gravações clínicas de todos os
// módulos: prontuário (PEP), enfermagem, SADT, internação (internacao/*, internacoes, documentos-internacao), cirurgia,
// farmácia e nutrição. O paciente sai do parâmetro da rota, da consulta ou (nas gravações) do corpo: o paciente direto
// (`p`, `paciente`...) ou um recurso que leva a ele (atendimento, internação, agendamento e ato cirúrgico), pelas chaves
// comuns ou pelo resolvedor declarado da rota (RESOLVEDORES_DE_ROTA); depois do método, o paciente que a rota declarou
// para a trilha (req.sghAlvo) também é conferido antes de a resposta sair. Toda rota assim passa
// pela decisão do domínio (decidirAcessoRestrito): com marca viva, só o liberado nominal, quem atende o paciente agora ou
// a quebra de vidro vigente; o resto recebe 403 `sem-vinculo` com o código `paciente-restrito` (com a oferta da quebra de vidro quando a marca a
// admite) e a tentativa vai à trilha. Falha fechada: sem poder decidir (banco fora), 503 e nada mostrado.
// Sem marca no paciente (o caso comum), uma só leitura indexada. Rotas sem paciente (catálogos, listas gerais) seguem.
// Nas leituras (GET), o nome dos pacientes marcados que a resposta mostra (listas e painéis: censo, mapa de leitos,
// central de comando, mapa cirúrgico, etiquetas) sai pela exibição da marca (iniciais, pseudônimo ou oculto), pela porta
// comum exibicoesRestritas + mascararNomesRestritos; só o paciente cujo prontuário a rota abriu e a decisão liberou
// aparece por inteiro. Falha fechada também aqui: sem conferir, 503.
// Em toda gravação as escritas ficam retidas numa transação (retenção do núcleo) que só confirma depois que o paciente
// declarado (sghAlvo) é liberado — inclusive quando ele difere do conferido antes do método; negado, nada fica gravado
// e a tentativa vai à trilha, fora da transação desfeita (C2-011). Se a confirmação falha depois de um banco já
// confirmado, a resposta diz "gravação incompleta" e o fato vai à trilha.
import {
  type CallHandler,
  type ExecutionContext,
  Inject,
  Injectable,
  type NestInterceptor,
  Optional,
} from '@nestjs/common';
import { EVENTOS_AUDITAVEIS } from '@sgh/contratos';
import { acessoRestritoPermite, mascararNomesRestritos, pacientesNaResposta } from '@sgh/dominio-cadastro';
import { PATH_METADATA } from '@nestjs/common/constants';
import { abrirRetencao, ErroGravacaoIncompleta, foraDaRetencao, type RetencaoEscritas } from '@sgh/nucleo';
import { catchError, finalize, from, Observable, switchMap, throwError } from 'rxjs';
import { REGISTRADOR_TRILHA } from '../../autorizacao/auditoria.interceptor.js';
import { correlacaoDaRequisicao, estacaoDaRequisicao } from '../../autorizacao/estacao.js';
import type { RequisicaoAutorizada } from '../../autorizacao/guarda.js';
import type { RegistradorTrilha } from '../../autorizacao/trilha.js';
import { ErroProblema } from '../../problema.filter.js';
import {
  ACESSO_RESTRITO,
  type AcessoRestritoProprio,
  type DecisaoRestrito,
} from './acesso-restrito-proprio.js';
import { ROTAS_DO_REGISTRO, type ResolvedorDeRota } from './resolvedores/index.js';

/** Módulos clínicos cujas rotas por paciente passam pelo filtro (prefixo do controller). */
export const MODULOS_CLINICOS_RESTRITOS = [
  'pep',
  'enfermagem',
  'sadt',
  'internacao',
  'internacoes',
  'documentos-internacao',
  'cirurgia',
  'farmacia',
  'nutricao',
] as const;
// O prefixo global é /api; os controllers declarados com 'api/sadt/...' ficam em /api/api/sadt (também cobertos).
const CAMINHO_CLINICO = new RegExp(`^/api/(?:api/)?(?:${MODULOS_CLINICOS_RESTRITOS.join('|')})(?:/|$)`);

/**
 * O que identifica o paciente na rota: ele mesmo ou um recurso clínico que tem o paciente — os 4 de base ou um tipo do
 * registro dos resolvedores (./resolvedores, validado ao carregar; tipo desconhecido na porta: 503, falha fechada).
 */
export type RecursoPaciente = string;
/** Parâmetros (rota, consulta e corpo) com o mesmo sentido em todas as rotas clínicas. */
export const CHAVES_ALVO: Readonly<Record<string, 'paciente' | RecursoPaciente>> = {
  p: 'paciente',
  paciente: 'paciente',
  idPaciente: 'paciente',
  pacienteId: 'paciente',
  atendimento: 'atendimento',
  idAtendimento: 'atendimento',
  atendimentoId: 'atendimento',
  atd: 'atendimento',
  internacao: 'internacao',
  internacaoId: 'internacao',
  int: 'internacao',
  agenda: 'agendamento-cirurgico',
  agendamentoCirurgico: 'agendamento-cirurgico',
  ato: 'ato-cirurgico',
  atoCirurgico: 'ato-cirurgico',
};
/**
 * Resolvedor declarado por rota: o parâmetro genérico (:id, :reg) que, nesta rota, é um recurso com paciente. Os de
 * base aqui; os dos módulos no registro (./resolvedores, um arquivo por fatia).
 */
export const RESOLVEDORES_DE_ROTA: readonly ResolvedorDeRota[] = [
  { rota: /^\/api\/internacoes\/:reg(?:\/|$)/, param: 'reg', recurso: 'internacao' },
  { rota: /^\/api\/documentos-internacao\/internacao\/:reg(?:\/|$)/, param: 'reg', recurso: 'internacao' },
  { rota: /^\/api\/cirurgia\/agendamentos\/:id(?:\/|$)/, param: 'id', recurso: 'agendamento-cirurgico' },
  { rota: /^\/api\/cirurgia\/atos\/:id(?:\/|$)/, param: 'id', recurso: 'ato-cirurgico' },
  ...ROTAS_DO_REGISTRO,
];

export interface AlvoRequisicao {
  paciente: number | null;
  recurso: { tipo: RecursoPaciente; id: number } | null;
}

const idValido = (v: unknown): number | null => {
  const s = Array.isArray(v) ? v[0] : v;
  return typeof s === 'string' && /^\d{1,15}$/.test(s) && Number(s) > 0
    ? Number(s)
    : typeof s === 'number' && Number.isSafeInteger(s) && s > 0
      ? s
      : null;
};

/**
 * O paciente (ou o recurso que leva a ele) que a requisição traz: pelo resolvedor declarado da rota, pelos parâmetros
 * da rota, pela consulta e, nas gravações, pelo corpo. O paciente direto vence o recurso.
 */
export function alvoDaRequisicao(req: {
  rota?: string;
  method?: string;
  params?: Record<string, unknown>;
  query?: Record<string, unknown>;
  body?: unknown;
}): AlvoRequisicao {
  const corpo =
    req.method && req.method !== 'GET' && req.body && typeof req.body === 'object' && !Array.isArray(req.body)
      ? (req.body as Record<string, unknown>)
      : {};
  const fontes = [req.params ?? {}, req.query ?? {}, corpo];
  let recurso: AlvoRequisicao['recurso'] = null;
  for (const r of RESOLVEDORES_DE_ROTA)
    if (req.rota && r.rota.test(req.rota)) {
      const v = idValido(req.params?.[r.param]);
      if (v !== null) recurso = { tipo: r.recurso, id: v };
    }
  for (const f of fontes)
    for (const [k, tipo] of Object.entries(CHAVES_ALVO)) {
      const v = idValido(f[k]);
      if (v === null) continue;
      if (tipo === 'paciente') return { paciente: v, recurso: null };
      recurso ??= { tipo, id: v };
    }
  return { paciente: null, recurso };
}

const juntar = (...partes: unknown[]): string =>
  `/${partes
    .flatMap((x) => (Array.isArray(x) ? x.slice(0, 1) : [x]))
    .filter((x): x is string => typeof x === 'string' && x.length > 0)
    .map((x) => x.replace(/^\/+|\/+$/g, ''))
    .filter(Boolean)
    .join('/')}`;

/** O modelo da rota (com o prefixo global), pelos metadados do controller e do método. */
export function rotaDoContexto(contexto: ExecutionContext): string | null {
  try {
    const c = Reflect.getMetadata(PATH_METADATA, contexto.getClass()) as unknown;
    const h = Reflect.getMetadata(PATH_METADATA, contexto.getHandler()) as unknown;
    return c === undefined && h === undefined ? null : juntar('api', c, h);
  } catch {
    return null;
  }
}

export const caminhoClinico = (url: string): boolean => CAMINHO_CLINICO.test(url.split('?')[0] ?? '');

@Injectable()
export class InterceptadorAcessoRestrito implements NestInterceptor {
  constructor(
    @Optional() @Inject(ACESSO_RESTRITO) private readonly porta: AcessoRestritoProprio | null = null,
    @Optional() @Inject(REGISTRADOR_TRILHA) private readonly trilha: RegistradorTrilha | null = null,
  ) {}

  intercept(contexto: ExecutionContext, proximo: CallHandler): Observable<unknown> {
    if (contexto.getType() !== 'http' || !this.porta) return proximo.handle();
    const req = contexto
      .switchToHttp()
      .getRequest<RequisicaoAutorizada & { originalUrl?: string; route?: { path?: unknown } }>();
    const a = req.sgh;
    const rota = rotaDoContexto(contexto) ?? (typeof req.route?.path === 'string' ? req.route.path : null);
    if (!a || !caminhoClinico(rota ?? req.originalUrl ?? req.url ?? '')) return proximo.handle();
    const alvo = alvoDaRequisicao({
      ...(req as unknown as Parameters<typeof alvoDaRequisicao>[0]),
      rota: rota ?? '',
    });
    const antes =
      alvo.paciente === null && alvo.recurso === null ? Promise.resolve(null) : this.conferir(req, alvo);
    const metodo = ((req as { method?: string }).method ?? 'GET').toUpperCase();
    const gravacao = !['GET', 'HEAD', 'OPTIONS'].includes(metodo);
    // Depois do método: o paciente que a própria rota declarou para a trilha (req.sghAlvo) passa pela mesma decisão,
    // o que cobre a leitura por um id que só o serviço resolve; negado, a resposta não sai.
    // Toda gravação (C2-011): as escritas do método ficam retidas numa transação que só confirma depois que o paciente
    // declarado (sghAlvo) passa pela decisão — também quando ele não é o conferido antes do método; negado, tudo é
    // desfeito (nada fica no prontuário restrito) e a tentativa vai à trilha, gravada fora da transação desfeita.
    return from(antes).pipe(
      switchMap((conferido) => {
        const retencao = gravacao ? abrirRetencao() : null;
        const metodo$ = retencao
          ? new Observable<unknown>((assinante) =>
              retencao.rodar(() => proximo.handle().subscribe(assinante)),
            )
          : proximo.handle();
        return metodo$.pipe(
          switchMap((resposta) => from(this.depois(req, resposta, conferido, retencao))),
          catchError((erro: unknown) =>
            retencao
              ? from(retencao.desfazer().catch(() => undefined)).pipe(switchMap(() => throwError(() => erro)))
              : throwError(() => erro),
          ),
          finalize(() => {
            // Sem resposta (cancelada): nada retido fica.
            if (retencao?.aberta) void retencao.desfazer().catch(() => undefined);
          }),
        );
      }),
    );
  }

  /** Depois do método: confere o paciente declarado (sghAlvo) e, na gravação retida, confirma ou desfaz. */
  private async depois(
    req: RequisicaoAutorizada,
    resposta: unknown,
    conferido: number | null,
    retencao: RetencaoEscritas | null,
  ): Promise<unknown> {
    const depois = idValido(req.sghAlvo?.paciente);
    const liberado = depois ?? conferido;
    if (depois !== null && depois !== conferido) {
      const r = await this.decidirPaciente(req, depois);
      if (r.negada) {
        // Primeiro desfaz (nada fica, travas soltas); depois a trilha da tentativa, fora da retenção.
        await retencao?.desfazer().catch(() => undefined);
        await this.negar(req, depois, r.negada);
      }
    }
    if (retencao) {
      try {
        await retencao.confirmar();
      } catch (erro) {
        if (erro instanceof ErroGravacaoIncompleta) await this.incompleta(req, liberado, erro);
        throw new ErroProblema(
          'indisponivel',
          503,
          'Gravação não confirmada',
          'Não foi possível confirmar a gravação; nada foi gravado.',
        );
      }
    }
    return this.mascarar(req, resposta, liberado);
  }

  /** Parte da gravação ficou (um banco confirmou, outro não): a trilha registra e a resposta diz isso. */
  private async incompleta(
    req: RequisicaoAutorizada,
    paciente: number | null,
    erro: ErroGravacaoIncompleta,
  ): Promise<never> {
    const a = req.sgh!;
    await foraDaRetencao(() =>
      this.trilha?.registrar({
        evento: EVENTOS_AUDITAVEIS.gravacaoIncompleta.codigo,
        rede: a.sessao.rede ?? '',
        hospital: a.sessao.estabelecimentoAtivo ?? '',
        usuario: a.sessao.usuario.login ?? a.sessao.usuario.id,
        estacao: estacaoDaRequisicao(req).slice(0, 80),
        correlacao: correlacaoDaRequisicao(req, 'gravacao-incompleta').slice(0, 64),
        recurso: 'cadastro.acessoRestrito',
        resultado: 'falha',
        ...(paciente !== null ? { paciente } : {}),
        tabelaAlvo: req.sghAlvo?.tabelaAlvo ?? 'retencao_escritas',
        ...(req.sghAlvo?.idAlvo ? { idAlvo: req.sghAlvo.idAlvo } : {}),
        chaveNaturalAlvo: `gravacao-incompleta:${erro.confirmados.length}/${erro.confirmados.length + erro.falhos.length}`,
      }),
    )?.catch(() => undefined);
    throw new ErroProblema(
      'erro-interno',
      500,
      'Gravação incompleta',
      'A gravação foi confirmada só em parte: confira o registro antes de repetir. O fato ficou na trilha.',
    );
  }

  /** Nas leituras, o nome dos pacientes marcados pela exibição da marca (o liberado pela rota fica por inteiro). */
  private async mascarar(
    req: RequisicaoAutorizada,
    resposta: unknown,
    liberado: number | null,
  ): Promise<unknown> {
    if ((req as { method?: string }).method !== 'GET') return resposta;
    const ids = pacientesNaResposta(resposta).filter((p) => p !== liberado);
    if (!ids.length) return resposta;
    let exibicoes;
    try {
      exibicoes = await this.porta!.exibicoesRestritas(req.sgh!.sessao.estabelecimentoAtivo ?? '', ids);
    } catch {
      throw new ErroProblema(
        'indisponivel',
        503,
        'Acesso restrito não conferido',
        'Não foi possível conferir como o nome dos pacientes aparece; nada foi mostrado.',
      );
    }
    return mascararNomesRestritos(resposta, exibicoes, liberado);
  }

  /** Decide pelo paciente do alvo; devolve o paciente conferido (null: o recurso não leva a paciente nenhum). */
  private async conferir(req: RequisicaoAutorizada, alvo: AlvoRequisicao): Promise<number | null> {
    let paciente = alvo.paciente;
    if (paciente === null && alvo.recurso !== null) {
      try {
        paciente = await this.porta!.pacienteDoRecurso(alvo.recurso.tipo, alvo.recurso.id);
      } catch {
        throw this.semDecisao();
      }
    }
    if (paciente === null) return null;
    const r = await this.decidirPaciente(req, paciente);
    if (r.negada) await this.negar(req, paciente, r.negada);
    return paciente;
  }

  private semDecisao(): ErroProblema {
    return new ErroProblema(
      'indisponivel',
      503,
      'Acesso restrito não conferido',
      'Não foi possível conferir a restrição de acesso do paciente; nada foi mostrado.',
    );
  }

  /** A decisão do domínio para o paciente; `negada` traz a decisão quando ela não libera. Sem decidir, 503. */
  private async decidirPaciente(
    req: RequisicaoAutorizada,
    paciente: number,
  ): Promise<{ negada: DecisaoRestrito | null }> {
    const a = req.sgh!;
    let decisao: DecisaoRestrito;
    try {
      decisao = await this.porta!.decidir({
        hospital: a.sessao.estabelecimentoAtivo ?? '',
        login: a.sessao.usuario.login ?? a.sessao.usuario.id,
        paciente,
        plataforma: a.sessao.usuario.ator === 'plataforma',
      });
    } catch {
      throw this.semDecisao();
    }
    return { negada: acessoRestritoPermite(decisao.desfecho) ? null : decisao };
  }

  /** A tentativa negada vai à trilha (fora de qualquer retenção: não se desfaz) e sai o 403. */
  private async negar(req: RequisicaoAutorizada, paciente: number, decisao: DecisaoRestrito): Promise<never> {
    const a = req.sgh!;
    await foraDaRetencao(() =>
      this.trilha?.registrar({
        evento: EVENTOS_AUDITAVEIS.permissaoNegada.codigo,
        rede: a.sessao.rede ?? '',
        hospital: a.sessao.estabelecimentoAtivo ?? '',
        usuario: a.sessao.usuario.login ?? a.sessao.usuario.id,
        estacao: estacaoDaRequisicao(req).slice(0, 80),
        correlacao: correlacaoDaRequisicao(req, 'paciente-restrito').slice(0, 64),
        recurso: 'cadastro.acessoRestrito',
        resultado: 'falha',
        paciente,
        tabelaAlvo: 'paciente_acesso_restrito',
        idAlvo: String(decisao.marcas[0] ?? paciente),
        chaveNaturalAlvo: `paciente-restrito:${decisao.desfecho}`,
      }),
    )?.catch(() => undefined);
    // O tipo é o da falta de vínculo: a tela do prontuário já oferece a quebra de vidro nele; o código distingue.
    throw new ErroProblema(
      'sem-vinculo',
      403,
      'Paciente com acesso restrito',
      decisao.desfecho === 'quebra-de-vidro'
        ? 'O prontuário deste paciente só abre para os profissionais liberados e para quem o atende agora. Em emergência, use a quebra de vidro.'
        : 'O prontuário deste paciente só abre para os profissionais liberados e para quem o atende agora.',
      { quebraDeVidro: decisao.desfecho === 'quebra-de-vidro', codigo: 'paciente-restrito' },
    );
  }
}
