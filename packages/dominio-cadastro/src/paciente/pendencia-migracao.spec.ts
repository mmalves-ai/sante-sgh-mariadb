// Unidade da regra de "não se aplica" da pendência de cadastro da migração (decisão 77).
import { describe, expect, it } from 'vitest';
import { errosNaoSeAplica } from './pendencia-migracao.js';

describe('pendência de cadastro da migração: não se aplica', () => {
  it('aberta com motivo: pode', () => {
    expect(errosNaoSeAplica('aberta', 'Paciente sem CNS')).toEqual([]);
  });
  it('motivo obrigatório (espaços não contam) e com teto', () => {
    expect(errosNaoSeAplica('aberta', '  a ')).toEqual(['motivo-obrigatorio']);
    expect(errosNaoSeAplica('aberta', null)).toEqual(['motivo-obrigatorio']);
    expect(errosNaoSeAplica('aberta', 'x'.repeat(501))).toEqual(['motivo-longo']);
  });
  it('só a aberta', () => {
    expect(errosNaoSeAplica('resolvida', 'Paciente sem CNS')).toEqual(['pendencia-nao-aberta']);
    expect(errosNaoSeAplica('nao_se_aplica', 'Outro motivo')).toEqual(['pendencia-nao-aberta']);
  });
});
