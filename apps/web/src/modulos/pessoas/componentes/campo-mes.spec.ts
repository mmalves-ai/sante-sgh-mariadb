// @vitest-environment jsdom
// Competência de Pessoas: mês do calendário (mm/aaaa na tela), com AAAA-MM só no contrato, e nenhum texto de tela pede
// o formato do contrato.
import { mount } from '@vue/test-utils';
import { describe, expect, it } from 'vitest';
import { mensagensWeb } from '../../../i18n/pt-BR.js';
import CampoMes from './CampoMes.vue';

describe('campo de competência', () => {
  it('é campo de mês, com rótulo ligado, e devolve AAAA-MM', async () => {
    const w = mount(CampoMes, { props: { rotulo: 'Competência', modelValue: '2026-12' } });
    const i = w.get('input');
    expect(i.attributes('type')).toBe('month');
    expect(w.get('label').attributes('for')).toBe(i.attributes('id'));
    expect(i.element.value).toBe('2026-12');
    await i.setValue('2027-02');
    expect(w.emitted('update:modelValue')).toEqual([['2027-02']]);
  });
  it('os textos de Pessoas não pedem AAAA-MM', () => {
    const m = mensagensWeb as unknown as Record<string, unknown>;
    expect(JSON.stringify([m['pessoas'], m['ponto'], m['f6']])).not.toContain('AAAA');
    expect(m['ponto']).toBeDefined();
    expect(m['f6']).toBeDefined();
  });
});
