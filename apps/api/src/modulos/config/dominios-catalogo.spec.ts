// Unidade da declaração derivada dos metadados (dominios-catalogo.ts): puro, sem banco.
import { CATALOGO_DECLARADO, DOMINIOS_DECLARADOS } from '@sgh/contratos';
import { describe, expect, it } from 'vitest';
import {
  ErroValorCampo,
  MODULO_DA_AREA,
  camelo,
  campoDaColuna,
  declararDominio,
  permissoesQueValem,
  recursoDaTabela,
  subitemDaArea,
  subitemDoDominio,
  tabelasDeDominio,
  type ColunaMeta,
  type DominioDeclarado,
  valorParaTela,
  valoresParaBanco,
  temTabelaDeDominio,
} from './dominios-catalogo.js';
import { fonteDominiosMemoria } from './dominios-fonte.js';
import { listaDaRegra, rotuloDoValor } from './dominios-valores.js';

const col = (coluna: string, tipo: string, o: Partial<ColunaMeta> = {}): ColunaMeta => ({
  coluna,
  tipo,
  tipoColuna: tipo,
  nulo: false,
  temPadrao: false,
  tamanho: null,
  escala: null,
  comentario: '',
  gerada: false,
  referencia: null,
  ...o,
});

const COLUNAS = [
  col('id', 'bigint'),
  col('codigo', 'varchar', { tamanho: 10 }),
  col('descricao', 'varchar', { tamanho: 20 }),
  col('ativo', 'tinyint', { tipoColuna: 'tinyint(1)', temPadrao: true }),
  col('exige_horario', 'tinyint', { tipoColuna: 'tinyint(1)', temPadrao: true }),
  col('valor', 'decimal', { escala: 2, tipoColuna: 'decimal(10,2) unsigned', nulo: true, temPadrao: true }),
  col('inicio', 'date', { nulo: true, temPadrao: true }),
  col('hora', 'time', { nulo: true, temPadrao: true }),
  col('tipo_id', 'bigint', { tipoColuna: 'bigint(20) unsigned', referencia: 'tipo_exemplo' }),
  col('chave_escopo', 'varchar', { gerada: true }),
  col('criado_em', 'datetime'),
  col('versao', 'int', { temPadrao: true }),
];

import { CADASTROS_ESTRUTURA, faixaInvertida, marcasDoTipo } from './dominios-estrutura.js';
describe('declaração do domínio pelos metadados', () => {
  const d = declararDominio('exemplo_dominio', 'CAD', 'Exemplos de domínio', COLUNAS)!;

  it('módulo pela área, recurso em camelCase, subitem e ações; colunas do núcleo e geradas fora', () => {
    expect(d).toMatchObject({
      modulo: 'cadastro',
      recurso: 'exemploDominio',
      subitem: 'demograficos',
      natureza: 'editavel',
    });
    expect(d.acoes).toEqual(['ler', 'criar', 'editar', 'inativar', 'exportar']);
    expect(d.campos.map((c) => c.campo)).toEqual([
      'codigo',
      'descricao',
      'exigeHorario',
      'valor',
      'inicio',
      'hora',
      'tipoId',
    ]);
    expect(d.rotulo.plural).toBe('Exemplos de domínio');
  });

  it('tipos: booleano como Sim/Não, decimal com casas, data, hora e referência pela FK', () => {
    const c = Object.fromEntries(d.campos.map((x) => [x.campo, x]));
    expect(c['exigeHorario']).toMatchObject({ tipo: 'letra', booleano: true, obrigatorio: false });
    expect(c['valor']).toMatchObject({ tipo: 'decimal', casas: 2, minimo: 0 });
    expect(c['inicio']?.tipo).toBe('data');
    expect(c['hora']?.tipo).toBe('hora');
    expect(c['tipoId']).toMatchObject({ tipo: 'referencia', referencia: 'tipoExemplo', obrigatorio: true });
    expect(c['codigo']).toMatchObject({ obrigatorio: true, editavel: false, maxBytes: 10, codigo: 'manual' });
  });

  it('tabela sem a forma de domínio, ou de área sem módulo, não é declarada', () => {
    expect(
      declararDominio(
        'x',
        'CAD',
        '',
        COLUNAS.filter((c) => c.coluna !== 'ativo'),
      ),
    ).toBeNull();
    expect(declararDominio('x', 'ZZZ', '', COLUNAS)).toBeNull();
  });

  it('catálogo do sistema é só consulta', () => {
    expect(declararDominio('acao_sistema', 'ADM', '', COLUNAS)).toMatchObject({
      natureza: 'sistema',
      acoes: ['ler', 'exportar'],
    });
  });

  it('valores da tela → banco: converte, confere e recusa com a lista de campos', () => {
    expect(
      valoresParaBanco(
        d,
        {
          codigo: 'A1',
          descricao: ' Um ',
          exigeHorario: 'sim',
          valor: '10,5',
          inicio: '2026-01-31',
          tipoId: 3,
        },
        'incluir',
      ),
    ).toEqual({
      codigo: 'A1',
      descricao: 'Um',
      exige_horario: true,
      valor: 10.5,
      inicio: '2026-01-31',
      tipo_id: 3,
    });
    const erro = (() => {
      try {
        valoresParaBanco(
          d,
          { codigo: 'A1', descricao: 'x'.repeat(21), valor: '1.234', hora: '25:00', outro: 1 },
          'incluir',
        );
      } catch (e) {
        return e;
      }
      return null;
    })();
    expect(erro).toBeInstanceOf(ErroValorCampo);
    expect([...(erro as ErroValorCampo).campos].sort()).toEqual([
      'descricao',
      'hora',
      'outro',
      'tipoId',
      'valor',
    ]);
    // Na alteração, o código não muda e só o enviado vai ao banco.
    expect(() => valoresParaBanco(d, { codigo: 'B2' }, 'alterar')).toThrow(ErroValorCampo);
    expect(valoresParaBanco(d, { descricao: 'Dois', inicio: '' }, 'alterar')).toEqual({
      descricao: 'Dois',
      inicio: null,
    });
  });

  it('valor do banco → tela', () => {
    const c = Object.fromEntries(d.campos.map((x) => [x.campo, x]));
    expect(valorParaTela(c['exigeHorario']!, 1)).toBe('sim');
    expect(valorParaTela(c['exigeHorario']!, 0)).toBe('nao');
    expect(valorParaTela(c['hora']!, '08:30:00')).toBe('08:30');
    expect(valorParaTela(c['inicio']!, new Date(2026, 0, 31))).toBe('2026-01-31');
    expect(valorParaTela(c['valor']!, '10.50')).toBe(10.5);
    expect(valorParaTela(c['descricao']!, null)).toBeNull();
  });

  it('a lista gerada das tabelas de domínio tem centenas de tabelas, todas em snake_case', () => {
    const t = tabelasDeDominio();
    expect(t.size).toBeGreaterThan(600);
    for (const nome of t.keys()) expect(nome).toMatch(/^[a-z][a-z0-9_]*$/);
    expect(camelo('grau_priorizacao_gut')).toBe('grauPriorizacaoGut');
  });
});

describe('subitem do domínio: o declarado no contrato vence o derivado da área', () => {
  const basicas = [
    col('id', 'bigint'),
    col('codigo', 'varchar', { tamanho: 30 }),
    col('descricao', 'varchar', { tamanho: 150 }),
    col('ativo', 'tinyint', { tipoColuna: 'tinyint(1)' }),
    col('versao', 'int', { temPadrao: true }),
  ];

  it('local_assistencia (PEP) vai ao subitem prescricaoLocais do contrato, não a clinicos', () => {
    expect(subitemDaArea('PEP')).toBe('clinicos');
    expect(declararDominio('local_assistencia', 'PEP', 'Local de assistência', basicas)?.subitem).toBe(
      'prescricaoLocais',
    );
    expect(subitemDoDominio('pep', 'localAssistencia', 'PEP')).toBe('prescricaoLocais');
  });

  it('sem declaração no contrato, o subitem segue a área; área sem subitem, hotelaria', () => {
    expect(declararDominio('tabela_sintetica_x', 'PEP', 'x', basicas)?.subitem).toBe('clinicos');
    expect(subitemDoDominio('financeiro', 'naoDeclaradoX', 'FIN')).toBe('hotelaria');
  });

  it('casa por módulo e recurso: o mesmo recurso declarado em outro módulo não muda o subitem', () => {
    // tipo_lancamento é FAT (módulo faturamento) no modelo; o contrato o declara em financeiro e em operadora.
    expect(subitemDoDominio('faturamento', 'tipoLancamento', 'FAT')).toBe('hotelaria');
  });

  // Levantamento dos grupos de domínios que ficavam sem o domínio (o subitem declarado no contrato difere do derivado
  // da área da tabela do modelo, com o mesmo módulo e recurso). Lista fechada: domínio novo nessa situação entra aqui
  // de propósito, e o catálogo já o põe no grupo certo.
  const AFETADOS: Readonly<Record<string, readonly string[]>> = {
    apoioExames: ['sadt.materialBiologico'],
    classificacaoExterna: ['integracao.perfilPrioridadeExterna'],
    faturamentoDominios: [
      'faturamento.classificacaoDespesa',
      'faturamento.grupoMotivoGlosa',
      'financeiro.formaRecebimento',
      'financeiro.tipoContaBancaria',
    ],
    financeiroCadastros: ['financeiro.tipoCobranca'],
    financeiroNaturezas: ['financeiro.naturezaOperacao'],
    financeiroRemessa: ['financeiro.ocorrenciaBancaria'],
    portariaCadastros: ['hotelaria.tipoVisitado', 'hotelaria.tipoVisitante'],
    prescricaoInteracoes: ['pep.classificacaoInteracao', 'pep.probabilidadeInteracao', 'pep.tipoInteracao'],
    prescricaoLocais: ['pep.localAssistencia'],
    recepcaoPaineis: ['recepcao.tipoPainel'],
    rhCadastroColaboradoresAdmissaoDependentes: [
      'pessoas.tipoColaborador',
      'pessoas.tipoFerias',
      'pessoas.tipoFolha',
    ],
    rhPontoEletronicoMarcacoesJustificativas: ['pessoas.tipoIntervalo'],
    rhProgramacaoEscalaBancoHoras: ['pessoas.classificacaoMarcacao', 'pessoas.tipoHora'],
  };

  it('os 13 grupos (22 domínios) afetados pela derivação só pela área, e o catálogo os põe no subitem do contrato', () => {
    const areaPorChave = new Map<string, string>();
    for (const [t, area] of tabelasDeDominio()) {
      const m = MODULO_DA_AREA[area];
      if (m) areaPorChave.set(`${m}.${camelo(t)}`, area);
    }
    const achados: Record<string, string[]> = {};
    for (const d of DOMINIOS_DECLARADOS) {
      const chave = `${d.modulo}.${d.recurso}`;
      const area = areaPorChave.get(chave);
      if (area === undefined || subitemDaArea(area) === d.subitem) continue;
      (achados[d.subitem] ??= []).push(chave);
      expect(subitemDoDominio(d.modulo, d.recurso, area)).toBe(d.subitem);
    }
    for (const l of Object.values(achados)) l.sort();
    expect(achados).toEqual(AFETADOS);
    expect(Object.keys(achados)).toHaveLength(13);
    expect(Object.values(achados).flat()).toHaveLength(22);
  });
});

describe('permissão, recurso e data do domínio', () => {
  it('a tabela sem permissão no catálogo aceita a das tabelas auxiliares; a que tem a própria, só a própria', () => {
    const codigos = new Set(CATALOGO_DECLARADO.map((p) => p.codigo));
    for (const acao of ['ler', 'criar', 'editar', 'inativar', 'exportar'] as const) {
      expect(
        permissoesQueValem({ modulo: 'pep', recurso: 'motivoReclassificacao', subitem: 'clinicos' }, acao),
      ).toEqual([`pep.motivoReclassificacao.${acao}`, `config.dominioAuxiliar.${acao}`]);
      expect(codigos.has(`config.dominioAuxiliar.${acao}`)).toBe(true);
    }
    expect(
      permissoesQueValem(
        { modulo: 'pep', recurso: 'localAssistencia', subitem: 'prescricaoLocais' },
        'editar',
      ),
    ).toEqual(['pep.localAssistencia.editar']);
  });

  it('quem vê o item de menu próprio lê as tabelas dele; gravar continua com as auxiliares', () => {
    const casos = [
      ['pep', 'intencaoTratamentoOncologico', 'oncologia', 'convenio.dominio.ler'],
      ['cadastro', 'alergeno', 'alergiasPrincipios', 'cadastro.alergia.ler'],
      ['sadt', 'bancadaAnalitica', 'setoresSadt', 'sadt.setorSadt.ler'],
      ['suprimentos', 'categoriaFornecimento', 'fornecedoresCategorias', 'suprimentos.categoria.ler'],
      ['pep', 'hemocomponente', 'prescricaoHemocomponentes', 'pep.hemocomponentePrescritivel.ler'],
    ] as const;
    for (const [modulo, recurso, subitem, doMenu] of casos) {
      const d = { modulo, recurso, subitem };
      expect(permissoesQueValem(d, 'ler'), recurso).toEqual([
        `${modulo}.${recurso}.ler`,
        'config.dominioAuxiliar.ler',
        doMenu,
      ]);
      expect(permissoesQueValem(d, 'editar'), recurso).toEqual([
        `${modulo}.${recurso}.editar`,
        'config.dominioAuxiliar.editar',
      ]);
    }
  });

  it('a especialidade usa o nome do contrato (menu, tela e permissão), também como referência', () => {
    expect(recursoDaTabela('especialidade_medica')).toBe('especialidade');
    expect(
      permissoesQueValem({ modulo: 'cadastro', recurso: 'especialidade', subitem: 'especialidades' }, 'ler'),
    ).toEqual(['cadastro.especialidade.ler']);
  });

  it('data que não existe no calendário é recusada; 29/02 de ano bissexto e 31/12 passam', () => {
    const data = campoDaColuna(
      {
        coluna: 'inicio',
        tipo: 'date',
        tipoColuna: 'date',
        nulo: false,
        temPadrao: false,
        tamanho: null,
        escala: null,
        comentario: '',
        gerada: false,
        referencia: null,
      },
      camelo,
    )!;
    const d = { campos: [data] } as unknown as DominioDeclarado;
    expect(valoresParaBanco(d, { inicio: '2028-02-29' }, 'alterar')).toEqual({ inicio: '2028-02-29' });
    expect(valoresParaBanco(d, { inicio: '2026-12-31' }, 'alterar')).toEqual({ inicio: '2026-12-31' });
    for (const inicio of ['2026-02-29', '2026-02-30', '2026-04-31'])
      expect(() => valoresParaBanco(d, { inicio }, 'alterar')).toThrow();
  });
});

describe('cadastros de estrutura (bloco, unidade de internação, centro de custo e setor de diagnóstico)', () => {
  const col = (coluna: string, o: Partial<ColunaMeta> = {}): ColunaMeta => ({
    coluna,
    tipo: 'varchar',
    tipoColuna: 'varchar(100)',
    nulo: false,
    temPadrao: false,
    tamanho: 100,
    escala: null,
    comentario: '',
    gerada: false,
    referencia: null,
    ...o,
  });
  const logico = { tipo: 'tinyint', tipoColuna: 'tinyint(1)', temPadrao: true, tamanho: null };
  const setor = declararDominio('setor_diagnostico', '', '', [
    col('id'),
    col('estabelecimento_id'),
    col('codigo'),
    col('nome'),
    col('tipo'),
    col('cabecalho_laudo', { nulo: true }),
    col('numeracao_automatica', logico),
    col('ativo', logico),
    col('versao'),
  ])!;

  it('a tabela com nome (sem descrição) é declarada só com os campos escolhidos e os valores aceitos', () => {
    expect(setor).toMatchObject({
      modulo: 'sadt',
      recurso: 'setorDiagnostico',
      subitem: 'setoresSadt',
      colunaNome: 'nome',
    });
    expect(setor.campos.map((c) => c.campo)).toEqual(['codigo', 'nome', 'tipo', 'numeracaoAutomatica']);
    expect(() => valoresParaBanco(setor, { tipo: 'inventado' }, 'alterar')).toThrow(ErroValorCampo);
    expect(valoresParaBanco(setor, { tipo: 'imagem' }, 'alterar')).toEqual({ tipo: 'imagem' });
  });

  it('coluna com lista de valores no banco vira escolha com rótulo em português e recusa outro valor', async () => {
    const regra = "`tipo` in ('concorrente','terminal','desinfeccao','nao_critica')";
    expect(listaDaRegra(regra)).toEqual({
      coluna: 'tipo',
      valores: ['concorrente', 'terminal', 'desinfeccao', 'nao_critica'],
    });
    expect(listaDaRegra("`grau` is null or `grau` in ('alto','medio')")?.valores).toEqual(['alto', 'medio']);
    expect(listaDaRegra("`gera` = 0 or `tipo` in ('compra','outra')")).toBeNull();
    expect(listaDaRegra("`a` is null or `b` in ('x')")).toBeNull();
    expect(listaDaRegra('`sinal` in (-1,0,1)')).toBeNull();
    const cat = await fonteDominiosMemoria().catalogo();
    const d = cat.find((x) => x.tabela === 'modalidade_limpeza')!;
    const tipo = d.campos.find((c) => c.campo === 'tipo')!;
    expect(tipo).toMatchObject({ tipo: 'letra', obrigatorio: true });
    expect(tipo.valores).toContainEqual({ valor: 'desinfeccao', rotulo: 'Desinfecção' });
    expect(() => valoresParaBanco(d, { tipo: 'limpeza' }, 'alterar')).toThrow(ErroValorCampo);
    expect(valoresParaBanco(d, { tipo: 'terminal' }, 'alterar')).toEqual({ tipo: 'terminal' });
  });

  it('rótulo da tabela pelo contrato e da coluna com acento; o tipo de atendimento é lista de escolha', async () => {
    const cat = await fonteDominiosMemoria().catalogo();
    const local = cat.find((x) => x.tabela === 'local_assistencia')!;
    expect(local.rotulo.singular).toBe('Local de assistência');
    const tipo = local.campos.find((c) => c.campo === 'tipoAtendimento')!;
    expect(tipo).toMatchObject({ tipo: 'letra', rotulo: 'Tipo atendimento' });
    expect(tipo.valores).toContainEqual({ valor: 'internacao', rotulo: 'Internação' });
    const limpeza = cat.find((x) => x.tabela === 'modalidade_limpeza')!;
    expect(limpeza.campos.find((c) => c.campo === 'exigeInspecao')!.rotulo).toBe('Exige inspeção');
    const observacao = cat.find((x) => x.tabela === 'local_observacao')!;
    expect(observacao).toMatchObject({
      modulo: 'atendimento',
      recurso: 'localObservacao',
      subitem: 'estruturaLeitos',
      colunaNome: 'nome',
    });
  });

  it('rótulo do valor: acento, sigla, expressão pronta e código sem letra', () => {
    expect(
      ['nao_critica', 'uti_adulto', 'pre_faturamento', 'balcao', 'email', 'variavel', 'AB', '01'].map(
        rotuloDoValor,
      ),
    ).toEqual(['Não crítica', 'UTI adulto', 'Pré-faturamento', 'Balcão', 'E-mail', 'Variável', 'AB', '01']);
  });

  it('campo com padrão no banco: vazio na inclusão fica com o padrão; na alteração é recusado, nunca nulo', () => {
    expect(
      valoresParaBanco(
        setor,
        { codigo: 'A', nome: 'B', tipo: 'outro', numeracaoAutomatica: null },
        'incluir',
      ),
    ).toEqual({ codigo: 'A', nome: 'B', tipo: 'outro' });
    expect(() => valoresParaBanco(setor, { numeracaoAutomatica: null }, 'alterar')).toThrow(ErroValorCampo);
  });

  it('as marcas seguem o tipo na inclusão e quando ele muda; a escolha da pessoa prevalece', () => {
    const u = CADASTROS_ESTRUTURA['unidade_internacao']!;
    const nada = { intensiva: 0, semi_intensiva: 0, hospital_dia: 0 };
    expect(marcasDoTipo(u, { tipo: 'uti_adulto', hospital_dia: true }, null)).toEqual({
      intensiva: true,
      semi_intensiva: false,
    });
    // A tela reenvia "não" (o gravado) junto com o tipo novo: a marca segue o tipo.
    expect(
      marcasDoTipo(u, { tipo: 'uti_adulto', intensiva: false }, { tipo: 'enfermaria', ...nada }),
    ).toMatchObject({ intensiva: true });
    expect(
      marcasDoTipo(u, { tipo: 'enfermaria', intensiva: true }, { tipo: 'uti_adulto', ...nada, intensiva: 1 }),
    ).toMatchObject({ intensiva: false });
    // Mudada agora pela pessoa, ou já diferente do tipo antigo: fica como ela decidiu.
    expect(
      marcasDoTipo(u, { tipo: 'isolamento', intensiva: true }, { tipo: 'enfermaria', ...nada }),
    ).not.toHaveProperty('intensiva');
    expect(
      marcasDoTipo(
        u,
        { tipo: 'apartamento', intensiva: true },
        { tipo: 'enfermaria', ...nada, intensiva: 1 },
      ),
    ).not.toHaveProperty('intensiva');
    expect(marcasDoTipo(u, { tipo: 'enfermaria' }, { tipo: 'enfermaria', ...nada, intensiva: 1 })).toEqual(
      {},
    );
    expect(marcasDoTipo(u, { descricao: 'X' }, { tipo: 'uti_adulto', ...nada })).toEqual({});
  });

  it('a faixa invertida é apontada; vazio não limita e a data do banco compara com o texto da tela', () => {
    const c = CADASTROS_ESTRUTURA['centro_custo']!;
    const inicio = new Date(2026, 1, 28);
    expect(faixaInvertida(c, { vigencia_inicio: inicio, vigencia_fim: '2026-02-27' })?.codigo).toBe(
      'vigencia-invertida',
    );
    expect(faixaInvertida(c, { vigencia_inicio: inicio, vigencia_fim: '2026-02-28' })).toBeNull();
    expect(faixaInvertida(c, { vigencia_inicio: inicio, vigencia_fim: null })).toBeNull();
    const u = CADASTROS_ESTRUTURA['unidade_internacao']!;
    expect(faixaInvertida(u, { idade_minima_anos: 9, idade_maxima_anos: 10 })).toBeNull();
    expect(faixaInvertida(u, { idade_minima_anos: 10, idade_maxima_anos: 9 })?.codigo).toBe(
      'idade-invertida',
    );
  });
});

describe('fonte em memória', () => {
  it('sim ou não em branco na inclusão grava o padrão, e o item pode ser alterado com o que a tela lê', async () => {
    const fonte = fonteDominiosMemoria();
    const d = (await fonte.catalogo()).find((x) => x.tabela === 'modalidade_limpeza')!;
    const ctx = {} as Parameters<typeof fonte.incluir>[0];
    const novos = valoresParaBanco(
      d,
      { codigo: 'T-1', descricao: 'Limpeza', tipo: 'terminal', tempoPrevistoMinutos: 45 },
      'incluir',
    );
    await fonte.incluir(ctx, d, novos);
    const lido = (await fonte.item('pc', d, 'T-1'))!;
    expect(lido.valores['exigeInspecao']).toBe('nao');
    const { codigo: _codigo, ...tela } = lido.valores;
    void _codigo;
    const valores = valoresParaBanco(d, { ...tela, tempoPrevistoMinutos: 75 }, 'alterar');
    await fonte.alterar(ctx, d, 'T-1', 1, valores);
    expect((await fonte.item('pc', d, 'T-1'))!.valores['tempoPrevistoMinutos']).toBe(75);
  });
});

describe('temTabelaDeDominio', () => {
  it('só o domínio que tem tabela no banco do cliente; a origem do lançamento contábil não tem', () => {
    expect(temTabelaDeDominio('catalogo.regionalSaude')).toBe(true);
    expect(temTabelaDeDominio('contabil.origemLancamento')).toBe(false);
    expect(temTabelaDeDominio('contabil.nire')).toBe(false);
  });
});
