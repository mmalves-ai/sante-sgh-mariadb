// O sinal da tela (contrato SINAIS_VITAIS: pas, fc, o2...) e o parâmetro do cadastro (parametro_vital.codigo, de fábrica:
// pressao_sistolica, frequencia_cardiaca...). A classificação de risco, os critérios dos protocolos e a prescrição leem o
// código do cadastro: a enfermagem grava no mesmo parâmetro, e a mesma pressão não fica em dois lugares.
import type { TipoSinalVital } from '@sgh/contratos';
import type { Leitor, TxOperacao } from '@sgh/nucleo';

export const PARAMETRO_DO_SINAL_VITAL: Readonly<Record<TipoSinalVital, string>> = {
  pas: 'pressao_sistolica',
  pad: 'pressao_diastolica',
  fc: 'frequencia_cardiaca',
  fr: 'frequencia_respiratoria',
  temperatura: 'temperatura',
  spo2: 'saturacao_oxigenio',
  o2: 'oxigenio_suplementar',
  acvpu: 'nivel_consciencia',
  dor: 'escala_dor',
  glicemia: 'glicemia_capilar',
  peso: 'peso',
  altura: 'altura',
  diurese: 'diurese',
};
const SINAL_DO_PARAMETRO = new Map(Object.entries(PARAMETRO_DO_SINAL_VITAL).map(([s, p]) => [p, s]));

/** Código do cadastro para o sinal da tela; o parâmetro que o hospital criou vale pelo próprio código. */
export const codigoDoParametro = (sinal: string): string =>
  Object.hasOwn(PARAMETRO_DO_SINAL_VITAL, sinal) ? PARAMETRO_DO_SINAL_VITAL[sinal as TipoSinalVital] : sinal;

/** Sinal da tela para o código do cadastro; o que não é de fábrica aparece com o código dele. */
export const sinalDoParametro = (codigo: string): string => SINAL_DO_PARAMETRO.get(codigo) ?? codigo;

/** O parâmetro ativo do sinal: o de fábrica; sem ele, o que o hospital cadastrou com o código da tela. */
export function lerParametroVital<T extends Record<string, unknown> = Record<string, unknown>>(
  l: Pick<TxOperacao, 'uma'>,
  sinal: string,
  colunas = 'id',
): Promise<T | null> {
  const codigo = codigoDoParametro(sinal);
  return l.uma<T>(
    `SELECT ${colunas} FROM parametro_vital WHERE codigo IN (?, ?) AND ativo ORDER BY codigo = ? DESC LIMIT 1`,
    [codigo, sinal, codigo],
  );
}

/** Os códigos do cadastro que são o mesmo sinal: o de fábrica e o que foi cadastrado com o código da tela. */
export function codigosDoMesmoSinal(codigo: string): readonly string[] {
  const deFabrica = codigoDoParametro(codigo);
  return [...new Set([deFabrica, sinalDoParametro(deFabrica)])];
}

/**
 * Os parâmetros do sinal, o que recebe a gravação primeiro. Limite, regra do setor e instrumento ligados a qualquer um
 * deles valem para o sinal, inclusive do parâmetro inativo: a tela continua mostrando essas configurações como ativas.
 */
export async function idsDoSinal(l: Pick<Leitor, 'consultar'>, sinal: string): Promise<number[]> {
  const codigos = codigosDoMesmoSinal(sinal);
  const rs = await l.consultar<{ id: number }>(
    `SELECT id FROM parametro_vital WHERE codigo IN (${codigos.map(() => '?').join(', ')})
      ORDER BY ativo DESC, codigo = ? DESC`,
    [...codigos, codigos[0]],
  );
  return rs.map((r) => Number(r.id));
}

/** Cada parâmetro com par no mesmo sinal → os ids do par (ele incluído). Quem não está no mapa vale sozinho. */
export async function paresDoMesmoSinal(l: Pick<Leitor, 'consultar'>): Promise<Map<number, number[]>> {
  const codigos = Object.keys(PARAMETRO_DO_SINAL_VITAL).flatMap(codigosDoMesmoSinal);
  const rs = await l.consultar<{ id: number; codigo: string }>(
    `SELECT id, codigo FROM parametro_vital WHERE codigo IN (${codigos.map(() => '?').join(', ')})`,
    codigos,
  );
  const porSinal = new Map<string, number[]>();
  for (const r of rs) {
    const k = codigoDoParametro(r.codigo);
    porSinal.set(k, [...(porSinal.get(k) ?? []), Number(r.id)]);
  }
  return new Map([...porSinal.values()].flatMap((ids) => ids.map((id) => [id, ids] as const)));
}

const FAIXA_DE_ALERTA = ['alerta_minimo', 'alerta_maximo'];
const EXIGENCIAS = [
  'exibe_local_afericao',
  'exige_local_afericao',
  'exibe_posicao_paciente',
  'exige_posicao_paciente',
];

/** O parâmetro que recebe a gravação com a faixa de alerta (se ele não tem) e as exigências do par ativo do sinal. */
export function juntarDoMesmoSinal<T extends Record<string, unknown>>(principal: T, outros: readonly T[]): T {
  const r: Record<string, unknown> = { ...principal };
  for (const o of outros) {
    for (const c of FAIXA_DE_ALERTA) r[c] ??= o[c];
    for (const c of EXIGENCIAS) if (Number(o[c] ?? 0) === 1) r[c] = o[c];
  }
  return r as T;
}
