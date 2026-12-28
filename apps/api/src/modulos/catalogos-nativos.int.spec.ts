// Os códigos nativos que a API procura pelo nome ao gravar (atendimento, estoque, conta e operadora) existem no cliente só com as
// migrações. Faltando um deles, o cliente novo recusa a operação inteira ("não está no catálogo deste cliente") e
// nenhuma tela diz que código cadastrar. Só leitura.
import { NucleoProprio } from '@sgh/nucleo';
import { afterAll, beforeAll, describe, expect, it } from 'vitest';
import { TIPO_MOVIMENTO } from './suprimentos/porta-propria.js';

const CLIENTE = process.env['SGH_CLIENTE_TESTE']?.trim() || 'f22_o1';
const SEM_BANCO = process.env['SGH_NUCLEO_SEM_BANCO'] === '1';

const NATIVOS: readonly (readonly [string, readonly string[]])[] = [
  ['categoria_atendimento', ['consulta', 'pa', 'exame', 'requisicaoLab']],
  ['tipo_movimento_estoque', Object.values(TIPO_MOVIMENTO)],
  ['tipo_entrada_estoque', ['compra', 'doacao']],
  ['motivo_ajuste_estoque', ['inventario']],
  ['origem_lancamento', ['estoque']],
  ['tipo_guia_plano', ['consulta', 'sp_sadt', 'internacao', 'resumo_internacao', 'honorario']],
  ['tipo_lancamento_fatura', ['franquia']],
];

describe.skipIf(SEM_BANCO)('códigos nativos do cliente (MariaDB)', () => {
  let nucleo: NucleoProprio;
  beforeAll(() => {
    nucleo = new NucleoProprio();
  });
  afterAll(() => nucleo?.encerrar());

  it.each(NATIVOS)('%s tem os códigos que a API procura', async (tabela, codigos) => {
    const achados = await nucleo.lerSomente({ cliente: CLIENTE, correlacao: 'nativos' }, (l) =>
      l.consultar<{ codigo: string }>(
        `SELECT codigo FROM ${tabela} WHERE codigo IN (${codigos.map(() => '?').join(', ')})`,
        [...codigos],
        { teto: 100 },
      ),
    );
    expect(achados.map((x) => x.codigo).sort()).toEqual([...codigos].sort());
  });
});
