// Cliente das pendências de cadastro da migração: GET /api/cadastros/pendencias-migracao (pendencias-migracao.controller.ts
// da API), validado pelo contrato do @sgh/contratos.
import {
  esquemaPaginaPendenciasCadastro,
  type PaginaPendenciasCadastro,
  type RegraPendenciaCadastro,
} from '@sgh/contratos';
import { erroDaResposta } from '../../casca/erros/problem-details.js';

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
