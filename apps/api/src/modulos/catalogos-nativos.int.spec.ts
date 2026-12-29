// Os códigos nativos que a API procura pelo nome ao gravar (atendimento, estoque, conta e operadora) existem no cliente só com as
// migrações. Faltando um deles, o cliente novo recusa a operação inteira ("não está no catálogo deste cliente") e
// nenhuma tela diz que código cadastrar. Só leitura.
import { NucleoProprio } from '@sgh/nucleo';
import { afterAll, beforeAll, describe, expect, it } from 'vitest';
import { NATIVOS } from './catalogos-nativos.spec-util.js';

const CLIENTE = process.env['SGH_CLIENTE_TESTE']?.trim() || 'f22_o1';
const SEM_BANCO = process.env['SGH_NUCLEO_SEM_BANCO'] === '1';

describe.skipIf(SEM_BANCO)('códigos nativos do cliente (MariaDB)', () => {
  let nucleo: NucleoProprio;
  beforeAll(() => {
    nucleo = new NucleoProprio();
  });
  afterAll(() => nucleo?.encerrar());

  it.each(NATIVOS)('%s tem os valores que a API procura', async (tabela, valores, coluna = 'codigo') => {
    const achados = await nucleo.lerSomente({ cliente: CLIENTE, correlacao: 'nativos' }, (l) =>
      l.consultar<{ valor: string }>(
        `SELECT DISTINCT ${coluna} AS valor FROM ${tabela} WHERE ${coluna} IN (${valores.map(() => '?').join(', ')})`,
        [...valores],
        { teto: 100 },
      ),
    );
    // Sem distinção de maiúsculas, como a busca da API no banco (o código tem unicidade nessa mesma comparação).
    const chaves = (l: readonly string[]) => l.map((x) => x.toLowerCase()).sort();
    expect(chaves(achados.map((x) => x.valor))).toEqual(chaves(valores));
  });
});
