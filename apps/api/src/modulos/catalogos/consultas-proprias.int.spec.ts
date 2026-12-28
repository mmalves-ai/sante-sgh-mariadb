// As consultas dos catálogos no banco próprio (MariaDB real; só leitura de tabelas de referência): toda tabela que a tela
// oferece responde (nenhuma dá "não encontrada" nem erro de SQL). SGH_NUCLEO_SEM_BANCO=1 pula este arquivo.
import { entidadeConsultaCatalogo } from '@sgh/contratos';
import { NucleoProprio } from '@sgh/nucleo';
import { afterAll, describe, expect, it } from 'vitest';
import { consultaPropria, ENTIDADES_PROPRIAS } from './consultas-proprias.js';

const CLIENTE = process.env['SGH_CLIENTE_TESTE']?.trim() || 'f22_o3';

describe.skipIf(process.env['SGH_NUCLEO_SEM_BANCO'] === '1')('consultas dos catálogos (MariaDB)', () => {
  const nucleo = new NucleoProprio();
  afterAll(() => nucleo.encerrar());

  it('as entidades oferecidas são do contrato e incluem as listas da tela da TUSS, dos medicamentos e do fiscal', () => {
    for (const e of ENTIDADES_PROPRIAS) expect(entidadeConsultaCatalogo(e), e).not.toBeNull();
    expect(ENTIDADES_PROPRIAS).toEqual(
      expect.arrayContaining(['motivoGlosa', 'dcb', 'cfop', 'tissTipoGuia']),
    );
  });

  it.each(ENTIDADES_PROPRIAS)(
    '%s: lista e busca respondem',
    async (entidade) => {
      for (const busca of [null, '1', 'ação'])
        expect(
          await nucleo.lerSomente({ cliente: CLIENTE, correlacao: 't-consultas-proprias' }, (l) =>
            consultaPropria(l, entidade, { busca, pagina: 0, porPagina: 5 }),
          ),
        ).toMatchObject({ total: expect.any(Number) });
    },
    60_000,
  );
});
