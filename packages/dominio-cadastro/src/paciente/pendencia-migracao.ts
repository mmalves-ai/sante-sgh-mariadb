// Pendência de cadastro da migração (decisão 77): a regra de "não se aplica". Só a pendência aberta pode ser marcada,
// e o motivo é obrigatório (3 a 500 letras, sem contar os espaços das pontas). Sem banco (fronteira do domínio).

export type ErroPendenciaMigracao = 'pendencia-nao-aberta' | 'motivo-obrigatorio' | 'motivo-longo';

export const MOTIVO_NAO_SE_APLICA_MIN = 3;
export const MOTIVO_NAO_SE_APLICA_MAX = 500;

/** Erros para marcar a pendência como "não se aplica" (lista vazia: pode). */
export function errosNaoSeAplica(
  situacao: string,
  motivo: string | null | undefined,
): ErroPendenciaMigracao[] {
  const erros: ErroPendenciaMigracao[] = [];
  if (situacao !== 'aberta') erros.push('pendencia-nao-aberta');
  const m = (motivo ?? '').trim();
  if (m.length < MOTIVO_NAO_SE_APLICA_MIN) erros.push('motivo-obrigatorio');
  else if (m.length > MOTIVO_NAO_SE_APLICA_MAX) erros.push('motivo-longo');
  return erros;
}
