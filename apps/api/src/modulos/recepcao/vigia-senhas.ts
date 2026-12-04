// Vigia das senhas da central de chamadas (M19; ficha, seção 11: a chamada feita por fora chega ao painel em até 2 s).
// A chamada gravada fora desta instância da API (a outra instância, o outro processo, o outro terminal ligado a outra
// API) não passa pelo controlador daqui: só o vigia a vê. Duas fontes:
//   - porta própria: o canal "senhas" do vigia de mudanças global (MOTOR_VIGIA, da internação), uma consulta leve à
//     trilha de auditoria por ciclo, qualquer que seja o número de painéis;
//   - porta em memória (dev/ci): o selo das senhas da porta, relido a cada ciclo (a "chamada por fora" do E2E chega
//     pelo arquivo RECEPCAO_SINTETICA_POR_FORA).
// O aviso só diz "mudou": a central relê o retrato e anuncia as chamadas novas (nada se repete).
import { contextoDoEstabelecimento } from '../cadastro/contexto-nucleo.js';
import type { MotorVigia } from '../internacao/public-api.js';
import type { AvisoMudancaSenhas } from './chamadas.js';

/**
 * O canal "senhas" do vigia global, pelo estabelecimento (o vigia chega sem sessão: cliente e estabelecimento).
 * Estabelecimento sem id (mapa ainda não carregado, código desconhecido): sem vigia, nunca erro no canal já aberto (a
 * mesma guarda do AvisosAtendimento); o painel segue pela releitura periódica.
 */
export function vigiaSenhasDoMotor(motor: Pick<MotorVigia, 'assinar'>): AvisoMudancaSenhas {
  return {
    assinar: (hospital, canal, ouvinte) => {
      const ctx = contextoDoEstabelecimento(hospital);
      if (ctx.estabelecimento == null) return () => undefined;
      return motor.assinar(ctx as Parameters<MotorVigia['assinar']>[0], canal, () => ouvinte());
    },
  };
}

interface EstadoSelo {
  readonly ouvintes: Set<() => void>;
  selo: string | null;
  temporizador: NodeJS.Timeout | null;
}

/** Vigia por selo (porta em memória): relê o selo a cada ciclo enquanto houver ouvinte e avisa quando ele muda. */
export class VigiaSenhasPorSelo implements AvisoMudancaSenhas {
  private readonly estados = new Map<string, EstadoSelo>();

  constructor(
    private readonly lerSelo: (hospital: string) => string,
    private readonly intervaloMs: number,
  ) {}

  assinar(hospital: string, _canal: 'senhas', ouvinte: () => void): () => void {
    let e = this.estados.get(hospital);
    if (!e) {
      e = { ouvintes: new Set(), selo: null, temporizador: null };
      this.estados.set(hospital, e);
    }
    const x = e;
    x.ouvintes.add(ouvinte);
    if (!x.temporizador) {
      x.selo = this.ler(hospital);
      x.temporizador = setInterval(() => this.ciclo(hospital, x), this.intervaloMs);
      x.temporizador.unref?.();
    }
    return () => {
      x.ouvintes.delete(ouvinte);
      if (x.ouvintes.size === 0 && x.temporizador) {
        clearInterval(x.temporizador);
        x.temporizador = null;
      }
    };
  }

  /** Um ciclo (os testes chamam direto): o selo mudou → todos os ouvintes do estabelecimento. */
  ciclo(hospital: string, x: EstadoSelo | undefined = this.estados.get(hospital)): void {
    if (!x) return;
    const selo = this.ler(hospital);
    if (selo === x.selo) return;
    x.selo = selo;
    for (const o of [...x.ouvintes]) {
      try {
        o();
      } catch {
        // Um ouvinte com defeito não derruba os outros.
      }
    }
  }

  private ler(hospital: string): string {
    try {
      return this.lerSelo(hospital);
    } catch {
      return '';
    }
  }
}
