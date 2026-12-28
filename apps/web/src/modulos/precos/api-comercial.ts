// Cliente dos cadastros comerciais: contrato e cobertura do plano (na tela do convênio), tabela de preço com edições,
// item faturável e preço do item. As gravações mandam o CSRF e a Idempotency-Key; erro vira ErroApi.
import {
  esquemaAcordosDoConvenio,
  esquemaPaginaItensFaturaveis,
  esquemaPaginaPrecosTabela,
  esquemaTabelasCadastro,
} from '@sgh/contratos';
import { z } from 'zod';
import { tokenCsrf } from '../../api.js';
import { erroDaResposta } from '../../casca/erros/problem-details.js';

const JSON_ACEITO = { accept: 'application/json' };
const esquemaGravado = z.object({ id: z.number() }).passthrough();

function chave(): string {
  try {
    return `web-${crypto.randomUUID()}`;
  } catch {
    return `web-${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 12)}`;
  }
}
async function ler<T>(url: string, esquema: z.ZodType<T, z.ZodTypeDef, unknown>): Promise<T> {
  const r = await fetch(url, { headers: JSON_ACEITO });
  if (!r.ok) throw await erroDaResposta(r);
  return esquema.parse(await r.json());
}
/** Grava um cadastro comercial; `caminho` começa depois de /api/. */
export async function gravarComercial(
  metodo: 'POST' | 'PUT',
  caminho: string,
  corpo: Record<string, unknown>,
): Promise<{ id: number }> {
  const r = await fetch(`/api/${caminho}`, {
    method: metodo,
    headers: {
      ...JSON_ACEITO,
      'content-type': 'application/json',
      'x-csrf': tokenCsrf(),
      'idempotency-key': chave(),
    },
    body: JSON.stringify(corpo),
  });
  if (!r.ok) throw await erroDaResposta(r);
  return esquemaGravado.parse(await r.json());
}
const pagina = (busca: string, n: number) =>
  `?${new URLSearchParams({ busca, pagina: String(n), porPagina: '25' }).toString()}`;

export const lerAcordos = (convenio: number) =>
  ler(`/api/cadastros/convenios/${convenio}/acordos`, esquemaAcordosDoConvenio);
export const lerTabelasCadastro = () => ler('/api/precos/cadastro/tabelas', esquemaTabelasCadastro);
export const lerItensFaturaveis = (busca: string, n: number) =>
  ler(`/api/precos/cadastro/itens${pagina(busca, n)}`, esquemaPaginaItensFaturaveis);
export const lerPrecosDaTabela = (tabela: number, busca: string, n: number) =>
  ler(`/api/precos/cadastro/tabelas/${tabela}/precos${pagina(busca, n)}`, esquemaPaginaPrecosTabela);
