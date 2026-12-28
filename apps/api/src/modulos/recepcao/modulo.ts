// Módulo da recepção (F2.2): guichê, fila, senhas, chegada do agendado, painéis e totem, termos, a classificação de
// risco no PA e os protocolos gerenciados, sobre as portas próprias (MariaDB pelo @sgh/nucleo) quando o núcleo e o
// cliente existem; as de memória só em dev/ci com as fontes sintéticas; fora disso, as indisponíveis (503 em tudo,
// falha fechada) — a mesma regra do F2-L.
// A liberação das funcionalidades vem da FONTE_CONFIGURACAO do módulo de configuração; sem ela, as telas ficam em
// consulta (falha fechada). Na memória, a fonte sintética da configuração.
// A central de chamadas anuncia as chamadas desta instância na hora e as gravadas fora dela (outra instância da API,
// outro terminal ligado a ela) pelo vigia das senhas (vigia-senhas.ts); sem vigia, pela releitura dos painéis.
import type { DynamicModule } from '@nestjs/common';
import type { Executor } from '@sgh/nucleo';
import { fontesSinteticas } from '../../sessao/montar.js';
import {
  chavesIniciaisSinteticas,
  FONTE_CONFIGURACAO,
  fonteConfiguracaoMemoria,
  parametrosIniciaisSinteticos,
  prerequisitosIniciaisSinteticos,
} from '../config/public-api.js';
import { FONTE_RISCO_PA, PORTA_ATENDIMENTO, type PortaAtendimento } from '../atendimento/public-api.js';
import { agendaMemoriaAtual } from '../agenda/public-api.js';
import { contextoDoEstabelecimento } from '../cadastro/contexto-nucleo.js';
import { PORTA_BLOCO_SEGURO, type PortaBlocoSeguro } from '../cirurgia/bloco-seguro-porta.js';
import { PainelBlocoFamilia } from '../cirurgia/painel-bloco-familia.js';
import { PORTA_CIRURGIA, type PortaCirurgia } from '../cirurgia/porta.js';
import { intervaloDoAmbiente, MOTOR_VIGIA, type MotorVigia } from '../internacao/public-api.js';
import type { ContextoModulo } from '../registro.js';
import {
  type PortaGuias,
  portaGuiasIndisponivel,
  portaGuiasMemoria,
  portaGuiasPropria,
} from './aplicacao/worklist-recepcao.js';
import { CentralChamadas } from './chamadas.js';
import { PORTA_CLASSIFICACAO, type PortaClassificacao } from './classificacao-porta.js';
import { PortaClassificacaoMemoria } from './classificacao-porta-memoria.js';
import { PortaClassificacaoPropria } from './classificacao-porta-propria.js';
import { ClassificacaoController, fonteAtendimentosPa, fonteRiscoPa } from './classificacao.controller.js';
import { ServicoClassificacao } from './classificacao-servico.js';
import { DispositivoController } from './dispositivo.controller.js';
import { EstruturaRecepcaoController } from './estrutura.controller.js';
import { EstruturaRecepcaoMemoria, PORTA_ESTRUTURA_RECEPCAO } from './estrutura-porta.js';
import { EstruturaRecepcaoPropria } from './estrutura-propria.js';
import { LocaisAtendimentoController } from './locais-atendimento.controller.js';
import { LocaisAtendimentoMemoria, PORTA_LOCAIS_ATENDIMENTO } from './locais-atendimento-porta.js';
import { LocaisAtendimentoPropria } from './locais-atendimento-propria.js';
import { GestaoRecepcaoController } from './gestao.controller.js';
import { portaClassificacaoIndisponivel, portaRecepcaoIndisponivel } from './indisponivel.js';
import { PORTA_RECEPCAO, type PortaRecepcao } from './porta.js';
import { lembrarRecepcaoMemoria, PortaRecepcaoMemoria } from './porta-memoria.js';
import { PortaRecepcaoPropria } from './porta-propria.js';
import { ProtocoloGerenciadoController } from './protocolo-gerenciado.controller.js';
import { RecepcaoController } from './recepcao.controller.js';
import { CENTRAL_CHAMADAS, PAINEL_BLOCO_TV, PAINEL_PA_TV, REDE_RECEPCAO } from './simbolos.js';
import { TermosRecepcaoController } from './termos.controller.js';
import { VigiaSenhasPorSelo, vigiaSenhasDoMotor } from './vigia-senhas.js';
import { PORTA_GUIAS, WorklistRecepcaoController } from './worklist.controller.js';

export interface OpcoesModuloRecepcao {
  /** Testes: as portas já montadas. */
  readonly recepcao?: PortaRecepcao;
  readonly classificacao?: PortaClassificacao;
  readonly guias?: PortaGuias;
  /** Testes: a fonte da liberação e dos parâmetros (null: sem fonte, telas em consulta). */
  readonly configuracao?: unknown;
  /** Testes: o executor do núcleo (padrão: o do NucleoProprio). */
  readonly executor?: Executor;
}

export function moduloRecepcao(ctx: ContextoModulo, opcoes: OpcoesModuloRecepcao = {}): DynamicModule {
  const cliente = ctx.configuracao.clientePadrao;
  const propria = ctx.nucleo !== null && cliente !== null;
  const memoria = !ctx.nucleo && fontesSinteticas(ctx.env);
  const nucleo = ctx.nucleo;
  const executor = propria && nucleo ? (opcoes.executor ?? nucleo.criarExecutor()) : null;
  const recepcao: PortaRecepcao =
    opcoes.recepcao ??
    (propria && nucleo && cliente
      ? new PortaRecepcaoPropria(nucleo, executor ?? nucleo.criarExecutor(), cliente)
      : memoria
        ? lembrarRecepcaoMemoria(
            new PortaRecepcaoMemoria(
              { estado: () => 'verde' },
              {
                agendadosExternos: (h) => agendaMemoriaAtual()?.agendadosDeHojeMemoria(h) ?? [],
                arquivoPorFora: ctx.env['RECEPCAO_SINTETICA_POR_FORA']?.trim() || null,
              },
            ),
          )
        : portaRecepcaoIndisponivel());
  const classificacao: PortaClassificacao =
    opcoes.classificacao ??
    (propria && nucleo && cliente
      ? new PortaClassificacaoPropria(nucleo, executor ?? nucleo.criarExecutor(), cliente)
      : memoria
        ? new PortaClassificacaoMemoria({ trilha: ctx.trilha })
        : portaClassificacaoIndisponivel());
  const guias: PortaGuias =
    opcoes.guias ??
    (propria && nucleo && cliente
      ? portaGuiasPropria(nucleo, cliente)
      : memoria
        ? portaGuiasMemoria
        : portaGuiasIndisponivel());
  const configuracao =
    opcoes.configuracao !== undefined
      ? opcoes.configuracao
      : recepcao.destino === 'memoria'
        ? fonteConfiguracaoMemoria(ctx.trilha, {
            chavesIniciais: chavesIniciaisSinteticas,
            prerequisitosIniciais: prerequisitosIniciaisSinteticos,
            parametrosIniciais: parametrosIniciaisSinteticos,
          })
        : null;
  const rede = ctx.configuracao.rede ?? '';
  return {
    module: class ModuloRecepcao {},
    // Global: o atendimento lê o risco do quadro (FONTE_RISCO_PA) e os módulos do PA usam as portas da recepção.
    global: true,
    controllers: [
      RecepcaoController,
      GestaoRecepcaoController,
      EstruturaRecepcaoController,
      LocaisAtendimentoController,
      TermosRecepcaoController,
      DispositivoController,
      ClassificacaoController,
      ProtocoloGerenciadoController,
      WorklistRecepcaoController,
    ],
    providers: [
      { provide: PORTA_RECEPCAO, useValue: recepcao },
      // 02-REC linha 33: o cadastro da estrutura (pontos, guichês e serviços) no banco do cliente; na sessão sintética,
      // em memória; sem nenhum dos dois, o controlador responde 503.
      {
        provide: PORTA_ESTRUTURA_RECEPCAO,
        useValue:
          propria && nucleo && cliente
            ? new EstruturaRecepcaoPropria(nucleo, cliente)
            : recepcao.destino === 'memoria'
              ? new EstruturaRecepcaoMemoria(recepcao)
              : null,
      },
      // C2-005: os locais de atendimento e os encaminhamentos entre locais, do mesmo jeito.
      {
        provide: PORTA_LOCAIS_ATENDIMENTO,
        useValue:
          propria && nucleo && cliente
            ? new LocaisAtendimentoPropria(nucleo, cliente)
            : recepcao.destino === 'memoria'
              ? new LocaisAtendimentoMemoria(recepcao)
              : null,
      },
      // A central assina o vigia das senhas: a chamada gravada fora desta instância chega ao painel em um ciclo. Na
      // porta própria, o canal "senhas" do vigia global da internação (sem o módulo dele, a releitura periódica); na
      // memória, o selo da porta.
      {
        provide: CENTRAL_CHAMADAS,
        useFactory: (motor: MotorVigia | null) =>
          new CentralChamadas(
            recepcao,
            rede,
            recepcao instanceof PortaRecepcaoMemoria
              ? new VigiaSenhasPorSelo(
                  (h) => recepcao.seloSenhas({ rede, hospital: h }),
                  intervaloDoAmbiente(ctx.env),
                )
              : motor
                ? vigiaSenhasDoMotor(motor)
                : null,
          ),
        inject: [{ token: MOTOR_VIGIA, optional: true }],
      },
      { provide: REDE_RECEPCAO, useValue: rede },
      { provide: PORTA_CLASSIFICACAO, useValue: classificacao },
      { provide: PORTA_GUIAS, useValue: guias },
      ...(configuracao ? [{ provide: FONTE_CONFIGURACAO, useValue: configuracao }] : []),
      // O risco do quadro do PA (lido pelo módulo do atendimento) e o painel de TV do PA: pela porta do atendimento,
      // quando o módulo dele está montado (global); sem ele, nada é oferecido (o quadro fica sem cor).
      {
        provide: FONTE_RISCO_PA,
        useFactory: (a: PortaAtendimento | null) => (a ? fonteRiscoPa(classificacao, a) : null),
        inject: [{ token: PORTA_ATENDIMENTO, optional: true }],
      },
      // O painel para familiares do centro cirúrgico (TV da espera, token do aparelho): lê o rastreio do bloco pelas
      // portas da cirurgia (global); sem o módulo dela, o aparelho é recusado.
      {
        provide: PAINEL_BLOCO_TV,
        useFactory: (bloco: PortaBlocoSeguro | null, cirurgia: PortaCirurgia | null) => {
          if (!bloco || !cirurgia) return null;
          const painel = new PainelBlocoFamilia(bloco, cirurgia);
          return {
            painel: (c: { rede: string; hospital: string }) =>
              painel.painel({
                ...contextoDoEstabelecimento(c.hospital),
                usuario: null,
                correlacao: 'painel-bloco-familia',
              }),
          };
        },
        inject: [
          { token: PORTA_BLOCO_SEGURO, optional: true },
          { token: PORTA_CIRURGIA, optional: true },
        ],
      },
      {
        provide: PAINEL_PA_TV,
        useFactory: (a: PortaAtendimento | null) =>
          a ? new ServicoClassificacao(classificacao, fonteAtendimentosPa(a, recepcao)) : null,
        inject: [{ token: PORTA_ATENDIMENTO, optional: true }],
      },
    ],
    exports: [
      PORTA_RECEPCAO,
      PORTA_CLASSIFICACAO,
      CENTRAL_CHAMADAS,
      FONTE_RISCO_PA,
      PAINEL_PA_TV,
      // A configuração sintética (só memória) vale também para os módulos do PA montados na mesma app de dev/ci.
      ...(configuracao ? [FONTE_CONFIGURACAO] : []),
    ],
  };
}

export function modulo(ctx: ContextoModulo): DynamicModule {
  return moduloRecepcao(ctx);
}
