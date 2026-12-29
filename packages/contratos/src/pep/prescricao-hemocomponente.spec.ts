// O código do hemocomponente do cadastro oficial cabe no contrato da prescrição (a coluna aceita 30 caracteres).
import { readFileSync } from 'node:fs';
import { describe, expect, it } from 'vitest';
import { esquemaHemoterapia } from './prescricao.js';

describe('prescrição de hemocomponente', () => {
  it('aceita todos os códigos da semente oficial', () => {
    const semente = JSON.parse(
      readFileSync(new URL('../../../../db/sementes/10_hemoterapia.json', import.meta.url), 'utf8'),
    ) as { hemocomponente: { codigo: string }[] };
    const recusados = semente.hemocomponente
      .map((h) => h.codigo)
      .filter(
        (codigo) =>
          !esquemaHemoterapia.safeParse({
            tipo: 'hemoterapia',
            hemocomponente: { ato: 0, codigo },
            dose: 1,
            unidade: 'UN',
            frequencia: null,
            indicacao: 'Sangramento ativo com coagulopatia',
          }).success,
      );
    expect(semente.hemocomponente.length).toBeGreaterThan(0);
    expect(recusados).toEqual([]);
  });
});
