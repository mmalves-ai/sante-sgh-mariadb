import { describe, expect, it } from 'vitest';
import { comFuso, horaDoHospital, noFusoDoEstabelecimento } from './fuso-da-leitura.js';

describe('a hora do hospital na leitura', () => {
  const noite = new Date('2026-12-29T01:50:07.000Z');

  it('depois das 21h, o instante em UTC volta no dia e na hora do hospital', async () => {
    const l = { uma: async () => ({ fuso_horario: 'America/Sao_Paulo' }) } as never;
    expect(await noFusoDoEstabelecimento(l, 1, async () => horaDoHospital(noite))).toBe(
      '2026-12-28T22:50:07',
    );
  });

  it('cada estabelecimento lê no próprio fuso, mesmo ao mesmo tempo', async () => {
    const ler = (fuso: string) =>
      noFusoDoEstabelecimento({ uma: async () => ({ fuso_horario: fuso }) } as never, 'pc', async () => {
        await new Promise((r) => setTimeout(r, 1));
        return horaDoHospital(noite);
      });
    expect(await Promise.all([ler('America/Manaus'), ler('America/Noronha')])).toEqual([
      '2026-12-28T21:50:07',
      '2026-12-28T23:50:07',
    ]);
  });

  it('texto do banco, vazio, fuso inválido e fora da leitura', () => {
    expect(horaDoHospital('2026-12-29 01:50:07.123')).toBe('2026-12-28T22:50:07');
    expect(horaDoHospital(null)).toBeNull();
    expect(comFuso('Fuso/Inexistente', () => horaDoHospital(noite))).toBe('2026-12-28T22:50:07');
  });
});
