// Horários de cada regra de horário de medicação, por número de doses ao dia. Três camadas, da mais geral à mais
// específica: os horários gerais do hospital, os da regra-base do mesmo tipo de atendimento e os da própria regra. Sem a
// regra-base, a regra de unidade ou de bloco sem horários seus deixaria o "8 em 8 horas" com um horário só.

/** A regra como o cadastro a guarda. */
export interface RegraComHorarios {
  readonly id: number;
  readonly tipoAtendimento: string;
  /** Início do dia e marcas de vigência, em texto: a regra copiada para uma unidade repete os da original. */
  readonly configuracao: string;
  readonly padrao: boolean;
  /** Vale para o hospital inteiro (sem unidade, bloco nem setor). */
  readonly doHospital: boolean;
}

export type HorariosPorDoses = ReadonlyMap<number, readonly string[]>;

/**
 * A regra-base: a do hospital, do mesmo tipo de atendimento e com horários. Regra sem horário nenhum seu é cópia da
 * original quando só uma tem a mesma configuração; no mais, a base é a marcada como padrão (a de menor código).
 */
function baseDe(
  regra: RegraComHorarios,
  candidatas: readonly RegraComHorarios[],
  semHorarios: boolean,
): RegraComHorarios | undefined {
  const iguais = semHorarios ? candidatas.filter((x) => x.configuracao === regra.configuracao) : [];
  return (iguais.length === 1 ? iguais[0] : undefined) ?? candidatas.find((x) => x.padrao) ?? iguais[0];
}

/** Os horários que valem em cada regra (por código); `proprios` são os gravados na regra e `gerais`, os do hospital. */
export function horariosDasRegras(
  regras: readonly RegraComHorarios[],
  proprios: ReadonlyMap<number, HorariosPorDoses>,
  gerais: HorariosPorDoses,
): Map<number, Map<number, readonly string[]>> {
  const comHorarios = regras
    .filter((x) => x.doHospital && (proprios.get(x.id)?.size ?? 0) > 0)
    .sort((x, y) => x.id - y.id);
  return new Map(
    regras.map((r) => {
      const seus = proprios.get(r.id) ?? new Map<number, readonly string[]>();
      // A regra do hospital que já é a padrão não herda de outra.
      const base =
        r.doHospital && r.padrao
          ? undefined
          : baseDe(
              r,
              comHorarios.filter((x) => x.id !== r.id && x.tipoAtendimento === r.tipoAtendimento),
              seus.size === 0,
            );
      const daBase = (base && proprios.get(base.id)) ?? new Map<number, readonly string[]>();
      return [r.id, new Map([...gerais, ...daBase, ...seus])];
    }),
  );
}
