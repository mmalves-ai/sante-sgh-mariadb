// Quem faz não confere (segregação): a recusa de "a mesma pessoa" compara a conta que gravou. Os administradores da
// plataforma gravam todos pela mesma conta técnica no banco do hospital, e o banco não aceita a mesma conta nos dois
// papéis: para eles a recusa diz o motivo de verdade, em vez de afirmar que foi a mesma pessoa.
import { atorPlataformaAtual } from '@sgh/nucleo';

export const MENSAGEM_CONTA_DA_PLATAFORMA =
  'Os administradores da plataforma gravam pela mesma conta e aqui contam como uma pessoa só: entre com um usuário do hospital para concluir.';

/** A mensagem da recusa por ser a mesma conta: a do caso ou, na sessão da plataforma, a que explica a conta comum. */
export const mensagemMesmaPessoa = (mensagem: string): string =>
  atorPlataformaAtual() ? MENSAGEM_CONTA_DA_PLATAFORMA : mensagem;
