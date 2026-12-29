// O sinal da tela (contrato SINAIS_VITAIS: pas, fc, o2...) e o parâmetro do cadastro (parametro_vital.codigo, de fábrica:
// pressao_sistolica, frequencia_cardiaca...). A classificação de risco, os critérios dos protocolos e a prescrição leem o
// código do cadastro: a enfermagem grava no mesmo parâmetro, e a mesma pressão não fica em dois lugares.
import type { TipoSinalVital } from '@sgh/contratos';
import type { TxOperacao } from '@sgh/nucleo';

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
  glicemia: 'glicemia',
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
