// Massa sintética dos leitos: a ocupação muda com a data, mas toda acomodação tem leito livre todo dia (as jornadas de
// admissão e de reserva dependem disso). Dados SINTÉTICOS.
import { describe, expect, it } from 'vitest';
import { FonteInternacaoMemoria } from './fonte-memoria.js';

describe('leitos livres na massa sintética', () => {
  it('em qualquer dia de um semestre, cada acomodação tem ao menos dois leitos livres e nenhum com dois pacientes', async () => {
    const inicio = Date.UTC(2026, 9, 1, 14);
    for (let d = 0; d < 180; d++) {
      const fonte = new FonteInternacaoMemoria({ agora: () => inicio + d * 86_400_000 });
      const l = await fonte.leiturasPainel();
      for (const a of l.acomodacoes) {
        const livres = l.leitos.filter(
          (x) => x.acomodacao === a.acomodacao && x.bloco === a.bloco && x.status === 'A' && x.reg === 0,
        );
        expect(livres.length, `${a.acomodacao}, dia ${d}`).toBeGreaterThanOrEqual(2);
      }
      const ocupados = l.abertas.map((x) => `${x.bloco}/${x.acomodacao}/${x.leito}`);
      expect(new Set(ocupados).size).toBe(ocupados.length);
    }
  });
});
