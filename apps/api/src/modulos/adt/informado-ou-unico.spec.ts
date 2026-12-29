// Cadastro com mais de uma opção sem escolha: a recusa diz o campo e lê bem com qualquer artigo ("o caráter").
import { describe, expect, it } from 'vitest';
import { informadoOuUnico } from './operacoes.js';

const tx = (ids: number[]) =>
  ({ uma: async () => null, consultar: async () => ids.map((id) => ({ id })) }) as unknown as Parameters<
    typeof informadoOuUnico
  >[0];
const pedir = (ids: number[]) =>
  informadoOuUnico(tx(ids), 'SELECT id FROM x WHERE ativo', [], null, 'carater', 'o caráter da internação');

describe('informado ou único', () => {
  it('a única opção vale sem escolha; com mais de uma, pede a escolha no campo', async () => {
    expect(await pedir([7])).toBe(7);
    await expect(pedir([7, 8])).rejects.toMatchObject({
      problema: {
        codigo: 'carater-obrigatorio',
        detail: 'Há mais de uma opção para o caráter da internação: escolha uma.',
      },
    });
  });
});
