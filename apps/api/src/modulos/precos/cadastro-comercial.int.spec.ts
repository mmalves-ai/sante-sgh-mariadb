// Contrato de efeito dos cadastros comerciais contra o MariaDB real, só com dados sintéticos (prefixo CCOM). Um hospital
// sem tabela, item, plano nem contrato cadastra tudo pelo serviço e a conta passa a ter valor; cada família é incluída,
// lida, comparada, alterada e encerrada. SGH_NUCLEO_SEM_BANCO=1 pula este arquivo.
import { randomUUID } from 'node:crypto';
import { type ContextoOperacao, type Escritor, NucleoProprio } from '@sgh/nucleo';
import { afterAll, beforeAll, describe, expect, it } from 'vitest';
import { limparTrilhaDaMassa } from '../../teste/limpar-trilha.spec-util.js';
import { PortaFaturamentoPropria } from '../faturamento/porta-propria.js';
import { precoVigente, tabelasDePreco } from '../faturamento/preco-conta.js';
import { regrasVigentesDaConta } from '../faturamento/regras-acordo-conta.js';
import {
  acordosDoConvenio,
  itensFaturaveis,
  type NomeOperacaoComercial,
  precosDaTabela,
  tabelasDoCadastro,
} from './cadastro-comercial-propria.js';
import { ServicoComercial } from './cadastro-comercial.controller.js';
import { indicesNaDataPropria, tabelaPorteAnestesicoNaDataPropria } from './indices-propria.js';

const CLIENTE = process.env['SGH_CLIENTE_TESTE']?.trim() || 'f22_o2';
const P = 'CCOM';
const COD = 83_990_001;
const ZERO = { honorario: 0, custoOperacional: 0, filme: 0, anestesia: 0, outros: 0 };

describe.skipIf(process.env['SGH_NUCLEO_SEM_BANCO'] === '1')('cadastros comerciais (MariaDB)', () => {
  let nucleo: NucleoProprio;
  let s: ServicoComercial;
  const ids: Record<string, number> = {};
  const op = (): ContextoOperacao => ({
    cliente: CLIENTE,
    estabelecimento: ids['est']!,
    usuario: ids['usuario']!,
    correlacao: 'teste-ccom',
    chaveIdempotencia: `ccom-${randomUUID()}`,
    reautenticadoEm: Date.now(),
  });
  const escrever = <T>(fn: (e: Escritor) => Promise<T>) =>
    nucleo.escrever({ cliente: CLIENTE, correlacao: 'teste-ccom' }, fn);
  const gravar = async (nome: NomeOperacaoComercial, e: unknown) => (await s.gravar(nome, op(), e)).id;
  const recusaDe = (p: Promise<unknown>) =>
    p.then(
      () => 'gravou',
      (e: { problema?: { codigo?: string } }) => e.problema?.codigo ?? String(e),
    );
  const ler = <T>(fn: Parameters<typeof nucleo.lerSomente<T>>[1]) =>
    nucleo.lerSomente({ cliente: CLIENTE, estabelecimento: ids['est']!, correlacao: 'teste-ccom' }, fn);
  const acordos = async () => (await ler((l) => acordosDoConvenio(l, ids['est']!, ids['fonte']!)))!;
  const tabela = async () =>
    (await ler((l) => tabelasDoCadastro(l, ids['est']!, null))).tabelas.find((t) => t.id === ids['tabela'])!;
  const precos = async () =>
    (await ler((l) => precosDaTabela(l, ids['tabela']!, { busca: String(COD), pagina: 0, porPagina: 20 })))
      .itens;
  const precoEm = (data: string) =>
    ler(async (l) =>
      precoVigente(l, await tabelasDePreco(l, ids['est']!, ids['fonte']!, null), ids['item']!, data),
    );

  const limpar = async (e: Escritor) => {
    const em = (sql: string) => e.executar(sql, [ids['est']]);
    const contas = '(SELECT id FROM conta_hospitalar WHERE estabelecimento_id = ?)';
    await em(
      `DELETE m FROM conta_hospitalar_item_memoria m JOIN conta_hospitalar_item i ON i.id = m.conta_hospitalar_item_id WHERE i.conta_hospitalar_id IN ${contas}`,
    );
    await em(`DELETE FROM conta_hospitalar_item WHERE conta_hospitalar_id IN ${contas}`);
    await em(`DELETE FROM conta_hospitalar_etapa WHERE conta_hospitalar_id IN ${contas}`);
    await em('DELETE FROM conta_hospitalar WHERE estabelecimento_id = ?');
    await em('DELETE FROM atendimento WHERE estabelecimento_id = ?');
    await em(
      'DELETE r FROM regra_desconto_grupo r JOIN contrato_fonte_pagadora k ON k.id = r.contrato_fonte_pagadora_id WHERE k.estabelecimento_id = ?',
    );
    const k = '(SELECT id FROM contrato_fonte_pagadora WHERE estabelecimento_id = ?)';
    await em(`DELETE FROM contrato_tabela_vigencia WHERE contrato_fonte_pagadora_id IN ${k}`);
    await em(`DELETE FROM contrato_fonte_pagadora_versao WHERE contrato_fonte_pagadora_id IN ${k}`);
    await em('DELETE FROM contrato_fonte_pagadora WHERE estabelecimento_id = ?');
    await e.executar(
      'DELETE pe FROM plano_fonte_pagadora_estabelecimento pe JOIN plano_fonte_pagadora p ON p.id = pe.plano_fonte_pagadora_id WHERE p.fonte_pagadora_id = ?',
      [ids['fonte']],
    );
    await e.executar('DELETE FROM plano_fonte_pagadora WHERE fonte_pagadora_id = ?', [ids['fonte']]);
    await e.executar('DELETE FROM valor_indice WHERE fonte_pagadora_id = ?', [ids['fonte']]);
    const t = '(SELECT id FROM tabela_preco WHERE estabelecimento_id = ?)';
    await em(
      `DELETE v FROM preco_procedimento_valor v JOIN preco_procedimento p ON p.id = v.preco_procedimento_id WHERE p.tabela_preco_id IN ${t}`,
    );
    await em(`DELETE FROM preco_procedimento WHERE tabela_preco_id IN ${t}`);
    await em(`DELETE FROM versao_tabela_preco WHERE tabela_preco_id IN ${t}`);
    await em('DELETE FROM tabela_preco WHERE estabelecimento_id = ?');
    // A tabela do segundo hospital da rede.
    await e.executar(
      'DELETE v FROM versao_tabela_preco v JOIN tabela_preco t ON t.id = v.tabela_preco_id WHERE t.codigo = ?',
      [`${P}TB`],
    );
    await e.executar('DELETE FROM tabela_preco WHERE codigo = ?', [`${P}TB`]);
    await e.executar('DELETE FROM item_faturavel WHERE codigo IN (?, ?)', [String(COD), String(COD + 1)]);
  };

  beforeAll(async () => {
    nucleo = new NucleoProprio();
    expect((await nucleo.cliente(CLIENTE)).banco).toBe(`cliente_${CLIENTE}`);
    s = new ServicoComercial(nucleo);
    await escrever(async (e) => {
      const agora = new Date();
      const g = async (
        nome: string,
        tab: string,
        campo: string,
        valor: unknown,
        mais: Record<string, unknown>,
      ) => {
        const l = await e.uma<{ id: number }>(`SELECT id FROM ${tab} WHERE ${campo} = ?`, [valor]);
        const v = { [campo]: valor, ...mais, criado_em: agora };
        ids[nome] = l
          ? Number(l.id)
          : await e.inserir(
              `INSERT INTO ${tab} (${Object.keys(v).join(', ')}) VALUES (${Object.keys(v)
                .map(() => '?')
                .join(', ')})`,
              Object.values(v),
            );
      };
      await g('est', 'estabelecimento', 'codigo', `${P}A`, {
        nome_fantasia: `ESTAB ${P}`,
        razao_social: `ESTAB ${P}`,
      });
      await g('usuario', 'usuario', 'login', 'ccom.teste', { nome: `TESTE ${P}`, tipo_conta: 'servico' });
      await g('fonte', 'fonte_pagadora', 'codigo', `${P}FP`, { nome: `OPERADORA ${P}`, tipo: 'operadora' });
      await g('estB', 'estabelecimento', 'codigo', `${P}B`, {
        nome_fantasia: `ESTAB B ${P}`,
        razao_social: `ESTAB B ${P}`,
      });
      await g('fonte2', 'fonte_pagadora', 'codigo', `${P}F2`, { nome: `OUTRA ${P}`, tipo: 'operadora' });
      await g('ch', 'indice_cobranca', 'codigo', `${P}CH`, {
        descricao: `CH ${P}`,
        tipo_indice: 'coeficiente_honorario',
      });
      await g('grupo', 'grupo_faturamento', 'codigo', `${P}G`, {
        descricao: `GRUPO ${P}`,
        tipo_grupo: 'honorario',
      });
      await limpar(e);
      for (const [f, est] of [
        [ids['fonte'], ids['est']],
        [ids['fonte'], ids['estB']],
        [ids['fonte2'], ids['est']],
      ])
        if (
          !(await e.uma(
            'SELECT id FROM fonte_pagadora_estabelecimento WHERE fonte_pagadora_id = ? AND estabelecimento_id = ?',
            [f, est],
          ))
        )
          await e.inserir(
            'INSERT INTO fonte_pagadora_estabelecimento (fonte_pagadora_id, estabelecimento_id, criado_em) VALUES (?, ?, ?)',
            [f, est, agora],
          );
      ids['plano'] = await e.inserir(
        "INSERT INTO plano_fonte_pagadora (fonte_pagadora_id, codigo, descricao, criado_em) VALUES (?, 'P1', 'PLANO SINTETICO', ?)",
        [ids['fonte'], agora],
      );
      // A conta do paciente sintético, aberta sem tabela nenhuma.
      await g('pessoa', 'pessoa_fisica', 'nome', `PACIENTE SINTETICO ${P}`, {});
      await g('paciente', 'paciente', 'pessoa_fisica_id', ids['pessoa'], { numero_prontuario: 920_399_001 });
      await g('pessoaProf', 'pessoa_fisica', 'nome', `PROFISSIONAL SINTETICO ${P}`, {});
      await g('prof', 'profissional', 'pessoa_fisica_id', ids['pessoaProf'], { tipo: 'corpo_clinico' });
      await g('categoria', 'categoria_atendimento', 'codigo', P, { descricao: P, tipo_base: 'internacao' });
      await g('carater', 'carater_atendimento_tiss', 'codigo_tiss', 'FAE', {
        descricao: 'CARATER SINTETICO FAE',
        versao_fonte: 'teste',
        urgencia: false,
      });
      const tc = await e.uma<{ id: number }>(
        "SELECT id FROM tipo_conta WHERE natureza = 'internacao' ORDER BY id LIMIT 1",
        [],
      );
      const at = await e.inserir(
        `INSERT INTO atendimento (estabelecimento_id, numero, paciente_id, categoria_atendimento_id, carater_atendimento_tiss_id, fonte_pagadora_id,
           profissional_id, situacao, entrada_em, criado_em) VALUES (?, ?, ?, ?, ?, ?, ?, 'aberto', '2026-01-20 11:00:00', ?)`,
        [
          ids['est'],
          `${P}-AT`,
          ids['paciente'],
          ids['categoria'],
          ids['carater'],
          ids['fonte'],
          ids['prof'],
          agora,
        ],
      );
      ids['conta'] = await e.inserir(
        `INSERT INTO conta_hospitalar (estabelecimento_id, numero, atendimento_id, paciente_id, fonte_pagadora_id,
           tipo_conta_id, natureza, competencia, inicio_em, criado_em)
         VALUES (?, ?, ?, ?, ?, ?, 'internacao', '2026-01-01', '2026-01-20 11:00:00', ?)`,
        [ids['est'], `${P}-C`, at, ids['paciente'], ids['fonte'], tc?.id, agora],
      );
    });
  });
  afterAll(async () => {
    if (!nucleo) return;
    await escrever(async (e) => {
      await limpar(e);
      await limparTrilhaDaMassa(e, { ids: [ids['est'], ids['estB']] });
    });
    await nucleo.encerrar();
  });

  const item = {
    descricao: 'Sessão sintética de reabilitação à beira do leito, com avaliação e orientação à família',
    descricaoResumida: null,
    grupoId: 0,
    sexo: 'ambos',
    idadeMinima: 0,
    idadeMaxima: 120,
    quantidadeMaxima: 2.5,
    numeroAuxiliares: 1,
    porteAnestesico: 3,
    exigeAutorizacao: true,
    situacao: 'ativo',
    motivoInativacao: null,
  };
  const lerItem = async () =>
    (await ler((l) => itensFaturaveis(l, { busca: String(COD), pagina: 0, porPagina: 5 }))).itens[0]!;

  it('item faturável: inclui, lê igual, altera, inativa com motivo e reativa', async () => {
    item.grupoId = ids['grupo']!;
    ids['item'] = await gravar('item.incluir', { codigo: String(COD), tipoItem: 'procedimento', ...item });
    expect(await lerItem()).toMatchObject({
      id: ids['item'],
      codigo: String(COD),
      tipoItem: 'procedimento',
      ...item,
    });
    expect(await recusaDe(gravar('item.incluir', { codigo: String(COD), tipoItem: 'taxa', ...item }))).toBe(
      'codigo-repetido',
    );
    const inativo = {
      ...item,
      porteAnestesico: null,
      situacao: 'inativo',
      motivoInativacao: 'Deixou de ser feito',
    };
    await gravar('item.alterar', { id: ids['item'], dados: { ...inativo, versao: 1 } });
    expect(await lerItem()).toMatchObject({ ...inativo, versao: 2 });
    expect(
      await recusaDe(gravar('item.alterar', { id: ids['item'], dados: { ...item, versao: 1 } })),
    ).toMatch(/conflito/);
    await gravar('item.alterar', { id: ids['item'], dados: { ...item, versao: 2 } });
    expect(await lerItem()).toMatchObject({ ...item, versao: 3 });
  });

  it('tabela com edição: inclui, lê igual, altera e recusa edição que se cruza', async () => {
    const t = {
      descricao: 'Tabela própria de honorários — convênio sintético',
      tipoItem: 'misto',
      referencia: 'propria',
      codigoTabelaTiss: '22',
      convenioId: ids['fonte'],
      situacao: 'ativa',
      observacao: null,
    };
    const primeiraEdicao = { edicao: '2026', inicio: '2026-01-01', fim: null };
    ids['tabela'] = await gravar('tabela.incluir', { codigo: `${P}T`, ...t, primeiraEdicao });
    expect(await tabela()).toMatchObject({ codigo: `${P}T`, ...t, daRede: false, edicoes: [primeiraEdicao] });
    await gravar('tabela.alterar', {
      id: ids['tabela'],
      dados: { ...t, observacao: 'Revisão anual', versao: 1 },
    });
    expect(await tabela()).toMatchObject({ observacao: 'Revisão anual', versao: 2 });
    const nova = { edicao: '2027', inicio: '2027-01-01', fim: null };
    expect(await recusaDe(gravar('tabela.edicao.incluir', { id: ids['tabela'], dados: nova }))).toBe(
      'entrada-invalida',
    );
  });

  const lancar = (data: string) =>
    new PortaFaturamentoPropria(nucleo, CLIENTE).executar(
      {
        cliente: CLIENTE,
        estabelecimento: ids['est']!,
        usuario: ids['usuario']!,
        correlacao: 'teste-ccom',
        rede: 'r',
        hospital: `${P}A`,
      },
      'faturamento.lancarItem',
      { conta: ids['conta'], tipo: 3, codigo: COD, quantidade: 2, data, hora: '10:00', local: 0, ato: 0 },
      op(),
    );

  it('preço: a conta sem valor passa a ter valor; correção, retirada e item fora da tabela', async () => {
    expect(await recusaDe(lancar('2026-01-20'))).toBe('item-fora-da-tabela');
    const valores = { ...ZERO, honorario: 1234.56, custoOperacional: 0.1, filme: 0.2 };
    ids['preco'] = await gravar('preco.incluir', {
      id: ids['tabela'],
      dados: { codigoItem: String(COD), inicio: '2026-01-01', valores },
    });
    expect((await precos())[0]).toMatchObject({
      id: ids['preco'],
      ativo: true,
      vigencias: [{ inicio: '2026-01-01', valores, total: 1234.86 }],
    });
    // Corrigir na mesma data, antes de qualquer uso, troca o preço sem apagar o anterior.
    const doPreco = (dados: unknown) => ({ id: ids['tabela'], precoId: ids['preco'], dados });
    await gravar('preco.vigencia', doPreco({ inicio: '2026-01-01', valores: { ...ZERO, honorario: 100 } }));
    await gravar('preco.vigencia', doPreco({ inicio: '2026-06-30', valores: { ...ZERO, honorario: 150.5 } }));
    expect((await precos())[0]!.vigencias.map((v) => [v.inicio, v.total])).toEqual([
      ['2026-06-30', 150.5],
      ['2026-01-01', 100],
    ]);

    await lancar('2026-01-20');
    const total = await escrever((e) =>
      e.uma<{ v: unknown }>(
        'SELECT valor_total AS v FROM conta_hospitalar_item WHERE conta_hospitalar_id = ? AND excluido_em IS NULL',
        [ids['conta']],
      ),
    );
    expect(Number(total?.v)).toBe(200);

    // Usado em conta: não se corrige nem se retira; o preço futuro, ainda sem uso, sai.
    expect(
      await recusaDe(
        gravar('preco.vigencia', doPreco({ inicio: '2026-01-01', valores: { ...ZERO, honorario: 1 } })),
      ),
    ).toBe('vigencia-usada');
    expect(await recusaDe(gravar('preco.retirar', doPreco({ inicio: '2026-01-01', motivo: 'Teste' })))).toBe(
      'vigencia-usada',
    );
    await gravar('preco.retirar', doPreco({ inicio: '2026-06-30', motivo: 'Lançado por engano' }));
    expect((await precoEm('2026-07-01'))?.unitario).toBe(100);
    await gravar('preco.situacao', doPreco({ versao: 1, ativo: false }));
    expect(await precoEm('2026-07-01')).toBeNull();
    await gravar('preco.situacao', doPreco({ versao: 2, ativo: true }));
  });

  it('encerrar a edição: dentro do período vale, depois não dá preço; a edição seguinte volta a valer', async () => {
    const ed = (await tabela()).edicoes[0]!;
    await gravar('tabela.edicao.encerrar', {
      id: ids['tabela'],
      edicaoId: ed.id,
      dados: { versao: ed.versao, fim: '2026-08-31' },
    });
    expect((await tabela()).edicoes[0]).toMatchObject({ fim: '2026-08-31' });
    expect((await precoEm('2026-08-31'))?.unitario).toBe(100);
    expect(await precoEm('2026-09-01')).toBeNull();
    await gravar('tabela.edicao.incluir', {
      id: ids['tabela'],
      dados: { edicao: '2027', inicio: '2027-01-01', fim: null },
    });
    expect((await precoEm('2027-02-28'))?.unitario).toBe(100);
  });

  const contrato = {
    numero: 'CT-001/2026',
    descricao: 'Contrato de prestação de serviços hospitalares — sintético',
    planoId: null as number | null,
    codigoPrestador: '000123',
    inicio: '2026-01-01',
    fim: null as string | null,
    situacao: 'vigente',
    prazoRetornoDias: 30,
    prazoApresentacaoDias: 60,
    prazoPagamentoDias: null,
    diaCorteFaturamento: 31,
    exigeGuia: true,
    exigeValidadeCarteira: true,
    cobraInsumos: false,
    faturaPelaDataAlta: true,
    abateDevolucao: false,
    exigeAuditoriaInterna: true,
    issRetidoPelaFonte: true,
    percentualIss: 2.5,
    percentualIr: 1.5,
    percentualCustoFinanceiro: null,
    observacao: 'Reajuste em março; cobrança à parte.\nSegunda linha.',
  };

  it('contrato: inclui, lê igual, liga a tabela, altera, encerra e não muda mais', async () => {
    const f = { fonteId: ids['fonte'] };
    const id = await gravar('contrato.incluir', { ...f, dados: contrato });
    expect((await acordos()).contratos[0]).toMatchObject({ id, ...contrato });
    expect(
      await recusaDe(gravar('contrato.incluir', { ...f, dados: { ...contrato, numero: 'CT-002' } })),
    ).toBe('entrada-invalida');
    const t = { tipoItem: 'honorario_internacao', tabelaId: ids['tabela'], inicio: '2026-01-01', fim: null };
    await gravar('contrato.tabela.incluir', { ...f, id, dados: t });
    expect(
      await recusaDe(gravar('contrato.tabela.incluir', { ...f, id, dados: { ...t, inicio: '2026-05-01' } })),
    ).toBe('vigencia-cruzada');
    await gravar('contrato.alterar', {
      ...f,
      id,
      dados: { ...contrato, percentualIss: 3.1234, observacao: null, versao: 1 },
    });
    expect((await acordos()).contratos[0]).toMatchObject({
      percentualIss: 3.1234,
      observacao: null,
      versao: 2,
      tabelas: [t],
    });
    await gravar('contrato.encerrar', {
      ...f,
      id,
      dados: { versao: 2, fim: '2026-11-30', motivo: 'Fim do acordo' },
    });
    expect((await acordos()).contratos[0]).toMatchObject({
      situacao: 'encerrado',
      fim: '2026-11-30',
      tabelas: [{ fim: '2026-11-30' }],
    });
    expect(await recusaDe(gravar('contrato.alterar', { ...f, id, dados: { ...contrato, versao: 3 } }))).toBe(
      'contrato-encerrado',
    );
    const retratos = await escrever((e) =>
      e.consultar(
        'SELECT tipo FROM contrato_fonte_pagadora_versao WHERE contrato_fonte_pagadora_id = ? ORDER BY numero_versao',
        [id],
      ),
    );
    expect(retratos.map((r) => r['tipo'])).toEqual(['original', 'aditivo', 'rescisao']);
  });

  it('plano: tabela e cobertura gravadas voltam iguais; a tabela em uso não é inativada', async () => {
    const p = (await acordos()).planos.find((x) => x.id === ids['plano'])!;
    const { id, versao, ...antes } = p;
    const dados = {
      ...antes,
      codigo: 'ENF-01',
      registroAns: '412.345/19-0',
      tabelaId: ids['tabela'],
      coparticipacao: true,
      permiteExterno: false,
      permiteDomiciliar: true,
      exigeSenha: true,
      observacao: 'Ação válida só com autorização',
    };
    await gravar('plano.cobertura', { fonteId: ids['fonte'], id, dados: { ...dados, versao } });
    expect((await acordos()).planos.find((x) => x.id === id)).toMatchObject(dados);
    const { id: tId, codigo, convenio, daRede, itens, edicoes, ...t } = await tabela();
    void [codigo, convenio, daRede, itens, edicoes];
    expect(await recusaDe(gravar('tabela.alterar', { id: tId, dados: { ...t, situacao: 'inativa' } }))).toBe(
      'tabela-em-uso',
    );
  });

  const novaTabela = async (codigo: string, situacao: string, convenioId: number | null, contexto = op()) =>
    (
      await s.gravar('tabela.incluir', contexto, {
        codigo,
        descricao: `Tabela sintética ${codigo}`,
        tipoItem: 'misto',
        referencia: 'propria',
        codigoTabelaTiss: null,
        convenioId,
        situacao,
        observacao: null,
        primeiraEdicao: { edicao: '2026', inicio: '2026-01-01', fim: null },
      })
    ).id;
  const noHospital = <T>(est: number, fn: Parameters<typeof nucleo.lerSomente<T>>[1]) =>
    nucleo.lerSomente({ cliente: CLIENTE, estabelecimento: est, correlacao: 'teste-ccom' }, fn);
  const planoEm = async (est: number) =>
    (await noHospital(est, (l) => acordosDoConvenio(l, est, ids['fonte']!)))!.planos.find(
      (x) => x.id === ids['plano'],
    )!;
  const tabelasEm = (est: number) =>
    noHospital(est, (l) => tabelasDePreco(l, est, ids['fonte']!, ids['plano']!));

  it('plano da rede: a tabela que um hospital escolhe não muda a do outro', async () => {
    const [a, b] = [ids['est']!, ids['estB']!];
    const naB = { ...op(), estabelecimento: b };
    ids['tabelaB'] = await novaTabela(`${P}TB`, 'ativa', null, naB);
    expect((await planoEm(b)).tabelaId).toBeNull();
    const { id, ...p } = await planoEm(b);
    await s.gravar('plano.cobertura', naB, {
      fonteId: ids['fonte'],
      id,
      dados: { ...p, tabelaId: ids['tabelaB'] },
    });
    expect((await planoEm(b)).tabelaId).toBe(ids['tabelaB']);
    expect((await planoEm(a)).tabelaId).toBe(ids['tabela']);
    expect((await tabelasEm(a))[0]).toBe(ids['tabela']);
    expect(await tabelasEm(a)).not.toContain(ids['tabelaB']);
    expect(await tabelasEm(b)).toEqual([ids['tabelaB']]);
    // A tabela exclusiva de A gravada no plano da rede (como antes desta regra) também não vale em B.
    await escrever((e) =>
      e.executar('UPDATE plano_fonte_pagadora SET tabela_preco_id = ? WHERE id = ?', [
        ids['tabela'],
        ids['plano'],
      ]),
    );
    const { id: idB, ...pb } = await planoEm(b);
    await s.gravar(
      'plano.cobertura',
      { ...naB, chaveIdempotencia: `ccom-${randomUUID()}` },
      {
        fonteId: ids['fonte'],
        id: idB,
        dados: { ...pb, tabelaId: null },
      },
    );
    expect((await planoEm(b)).tabelaId).toBeNull();
    expect(await tabelasEm(b)).toEqual([]);
    expect((await planoEm(a)).tabelaId).toBe(ids['tabela']);
  });

  it('tabela em elaboração: não entra no plano nem dá preço à conta', async () => {
    const rascunho = await novaTabela(`${P}T27`, 'em_elaboracao', ids['fonte']!);
    expect((await acordos()).tabelas.map((t) => t.id)).not.toContain(rascunho);
    const { id, ...p } = await planoEm(ids['est']!);
    expect(
      await recusaDe(
        gravar('plano.cobertura', { fonteId: ids['fonte'], id, dados: { ...p, tabelaId: rascunho } }),
      ),
    ).toBe('tabela-inexistente');
    await escrever((e) =>
      e.executar(
        'UPDATE plano_fonte_pagadora_estabelecimento SET tabela_preco_id = ? WHERE plano_fonte_pagadora_id = ? AND estabelecimento_id = ?',
        [rascunho, ids['plano'], ids['est']],
      ),
    );
    expect(await tabelasEm(ids['est']!)).toEqual([ids['tabela']]);
    await escrever((e) =>
      e.executar(
        'UPDATE plano_fonte_pagadora_estabelecimento SET tabela_preco_id = ? WHERE plano_fonte_pagadora_id = ? AND estabelecimento_id = ?',
        [ids['tabela'], ids['plano'], ids['est']],
      ),
    );
  });

  it('troca do convênio dono: recusada com a tabela em uso, aceita na tabela ainda sem uso', async () => {
    const dono = async (id: number, convenioId: number | null) => {
      const t = (await ler((l) => tabelasDoCadastro(l, ids['est']!, null))).tabelas.find((x) => x.id === id)!;
      const { id: tId, codigo, convenio, daRede, itens, edicoes, ...dados } = t;
      void [tId, codigo, convenio, daRede, itens, edicoes];
      return recusaDe(gravar('tabela.alterar', { id, dados: { ...dados, convenioId } }));
    };
    expect(await dono(ids['tabela']!, ids['fonte2']!)).toBe('tabela-em-uso');
    // Fora do plano e do contrato, a conta já valorada por ela ainda segura o dono.
    await escrever(async (e) => {
      await e.executar('DELETE FROM contrato_tabela_vigencia WHERE tabela_preco_id = ?', [ids['tabela']]);
      await e.executar('UPDATE plano_fonte_pagadora SET tabela_preco_id = NULL WHERE id = ?', [ids['plano']]);
      await e.executar(
        'UPDATE plano_fonte_pagadora_estabelecimento SET tabela_preco_id = NULL WHERE plano_fonte_pagadora_id = ?',
        [ids['plano']],
      );
    });
    expect(await dono(ids['tabela']!, ids['fonte2']!)).toBe('tabela-em-uso');
    const livre = await novaTabela(`${P}TL`, 'ativa', ids['fonte']!);
    expect(await dono(livre, ids['fonte2']!)).toBe('gravou');
  });

  it('contrato de um plano vale só para ele; suspenso não dá índice, porte nem regra', async () => {
    const f = { fonteId: ids['fonte'] };
    const em = '2027-06-15';
    const [geral, ouro] = [
      await novaTabela(`${P}TX`, 'ativa', ids['fonte']!),
      await novaTabela(`${P}TY`, 'ativa', ids['fonte']!),
    ];
    const criar = async (numero: string, planoId: number | null, inicio: string, tabelaId: number) => {
      const id = await gravar('contrato.incluir', { ...f, dados: { ...contrato, numero, planoId, inicio } });
      const t = { tipoItem: 'honorario_internacao', tabelaId, inicio, fim: null };
      await gravar('contrato.tabela.incluir', { ...f, id, dados: t });
      return id;
    };
    const kGeral = await criar('CT-GERAL', null, '2027-01-01', geral);
    const kOuro = await criar('CT-OURO', ids['plano']!, '2027-06-01', ouro);
    await escrever((e) =>
      e.inserir(
        `INSERT INTO valor_indice (indice_cobranca_id, operacao, ocorrido_em, fonte_pagadora_id, vigencia_inicio,
           valor_indice, criado_em) VALUES (?, 'inclusao', ?, ?, '2027-01-01', 0.5, ?)`,
        [ids['ch'], new Date(), ids['fonte'], new Date()],
      ),
    );
    const est = ids['est']!;
    const porte = (plano: number | null) =>
      ler((l) => tabelaPorteAnestesicoNaDataPropria(l, est, ids['fonte']!, 'internacao', em, plano));
    const indice = async (plano: number | null) =>
      (await ler((l) => indicesNaDataPropria(l, est, ids['fonte']!, em, plano))).get(1);
    const outroPlano = 999_999_999;
    expect([await porte(ids['plano']!), await porte(outroPlano), await porte(null)]).toEqual([
      ouro,
      geral,
      geral,
    ]);
    // O desconto do contrato do plano não alcança o paciente de outro plano.
    await escrever((e) =>
      e.inserir(
        `INSERT INTO regra_desconto_grupo (contrato_fonte_pagadora_id, grupo_faturamento_id, vigencia_inicio, percentual_desconto, criado_em)
         VALUES (?, ?, '2027-06-01', 10, ?)`,
        [kOuro, ids['grupo'], new Date()],
      ),
    );
    const descontos = (plano: number | null) =>
      ler(
        async (l) =>
          (await regrasVigentesDaConta(l as never, est, ids['fonte']!, em, plano)).descontos.length,
      );
    expect([await descontos(ids['plano']!), await descontos(outroPlano)]).toEqual([1, 0]);

    expect(await indice(outroPlano)).toBe(0.5);
    await gravar('contrato.alterar', {
      ...f,
      id: kGeral,
      dados: { ...contrato, numero: 'CT-GERAL', inicio: '2027-01-01', situacao: 'suspenso', versao: 1 },
    });
    expect([await porte(outroPlano), await indice(outroPlano)]).toEqual([null, undefined]);
    expect([await porte(ids['plano']!), await indice(ids['plano']!)]).toEqual([ouro, 0.5]);
  });
});
