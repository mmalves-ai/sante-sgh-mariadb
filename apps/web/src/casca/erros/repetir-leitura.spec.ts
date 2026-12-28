import { expect, it } from 'vitest';
import { ErroApi, repetirLeitura } from './problem-details.js';

it('recusa da API (4xx) aparece na hora; falha de rede ou do servidor tenta mais uma vez', () => {
  for (const status of [400, 403, 404, 409]) expect(repetirLeitura(0, new ErroApi(null, status))).toBe(false);
  expect(repetirLeitura(0, new ErroApi(null, 503))).toBe(true);
  expect(repetirLeitura(0, new TypeError('rede'))).toBe(true);
  expect(repetirLeitura(1, new ErroApi(null, 503))).toBe(false);
});
