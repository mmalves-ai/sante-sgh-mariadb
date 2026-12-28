import { expect, it } from 'vitest';
import { textoNaoLiberado } from './apoio-gravacao.js';

it.each([
  ['a escala de plantão', 'A escala de plantão ainda não foi liberada para gravar'],
  ['o ponto', 'O ponto ainda não foi liberado para gravar'],
  ['os treinamentos', 'Os treinamentos ainda não foram liberados para gravar'],
  ['as compras', 'As compras ainda não foram liberadas para gravar'],
])('o aviso concorda com %s', (nome, inicio) => {
  expect(textoNaoLiberado(nome).startsWith(inicio)).toBe(true);
});
