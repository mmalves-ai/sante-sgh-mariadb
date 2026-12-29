// Todo relatório do catálogo tem a sua linha no banco (99zx_catalogo_relatorios_chaves.sql): sem ela, gerar, exportar e
// agendar recusam com "relatorio-nao-cadastrado". E o texto que a tela mostra não leva nome de coluna do sistema de origem.
import { readFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import { RELATORIOS_CATALOGO } from '@sgh/contratos';
import { describe, expect, it } from 'vitest';

const SEMENTE = readFileSync(
  fileURLToPath(
    new URL('../../../../../db/migracoes/19_REL/99zx_catalogo_relatorios_chaves.sql', import.meta.url),
  ),
  'utf8',
);

describe('catálogo de relatórios no banco', () => {
  it('nenhum relatório do catálogo fica sem a linha no banco', () => {
    const faltam = RELATORIOS_CATALOGO.filter((r) => !SEMENTE.includes(`'${r.codigo}'`)).map((r) => r.codigo);
    expect(faltam).toEqual([]);
  });

  it('a fórmula mostrada na tela está em português, sem nome de coluna', () => {
    const tecnicos = RELATORIOS_CATALOGO.filter((r) =>
      /[A-Z]+_[A-Z]|\b(QTDE|GLOSADO|FECHADA|RESLIB|DIGRES|DATA)\b/.test(r.formula),
    ).map((r) => r.codigo);
    expect(tecnicos).toEqual([]);
  });
});
