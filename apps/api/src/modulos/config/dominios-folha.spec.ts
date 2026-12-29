// Cadastros da folha no CRUD genérico: a permissão que vale para cada um e a gravação em memória pelo número do registro.
import { describe, expect, it } from 'vitest';
import { ErroValorCampo, permissoesQueValem, valoresParaBanco } from './dominios-catalogo.js';
import { fonteDominiosMemoria } from './dominios-fonte.js';

const achar = async (fonte: ReturnType<typeof fonteDominiosMemoria>, recurso: string) =>
  (await fonte.catalogo()).find((d) => d.modulo === 'pessoas' && d.recurso === recurso)!;

describe('cadastros da folha', () => {
  it('incluir rubrica e mexer nas incidências é de quem altera as rubricas; as faixas seguem a tabela legal', async () => {
    const fonte = fonteDominiosMemoria();
    const rubrica = await achar(fonte, 'rubrica');
    expect(permissoesQueValem(rubrica, 'criar')).toEqual(['pessoas.rubrica.editar']);
    expect(permissoesQueValem(rubrica, 'inativar')).toEqual(['pessoas.rubrica.inativar']);
    const incidencia = await achar(fonte, 'incidenciaRubrica');
    expect(permissoesQueValem(incidencia, 'ler')).toEqual(['pessoas.rubrica.ler']);
    expect(permissoesQueValem(incidencia, 'editar')).toEqual(['pessoas.rubrica.editar']);
    const faixa = await achar(fonte, 'faixaTabelaLegal');
    for (const a of ['ler', 'criar', 'editar', 'inativar', 'exportar'] as const)
      expect(permissoesQueValem(faixa, a)).toEqual([`pessoas.tabelaLegalFolha.${a}`]);
  });

  it('a rubrica é achada pelo número do registro (o código se repete a cada vigência) e se altera por ele', async () => {
    const fonte = fonteDominiosMemoria();
    const d = await achar(fonte, 'rubrica');
    const primeira = (await fonte.item('h', d, '1'))!;
    expect(primeira.valores['descricao']).toBe('Salário base');
    const { codigo: _c, ...resto } = primeira.valores;
    void _c;
    const nova = await fonte.incluir(
      {} as never,
      d,
      valoresParaBanco(d, { ...resto, codigo: '1', vigenciaInicio: '2027-01-01' }, 'incluir'),
    );
    expect(nova.codigo).not.toBe('1');
    await fonte.alterar(
      {} as never,
      d,
      nova.codigo,
      1,
      valoresParaBanco(d, { descricao: 'Salário 2027' }, 'alterar'),
    );
    expect((await fonte.item('h', d, nova.codigo))!.valores['descricao']).toBe('Salário 2027');
    expect((await fonte.item('h', d, '1'))!.valores['descricao']).toBe('Salário base');
  });

  it('o tributo da incidência é obrigatório', async () => {
    const d = await achar(fonteDominiosMemoria(), 'incidenciaRubrica');
    expect(() => valoresParaBanco(d, { rubricaId: 1, vigenciaInicio: '2026-01-01' }, 'incluir')).toThrow(
      ErroValorCampo,
    );
  });
});
