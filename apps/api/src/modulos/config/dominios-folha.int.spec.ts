// Rubricas, incidências, tabelas legais e faixas gravadas pelo CRUD genérico no MariaDB e lidas pela porta da folha.
// Massa sintética própria (códigos F53RUB*), limpa no fim. SGH_NUCLEO_SEM_BANCO=1 pula.
import { randomUUID } from 'node:crypto';
import { NucleoProprio } from '@sgh/nucleo';
import { afterAll, beforeAll, describe, expect, it } from 'vitest';
import { limparTrilhaDaMassa } from '../../teste/limpar-trilha.spec-util.js';
import { PortaRubricasPropria } from '../pessoas/rubricas/porta-rubricas-propria.js';
import { type DominioDeclarado, valoresParaBanco } from './dominios-catalogo.js';
import { type ContextoDominio, FonteDominiosPropria } from './dominios-fonte.js';

const CLIENTE = process.env['SGH_CLIENTE_TESTE']?.trim() || 'f22_o1';
const SEM_BANCO = process.env['SGH_NUCLEO_SEM_BANCO'] === '1';
const H = 'f53ruba';
const OUTRO = 'f53rubb';
const cor = { cliente: CLIENTE, correlacao: 'teste-f53rub' };
// Vigência muito à frente: não encosta em nenhuma tabela legal de verdade.
const INICIO = '2095-01-01';

describe.skipIf(SEM_BANCO)('cadastros da folha pela tela (MariaDB)', () => {
  let nucleo: NucleoProprio;
  let fonte: FonteDominiosPropria;
  const est: Record<string, number> = {};
  const id: Record<string, number> = {};
  const ctx = (hospital = H): ContextoDominio => ({
    hospital,
    usuarioId: null,
    login: 'f53rub',
    correlacao: 'teste-f53rub',
    chaveIdempotencia: `f53rub-${randomUUID()}`,
  });
  const dominio = async (recurso: string): Promise<DominioDeclarado> =>
    (await fonte.catalogo()).find((d) => d.modulo === 'pessoas' && d.recurso === recurso)!;
  const incluir = async (d: DominioDeclarado, v: Record<string, unknown>, h = H) =>
    (await fonte.incluir(ctx(h), d, valoresParaBanco(d, v as never, 'incluir'))).codigo;
  const alterar = (d: DominioDeclarado, codigo: string, versao: number, v: Record<string, unknown>, h = H) =>
    fonte.alterar(ctx(h), d, codigo, versao, valoresParaBanco(d, v as never, 'alterar'));

  const limpar = () =>
    nucleo.escrever(cor, async (e) => {
      await e.executar(
        "DELETE i FROM incidencia_rubrica i JOIN rubrica r ON r.id = i.rubrica_id WHERE r.codigo LIKE 'F53RUB%'",
      );
      await e.executar("DELETE FROM rubrica WHERE codigo LIKE 'F53RUB%'");
      await e.executar(
        'DELETE f FROM faixa_tabela_legal f JOIN tabela_legal_vigencia t ON t.id = f.tabela_legal_vigencia_id WHERE t.vigencia_inicio = ?',
        [INICIO],
      );
      await e.executar('DELETE FROM tabela_legal_vigencia WHERE vigencia_inicio = ?', [INICIO]);
      await e.executar("DELETE FROM tipo_rubrica WHERE codigo LIKE 'F53RUB%'");
      await e.executar("DELETE FROM tipo_referencia_rubrica WHERE codigo LIKE 'F53RUB%'");
      await e.executar("DELETE FROM codigo_incidencia_rubrica WHERE versao_fonte = 'F53RUB'");
      await limparTrilhaDaMassa(e, { codigos: [H, OUTRO] });
    });

  beforeAll(async () => {
    nucleo = new NucleoProprio();
    fonte = new FonteDominiosPropria(nucleo, CLIENTE);
    await limpar();
    const agora = new Date();
    await nucleo.escrever(cor, async (e) => {
      for (const c of [H, OUTRO]) {
        const x = await e.uma<{ id: number }>('SELECT id FROM estabelecimento WHERE codigo = ?', [c]);
        est[c] = x
          ? Number(x.id)
          : await e.inserir(
              'INSERT INTO estabelecimento (codigo, nome_fantasia, razao_social, criado_em) VALUES (?, ?, ?, ?)',
              [c, `Hospital sintético ${c}`, `Hospital sintético ${c} (fictício)`, agora],
            );
      }
      id['tipo'] = await e.inserir(
        "INSERT INTO tipo_rubrica (codigo, descricao, natureza, sinal, criado_em) VALUES ('F53RUBP', 'Provento sintético', 'provento', 1, ?)",
        [agora],
      );
      id['ref'] = await e.inserir(
        "INSERT INTO tipo_referencia_rubrica (codigo, descricao, unidade, criado_em) VALUES ('F53RUBV', 'Valor sintético', 'valor', ?)",
        [agora],
      );
      for (const t of ['inss', 'irrf'])
        id[t] = await e.inserir(
          "INSERT INTO codigo_incidencia_rubrica (tributo, codigo_incidencia, descricao, versao_fonte, criado_em) VALUES (?, '97', 'Base sintética', 'F53RUB', ?)",
          [t, agora],
        );
      id['natureza'] = Number(
        (await e.uma<{ id: number }>('SELECT MIN(id) AS id FROM natureza_rubrica'))!.id,
      );
    });
  });
  afterAll(async () => {
    await limpar();
    await nucleo.encerrar();
  });

  it('rubrica: inclui, lê, altera, versiona o mesmo código por vigência e a folha a enxerga; outro hospital não', async () => {
    const d = await dominio('rubrica');
    const v = {
      codigo: 'F53RUB1',
      descricao: 'Gratificação de função — coordenação',
      tipoRubricaId: id['tipo'],
      naturezaRubricaId: id['natureza'],
      tipoReferenciaRubricaId: id['ref'],
      vigenciaInicio: '2026-01-01',
      vigenciaFim: '2026-02-28',
      percentualIncidencia: 12.3456,
      formula: 'salario * 0,1',
      papelResumoFolha: 'proventos',
      usaEmFerias: 'sim',
      incideDsr: 'sim',
    };
    expect(() => valoresParaBanco(d, { ...v, naturezaRubricaId: null } as never, 'incluir')).toThrow();
    const c = await incluir(d, v);
    expect((await fonte.item(H, d, c))!.valores).toMatchObject({
      ...v,
      adicional: null,
      usaEmRescisao: 'nao',
    });
    const segunda = await incluir(d, { ...v, vigenciaInicio: '2026-03-01', vigenciaFim: null });
    expect(segunda).not.toBe(c);
    await alterar(d, segunda, 1, { descricao: 'Gratificação de chefia', percentualIncidencia: 15.5 });
    expect((await fonte.item(H, d, segunda))!.valores).toMatchObject({
      descricao: 'Gratificação de chefia',
      percentualIncidencia: 15.5,
      vigenciaInicio: '2026-03-01',
    });
    await expect(alterar(d, c, 1, { vigenciaFim: '2025-12-31' })).rejects.toMatchObject({
      problema: { codigo: 'vigencia-invertida' },
    });
    expect((await fonte.listar(OUTRO, d, true)).itens).toEqual([]);
    id['rubrica'] = Number(segunda);
  });

  it('incidência: exige o código do mesmo tributo, chega à folha, inativa e reativa; outro hospital não a alcança', async () => {
    const d = await dominio('incidenciaRubrica');
    const campo = d.campos.find((x) => x.campo === 'codigoIncidenciaRubricaId')!;
    const opcoes = await fonte.opcoes(H, d, campo, { busca: 'imposto 97 sintética' });
    expect(opcoes.opcoes.map((o) => o.rotulo)).toEqual(['Imposto de renda (IRRF): 97 - Base sintética']);
    const v = { rubricaId: id['rubrica'], tributo: 'inss', vigenciaInicio: '2026-03-01', vigenciaFim: null };
    await expect(incluir(d, { ...v, codigoIncidenciaRubricaId: id['irrf'] })).rejects.toMatchObject({
      problema: { codigo: 'codigo-de-outro-tributo' },
    });
    const c = await incluir(d, { ...v, codigoIncidenciaRubricaId: id['inss'] });
    expect(await fonte.item(H, d, c)).toMatchObject({
      ativo: true,
      valores: { ...v, codigoIncidenciaRubricaId: id['inss'] },
    });
    const folha = async () =>
      (
        await new PortaRubricasPropria(nucleo).rubricas(
          { cliente: CLIENTE, estabelecimento: est[H]!, usuario: null, correlacao: 't' } as never,
          null,
        )
      ).find((r) => r.id === id['rubrica'])?.esocial.inss;
    expect(await folha()).toBe('97');
    expect(await fonte.item(OUTRO, d, c)).toBeNull();
    expect((await fonte.listar(OUTRO, d, true)).itens.map((x) => x.codigo)).not.toContain(c);
    await expect(alterar(d, c, 1, { vigenciaInicio: '2026-04-01' }, OUTRO)).rejects.toThrow();
    await fonte.mudarSituacao(ctx(), d, c, 1, false, 'Teste de inativação');
    expect(await folha()).toBeNull();
    expect((await fonte.listar(H, d, false)).itens).toEqual([]);
    expect((await fonte.listar(H, d, true)).itens).toEqual([
      expect.objectContaining({ codigo: c, ativo: false }),
    ]);
    await fonte.mudarSituacao(ctx(), d, c, 2, true, 'Teste de reativação');
    expect(await folha()).toBe('97');
  });

  it('tabela legal e faixas: gravadas pela tela, aparecem na folha na vigência delas', async () => {
    const t = await dominio('tabelaLegalFolha');
    const f = await dominio('faixaTabelaLegal');
    const tabela = await incluir(t, {
      tipoTabela: 'irrf',
      vigenciaInicio: INICIO,
      deducaoDependente: 189.59,
      fundamentoLegal: 'Lei sintética nº 1',
    });
    const opcoes = await fonte.opcoes(
      H,
      f,
      f.campos.find((x) => x.campo === 'tabelaLegalVigenciaId')!,
      {
        valores: [Number(tabela)],
      },
    );
    expect(opcoes.opcoes).toEqual([
      { valor: tabela, rotulo: 'Imposto de renda (IRRF) (desde 01/01/2095)', ativo: true },
    ]);
    const base = { tabelaLegalVigenciaId: Number(tabela), aliquota: 0, parcelaDeduzir: 0 };
    await incluir(f, { ...base, sequencia: 1, limiteInferior: 0, limiteSuperior: 2428.8 });
    const b = await incluir(f, {
      ...base,
      sequencia: 2,
      limiteInferior: 2428.81,
      limiteSuperior: null,
      aliquota: 7,
    });
    await alterar(f, b, 1, { aliquota: 7.5, parcelaDeduzir: 182.16 });
    await expect(alterar(f, b, 2, { limiteSuperior: 10 })).rejects.toMatchObject({
      problema: { codigo: 'faixa-invertida' },
    });
    const lidas = await new PortaRubricasPropria(nucleo).tabelasLegais({
      cliente: CLIENTE,
      estabelecimento: est[H]!,
      usuario: null,
      correlacao: 't',
    } as never);
    expect(lidas.find((x) => x.inicio === INICIO)?.irrf).toMatchObject({
      deducaoDependente: 18_959,
      faixas: [
        { de: 0, ate: 242_880, aliquota: 0, deducao: 0 },
        { de: 242_881, ate: null, aliquota: 750, deducao: 18_216 },
      ],
    });
  });
});
