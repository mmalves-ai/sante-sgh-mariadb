import { describe, expect, it } from 'vitest';
import type { PortaFormularioNovo } from './formulario-novo-porta.js';
import { ServicoFormularioNovo } from './formulario-novo-servico.js';

describe('formulário novo guardado em outro formato', () => {
  it('o detalhe recusa com a orientação (409), não como falha do sistema', async () => {
    const porta = {
      versao: async () => ({
        id: 7,
        titulo: 'Escala sintética',
        definicao: { formato: 'antigo' },
        casos: [],
      }),
      hoje: async () => '2026-12-28',
      eventos: async () => [],
    } as unknown as PortaFormularioNovo;
    const erro = await new ServicoFormularioNovo(porta).detalhe({} as never, 7).catch((e: unknown) => e);
    expect(erro).toMatchObject({ extras: { codigo: 'definicao-ilegivel' } });
    expect((erro as { getStatus(): number }).getStatus()).toBe(409);
  });
});
