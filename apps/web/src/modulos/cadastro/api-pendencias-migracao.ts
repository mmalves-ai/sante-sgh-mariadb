// Cliente das pendências de cadastro da migração: GET /api/cadastros/pendencias-migracao e
// POST /api/cadastros/pendencias-migracao/:id/nao-se-aplica (pendencias-migracao.controller.ts da API), validados pelo
// contrato do @sgh/contratos.
import {
  esquemaPaginaPendenciasCadastro,
  esquemaRespostaNaoSeAplicaPendencia,
  type PaginaPendenciasCadastro,
  type RegraPendenciaCadastro,
  type RespostaNaoSeAplicaPendencia,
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

export async function lerPendenciasMigracao(
  regra: RegraPendenciaCadastro,
  pagina: number,
  tamanho = 50,
  buscar: typeof fetch = fetch,
): Promise<PaginaPendenciasCadastro> {
  const q = new URLSearchParams({ regra, pagina: String(pagina), tamanho: String(tamanho) });
  const r = await buscar(`/api/cadastros/pendencias-migracao?${q.toString()}`, {
    headers: { accept: 'application/json' },
  });
  if (!r.ok) throw await erroDaResposta(r);
  return esquemaPaginaPendenciasCadastro.parse(await r.json());
}

/** Marca a pendência como "não se aplica" (motivo obrigatório; a API confere 3 a 500 letras). */
export async function marcarNaoSeAplica(
  id: number,
  motivo: string,
  buscar: typeof fetch = fetch,
): Promise<RespostaNaoSeAplicaPendencia> {
  const r = await buscar(`/api/cadastros/pendencias-migracao/${id}/nao-se-aplica`, {
    method: 'POST',
    headers: {
      accept: 'application/json',
      'content-type': 'application/json',
      'x-csrf': tokenCsrf(),
      'idempotency-key': chave(),
    },
    body: JSON.stringify({ motivo }),
  });
  if (!r.ok) throw await erroDaResposta(r);
  return esquemaRespostaNaoSeAplicaPendencia.parse(await r.json());
}
