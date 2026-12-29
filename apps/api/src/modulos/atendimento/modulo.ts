// Módulo do atendimento externo na API migrada (F2.2): recepção ambulatorial, consultório e pronto atendimento. A porta
// é a própria sobre o banco do cliente quando o núcleo existe; sem núcleo, a memória sintética só em dev/ci; fora
// disso, a indisponível (503, falha fechada). Os testes passam a porta pelas opções.
import { type DynamicModule, type FactoryProvider, Module } from '@nestjs/common';
import { fontesSinteticas } from '../../sessao/montar.js';
import { IMPRESSAO_IDENTIFICACAO } from '../administracao/impressao-identificacao-emissao.js';
import { ImpressaoIdentificacaoPropria } from '../administracao/impressao-identificacao-propria.js';
import { ligarMapaEstabelecimentos } from '../cadastro/contexto-nucleo.js';
import { cadastroMemoriaAtual, PortaCadastroMemoria } from '../cadastro/porta-memoria.js';
import { intervaloDoAmbiente, MOTOR_VIGIA, type MotorVigia } from '../internacao/public-api.js';
import { recepcaoMemoriaAtual } from '../recepcao/porta-memoria.js';
import { VigiaSenhasPorSelo } from '../recepcao/vigia-senhas.js';
import type { ContextoModulo } from '../registro.js';
import { AtendimentoController } from './atendimento.controller.js';
import { AVISOS_ATENDIMENTO, AvisosAtendimento } from './avisos.js';
import { ImpressaoIdentificacaoController } from './impressao-identificacao.controller.js';
import { LocaisAtendimentoPropria } from './locais-atendimento.js';
import { LOCAIS_ATENDIMENTO, LocaisAtendimentoController } from './locais-atendimento.controller.js';
import { PaController } from './pa.controller.js';
import { PORTA_ATENDIMENTO, type PortaAtendimento, portaAtendimentoIndisponivel } from './porta.js';
import { lembrarAtendimentoMemoria, PortaAtendimentoMemoria } from './porta-memoria.js';
import { PortaAtendimentoPropria } from './porta-propria.js';
import { RegrasImpressaoPropria } from './regras-impressao.js';
import { REGRAS_IMPRESSAO, RegrasImpressaoController } from './regras-impressao.controller.js';
import { RegraPlanoPropria } from './regra-plano-propria.js';
import { REGRA_PLANO, RegraPlanoController } from './regra-plano.controller.js';

export interface OpcoesModuloAtendimento {
  /** Porta pronta (testes). */
  readonly porta?: PortaAtendimento;
}

/** A porta do atendimento pela regra do módulo (sem as opções de teste). */
export async function portaDoAtendimento(ctx: ContextoModulo): Promise<PortaAtendimento> {
  const cliente = ctx.configuracao.clientePadrao;
  if (ctx.nucleo && cliente) {
    await ligarMapaEstabelecimentos(cliente, ctx.nucleo);
    return new PortaAtendimentoPropria(ctx.nucleo, cliente);
  }
  if (!ctx.nucleo && fontesSinteticas(ctx.env)) {
    // A abertura confere o paciente no cadastro: o mesmo cadastro em memória do processo (o que a busca da recepção lê),
    // ou um próprio quando o módulo do cadastro não está montado. A senha chamada no guichê vem da recepção em memória
    // do processo (lida na hora: o módulo da recepção pode ser montado depois deste).
    const proprio = new PortaCadastroMemoria();
    return lembrarAtendimentoMemoria(
      new PortaAtendimentoMemoria(
        { estado: () => 'verde' },
        {
          lerPacientes: (c, ids) => (cadastroMemoriaAtual() ?? proprio).lerPacientes(c, ids),
          get recepcao() {
            return recepcaoMemoriaAtual();
          },
        },
      ),
    );
  }
  return portaAtendimentoIndisponivel();
}

/**
 * Os avisos da fila do consultório, do quadro do PA e da fila da recepção: o canal "senhas" do vigia global da
 * internação (MOTOR_VIGIA). A senha emitida ou chamada em outro módulo, outro terminal ou outra instância chega ao vivo;
 * sem o vigia, só na releitura de segurança da tela (um minuto com o canal aberto). Sem banco (fontes sintéticas), o
 * selo das senhas da recepção em memória; sem o módulo da internação, só as gravações deste processo avisam.
 */
export function provedorAvisosAtendimento(ctx: ContextoModulo): FactoryProvider<AvisosAtendimento> {
  const semBanco = !ctx.nucleo && fontesSinteticas(ctx.env);
  return {
    provide: AVISOS_ATENDIMENTO,
    useFactory: (motor: MotorVigia | null) => {
      if (!semBanco) return new AvisosAtendimento(motor ?? null);
      const selo = new VigiaSenhasPorSelo(
        (h) => recepcaoMemoriaAtual()?.seloSenhas({ rede: ctx.configuracao.rede ?? '', hospital: h }) ?? '',
        intervaloDoAmbiente(ctx.env),
      );
      return new AvisosAtendimento(
        {
          assinar: (alvo, _canal, ouvinte) =>
            selo.assinar(alvo.cliente, 'senhas', () => ouvinte({} as never)),
        },
        'senhas',
        (hospital) => ({ cliente: hospital, estabelecimento: 0 }),
      );
    },
    inject: [{ token: MOTOR_VIGIA, optional: true }],
  };
}

@Module({})
export class ModuloAtendimento {}

export async function modulo(
  ctx: ContextoModulo,
  opcoes: OpcoesModuloAtendimento = {},
): Promise<DynamicModule> {
  const porta = opcoes.porta ?? (await portaDoAtendimento(ctx));
  return {
    module: ModuloAtendimento,
    // Global: o NIR (o PA aberto de onde se pede o leito), a classificação de risco, os protocolos gerenciados e o
    // quadro do PA leem a porta do atendimento (@Optional); sem o global ela chega nula fora deste módulo.
    global: true,
    controllers: [
      AtendimentoController,
      PaController,
      LocaisAtendimentoController,
      RegrasImpressaoController,
      RegraPlanoController,
      ImpressaoIdentificacaoController,
    ],
    providers: [
      { provide: PORTA_ATENDIMENTO, useValue: porta },
      // Pulseira e etiqueta com a 1ª impressão registrada e a reimpressão por motivo (01-ADM L79): só no banco próprio.
      {
        provide: IMPRESSAO_IDENTIFICACAO,
        useValue:
          ctx.nucleo && ctx.configuracao.clientePadrao
            ? new ImpressaoIdentificacaoPropria(ctx.nucleo, ctx.configuracao.clientePadrao)
            : null,
      },
      // Manutenção dos locais de atendimento (02-REC linha 34): só no banco próprio (sem ele, as rotas dão 503).
      {
        provide: LOCAIS_ATENDIMENTO,
        useValue:
          ctx.nucleo && ctx.configuracao.clientePadrao
            ? new LocaisAtendimentoPropria(ctx.nucleo, ctx.configuracao.clientePadrao)
            : null,
      },
      // Regras de impressão da recepção e emissões do atendimento (02-REC linha 35): só no banco próprio.
      {
        provide: REGRAS_IMPRESSAO,
        useValue:
          ctx.nucleo && ctx.configuracao.clientePadrao
            ? new RegrasImpressaoPropria(ctx.nucleo, ctx.configuracao.clientePadrao)
            : null,
      },
      // Regra própria do plano da fonte pagadora na recepção (02-CAD linha 24): só no banco próprio.
      {
        provide: REGRA_PLANO,
        useValue:
          ctx.nucleo && ctx.configuracao.clientePadrao
            ? new RegraPlanoPropria(ctx.nucleo, ctx.configuracao.clientePadrao)
            : null,
      },
      provedorAvisosAtendimento(ctx),
    ],
    exports: [PORTA_ATENDIMENTO, AVISOS_ATENDIMENTO],
  };
}
