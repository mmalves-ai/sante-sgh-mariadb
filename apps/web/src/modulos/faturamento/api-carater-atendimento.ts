// Cliente do caráter do atendimento da conta (decisão 72): GET e POST /api/faturamento/contas/:id/carater-atendimento
// (carater-atendimento.controller.ts da API), validados pelo contrato do @sgh/contratos.
import {
  type CaraterAtendimentoConta,
  esquemaCaraterAtendimentoConta,
  esquemaRespostaInformarCarater,
  type RespostaInformarCarater,
} from '@sgh/contratos';
import { tokenCsrf } from '../../api.js';
import { erroDaResposta } from '../../casca/erros/problem-details.js';

function chave(): string {
  try {
    return `web-${crypto.randomUUID()}`;
  } catch {
    return `web-${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 12)}`;
  }
}

export async function lerCaraterAtendimento(
  contaId: number,
  buscar: typeof fetch = fetch,
): Promise<CaraterAtendimentoConta> {
  const r = await buscar(`/api/faturamento/contas/${contaId}/carater-atendimento`, {
    headers: { accept: 'application/json' },
  });
  if (!r.ok) throw await erroDaResposta(r);
  return esquemaCaraterAtendimentoConta.parse(await r.json());
}

/** Informa o caráter do atendimento migrado sem caráter (a API recusa a troca de um caráter já gravado). */
export async function informarCaraterAtendimento(
  contaId: number,
  codigo: string,
  buscar: typeof fetch = fetch,
): Promise<RespostaInformarCarater> {
  const r = await buscar(`/api/faturamento/contas/${contaId}/carater-atendimento`, {
    method: 'POST',
    headers: {
      accept: 'application/json',
      'content-type': 'application/json',
      'x-csrf': tokenCsrf(),
      'idempotency-key': chave(),
    },
    body: JSON.stringify({ codigo }),
  });
  if (!r.ok) throw await erroDaResposta(r);
  return esquemaRespostaInformarCarater.parse(await r.json());
}
