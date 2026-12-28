// O parentesco do responsável declarado na recepção: o contrato manda o número da lista da tela (0 a 8) e o banco guarda
// o grau do cadastro do hospital, achado pelo código nativo (db/migracoes/16_SGO/99zzc_graus_parentesco_nativos). O código
// é um nome, e não o número da tela, porque o mesmo cadastro recebe os graus que o hospital já usava, numerados por ele.
import { recusa, type TxOperacao } from '@sgh/nucleo';

/** Código do grau no cadastro, na ordem dos números da tela. */
export const GRAUS_PARENTESCO_RESPONSAVEL = [
  'conjuge',
  'pai',
  'mae',
  'filho',
  'mae_recem_nascido',
  'irmao',
  'avo',
  'tutor_curador',
  'outro',
] as const;

/** O número da tela pelo código do grau gravado; nulo quando não há grau ou ele não está na lista da tela. */
export function parentescoDaTela(codigo: unknown): number | null {
  const n = (GRAUS_PARENTESCO_RESPONSAVEL as readonly unknown[]).indexOf(codigo);
  return n < 0 ? null : n;
}

/** O grau do cadastro para o número escolhido na tela; sem ele, recusa (nunca grava o responsável sem o parentesco). */
export async function idDoParentesco(tx: Pick<TxOperacao, 'uma'>, parentesco: number): Promise<number> {
  const g = await tx.uma<{ id: unknown }>(
    'SELECT id FROM grau_parentesco_dependente WHERE codigo = ? AND ativo',
    [GRAUS_PARENTESCO_RESPONSAVEL[parentesco] ?? ''],
  );
  if (!g)
    throw recusa(
      'parentesco-nao-configurado',
      'O parentesco escolhido para o responsável não está ativo no cadastro de graus de parentesco do hospital. Escolha outro ou peça a ativação.',
      { campos: ['responsavel'] },
    );
  return Number(g.id);
}
