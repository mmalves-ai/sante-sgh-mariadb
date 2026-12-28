// Cliente da aba "Registros clínicos" do painel de contas do banco (imutabilidade), validado pelo contrato.
import { esquemaImutabilidadeResposta, type ImutabilidadeResposta } from '@sgh/contratos';
import { erroDaResposta } from '../../casca/erros/problem-details.js';

export const ROTA_IMUTABILIDADE = '/api/administracao/acesso/contas-banco/imutabilidade';

export async function buscarImutabilidade(buscar: typeof fetch = fetch): Promise<ImutabilidadeResposta> {
  const r = await buscar(ROTA_IMUTABILIDADE, { headers: { accept: 'application/json' } });
  if (!r.ok) throw await erroDaResposta(r);
  return esquemaImutabilidadeResposta.parse(await r.json());
}
