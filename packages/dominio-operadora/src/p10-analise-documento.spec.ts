import { describe, expect, it } from 'vitest';
import { analisarDocumentoDoPortal } from './portal-prestador-pedidos.js';

describe('P10: análise do documento enviado pelo portal do prestador', () => {
  it('aceita o documento recebido ou em validação, sem motivo', () => {
    expect(analisarDocumentoDoPortal('recebido', 'aceitar', 'ignorado')).toEqual({
      situacao: 'aceito',
      motivo: null,
    });
    expect(analisarDocumentoDoPortal('validando', 'aceitar', null)).toEqual({
      situacao: 'aceito',
      motivo: null,
    });
  });
  it('recusa só com o motivo, aparado e até 500 caracteres', () => {
    expect(analisarDocumentoDoPortal('recebido', 'recusar', '  Alvará vencido ')).toEqual({
      situacao: 'rejeitado',
      motivo: 'Alvará vencido',
    });
    expect(analisarDocumentoDoPortal('recebido', 'recusar', ' ')).toEqual({
      problema: { codigo: 'recusa-sem-motivo', campo: 'motivo' },
    });
    expect(analisarDocumentoDoPortal('recebido', 'recusar', 'x'.repeat(501))).toEqual({
      problema: { codigo: 'motivo-longo', campo: 'motivo' },
    });
  });
  it('documento já decidido não volta', () => {
    for (const s of ['aceito', 'rejeitado', 'processado'])
      expect(analisarDocumentoDoPortal(s, 'aceitar', null)).toEqual({
        problema: { codigo: 'documento-ja-analisado', campo: 'situacao' },
      });
  });
});
