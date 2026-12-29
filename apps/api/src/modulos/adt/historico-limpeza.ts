// O histórico das etapas da limpeza (solicitacao_limpeza.historico_etapas): cada etapa registrada é uma linha, em ordem.
// Sem ele a pausa e a nova execução depois da reprovação se perdiam, porque os instantes da solicitação guardam só uma
// vez cada etapa. A limpeza sem histórico (anterior ou migrada) segue pelos instantes.
import type { EtapaLimpeza } from '@sgh/contratos';
import type { EtapaDaLimpeza } from './porta.js';

export type RegistroEtapa = Pick<EtapaDaLimpeza, 'etapa' | 'prazo' | 'checklist' | 'foto' | 'aparelho'> & {
  /** Instante ISO (UTC). */
  readonly em: string;
  /** Login de quem registrou; nulo quando a etapa saiu dos instantes da solicitação. */
  readonly por: string | null;
};

const listaDeTextos = (v: unknown): string[] => (Array.isArray(v) ? v.map(String) : []);
const textoOuNulo = (v: unknown): string | null => (typeof v === 'string' && v !== '' ? v : null);

function json(v: unknown): unknown {
  if (typeof v !== 'string') return v;
  try {
    return JSON.parse(v);
  } catch {
    return null;
  }
}

const registro = (etapa: EtapaLimpeza, em: Date, checklist: string[] = []): RegistroEtapa => ({
  etapa,
  em: em.toISOString(),
  por: null,
  prazo: null,
  checklist,
  foto: null,
  aparelho: null,
});

/** As etapas depois do pedido, na ordem em que aconteceram. */
export function etapasRegistradas(r: Readonly<Record<string, unknown>>): RegistroEtapa[] {
  const guardado = json(r['historico_etapas']);
  const doInstante = (etapa: EtapaLimpeza, coluna: string, checklist?: string[]): RegistroEtapa[] =>
    r[coluna] instanceof Date ? [registro(etapa, r[coluna], checklist)] : [];
  const fim = [...doInstante('liberado', 'concluida_em'), ...doInstante('cancelado', 'cancelada_em')];
  if (!Array.isArray(guardado))
    return [
      ...doInstante('atribuido', 'fim_aguardando_em'),
      ...doInstante('emExecucao', 'inicio_higienizacao_em'),
      ...doInstante('concluido', 'fim_higienizacao_em'),
      ...doInstante(
        r['resultado'] === 'reprovada' ? 'reprovado' : 'inspecionado',
        'inspecionado_em',
        listaDeTextos(json(r['checklist'])),
      ),
      ...fim,
    ];
  const etapas = (guardado as Record<string, unknown>[]).map((x) => ({
    etapa: x['etapa'] as EtapaLimpeza,
    em: String(x['em']),
    por: textoOuNulo(x['por']),
    prazo: textoOuNulo(x['prazo']),
    checklist: listaDeTextos(x['checklist']),
    foto: textoOuNulo(x['foto']),
    aparelho: textoOuNulo(x['aparelho']),
  }));
  // A liberação pela ação "Liberar leito" e o cancelamento da alta encerram sem passar pela etapa da higienização.
  return [...etapas, ...fim.filter((f) => !etapas.some((x) => x.etapa === f.etapa))];
}
