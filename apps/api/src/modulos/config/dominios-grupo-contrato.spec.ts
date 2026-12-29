// O grupo (subitem) do domínio cuja tabela é de uma área e cujo contrato declara o vocabulário em outro módulo, com o
// mesmo recurso: o mapa explícito tabela → contrato dono (CONTRATO_DA_TABELA) põe o domínio no subitem declarado, sem
// mudar a permissão (a do módulo da área), e nenhum outro domínio muda de grupo.
import { describe, expect, it } from 'vitest';
import { DOMINIOS_DECLARADOS, dominioPublico } from '@sgh/contratos';
import {
  CONTRATO_DA_TABELA,
  MODULO_DA_AREA,
  SUBITEM_DA_TABELA,
  camelo,
  declararDominio,
  subitemDaArea,
  subitemDoDominio,
  type ColunaMeta,
} from './dominios-catalogo.js';
import { dominiosSinteticos } from './dominios-fonte.js';
import { TABELAS_DOMINIO } from './dominios-tabelas.js';

/** Fora do mapa, de propósito (decisão registrada): o contrato fala de outro vocabulário com o mesmo nome. */
const FORA_DO_MAPA: ReadonlySet<string> = new Set([
  'origem_lancamento contabil.origemLancamento',
  'tipo_lancamento operadora.tipoLancamento',
  'tipo_endereco operadora.tipoEndereco',
]);

const tabelas = Object.entries(TABELAS_DOMINIO).flatMap(([area, ts]) =>
  ts.map((tabela) => ({ tabela, area, modulo: MODULO_DA_AREA[area]!, recurso: camelo(tabela) })),
);

/** As tabelas cujo `<módulo da área>.<recurso>` o contrato não declara, mas outro módulo declara o mesmo recurso. */
const residuo = tabelas.flatMap((t) =>
  dominioPublico(t.modulo, t.recurso)
    ? []
    : DOMINIOS_DECLARADOS.filter((d) => d.recurso === t.recurso).map((d) => ({ ...t, contrato: d })),
);

const col = (coluna: string, tipo = 'varchar', tipoColuna = 'varchar(60)'): ColunaMeta => ({
  coluna,
  tipo,
  tipoColuna,
  nulo: false,
  temPadrao: false,
  tamanho: 60,
  escala: null,
  comentario: '',
  gerada: false,
  referencia: null,
});
const basicas = [
  col('id', 'bigint', 'bigint(20)'),
  col('codigo'),
  col('descricao'),
  col('ativo', 'tinyint', 'tinyint(1)'),
  col('versao', 'int', 'int(11)'),
];

describe('domínio com o vocabulário declarado em outro módulo: o subitem é o do contrato dono', () => {
  it('o resíduo tem os 26 pares contrato × tabela, todos no mapa ou fora dele com decisão', () => {
    expect(residuo).toHaveLength(26);
    const semDecisao = residuo.filter(
      (r) =>
        CONTRATO_DA_TABELA[r.tabela] !== `${r.contrato.modulo}.${r.recurso}` &&
        !FORA_DO_MAPA.has(`${r.tabela} ${r.contrato.modulo}.${r.recurso}`),
    );
    expect(semDecisao.map((r) => `${r.tabela} ${r.contrato.modulo}.${r.recurso}`)).toEqual([]);
  });

  it('toda tabela do mapa é de domínio, sem contrato no próprio módulo, e o contrato dono existe com o mesmo recurso', () => {
    const porTabela = new Map(tabelas.map((t) => [t.tabela, t]));
    for (const [tabela, dono] of Object.entries(CONTRATO_DA_TABELA)) {
      const t = porTabela.get(tabela);
      expect(t, tabela).toBeDefined();
      expect(dominioPublico(t!.modulo, t!.recurso), tabela).toBeUndefined();
      const [m, r] = dono.split('.') as [string, string];
      expect(r, tabela).toBe(t!.recurso);
      expect(dominioPublico(m, r), dono).toBeDefined();
    }
  });

  it('cada tabela do mapa cai no subitem declarado pelo contrato dono, e a permissão segue a do módulo da área', () => {
    expect(Object.keys(CONTRATO_DA_TABELA)).toHaveLength(23);
    for (const [tabela, dono] of Object.entries(CONTRATO_DA_TABELA)) {
      const t = tabelas.find((x) => x.tabela === tabela)!;
      const [m, r] = dono.split('.') as [string, string];
      const d = declararDominio(tabela, t.area, '', basicas);
      expect(d?.subitem, tabela).toBe(dominioPublico(m, r)!.subitem);
      expect(d?.modulo, tabela).toBe(t.modulo);
      expect(d?.recurso, tabela).toBe(t.recurso);
    }
    expect(subitemDoDominio('ocupacional', 'tipoFranquia', 'SGO', 'tipo_franquia')).toBe('operadoraDominios');
    expect(subitemDoDominio('financeiro', 'origemBem', 'FIN', 'origem_bem')).toBe('patrimonioBens');
    expect(subitemDoDominio('administracao', 'oidIcp', 'ADM', 'oid_icp')).toBe('assinaturaCadastros');
    // O nome na tela é o do contrato dono, não o da tabela ("Oid icp").
    const rotulo = (tabela: string) => dominiosSinteticos().find((d) => d.tabela === tabela)?.rotulo;
    expect(rotulo('oid_icp')).toEqual({ singular: 'OID ICP-Brasil', plural: 'OIDs ICP-Brasil' });
    expect(rotulo('tipo_certificado')).toEqual({
      singular: 'Tipo de certificado',
      plural: 'Tipos de certificado aceitos (A1, A3, em nuvem, assinatura eletrônica avançada)',
    });
    expect(subitemDoDominio('cirurgia', 'modoVentilatorio', 'CC', 'modo_ventilatorio')).toBe('clinicos');
  });

  it('a tabela com item de menu próprio vai ao grupo do menu: existe, não repete o mapa do contrato e muda de grupo', () => {
    for (const [tabela, subitem] of Object.entries(SUBITEM_DA_TABELA)) {
      const t = tabelas.find((x) => x.tabela === tabela);
      expect(t, tabela).toBeDefined();
      expect(CONTRATO_DA_TABELA[tabela], tabela).toBeUndefined();
      expect(declararDominio(tabela, t!.area, '', basicas)?.subitem, tabela).toBe(subitem);
    }
  });

  it('nenhum outro domínio muda de grupo: fora do mapa, o subitem é o de antes (contrato do módulo da área ou área)', () => {
    const mudou = tabelas
      .filter((t) => CONTRATO_DA_TABELA[t.tabela] === undefined && SUBITEM_DA_TABELA[t.tabela] === undefined)
      .filter(
        (t) =>
          subitemDoDominio(t.modulo, t.recurso, t.area, t.tabela) !==
          (dominioPublico(t.modulo, t.recurso)?.subitem ?? subitemDaArea(t.area)),
      );
    expect(mudou.map((t) => t.tabela)).toEqual([]);
    expect(subitemDoDominio('faturamento', 'origemLancamento', 'FAT', 'origem_lancamento')).toBe('hotelaria');
    expect(subitemDoDominio('cadastro', 'tipoEndereco', 'CAD', 'tipo_endereco')).toBe('demograficos');
  });
});
