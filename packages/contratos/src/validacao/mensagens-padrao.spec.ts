import { afterAll, beforeAll, describe, expect, it } from 'vitest';
import { z } from 'zod';
import { ligarMensagensPadrao } from './mensagens-padrao.js';

const antes = z.config().localeError;
const textos = (e: z.ZodType, v: unknown) => {
  const r = e.safeParse(v);
  return r.success ? [] : r.error.issues.map((i) => i.message);
};

describe('mensagens padrão dos contratos', () => {
  beforeAll(ligarMensagensPadrao);
  afterAll(() => void z.config({ localeError: antes }));

  it('fala português e não mostra termo técnico', () => {
    const e = z.object({
      n: z.number(),
      o: z.enum(['a', 'b']),
      l: z.array(z.string()),
      d: z.iso.date(),
      t: z.string().min(3),
      u: z.discriminatedUnion('k', [z.object({ k: z.literal('x') })]),
    });
    expect(textos(e, {})).toEqual(Array(6).fill('Preencha o campo obrigatório.'));
    const t = textos(e, { n: 'x', o: 'c', l: 1, d: '2026-99-99', t: 'ab', u: { k: 'y' } });
    expect(t).toEqual([
      'Digite um número.',
      'Escolha uma das opções disponíveis.',
      'Informe ao menos um item da lista.',
      'A data não é válida.',
      'Digite ao menos 3 caracteres.',
      expect.any(String),
    ]);
    expect(t.join(' ')).not.toMatch(/invalid|expected|received|undefined/i);
  });

  it('a mensagem escrita no esquema continua valendo', () => {
    expect(textos(z.string().min(2, 'Digite o nome.'), '')).toEqual(['Digite o nome.']);
  });
});
