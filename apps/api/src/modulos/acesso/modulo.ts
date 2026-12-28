// Módulo do acesso (F2.2, onda 2): o saneamento dos perfis de acesso amplo e, com a fonte da gestão, o provisionamento
// pelo RH e o "aplicar acessos de um usuário-modelo". Com o núcleo, a porta e o executor próprios (MariaDB pelo
// @sgh/nucleo); sem núcleo, a porta sintética só em dev/ci; fora disso, nada do saneamento é montado e a rota responde
// 503 pelo próprio controlador (falha fechada) — a mesma regra do F2-L.
// A fonte da gestão (FONTE_GESTAO) é a do lote da gestão do acesso (gestao-fonte-propria.ts com o núcleo; a de memória
// em dev/ci sem núcleo): sem nenhuma das duas, os controladores do RH e do usuário-modelo não são montados.
// Integração da onda 2 (ondas finais): com a fonte da gestão, também a gestão, a recertificação, os pedidos de acesso,
// a consulta do acesso, a comunicação (mensagens, comunicados, avisos), as contas dormentes e o conselho; a identidade
// (segundo fator) pela porta própria; as contas do banco pela porta própria. O acesso de emergência ("quebra de vidro")
// com o registro próprio (banco do cliente) ou em memória (dev/ci); o alerta ao Auditor e o registro são exportados às
// guardas do prontuário; o vínculo assistencial é o do módulo do prontuário.
import { chaveMestra, formulasSenhaMigrada } from '@sgh/dominio-acesso';
import { randomBytes } from 'node:crypto';
import type { DynamicModule, Provider, Type } from '@nestjs/common';
import { logger } from '../../logger.js';
import { fontesSinteticas } from '../../sessao/montar.js';
import { ligarMapaEstabelecimentos } from '../cadastro/contexto-nucleo.js';
import { FONTE_CONFIGURACAO, type FonteConfiguracao } from '../config/configuracao-fonte.js';
import type { ContextoModulo } from '../registro.js';
import { ALERTA_AUDITOR, type AlertaAuditor, alertaAuditorDoAmbiente } from './alerta.js';
import { AvisosClinicosController } from './avisos-clinicos.controller.js';
import { EntradaOidc } from './entrada-oidc.js';
import { ENTRADA_OIDC, ProvedorIdentidadeController } from './provedor-identidade.controller.js';
import { PORTA_PROVEDOR_IDENTIDADE, PortaProvedorIdentidadePropria } from './provedor-identidade-propria.js';
import { senhaDoCofreDoAmbiente } from '../administracao/email-teste-conexao.js';
import { PORTA_AVISOS_CLINICOS, PortaAvisosClinicosPropria } from './avisos-clinicos-propria.js';
import { parteComunicacaoDoAcesso } from './comunicacao-modulo.js';
import { ConsultaAcessoController } from './consulta.controller.js';
import { ContasBancoController } from './contas-banco/contas-banco.controller.js';
import type { PortaContasBanco } from './contas-banco/porta.js';
import { PORTA_CONTAS_BANCO } from './contas-banco/porta.js';
import { PortaContasBancoMemoria } from './contas-banco/porta-memoria.js';
import {
  contasSghDoAmbiente,
  PortaContasBancoPropria,
  portaContasBancoIndisponivel,
} from './contas-banco/porta-propria.js';
import {
  EmergenciaController,
  REGISTRO_EMERGENCIA,
  type RegistroEmergencia,
  RegistroEmergenciaMemoria,
  RegistroEmergenciaPropria,
} from './emergencia.controller.js';
import { GestaoAcessoController } from './gestao.controller.js';
import { FONTE_GESTAO, type FonteGestao, fonteGestaoMemoria } from './gestao-fonte.js';
import { IdentidadeController, SERVICO_IDENTIDADE } from './identidade/identidade.controller.js';
import { PortaIdentidadePropria } from './identidade/porta-identidade-propria.js';
import { portaIdentidadeSintetica } from './identidade/porta-identidade-sintetica.js';
import { type PortaIdentidade, ServicoIdentidade } from './identidade/servico-identidade.js';
import { NUCLEO_ACESSO } from './legado-acesso.js';
import { PedidosAcessoController, PedidosAcessoGestaoController } from './pedido-acesso.controller.js';
import { RecertificacaoController } from './recertificacao.controller.js';
import { fonteGestaoPropria } from './gestao-fonte-propria.js';
import { PinGestaoController } from './pin-gestao.controller.js';
import { RhAcessoController } from './rh.controller.js';
import { administradoresMaximoPelaConfiguracao } from './saneamento/parametro.js';
import type { PortaSaneamento } from './saneamento/porta.js';
import { ExecutorSaneamentoProprio, PortaSaneamentoPropria } from './saneamento/porta-propria.js';
import { ExecutorSaneamentoSintetico, PortaSaneamentoSintetica } from './saneamento/porta-sintetica.js';
import { SaneamentoController, SERVICO_SANEAMENTO } from './saneamento/saneamento.controller.js';
import { type ExecutorSaneamento, ServicoSaneamento } from './saneamento/servico.js';
import { UsuarioModeloController } from './usuario-modelo.controller.js';

export interface OpcoesModuloAcesso {
  /** Testes: a porta do saneamento já montada. */
  readonly saneamento?: PortaSaneamento;
  /** Testes: o executor da aplicação do saneamento (null: sem gravação). */
  readonly executorSaneamento?: ExecutorSaneamento | null;
  /** A fonte da gestão do acesso (montagem do integrador ou testes). */
  readonly fonteGestao?: FonteGestao;
  /** Testes: o alerta ao Auditor do acesso de emergência. */
  readonly alertaAuditor?: AlertaAuditor;
}

/** A porta e o executor do saneamento pela regra do módulo. */
export async function saneamentoDoModulo(
  ctx: ContextoModulo,
  opcoes: OpcoesModuloAcesso = {},
): Promise<{ porta: PortaSaneamento | null; executor: ExecutorSaneamento | null }> {
  const cliente = ctx.configuracao.clientePadrao;
  if (opcoes.saneamento) return { porta: opcoes.saneamento, executor: opcoes.executorSaneamento ?? null };
  if (ctx.nucleo && cliente) {
    await ligarMapaEstabelecimentos(cliente, ctx.nucleo);
    return {
      porta: new PortaSaneamentoPropria(ctx.nucleo, cliente),
      executor: opcoes.executorSaneamento ?? new ExecutorSaneamentoProprio(ctx.nucleo, cliente),
    };
  }
  // Dev/ci sem núcleo: o plano em memória e a aplicação sobre o mesmo estado sintético do acesso.
  if (!ctx.nucleo && fontesSinteticas(ctx.env))
    return {
      porta: new PortaSaneamentoSintetica(),
      executor:
        opcoes.executorSaneamento !== undefined
          ? opcoes.executorSaneamento
          : new ExecutorSaneamentoSintetico(),
    };
  return { porta: null, executor: null };
}

/** O leitor do cofre para o segredo do cliente OpenID (sem cofre configurado: só clientes públicos com PKCE). */
function cofreDaEntrada(env: ContextoModulo['env']) {
  try {
    return senhaDoCofreDoAmbiente(env);
  } catch {
    return null;
  }
}

export async function moduloAcesso(
  ctx: ContextoModulo,
  opcoes: OpcoesModuloAcesso = {},
): Promise<DynamicModule> {
  const { porta, executor } = await saneamentoDoModulo(ctx, opcoes);
  const servico: Provider = {
    provide: SERVICO_SANEAMENTO,
    inject: [{ token: FONTE_CONFIGURACAO, optional: true }],
    useFactory: (configuracao: FonteConfiguracao | null | undefined) =>
      porta
        ? new ServicoSaneamento({
            porta,
            executor,
            administradoresMaximo: administradoresMaximoPelaConfiguracao(() => configuracao ?? null),
            invalidar: async (rede, hospital, login) => {
              const a = ctx.servico?.servicoAutorizacao;
              if (!a) return;
              await (login ? a.invalidar(rede, hospital, login) : a.invalidarEstabelecimento(rede, hospital));
            },
          })
        : null,
  };
  const cliente = ctx.configuracao.clientePadrao;
  const gestao =
    opcoes.fonteGestao ??
    (ctx.nucleo && cliente
      ? fonteGestaoPropria(ctx.nucleo, cliente)
      : !ctx.nucleo && fontesSinteticas(ctx.env)
        ? fonteGestaoMemoria(ctx.trilha)
        : null);
  const comunicacao = parteComunicacaoDoAcesso(ctx, gestao);
  const controllers: Type[] = [
    SaneamentoController,
    ...comunicacao.controllers,
    ContasBancoController,
    // F3.5 (05-SADT linha 10): os avisos clínicos do destinatário na central de avisos (só com o banco do cliente).
    AvisosClinicosController,
    // 01-ADM L61: login único corporativo (cadastro do provedor, vínculos e entrada pelo OpenID).
    ProvedorIdentidadeController,
  ];
  if (gestao)
    controllers.push(
      RhAcessoController,
      PinGestaoController,
      UsuarioModeloController,
      GestaoAcessoController,
      RecertificacaoController,
      PedidosAcessoController,
      PedidosAcessoGestaoController,
      ConsultaAcessoController,
    );
  const emergencia = emergenciaDoModulo(ctx);
  if (emergencia) controllers.push(EmergenciaController);
  const identidade = identidadeDoModulo(ctx);
  if (identidade) {
    controllers.push(IdentidadeController);
    // A entrada pede o código (ou recusa pela política) com este mesmo serviço.
    ctx.identidadeTardia?.ligar(identidade);
  }
  const nucleo = ctx.nucleo;
  return {
    module: class ModuloAcesso {},
    // Global: a comunicação (PORTA_COMUNICACAO, AVISOS_INICIO) e a fonte da gestão servem aos módulos que avisam no sino.
    global: true,
    controllers,
    providers: [
      servico,
      ...comunicacao.providers,
      { provide: PORTA_CONTAS_BANCO, useValue: contasBancoDoModulo(ctx) },
      {
        provide: PORTA_AVISOS_CLINICOS,
        useValue: ctx.nucleo && cliente ? new PortaAvisosClinicosPropria(ctx.nucleo, cliente) : null,
      },
      {
        provide: PORTA_PROVEDOR_IDENTIDADE,
        useValue: ctx.nucleo && cliente ? new PortaProvedorIdentidadePropria(ctx.nucleo, cliente) : null,
      },
      {
        provide: ENTRADA_OIDC,
        useValue: ctx.nucleo && cliente ? new EntradaOidc(undefined, cofreDaEntrada(ctx.env)) : null,
      },
      ...(emergencia
        ? [
            { provide: REGISTRO_EMERGENCIA, useValue: emergencia },
            {
              provide: ALERTA_AUDITOR,
              useValue:
                opcoes.alertaAuditor ??
                alertaAuditorDoAmbiente(ctx.env, ctx.nucleo ? (cliente ?? null) : null),
            },
          ]
        : []),
      ...(identidade ? [{ provide: SERVICO_IDENTIDADE, useValue: identidade }] : []),
      ...(gestao
        ? [
            { provide: FONTE_GESTAO, useValue: gestao },
            {
              provide: NUCLEO_ACESSO,
              useValue:
                nucleo && cliente
                  ? { cliente, lerSomente: nucleo.lerSomente.bind(nucleo) as typeof nucleo.lerSomente }
                  : null,
            },
          ]
        : []),
    ],
    exports: [
      SERVICO_SANEAMENTO,
      PORTA_CONTAS_BANCO,
      ...comunicacao.exports,
      ...(gestao ? [FONTE_GESTAO] : []),
      ...(emergencia ? [REGISTRO_EMERGENCIA, ALERTA_AUDITOR] : []),
    ],
  };
}

/** O registro do acesso de emergência: próprio com o núcleo; memória só em dev/ci sintético; senão, sem a rota. */
function emergenciaDoModulo(ctx: ContextoModulo): RegistroEmergencia | null {
  const cliente = ctx.configuracao.clientePadrao;
  if (ctx.nucleo && cliente) return new RegistroEmergenciaPropria(ctx.nucleo, cliente);
  if (!ctx.nucleo && fontesSinteticas(ctx.env)) {
    // Os pacientes sintéticos ficam na memória dos outros módulos: aqui, todo paciente existe.
    return new RegistroEmergenciaMemoria(ctx.trilha, () => true);
  }
  return null;
}

/** A porta das contas do banco pela regra do F2-L: própria com o núcleo, memória só em dev/ci sintético. */
function contasBancoDoModulo(ctx: ContextoModulo): PortaContasBanco {
  const cliente = ctx.configuracao.clientePadrao;
  if (ctx.nucleo && cliente)
    return new PortaContasBancoPropria(ctx.nucleo, cliente, contasSghDoAmbiente(ctx.env));
  if (!ctx.nucleo && fontesSinteticas(ctx.env)) return new PortaContasBancoMemoria();
  return portaContasBancoIndisponivel();
}

/** O serviço da identidade (segundo fator): porta própria com o núcleo; sintética só em dev/ci sem núcleo. */
function identidadeDoModulo(ctx: ContextoModulo): ServicoIdentidade | null {
  const cliente = ctx.configuracao.clientePadrao;
  const sintetica = !ctx.nucleo && fontesSinteticas(ctx.env);
  const porta: PortaIdentidade | null =
    ctx.nucleo && cliente
      ? new PortaIdentidadePropria(ctx.nucleo, cliente)
      : sintetica
        ? portaIdentidadeSintetica()
        : null;
  if (!porta) return null;
  return new ServicoIdentidade({
    porta,
    // Sem a chave mestra do ambiente, o cadastro do segundo fator fica indisponível (falha fechada), exceto no dev
    // sintético, que usa uma chave descartável do processo.
    chave:
      chaveMestra(ctx.env['ACESSO_CHAVE_MESTRA'] ?? ctx.env['PLATAFORMA_CHAVE_MESTRA']) ??
      (sintetica ? randomBytes(32) : null),
    emissor: ctx.configuracao.produtoNome,
    // Senha migrada: a fórmula fixada no ambiente (FORMULA_SENHA_MIGRADA) ou todas as candidatas; o aviso leva só o
    // nome da fórmula que casou, sem dado pessoal.
    formulasSenhaMigrada: formulasSenhaMigrada(ctx.env),
    aviso: (m, c) => logger.warn(c, m),
  });
}

export function modulo(ctx: ContextoModulo): Promise<DynamicModule> {
  return moduloAcesso(ctx);
}
