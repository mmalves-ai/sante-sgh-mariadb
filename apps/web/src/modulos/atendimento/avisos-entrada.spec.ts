import { readFileSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';
import { describe, expect, it } from 'vitest';
import { avisosDaEntrada } from './avisos-entrada.js';

const AQUI = dirname(fileURLToPath(import.meta.url));

describe('avisos da entrada do paciente', () => {
  it('a conta que não abriu aparece com o motivo, e o responsável que falta também', () => {
    expect(
      avisosDaEntrada({
        reg: 1,
        alertaConta: 'tipo-conta-inexistente',
        alertaContaMotivo: 'Falta o tipo de conta.',
        alertaRepresentacaoMotivo: 'Menor sem responsável no cadastro.',
      }),
    ).toEqual([
      'A conta do paciente não foi aberta. Falta o tipo de conta. Avise o faturamento.',
      'Menor sem responsável no cadastro.',
    ]);
  });
  it('sem pendência não há aviso', () =>
    expect(avisosDaEntrada({ reg: 1, alertaContaMotivo: '' })).toEqual([]));
  it('a abertura do atendimento e a internação mostram os avisos', () => {
    for (const t of ['telas/AbrirAtendimentoTela.vue', '../adt/telas/AdmissaoTela.vue'])
      expect(readFileSync(join(AQUI, t), 'utf8')).toContain('avisosDaEntrada(r.resultado)');
  });
});
