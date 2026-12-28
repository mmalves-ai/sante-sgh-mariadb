// O login real do administrador da plataforma em dados.ator, em toda linha da trilha feita na requisição dele.
import { describe, expect, it } from 'vitest';
import { atorPlataformaAtual, comAtorDaPlataforma, executarComoPlataforma } from './plataforma.js';

const dono = { login: 'plataforma:dono' };

describe('ator da plataforma na trilha', () => {
  it('fora da requisição da plataforma, a linha não muda', () => {
    const d = { operacao: 'x', dados: { a: 1 } };
    expect(atorPlataformaAtual()).toBeNull();
    expect(comAtorDaPlataforma(d)).toBe(d);
    expect(comAtorDaPlataforma(null)).toBeNull();
  });

  it('na requisição dele, o ator entra sem apagar o que a operação gravou, também depois de esperar o banco', async () => {
    await executarComoPlataforma(dono, async () => {
      await Promise.resolve();
      expect(comAtorDaPlataforma({ operacao: 'x', dados: { a: 1 } })).toEqual({
        operacao: 'x',
        dados: { a: 1, ator: 'plataforma:dono' },
      });
      expect(comAtorDaPlataforma(undefined)).toEqual({ dados: { ator: 'plataforma:dono' } });
      expect(comAtorDaPlataforma({ dados: [1] })).toEqual({
        dados: { valor: [1], ator: 'plataforma:dono' },
      });
      expect(comAtorDaPlataforma('texto')).toEqual({ valor: 'texto', dados: { ator: 'plataforma:dono' } });
    });
  });
});
