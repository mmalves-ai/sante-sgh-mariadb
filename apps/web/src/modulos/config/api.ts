// Cliente da tela "Conexões e avisos de colisão", validado pelo contrato.
import { esquemaPainelConexoes, type PainelConexoes } from '@sgh/contratos';

export async function buscarPainelConexoes(buscar: typeof fetch = fetch): Promise<PainelConexoes> {
  const r = await buscar('/api/config/conexoes', { headers: { accept: 'application/json' } });
  if (!r.ok) throw new Error(`A API respondeu ${r.status}.`);
  return esquemaPainelConexoes.parse(await r.json());
}

/** Total de colisões de uma linha (todas as horas). */
export function totalColisoes(porHora: Readonly<Record<string, number>>): number {
  return Object.values(porHora).reduce((a, b) => a + b, 0);
}
