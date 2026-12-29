import { executarComoPlataforma } from '@sgh/nucleo';
import { describe, expect, it } from 'vitest';
import { MENSAGEM_CONTA_DA_PLATAFORMA, mensagemMesmaPessoa } from './mesma-pessoa.js';

describe('recusa por ser a mesma conta', () => {
  it('usuário do hospital: a mensagem do caso', () => {
    expect(mensagemMesmaPessoa('Quem pede não aprova.')).toBe('Quem pede não aprova.');
  });
  it('administrador da plataforma: a que explica a conta comum', async () => {
    const m = await executarComoPlataforma({ login: 'SINT.OUTRO' } as never, async () =>
      mensagemMesmaPessoa('Quem pede não aprova.'),
    );
    expect(m).toBe(MENSAGEM_CONTA_DA_PLATAFORMA);
  });
});
