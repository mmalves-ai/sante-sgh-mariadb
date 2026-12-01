// Cliente dos "Dados não informados" da conta (R1-3 e R''-4, G3): POST /api/faturamento/contas/:id/dados-nao-informados
// (conta-complementos.controller.ts da API). A conta migrada sem competência ou sem início não fecha; o faturista
// informa só o que falta (a API nunca sobrescreve o que a conta já tem).
import { esquemaResultadoFaturamento, type ResultadoFaturamento } from '@sgh/contratos';
import { tokenCsrf } from '../../api.js';
import { ErroApi, erroDaResposta } from '../../casca/erros/problem-details.js';

/** Os dados que a trava 'conta-sem-dado-informado' pode pedir. */
export type DadoNaoInformadoConta = 'competencia' | 'inicio';

/** Os dados que faltam, lidos da recusa 'conta-sem-dado-informado' (campos competencia e inicioEm); nulo se não é ela. */
export function dadosQueFaltamDaRecusa(e: unknown): DadoNaoInformadoConta[] | null {
  if (!(e instanceof ErroApi) || !e.problema) return null;
  const p = e.problema as { codigo?: unknown; campos?: unknown };
  if (p.codigo !== 'conta-sem-dado-informado') return null;
  const campos = Array.isArray(p.campos) ? p.campos.map(String) : [];
  const faltam: DadoNaoInformadoConta[] = [];
  if (campos.includes('competencia')) faltam.push('competencia');
  if (campos.includes('inicioEm') || campos.includes('inicio')) faltam.push('inicio');
  return faltam.length > 0 ? faltam : ['competencia', 'inicio'];
}

function chave(): string {
  try {
    return `web-${crypto.randomUUID()}`;
  } catch {
    return `web-${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 12)}`;
  }
}

/** Informa a competência (AAAA-MM) e/ou o início (AAAA-MM-DDTHH:MM) da conta migrada sem eles. */
export async function informarDadosNaoInformados(
  contaId: number,
  dados: { competencia: string | null; inicio: string | null },
  buscar: typeof fetch = fetch,
): Promise<ResultadoFaturamento> {
  const r = await buscar(`/api/faturamento/contas/${contaId}/dados-nao-informados`, {
    method: 'POST',
    headers: {
      accept: 'application/json',
      'content-type': 'application/json',
      'x-csrf': tokenCsrf(),
      'idempotency-key': chave(),
    },
    body: JSON.stringify({ competencia: dados.competencia, inicio: dados.inicio }),
  });
  if (!r.ok) throw await erroDaResposta(r);
  return esquemaResultadoFaturamento.parse(await r.json());
}
