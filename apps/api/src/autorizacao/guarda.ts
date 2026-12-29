// Guarda global de permissão (ficha do M06, regra 5 e 11): sessão → permissão, com as MESMAS regras CASL da
// tela (regrasDeAcesso de @sgh/dominio-acesso). Rota sem @Permissao nem @Publica é recusada (falha fechada).
// Os passos seguintes (escopo, categoria, vínculo) são do handler, pela `decidir` sobre o registro.
// Com a sessão real, todo método que muda estado exige o CSRF por token duplo (M05). A tentativa negada
// (sessão válida sem a permissão) vai à trilha própria, com resultado "falha".
import { type CanActivate, type ExecutionContext, Inject, Injectable, Optional } from '@nestjs/common';
import { Reflector } from '@nestjs/core';
import { EVENTOS_AUDITAVEIS, type Sessao } from '@sgh/contratos';
import { type AbilitySgh, abilityDaSessao, pode } from '@sgh/dominio-acesso';
import { executarComoPlataforma } from '@sgh/nucleo';
import { executarComo } from './como.js';
import { atoDePessoaDoHospital } from './plataforma.js';
import { ErroProblema } from '../problema.filter.js';
import {
  CHAVE_CONTA_PLATAFORMA,
  CHAVE_PERMISSAO,
  CHAVE_PERMISSAO_OU,
  CHAVE_PUBLICA,
  CHAVE_TROCA_SENHA,
} from './decoradores.js';
import { correlacaoDaRequisicao, estacaoDaRequisicao } from './estacao.js';
import {
  RESOLVEDOR_SESSAO,
  type RequisicaoComCabecalhos,
  type ResolvedorSessao,
} from './resolvedor-sessao.js';
import { AUDITORIA_COMO, REGISTRADOR_TRILHA } from './simbolos.js';
import type { RegistradorTrilha } from './trilha.js';
import { COOKIE_PLATAFORMA, COOKIE_PLATAFORMA_DEV, lerCookie } from '../sessao/cookies.js';
import { ErroSessao } from '../sessao/servico-sessao.js';

/** ADR 0021: a escrita recusada antes do handler, numa sessão "como", vai à auditoria como "blocked". */
export interface AuditoriaComoBloqueio {
  registrarBloqueada(
    como: NonNullable<RequisicaoComCabecalhos['sghComo']>,
    metodo: string,
    caminho: string,
    http: number,
  ): Promise<void>;
}

const semAtos = new WeakMap<readonly string[], readonly string[]>();
/** As permissões sem os atos de pessoa do hospital, filtradas uma vez por lista (a do administrador é grande). */
function semAtosDePessoa(permissoes: readonly string[]): readonly string[] {
  let r = semAtos.get(permissoes);
  if (!r) {
    r = permissoes.filter((x) => !atoDePessoaDoHospital(x));
    semAtos.set(permissoes, r);
  }
  return r;
}

export interface AutorizacaoDaRequisicao {
  readonly sessao: Sessao;
  readonly real: boolean;
  readonly ability: AbilitySgh;
  readonly permissao: string;
  /** Login do administrador da plataforma (a sessão opera pela conta técnica do cliente). */
  readonly plataforma?: string;
}

/** Alvo do evento auditado, informado pelo handler ao interceptor do @Auditar (só identificadores). */
export interface AlvoAuditado {
  readonly paciente?: number;
  readonly atendimento?: number;
  readonly tabelaAlvo?: string;
  readonly idAlvo?: string;
  /** M11: chave natural sem dado pessoal (ex.: o tipo da busca e a quantidade de resultados). */
  readonly chaveNaturalAlvo?: string;
}

export type RequisicaoAutorizada = RequisicaoComCabecalhos & {
  sgh?: AutorizacaoDaRequisicao;
  sghAlvo?: AlvoAuditado;
};

const METODOS_SEGUROS = new Set(['GET', 'HEAD', 'OPTIONS']);

/** O cookie da sessão da conta da plataforma (com ou sem o prefixo __Host-); quem confere a sessão é o handler. */
function temCookieConta(req: RequisicaoComCabecalhos): boolean {
  const c = req.headers['cookie'];
  const cab = Array.isArray(c) ? c.join('; ') : c;
  return !!(lerCookie(cab, COOKIE_PLATAFORMA) || lerCookie(cab, COOKIE_PLATAFORMA_DEV));
}

@Injectable()
export class GuardaPermissao implements CanActivate {
  constructor(
    @Inject(Reflector) private readonly reflector: Reflector,
    @Inject(RESOLVEDOR_SESSAO) private readonly resolvedor: ResolvedorSessao,
    @Inject(REGISTRADOR_TRILHA) private readonly trilha: RegistradorTrilha | null,
    @Optional() @Inject(AUDITORIA_COMO) private readonly auditoriaComo: AuditoriaComoBloqueio | null = null,
  ) {}

  async canActivate(contexto: ExecutionContext): Promise<boolean> {
    const alvos = [contexto.getHandler(), contexto.getClass()];
    if (this.reflector.getAllAndOverride<string>(CHAVE_PUBLICA, alvos)) return true;
    const permissao = this.reflector.getAllAndOverride<string>(CHAVE_PERMISSAO, alvos);
    if (!permissao) throw new ErroProblema('sem-permissao', 403, 'Rota sem permissão declarada');
    const alternativas = this.reflector.getAllAndOverride<readonly string[]>(CHAVE_PERMISSAO_OU, alvos) ?? [];
    const naTroca = !!this.reflector.getAllAndOverride<string>(CHAVE_TROCA_SENHA, alvos);
    const req = contexto.switchToHttp().getRequest<RequisicaoAutorizada>();
    if (this.reflector.getAllAndOverride<string>(CHAVE_CONTA_PLATAFORMA, alvos) && temCookieConta(req))
      return this.comContaPlataforma(req, permissao, alternativas);
    // Erro do serviço de sessão (banco, armazém, guarda do "como"): 503, nunca libera (falha fechada).
    const r = await this.resolvedor.resolver(req).catch((e: unknown) => {
      if (e instanceof ErroSessao && e.tipo === 'indisponivel')
        throw new ErroProblema('indisponivel', 503, 'Serviço indisponível', e.detalhe);
      throw e;
    });
    if (!r) throw new ErroProblema('nao-autenticado', 401, 'Sessão necessária', 'Entre para continuar.');
    if (r.como) {
      req.sghComo = r.como;
      const c = r.como;
      try {
        // Marcada como o interceptor marca o handler: a negação gravada aqui vai à trilha com a origem
        // do ator real (conta e sessão de suporte), não só com o alvo.
        return await executarComo(
          { sessao: c.sessao, atorTipo: c.atorTipo, idConta: c.idConta, alvo: c.alvoLogin, acao: null },
          () => this.conferir(req, r, permissao, alternativas, naTroca),
        );
      } catch (e) {
        const metodo = (req.method ?? 'GET').toUpperCase();
        if (!METODOS_SEGUROS.has(metodo) && e instanceof ErroProblema)
          await this.auditoriaComo?.registrarBloqueada(
            r.como,
            metodo,
            (req.url ?? '').split(/[?#]/)[0]?.slice(0, 300) ?? '',
            e.getStatus(),
          );
        throw e;
      }
    }
    const conferir = () => this.conferir(req, r, permissao, alternativas, naTroca);
    return r.plataforma ? executarComoPlataforma({ login: r.plataforma }, conferir) : conferir();
  }

  private async conferir(
    req: RequisicaoAutorizada,
    r: { sessao: Sessao; real: boolean; plataforma?: string },
    permissao: string,
    alternativas: readonly string[] = [],
    naTroca = false,
  ): Promise<boolean> {
    const a = await this.avaliar(req, r, permissao, alternativas, naTroca);
    if (a === 'bloqueada')
      throw new ErroProblema('sessao-bloqueada', 423, 'Sessão bloqueada', 'Confirme a senha para continuar.');
    if (a === 'csrf') throw new ErroProblema('sem-permissao', 403, 'Requisição não autenticada (CSRF)');
    if (a === 'troca-pendente')
      throw new ErroProblema(
        'troca-senha-pendente',
        403,
        'Troca de senha pendente',
        'Escolha uma senha nova para continuar.',
      );
    if (a === 'sem-permissao') {
      await this.registrarNegacao(req, r.sessao, permissao);
      if (r.plataforma && atoDePessoaDoHospital(permissao))
        throw new ErroProblema(
          'sem-permissao',
          403,
          'Ato de um profissional do hospital',
          'O administrador da plataforma não tem registro profissional nem assinatura no hospital. Entre com a conta de quem realiza este registro.',
        );
      throw new ErroProblema('sem-permissao', 403, 'Sem permissão', 'Seu perfil não permite esta ação.');
    }
    req.sgh = a;
    return true;
  }

  /** A sessão do hospital passa (bloqueio, CSRF nas escritas da sessão real, permissão)? Sem efeito colateral. */
  private async avaliar(
    req: RequisicaoAutorizada,
    r: { sessao: Sessao; real: boolean; plataforma?: string },
    permissao: string,
    alternativas: readonly string[],
    naTroca = false,
  ): Promise<AutorizacaoDaRequisicao | 'bloqueada' | 'csrf' | 'sem-permissao' | 'troca-pendente'> {
    if (r.sessao.bloqueada) return 'bloqueada';
    if (r.real && !METODOS_SEGUROS.has((req.method ?? 'GET').toUpperCase()))
      if (!(await this.resolvedor.csrfConfere(req))) return 'csrf';
    // Escrita do administrador da plataforma: tudo, menos os atos de um profissional ou da própria pessoa.
    const escrita = !METODOS_SEGUROS.has((req.method ?? 'GET').toUpperCase());
    const permissoes = r.plataforma && escrita ? semAtosDePessoa(r.sessao.permissoes) : r.sessao.permissoes;
    const ability = abilityDaSessao(permissoes, r.sessao.escopos);
    // A declarada ou, se a rota tiver (@PermissaoOu), uma das alternativas: vale a primeira que a sessão tiver.
    const valeu = pode(ability, permissao) ? permissao : alternativas.find((x) => pode(ability, x));
    if (!valeu) return 'sem-permissao';
    // Entrou com a senha do sistema anterior: até trocar, só as rotas @LiberadaNaTrocaDeSenha (a troca e a política;
    // as rotas @Publica da própria sessão, como ler a sessão e sair, não passam por aqui). PIN e troca rápida, que têm
    // a mesma permissão, ficam fora. Sem a troca disponível por aqui, nada é travado.
    if (r.sessao.trocaSenha === 'senha-migrada' && r.sessao.trocaSenhaPeloNovo !== false && !naTroca)
      return 'troca-pendente';
    return {
      sessao: r.sessao,
      real: r.real,
      ability,
      permissao: valeu,
      ...(r.plataforma ? { plataforma: r.plataforma } : {}),
    };
  }

  /**
   * @AceitaContaPlataforma com o cookie da conta (ADR 0021): a sessão do hospital (sem "como") vale se passar
   * inteira; senão a requisição segue SEM req.sgh e o handler confere a conta da plataforma (papel, CSRF próprio),
   * respondendo 401/403 ele mesmo. Nada vai à trilha de negação aqui: quem decide a recusa é o handler.
   */
  private async comContaPlataforma(
    req: RequisicaoAutorizada,
    permissao: string,
    alternativas: readonly string[],
  ): Promise<boolean> {
    const r = await this.resolvedor.resolver(req).catch(() => null);
    if (r && !r.como) {
      const a = await this.avaliar(req, r, permissao, alternativas);
      if (typeof a !== 'string') req.sgh = a;
    }
    return true;
  }

  private async registrarNegacao(req: RequisicaoAutorizada, sessao: Sessao, permissao: string) {
    if (!this.trilha) return;
    await this.trilha
      .registrar({
        evento: EVENTOS_AUDITAVEIS.permissaoNegada.codigo,
        rede: sessao.rede ?? '',
        hospital: sessao.estabelecimentoAtivo ?? '',
        usuario: sessao.usuario.login ?? sessao.usuario.id,
        estacao: estacaoDaRequisicao(req),
        correlacao: correlacaoDaRequisicao(req, 'negada'),
        recurso: permissao.slice(0, 80),
        resultado: 'falha',
      })
      .catch(() => undefined);
  }
}
