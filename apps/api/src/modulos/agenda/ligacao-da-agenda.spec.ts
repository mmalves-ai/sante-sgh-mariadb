// Ligação revisada da agenda: o detalhe mostra o profissional ligado, mesmo fora da lista de profissionais ativos.
import { describe, expect, it } from 'vitest';
import { ligacaoDaAgenda, resumoAgenda } from './servico.js';
import type { AgendaVista, VinculoAgenda } from './tipos.js';

const agenda = {
  id: 1,
  nome: 'CARDIOLOGIA',
  unidade: null,
  ativa: true,
  gradeInicio: null,
} as unknown as AgendaVista;
const vinculo = {
  profissional: 9,
  profissionalNome: 'ANA MEDICA SINTETICO',
  especialidade: null,
  local: null,
  unidade: null,
  situacao: 'revisada',
} as unknown as VinculoAgenda;

describe('ligação da agenda', () => {
  it('o profissional ligado aparece no resumo', () => {
    const l = ligacaoDaAgenda(agenda, new Map([[1, vinculo]]), [], []);
    expect(l.profissional).toEqual({ id: 9, nome: 'ANA MEDICA SINTETICO' });
    expect(resumoAgenda(agenda, l).profissional).toBe('ANA MEDICA SINTETICO');
  });
});
