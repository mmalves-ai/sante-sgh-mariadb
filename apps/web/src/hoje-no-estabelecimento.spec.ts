// O dia corrente das telas é o do hospital: `new Date().toISOString()` recortado dá o dia de UTC, que das 21h à
// meia-noite já é o de amanhã. O auxiliar é `hojeNoEstabelecimento` (modulos/internacao/formato.ts).
import { readdirSync, readFileSync } from 'node:fs';
import { join } from 'node:path';
import { describe, expect, it } from 'vitest';
import { dataHoraBr } from './modulos/pep/formato.js';
import { hojeNoEstabelecimento, instanteTela, naHoraDoHospital } from './modulos/internacao/formato.js';
import { quando } from './modulos/suprimentos/usar-suprimentos.js';

const RAIZ = import.meta.dirname;
const fontes = readdirSync(RAIZ, { recursive: true, encoding: 'utf8' }).filter(
  (f) => /\.(ts|vue)$/.test(f) && !f.includes('.spec'),
);

describe('o dia e a hora das telas são os do hospital', () => {
  it('nenhuma tela calcula o dia corrente em UTC', () => {
    const usos = fontes.filter((f) =>
      /new Date\(\)\s*\.toISOString\(\)\s*\.(?:slice|substring|split)\(/.test(
        readFileSync(join(RAIZ, f), 'utf8'),
      ),
    );
    expect(usos).toEqual([]);
  });

  it('depois das 21h, hoje ainda é hoje', () => {
    expect(hojeNoEstabelecimento(Date.parse('2026-12-29T01:50:00Z'))).toBe('2026-12-28');
    expect(hojeNoEstabelecimento(Date.parse('2026-12-29T03:00:00Z'))).toBe('2026-12-29');
  });

  it('o instante com o fuso escrito é convertido; o que já vem na hora do hospital fica igual', () => {
    const z = '2026-12-29T01:50:07.000Z';
    expect(naHoraDoHospital(z)).toBe('2026-12-28T22:50:07');
    for (const f of [instanteTela, dataHoraBr, quando]) {
      expect(f(z)).toBe('28/12/2026 22:50');
      expect(f('2026-12-28T22:50:07')).toBe('28/12/2026 22:50');
      expect(f('2026-12-28')).toBe('28/12/2026');
    }
  });
});
