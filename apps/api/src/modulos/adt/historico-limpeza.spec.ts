// O histórico das etapas da limpeza: em ordem quando gravado; pelos instantes quando a limpeza é anterior a ele.
import { describe, expect, it } from 'vitest';
import { etapasRegistradas } from './historico-limpeza.js';

const d = (h: string) => new Date(`2026-12-28T${h}:00.000Z`);
const etapas = (r: Record<string, unknown>) => etapasRegistradas(r).map((x) => x.etapa);

describe('histórico da limpeza', () => {
  it('sem histórico gravado, pelos instantes da solicitação e da última inspeção', () => {
    const r = {
      historico_etapas: null,
      fim_aguardando_em: d('10:00'),
      inicio_higienizacao_em: d('10:05'),
      fim_higienizacao_em: d('10:40'),
      concluida_em: null,
      cancelada_em: null,
      inspecionado_em: d('10:50'),
      resultado: 'reprovada',
      checklist: '["piso"]',
    };
    expect(etapas(r)).toEqual(['atribuido', 'emExecucao', 'concluido', 'reprovado']);
    expect(etapasRegistradas(r).at(-1)).toMatchObject({ checklist: ['piso'], por: null });
  });

  it('com histórico, na ordem gravada; a liberação feita por fora entra no fim, uma vez só', () => {
    const um = (etapa: string, em: Date) => ({ etapa, em: em.toISOString(), por: 'SINT.A' });
    const gravado = [um('emExecucao', d('10:00')), um('pausado', d('10:10')), um('emExecucao', d('10:30'))];
    const r = { historico_etapas: JSON.stringify(gravado), inicio_higienizacao_em: d('10:00') };
    expect(etapas(r)).toEqual(['emExecucao', 'pausado', 'emExecucao']);
    expect(etapas({ ...r, concluida_em: d('11:00') }).at(-1)).toBe('liberado');
    const comFim = JSON.stringify([...gravado, um('liberado', d('11:00'))]);
    expect(etapas({ historico_etapas: comFim, concluida_em: d('11:00') })).toHaveLength(4);
  });
});
