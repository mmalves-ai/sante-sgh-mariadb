// Integração da família "pep-resto" (gravações próprias do executar de documentos) contra o MariaDB real (cliente de
// teste f22_o4, com a migração 06_PEP/93_receita_conteudo). Massa SINTÉTICA do lote l93pr: cadastros reaproveitáveis
// garantidos no beforeAll; alergias, receitas, atestados, exames externos, sumários e documentos do prontuário do lote
// apagados no início e no fim (só a massa de teste; a porta nunca apaga). A trilha do executor não é apagada (cadeia do
// SBIS-16). Nenhum dado de pessoa real. SGH_NUCLEO_SEM_BANCO=1 pula.
import { randomUUID } from 'node:crypto';
import { ErroOperacao, type Escritor, NucleoProprio } from '@sgh/nucleo';
import { afterAll, beforeAll, describe, expect, it } from 'vitest';
import { catalogoManifestacoes, historicoDaAlergia } from './alergias-historico-propria.js';
import { rtfDaReceitaEmVias, rtfParaTexto, textoCorrido } from '@sgh/dominio-pep';
import { lerReceita } from './documentos-propria-painel.js';
import { operacoesDocumentosPropria } from './documentos-propria-operacoes.js';
import { lerItensReceita } from './receita-itens-propria.js';
import { dataHora, fusoValido } from './registro-porta-propria.js';

const CLIENTE = process.env['SGH_CLIENTE_TESTE_DOCS_RESTO']?.trim() || 'f22_o4';
const SEM_BANCO = process.env['SGH_NUCLEO_SEM_BANCO'] === '1';
const P = 'l93pr';
const LOGIN = `${P}.medico`;
const CBO = '225125';
const HASH = 'b'.repeat(64);
const DOC = 'x'.repeat(60);
const ITEM_RX = {
  medicamento: 'DIPIRONA SINTETICA',
  posologia: '1 comprimido se dor',
  quantidade: '10 comprimidos',
  usoContinuo: false,
};
/** Nome do item sintético do catálogo (antimicrobiano), em maiúsculas como o cadastro. */
const ATB = `${P.toUpperCase()} AMOXICILINA SINTETICA`;
/** Controlado só pela lista do princípio ativo (a marca do item fica FALSE) e controlado pela marca do item. */
const CTRL_LISTA = `${P.toUpperCase()} CLONAZEPAM SINTETICO`;
const CTRL_MARCA = `${P.toUpperCase()} MORFINA SINTETICA`;

async function garantir(e: Escritor, sel: string, p: unknown[], ins: string, pi: unknown[]): Promise<number> {
  const x = await e.uma(sel, p);
  if (x) return Number(x['id']);
  return e.inserir(ins, pi);
}

async function codigo(p: Promise<unknown>): Promise<string> {
  try {
    await p;
    return 'sem-erro';
  } catch (e) {
    return e instanceof ErroOperacao ? String(e.problema.codigo) : String(e);
  }
}

describe.skipIf(SEM_BANCO)('documentos-propria-operacoes contra o MariaDB (cliente f22_o4)', () => {
  let nucleo: NucleoProprio;
  const ids = {
    est: 0,
    usuario: 0,
    prof: 0,
    inscricao: 0,
    paciente: 0,
    atendimento: 0,
    alergeno: 0,
    principio: 0,
    manifestacao: 0,
  };
  let fuso = 'America/Sao_Paulo';
  const C = () => ({
    rede: 'rede-sintetica',
    hospital: P,
    cliente: CLIENTE,
    estabelecimento: null,
    usuario: ids.usuario,
    correlacao: `${P}-op`,
  });
  const ctx = (n: string) => ({
    cliente: CLIENTE,
    estabelecimento: ids.est,
    usuario: ids.usuario,
    correlacao: `${P}-${n}`,
    chaveIdempotencia: `${P}:${randomUUID()}`,
  });
  const ops = () => operacoesDocumentosPropria(nucleo, CLIENTE);
  const agoraLocal = (minutos = 0) =>
    (dataHora(new Date(Date.now() + minutos * 60_000), fuso) ?? '').slice(0, 16);
  const uma = (sql: string, p: unknown[]) =>
    nucleo.lerSomente({ cliente: CLIENTE, correlacao: `${P}-conf` }, (l) => l.uma(sql, p));
  const consultar = (sql: string, p: unknown[]) =>
    nucleo.lerSomente({ cliente: CLIENTE, correlacao: `${P}-conf` }, (l) => l.consultar(sql, p));
  const versao = async () => {
    const r = await uma(
      `SELECT COALESCE(GROUP_CONCAT(id ORDER BY id), '') AS v FROM alergia_paciente
        WHERE paciente_id = ? AND ativa = TRUE AND excluido_em IS NULL AND tipo_registro IN ('alergia','intolerancia')
          AND situacao_registro = 'confirmado'`,
      [ids.paciente],
    );
    return String(r?.['v'] ?? '');
  };

  const limpar = (e: Escritor) =>
    (async () => {
      const est = '(SELECT id FROM estabelecimento WHERE codigo = ?)';
      await e.executar(
        `DELETE ev FROM documento_prontuario_evento ev JOIN documento_prontuario d ON d.id = ev.documento_prontuario_id
          WHERE d.estabelecimento_id IN ${est}`,
        [P],
      );
      await e.executar(
        `UPDATE documento_emitido SET documento_prontuario_id = NULL WHERE estabelecimento_id IN ${est}`,
        [P],
      );
      await e.executar(
        `UPDATE sumario_alta SET documento_prontuario_id = NULL WHERE estabelecimento_id IN ${est}`,
        [P],
      );
      await e.executar(`DELETE FROM documento_prontuario WHERE estabelecimento_id IN ${est}`, [P]);
      for (const t of ['alergia_paciente_evento', 'alergia_paciente_manifestacao'])
        await e.executar(
          `DELETE x FROM ${t} x JOIN alergia_paciente a ON a.id = x.alergia_paciente_id WHERE a.estabelecimento_id IN ${est}`,
          [P],
        );
      await e.executar(
        `DELETE pp FROM alergia_paciente_principio pp JOIN alergia_paciente a ON a.id = pp.alergia_paciente_id
          WHERE a.estabelecimento_id IN ${est}`,
        [P],
      );
      await e.executar(
        `DELETE x FROM sumario_alta_secao x JOIN sumario_alta s ON s.id = x.sumario_alta_id
          WHERE s.estabelecimento_id IN ${est}`,
        [P],
      );
      await e.executar(
        `DELETE i FROM receita_medica_item i JOIN receita_medica r ON r.id = i.receita_medica_id
          WHERE r.estabelecimento_id IN ${est}`,
        [P],
      );
      await e.executar(
        `DELETE v FROM documento_emitido_versao v JOIN documento_emitido d ON d.id = v.documento_emitido_id
          WHERE d.estabelecimento_id IN ${est}`,
        [P],
      );
      for (const t of [
        'alergia_paciente',
        'documento_emitido',
        'receita_medica',
        'exame_lancado_prontuario',
        'sumario_alta',
      ])
        await e.executar(`DELETE FROM ${t} WHERE estabelecimento_id IN ${est}`, [P]);
    })();

  beforeAll(async () => {
    nucleo = new NucleoProprio();
    expect((await nucleo.cliente(CLIENTE)).banco).toBe(`cliente_${CLIENTE}`);
    await nucleo.escrever({ cliente: CLIENTE, correlacao: `${P}-preparo` }, async (e) => {
      await limpar(e);
      const agora = new Date();
      ids.est = await garantir(
        e,
        'SELECT id FROM estabelecimento WHERE codigo = ?',
        [P],
        'INSERT INTO estabelecimento (codigo, nome_fantasia, razao_social, criado_em) VALUES (?, ?, ?, ?)',
        [P, `Hospital sintético ${P}`, `Hospital sintético ${P} (fictício)`, agora],
      );
      fuso = fusoValido(
        (await e.uma('SELECT fuso_horario FROM estabelecimento WHERE id = ?', [ids.est]))?.['fuso_horario'],
      );
      ids.usuario = await garantir(
        e,
        'SELECT id FROM usuario WHERE login = ?',
        [LOGIN],
        'INSERT INTO usuario (login, nome, cpf, criado_em) VALUES (?, ?, ?, ?)',
        [LOGIN, `Conta sintética ${LOGIN}`, '24000093101', agora],
      );
      const pessoa = (nome: string) =>
        garantir(
          e,
          'SELECT id FROM pessoa_fisica WHERE nome = ?',
          [nome],
          'INSERT INTO pessoa_fisica (nome, criado_em) VALUES (?, ?)',
          [nome, agora],
        );
      const pessoaProf = await pessoa(`PESSOA SINTETICA ${P} PROFISSIONAL`);
      const pessoaPac = await pessoa(`PESSOA SINTETICA ${P} PACIENTE`);
      ids.prof = await garantir(
        e,
        'SELECT id FROM profissional WHERE pessoa_fisica_id = ?',
        [pessoaProf],
        "INSERT INTO profissional (pessoa_fisica_id, tipo, observacao, criado_em) VALUES (?, 'assistencial', ?, ?)",
        [pessoaProf, `massa ${P}`, agora],
      );
      const ocupacao = await garantir(
        e,
        'SELECT id FROM ocupacao_cbo WHERE codigo_cbo = ?',
        [CBO],
        'INSERT INTO ocupacao_cbo (codigo_cbo, descricao, criado_em) VALUES (?, ?, ?)',
        [CBO, 'Médico clínico (sintético)', agora],
      );
      const conselho = await garantir(
        e,
        'SELECT id FROM conselho_classe WHERE sigla = ? OR codigo_tiss = ? ORDER BY (sigla = ?) DESC LIMIT 1',
        ['LZNOVTRES', 'Z3', 'LZNOVTRES'],
        'INSERT INTO conselho_classe (codigo_tiss, sigla, descricao, criado_em) VALUES (?, ?, ?, ?)',
        ['Z3', 'LZNOVTRES', 'Conselho sintético do lote l93pr', agora],
      );
      const pais = await garantir(
        e,
        "SELECT id FROM pais_referencia WHERE codigo_iso = 'BR'",
        [],
        "INSERT INTO pais_referencia (codigo_iso, descricao, criado_em) VALUES ('BR', 'Brasil', ?)",
        [agora],
      );
      const uf = await garantir(
        e,
        "SELECT id FROM unidade_federativa WHERE sigla = 'RJ'",
        [],
        "INSERT INTO unidade_federativa (codigo_ibge, sigla, descricao, pais_referencia_id, criado_em) VALUES ('33', 'RJ', 'Rio de Janeiro', ?, ?)",
        [pais, agora],
      );
      ids.inscricao = await garantir(
        e,
        'SELECT id FROM inscricao_conselho WHERE profissional_id = ? AND sequencia = 1',
        [ids.prof],
        `INSERT INTO inscricao_conselho (profissional_id, sequencia, conselho_classe_id, unidade_federativa_id,
           numero_inscricao, ocupacao_cbo_id, principal, criado_em) VALUES (?, 1, ?, ?, '930001', ?, TRUE, ?)`,
        [ids.prof, conselho, uf, ocupacao, agora],
      );
      await garantir(
        e,
        'SELECT id FROM usuario_vinculo_profissional WHERE usuario_id = ? AND estabelecimento_id = ?',
        [ids.usuario, ids.est],
        `INSERT INTO usuario_vinculo_profissional (usuario_id, estabelecimento_id, profissional_id, vigencia_inicio,
           criado_em) VALUES (?, ?, ?, '2026-01-01', ?)`,
        [ids.usuario, ids.est, ids.prof, agora],
      );
      ids.paciente = await garantir(
        e,
        'SELECT id FROM paciente WHERE pessoa_fisica_id = ?',
        [pessoaPac],
        'INSERT INTO paciente (pessoa_fisica_id, numero_prontuario, criado_em) VALUES (?, ?, ?)',
        [pessoaPac, 902_493_001, agora],
      );
      const categoriaAt = await garantir(
        e,
        'SELECT id FROM categoria_atendimento WHERE codigo = ?',
        [`${P}amb`],
        "INSERT INTO categoria_atendimento (codigo, descricao, tipo_base, criado_em) VALUES (?, ?, 'ambulatorio', ?)",
        [`${P}amb`, 'Categoria sintética', agora],
      );
      const carater = await garantir(
        e,
        'SELECT id FROM carater_atendimento_tiss WHERE codigo_tiss = ?',
        [`${P}c`],
        'INSERT INTO carater_atendimento_tiss (codigo_tiss, descricao, versao_fonte, criado_em) VALUES (?, ?, ?, ?)',
        [`${P}c`, 'Caráter sintético', 'teste', agora],
      );
      const fonte = await garantir(
        e,
        'SELECT id FROM fonte_pagadora WHERE codigo = ?',
        [`${P}fp`],
        "INSERT INTO fonte_pagadora (codigo, nome, tipo, criado_em) VALUES (?, ?, 'particular', ?)",
        [`${P}fp`, 'Fonte pagadora sintética', agora],
      );
      ids.atendimento = await garantir(
        e,
        'SELECT id FROM atendimento WHERE estabelecimento_id = ? AND numero = ?',
        [ids.est, 'L93-1'],
        `INSERT INTO atendimento (estabelecimento_id, numero, paciente_id, categoria_atendimento_id,
           carater_atendimento_tiss_id, fonte_pagadora_id, profissional_id, entrada_em, criado_em, situacao)
         VALUES (?, 'L93-1', ?, ?, ?, ?, ?, ?, ?, 'aberto')`,
        [
          ids.est,
          ids.paciente,
          categoriaAt,
          carater,
          fonte,
          ids.prof,
          new Date('2026-11-20T10:00:00Z'),
          agora,
        ],
      );
      await garantir(
        e,
        'SELECT id FROM tipo_receita WHERE codigo = ?',
        [`${P}simples`],
        'INSERT INTO tipo_receita (codigo, descricao, padrao, validade_dias, criado_em) VALUES (?, ?, TRUE, 30, ?)',
        [`${P}simples`, 'Receita simples sintética', agora],
      );
      await garantir(
        e,
        "SELECT id FROM sequencia_negocio WHERE tipo = 'receita_medica' AND estabelecimento_id = ?",
        [ids.est],
        "INSERT INTO sequencia_negocio (estabelecimento_id, tipo, prefixo, proximo_valor, criado_em) VALUES (?, 'receita_medica', 'RX-', 1, ?)",
        [ids.est, agora],
      );
      // C2-021: tipo de receita de antimicrobiano (2 vias, 10 dias), unidade de duração em dias e um antimicrobiano do
      // catálogo, todos sintéticos e reaproveitáveis.
      await garantir(
        e,
        'SELECT id FROM tipo_receita WHERE codigo = ?',
        [`${P}atb`],
        `INSERT INTO tipo_receita (codigo, descricao, padrao, antimicrobiano, numero_vias, validade_dias, criado_em)
         VALUES (?, ?, TRUE, TRUE, 2, 10, ?)`,
        [`${P}atb`, 'Receita de antimicrobiano sintética', agora],
      );
      await garantir(
        e,
        'SELECT id FROM unidade_duracao_tratamento WHERE ativo = TRUE AND dias_equivalentes = 1 ORDER BY id LIMIT 1',
        [],
        'INSERT INTO unidade_duracao_tratamento (codigo, descricao, dias_equivalentes, criado_em) VALUES (?, ?, 1, ?)',
        [`${P}dia`, 'Dia (sintético)', agora],
      );
      const tipoMed = await garantir(
        e,
        'SELECT id FROM tipo_item_prescricao WHERE codigo = ?',
        [`${P}med`],
        "INSERT INTO tipo_item_prescricao (codigo, descricao, categoria, criado_em) VALUES (?, 'Medicamento sintético', 'medicamento', ?)",
        [`${P}med`, agora],
      );
      await garantir(
        e,
        'SELECT id FROM item_prescritivel WHERE codigo = ?',
        [`${P}amx`],
        `INSERT INTO item_prescritivel (codigo, descricao, tipo_item_prescricao_id, antimicrobiano, criado_em)
         VALUES (?, ?, ?, TRUE, ?)`,
        [`${P}amx`, ATB, tipoMed, agora],
      );
      // C2-021: receituário de controle especial, uma lista de controle especial, um princípio nela e dois controlados
      // do catálogo (um só pela lista do princípio, outro só pela marca do item), todos sintéticos.
      await garantir(
        e,
        'SELECT id FROM tipo_receita WHERE codigo = ?',
        [`${P}ce`],
        `INSERT INTO tipo_receita (codigo, descricao, padrao, controle_especial, numero_vias, validade_dias, criado_em)
         VALUES (?, ?, TRUE, TRUE, 2, 30, ?)`,
        [`${P}ce`, 'Receita de controle especial sintética', agora],
      );
      const listaCe = await garantir(
        e,
        'SELECT id FROM lista_controle_especial WHERE codigo_lista = ?',
        [P.toUpperCase()],
        `INSERT INTO lista_controle_especial (codigo_lista, descricao, vigencia_inicio, versao_fonte, criado_em)
         VALUES (?, 'Lista sintética', '2026-01-01', 'teste', ?)`,
        [P.toUpperCase(), agora],
      );
      const principioCe = await garantir(
        e,
        'SELECT id FROM principio_ativo WHERE codigo_dcb = ?',
        [`${P}pc`],
        `INSERT INTO principio_ativo (codigo_dcb, descricao, lista_controle_especial_id, versao_fonte, criado_em)
         VALUES (?, 'Princípio controlado sintético', ?, 'teste', ?)`,
        [`${P}pc`, listaCe, agora],
      );
      await garantir(
        e,
        'SELECT id FROM item_prescritivel WHERE codigo = ?',
        [`${P}clz`],
        `INSERT INTO item_prescritivel (codigo, descricao, tipo_item_prescricao_id, principio_ativo_id, controlado, criado_em)
         VALUES (?, ?, ?, ?, FALSE, ?)`,
        [`${P}clz`, CTRL_LISTA, tipoMed, principioCe, agora],
      );
      await garantir(
        e,
        'SELECT id FROM item_prescritivel WHERE codigo = ?',
        [`${P}mrf`],
        `INSERT INTO item_prescritivel (codigo, descricao, tipo_item_prescricao_id, controlado, criado_em)
         VALUES (?, ?, ?, TRUE, ?)`,
        [`${P}mrf`, CTRL_MARCA, tipoMed, agora],
      );
      for (const cat of ['outro', 'receita', 'atestado', 'declaracao', 'sumario', 'laudo'])
        await garantir(
          e,
          'SELECT id FROM tipo_documento_clinico WHERE codigo = ?',
          [`${P}${cat}`],
          'INSERT INTO tipo_documento_clinico (codigo, descricao, categoria, criado_em) VALUES (?, ?, ?, ?)',
          [`${P}${cat}`, `Tipo sintético ${cat}`, cat, agora],
        );
      await garantir(
        e,
        "SELECT id FROM situacao_documento_prontuario WHERE categoria = 'lancado' AND ativo = TRUE LIMIT 1",
        [],
        'INSERT INTO situacao_documento_prontuario (codigo, descricao, categoria, criado_em) VALUES (?, ?, ?, ?)',
        [`${P}lanc`, 'Lançado (sintético)', 'lancado', agora],
      );
      ids.alergeno = await garantir(
        e,
        'SELECT id FROM alergeno WHERE codigo = ?',
        [`${P}ag`],
        "INSERT INTO alergeno (codigo, descricao, natureza, criado_em) VALUES (?, 'Agente sintético', 'medicamento', ?)",
        [`${P}ag`, agora],
      );
      ids.principio = await garantir(
        e,
        'SELECT id FROM principio_ativo WHERE codigo_dcb = ?',
        [`${P}pa`],
        "INSERT INTO principio_ativo (codigo_dcb, descricao, versao_fonte, criado_em) VALUES (?, 'Princípio sintético', 'teste', ?)",
        [`${P}pa`, agora],
      );
      ids.manifestacao = await garantir(
        e,
        'SELECT id FROM manifestacao_alergica WHERE codigo = ?',
        [`${P}mf`],
        "INSERT INTO manifestacao_alergica (codigo, descricao, criado_em) VALUES (?, 'Manifestação sintética', ?)",
        [`${P}mf`, agora],
      );
    });
  }, 60_000);

  afterAll(async () => {
    if (nucleo) {
      await nucleo.escrever({ cliente: CLIENTE, correlacao: `${P}-limpeza` }, (e) => limpar(e));
      await nucleo.encerrar();
    }
  });

  const baseAlergia = () => ({
    paciente: ids.paciente,
    atendimento: ids.atendimento,
    cbo: ids.inscricao,
    registro: 1,
    nega: false,
    principios: [] as number[],
    hashConteudo: HASH,
  });

  it('alergia do catálogo com princípio; duplicada recusa; versão velha é conflito', async () => {
    const r = await ops()['pep.registrarAlergia']!(
      C(),
      {
        ...baseAlergia(),
        agente: ids.alergeno,
        principios: [ids.principio],
        manifestacoes: [ids.manifestacao, ids.manifestacao],
        gravidade: 'grave',
        origem: 'relato-paciente',
        versao: await versao(),
      },
      ctx('ag'),
    );
    expect(Number(r['alergia'])).toBeGreaterThan(0);
    expect(Number(r['documento'])).toBeGreaterThan(0);
    const l = await uma(
      `SELECT a.fonte_informacao, a.registrado_profissional_id, (SELECT COUNT(*) FROM alergia_paciente_principio p
          WHERE p.alergia_paciente_id = a.id) AS princ FROM alergia_paciente a WHERE a.id = ?`,
      [r['alergia']],
    );
    expect(l?.['fonte_informacao']).toBe('relato_paciente');
    expect(Number(l?.['registrado_profissional_id'])).toBe(ids.prof);
    expect(Number(l?.['princ'])).toBe(1);
    // 03-PEP L100: a manifestação e o evento de inclusão ficam no banco, na mesma transação.
    const h = await uma(
      `SELECT (SELECT COUNT(*) FROM alergia_paciente_manifestacao m WHERE m.alergia_paciente_id = ?
                 AND m.manifestacao_alergica_id = ?) AS manif,
              ev.operacao, ev.evento, ev.usuario_id, ev.profissional_id, ev.motivo,
              JSON_EXTRACT(ev.dados, '$.manifestacoes[0]') AS dm, JSON_EXTRACT(ev.dados, '$.ativa') AS da
         FROM alergia_paciente_evento ev WHERE ev.alergia_paciente_id = ?`,
      [r['alergia'], ids.manifestacao, r['alergia']],
    );
    expect(Number(h?.['manif'])).toBe(1);
    expect([h?.['operacao'], h?.['evento'], h?.['motivo']]).toEqual(['inclusao', 'inclusao', null]);
    expect(Number(h?.['usuario_id'])).toBe(ids.usuario);
    expect(Number(h?.['profissional_id'])).toBe(ids.prof);
    expect(Number(h?.['dm'])).toBe(ids.manifestacao);
    expect(String(h?.['da'])).toBe('true');
    expect(
      await codigo(
        ops()['pep.registrarAlergia']!(
          C(),
          {
            ...baseAlergia(),
            descricaoLivre: 'Agente manifesto',
            manifestacoes: [999_999_999],
            versao: await versao(),
          },
          ctx('mfx'),
        ),
      ),
    ).toBe('entrada-invalida');
    expect(
      await codigo(
        ops()['pep.registrarAlergia']!(
          C(),
          { ...baseAlergia(), agente: ids.alergeno, versao: await versao() },
          ctx('ag2'),
        ),
      ),
    ).toBe('duplicada');
    expect(
      await codigo(
        ops()['pep.registrarAlergia']!(
          C(),
          { ...baseAlergia(), agente: ids.alergeno, versao: '' },
          ctx('ag3'),
        ),
      ),
    ).toBe('conflito-versao');
  });

  it('alergia livre: duplicidade pela descrição normalizada', async () => {
    const r = await ops()['pep.registrarAlergia']!(
      C(),
      { ...baseAlergia(), descricaoLivre: 'Dipirona Sódica', versao: await versao() },
      ctx('lv'),
    );
    const l = await uma('SELECT alergeno_id, descricao_livre FROM alergia_paciente WHERE id = ?', [
      r['alergia'],
    ]);
    expect(l?.['alergeno_id']).toBeNull();
    expect(
      await codigo(
        ops()['pep.registrarAlergia']!(
          C(),
          { ...baseAlergia(), descricaoLivre: '  dipirona   SODICA ', versao: await versao() },
          ctx('lv2'),
        ),
      ),
    ).toBe('duplicada');
  });

  it('inativar: nova versão com motivo, nada apagado; a segunda vez é conflito', async () => {
    const v = await versao();
    const alvo = Number(v.split(',')[0]);
    const r = await ops()['pep.inativarAlergia']!(
      C(),
      { paciente: ids.paciente, alergia: alvo, motivo: 'Informação corrigida pelo paciente', versao: v },
      ctx('in'),
    );
    expect(r['alergia']).toBe(alvo);
    const l = await uma(
      'SELECT ativa, motivo_inativacao, inativado_por_usuario_id, versao FROM alergia_paciente WHERE id = ?',
      [alvo],
    );
    expect(Number(l?.['ativa'])).toBe(0);
    expect(Number(l?.['inativado_por_usuario_id'])).toBe(ids.usuario);
    expect(Number(l?.['versao'])).toBe(2);
    const ev = await uma(
      `SELECT operacao, evento, motivo, usuario_id, JSON_EXTRACT(dados, '$.ativa') AS da
         FROM alergia_paciente_evento WHERE alergia_paciente_id = ? AND evento = 'inativacao'`,
      [alvo],
    );
    expect([ev?.['operacao'], ev?.['motivo']]).toEqual(['alteracao', 'Informação corrigida pelo paciente']);
    expect(Number(ev?.['usuario_id'])).toBe(ids.usuario);
    expect(String(ev?.['da'])).toBe('false');
    // A leitura do histórico: a linha do tempo inteira da alergia retirada, com o motivo e o autor.
    const hist = await historicoDaAlergia(nucleo, CLIENTE, C(), ids.paciente, alvo);
    expect(hist.passos.map((p) => p.titulo)).toEqual(['Registrada', 'Retirada da lista']);
    expect(hist.passos[1]!.motivo).toBe('Informação corrigida pelo paciente');
    expect(hist.passos.every((p) => p.quando !== null)).toBe(true);
    expect(hist.manifestacoes.map((m) => m.id)).toEqual([ids.manifestacao]);
    expect((await catalogoManifestacoes(nucleo, CLIENTE, C())).some((m) => m.id === ids.manifestacao)).toBe(
      true,
    );
    expect(await codigo(historicoDaAlergia(nucleo, CLIENTE, C(), ids.paciente + 1_000_000, alvo))).toBe(
      'registro-inexistente',
    );
    expect(
      await codigo(
        ops()['pep.inativarAlergia']!(
          C(),
          {
            paciente: ids.paciente,
            alergia: alvo,
            motivo: 'Informação corrigida pelo paciente',
            versao: await versao(),
          },
          ctx('in2'),
        ),
      ),
    ).toBe('conflito-versao');
  });

  it('nega alergias: grava a declaração; repetida sem alergia depois recusa', async () => {
    const r = await ops()['pep.registrarAlergia']!(
      C(),
      { ...baseAlergia(), nega: true, versao: await versao() },
      ctx('ng'),
    );
    expect(r['alergia']).toBe(0);
    const ng = await uma(
      `SELECT COUNT(*) AS n FROM alergia_paciente_evento ev JOIN alergia_paciente a ON a.id = ev.alergia_paciente_id
        WHERE a.paciente_id = ? AND a.tipo_registro = 'nega_alergias' AND ev.evento = 'inclusao'`,
      [ids.paciente],
    );
    expect(Number(ng?.['n'])).toBe(1);
    expect(
      await codigo(
        ops()['pep.registrarAlergia']!(
          C(),
          { ...baseAlergia(), nega: true, manifestacoes: [ids.manifestacao], versao: await versao() },
          ctx('ngm'),
        ),
      ),
    ).toBe('manifestacao-em-declaracao');
    expect(
      await codigo(
        ops()['pep.registrarAlergia']!(
          C(),
          { ...baseAlergia(), nega: true, versao: await versao() },
          ctx('ng2'),
        ),
      ),
    ).toBe('nega-repetida');
  });

  const baseDoc = () => ({
    paciente: ids.paciente,
    atendimento: ids.atendimento,
    cbo: ids.inscricao,
    retratos: { htAtendimento: ids.atendimento, htPaciente: ids.paciente },
    dataHoraClinica: agoraLocal(),
    documento: DOC,
    hashConteudo: HASH,
  });

  it('reativar (C1-104): a retirada volta à lista com motivo e evento; já ativa e motivo curto recusam', async () => {
    const r0 = await uma(
      `SELECT id FROM alergia_paciente WHERE paciente_id = ? AND ativa = FALSE AND alergeno_id = ? AND excluido_em IS NULL
        ORDER BY id LIMIT 1`,
      [ids.paciente, ids.alergeno],
    );
    const alvo = Number(r0?.['id']);
    expect(alvo).toBeGreaterThan(0);
    expect(
      await codigo(
        ops()['pep.reativarAlergia']!(
          C(),
          { paciente: ids.paciente, alergia: alvo, motivo: 'curto', versao: await versao() },
          ctx('rcurto'),
        ),
      ),
    ).toBe('entrada-invalida');
    const r = await ops()['pep.reativarAlergia']!(
      C(),
      {
        paciente: ids.paciente,
        alergia: alvo,
        motivo: 'Retirada por engano na admissão',
        versao: await versao(),
      },
      ctx('re'),
    );
    expect(r['alergia']).toBe(alvo);
    const l = await uma(
      'SELECT ativa, inativado_em, motivo_inativacao, versao, excluido_em FROM alergia_paciente WHERE id = ?',
      [alvo],
    );
    expect(Number(l?.['ativa'])).toBe(1);
    expect([l?.['inativado_em'], l?.['motivo_inativacao'], l?.['excluido_em']]).toEqual([null, null, null]);
    expect(Number(l?.['versao'])).toBe(3);
    const ev = await uma(
      `SELECT operacao, motivo, usuario_id, JSON_EXTRACT(dados, '$.ativa') AS da,
              (SELECT COUNT(*) FROM alergia_paciente_evento x WHERE x.alergia_paciente_id = ?) AS n
         FROM alergia_paciente_evento WHERE alergia_paciente_id = ? AND evento = 'reativacao'`,
      [alvo, alvo],
    );
    expect([ev?.['operacao'], ev?.['motivo']]).toEqual(['alteracao', 'Retirada por engano na admissão']);
    expect(Number(ev?.['usuario_id'])).toBe(ids.usuario);
    expect(String(ev?.['da'])).toBe('true');
    // Histórico inteiro mantido: inclusão, retirada e reativação.
    expect(Number(ev?.['n'])).toBe(3);
    const hist = await historicoDaAlergia(nucleo, CLIENTE, C(), ids.paciente, alvo);
    expect(hist.passos.map((p) => p.titulo)).toEqual(['Registrada', 'Retirada da lista', 'Reativada']);
    expect(
      await codigo(
        ops()['pep.reativarAlergia']!(
          C(),
          {
            paciente: ids.paciente,
            alergia: alvo,
            motivo: 'Retirada por engano na admissão',
            versao: await versao(),
          },
          ctx('re2'),
        ),
      ),
    ).toBe('ja-ativa');
  });

  it('alterar (C1-104) e alergia do formulário sem registro: campos, manifestações e evento; sem mudança recusa', async () => {
    const r = await ops()['pep.registrarAlergia']!(
      C(),
      {
        paciente: ids.paciente,
        atendimento: ids.atendimento,
        cbo: ids.inscricao,
        nega: false,
        principios: [],
        hashConteudo: HASH,
        descricaoLivre: 'Látex sintético',
        manifestacoes: [ids.manifestacao],
        versao: await versao(),
      },
      ctx('fo'),
    );
    const alvo = Number(r['alergia']);
    const l0 = await uma(
      'SELECT registro_assistencial_id, atendimento_id FROM alergia_paciente WHERE id = ?',
      [alvo],
    );
    expect(l0?.['registro_assistencial_id']).toBeNull();
    expect(Number(l0?.['atendimento_id'])).toBe(ids.atendimento);
    const pedido = {
      paciente: ids.paciente,
      alergia: alvo,
      gravidade: 'grave',
      reacao: 'Edema de glote',
      origem: 'reacao-observada',
      observacao: null,
      manifestacoes: [] as number[],
      motivo: 'Reação observada na enfermaria',
    };
    // O estado lido pela tela antes de cada alteração (controle de concorrência da linha).
    const lido0 = {
      gravidade: null,
      reacao: null,
      origem: null,
      observacao: null,
      manifestacoes: [ids.manifestacao],
    };
    const lido1 = {
      ...lido0,
      gravidade: 'grave',
      reacao: 'Edema de glote',
      origem: 'reacao-observada',
      manifestacoes: [],
    };
    const lido2 = { ...lido1, manifestacoes: [ids.manifestacao] };
    await ops()['pep.alterarAlergia']!(C(), { ...pedido, lido: lido0, versao: await versao() }, ctx('al'));
    const l = await uma(
      `SELECT gravidade, reacao, fonte_informacao, ativa, versao,
              (SELECT COUNT(*) FROM alergia_paciente_manifestacao m WHERE m.alergia_paciente_id = ?
                 AND m.excluido_em IS NULL) AS mv,
              (SELECT COUNT(*) FROM alergia_paciente_manifestacao m WHERE m.alergia_paciente_id = ?
                 AND m.excluido_em IS NOT NULL) AS mx
         FROM alergia_paciente WHERE id = ?`,
      [alvo, alvo, alvo],
    );
    expect([l?.['gravidade'], l?.['reacao'], l?.['fonte_informacao']]).toEqual([
      'grave',
      'Edema de glote',
      'reacao_observada',
    ]);
    expect([Number(l?.['ativa']), Number(l?.['versao']), Number(l?.['mv']), Number(l?.['mx'])]).toEqual([
      1, 2, 0, 1,
    ]);
    const ev = await uma(
      `SELECT operacao, motivo, JSON_EXTRACT(dados, '$.gravidade') AS g, JSON_LENGTH(dados, '$.manifestacoes') AS nm
         FROM alergia_paciente_evento WHERE alergia_paciente_id = ? AND evento = 'alteracao'`,
      [alvo],
    );
    expect([ev?.['operacao'], ev?.['motivo'], String(ev?.['g']), Number(ev?.['nm'])]).toEqual([
      'alteracao',
      'Reação observada na enfermaria',
      'grave',
      0,
    ]);
    // A manifestação que volta é restaurada (a mesma linha), sem segunda linha.
    await ops()['pep.alterarAlergia']!(
      C(),
      {
        ...pedido,
        manifestacoes: [ids.manifestacao],
        motivo: undefined,
        lido: lido1,
        versao: await versao(),
      },
      ctx('al2'),
    );
    const m = await consultar(
      'SELECT excluido_em FROM alergia_paciente_manifestacao WHERE alergia_paciente_id = ?',
      [alvo],
    );
    expect(m.map((x) => x['excluido_em'])).toEqual([null]);
    expect(
      await codigo(
        ops()['pep.alterarAlergia']!(
          C(),
          { ...pedido, manifestacoes: [ids.manifestacao], lido: lido2, versao: await versao() },
          ctx('al3'),
        ),
      ),
    ).toBe('sem-mudanca');
    expect(
      await codigo(
        ops()['pep.alterarAlergia']!(
          C(),
          { ...pedido, gravidade: 'leve', lido: lido2, versao: '' },
          ctx('al4'),
        ),
      ),
    ).toBe('conflito-versao');
    // Duas alterações a partir da mesma leitura (lido2): a primeira grava; a segunda, com a tela antiga, é recusada
    // com 409 e não desfaz a gravidade nem a manifestação retirada pela primeira.
    await ops()['pep.alterarAlergia']!(
      C(),
      {
        ...pedido,
        gravidade: 'leve',
        manifestacoes: [],
        motivo: undefined,
        lido: lido2,
        versao: await versao(),
      },
      ctx('al5'),
    );
    const segunda = ops()['pep.alterarAlergia']!(
      C(),
      {
        ...pedido,
        manifestacoes: [ids.manifestacao],
        reacao: 'Urticária',
        lido: lido2,
        versao: await versao(),
      },
      ctx('al6'),
    );
    const erro = await segunda.then(
      () => null,
      (e: unknown) => (e instanceof ErroOperacao ? e.problema : null),
    );
    expect([erro?.status, erro?.codigo]).toEqual([409, 'estado-mudou']);
    const fim = await uma(
      `SELECT gravidade, reacao,
              (SELECT COUNT(*) FROM alergia_paciente_manifestacao m WHERE m.alergia_paciente_id = ?
                 AND m.excluido_em IS NULL) AS mv,
              (SELECT COUNT(*) FROM alergia_paciente_evento e WHERE e.alergia_paciente_id = ?
                 AND e.evento = 'alteracao') AS ne
         FROM alergia_paciente WHERE id = ?`,
      [alvo, alvo, alvo],
    );
    expect([fim?.['gravidade'], fim?.['reacao'], Number(fim?.['mv']), Number(fim?.['ne'])]).toEqual([
      'leve',
      'Edema de glote',
      0,
      3,
    ]);
  });

  it('receita: número da sequência, conteúdo na linha e documento do prontuário', async () => {
    const r = await ops()['pep.emitirDocumento']!(
      C(),
      {
        ...baseDoc(),
        familia: 'receita',
        tipo: 'receita',
        itens: [ITEM_RX],
        rtf: '{\\rtf1 receita sintetica}',
      },
      ctx('rx'),
    );
    const l = await uma(
      `SELECT r.numero, r.conteudo, r.hash_conteudo, r.situacao, r.validade_ate IS NOT NULL AS validade,
              d.entidade_origem FROM receita_medica r JOIN documento_prontuario d ON d.id = ? WHERE r.id = ?`,
      [r['documento'], r['origem']],
    );
    expect(String(l?.['numero'])).toMatch(/^RX-\d+$/);
    expect(l?.['conteudo']).toBe('{\\rtf1 receita sintetica}');
    expect(l?.['hash_conteudo']).toBe(HASH);
    expect(l?.['situacao']).toBe('emitida');
    expect(Number(l?.['validade'])).toBe(1);
    expect(l?.['entidade_origem']).toBe('receita_medica');
  });

  it('receita de antimicrobiano (C2-021): itens estruturados, item do catálogo, quantidade e duração em número', async () => {
    const itens = [
      {
        medicamento: ATB.toLowerCase(),
        concentracao: '500 mg',
        forma: 'cápsula',
        via: 'oral',
        posologia: '1 cápsula de 8/8 h',
        quantidade: '21 cápsulas',
        duracao: '7 dias',
        usoContinuo: false,
      },
      {
        medicamento: 'PARACETAMOL SINTETICO',
        posologia: '1 comprimido se febre',
        quantidade: 'uma caixa',
        duracao: '3 dias',
        usoContinuo: false,
      },
    ];
    // O documento emitido sai em vias na emissão (como o serviço monta) e é gravado assim.
    const emitido = rtfDaReceitaEmVias('antimicrobiano', itens, 'Retornar se piorar');
    const r = await ops()['pep.emitirDocumento']!(
      C(),
      {
        ...baseDoc(),
        familia: 'receita',
        tipo: 'receita-antimicrobiano',
        itens,
        orientacoes: 'Retornar se piorar',
        rtf: emitido,
      },
      ctx('rx-atb'),
    );
    const rx = await uma(
      `SELECT t.antimicrobiano, t.controle_especial, r.numero_vias, r.orientacoes FROM receita_medica r
         JOIN tipo_receita t ON t.id = r.tipo_receita_id WHERE r.id = ?`,
      [r['origem']],
    );
    expect(rx).toMatchObject({ numero_vias: 2, orientacoes: 'Retornar se piorar' });
    expect(Number(rx?.['antimicrobiano'])).toBe(1);
    expect(Number(rx?.['controle_especial'])).toBe(0);
    const ls = await consultar(
      `SELECT i.sequencia, i.item_prescritivel_id IS NOT NULL AS catalogo, ip.codigo, i.medicamento, i.concentracao,
              i.forma_farmaceutica, i.via_descricao, i.quantidade, i.quantidade_descricao, i.duracao_tratamento,
              u.dias_equivalentes, i.uso_continuo, i.origem, i.criado_por IS NOT NULL AS autor
         FROM receita_medica_item i
         LEFT JOIN item_prescritivel ip ON ip.id = i.item_prescritivel_id
         LEFT JOIN unidade_duracao_tratamento u ON u.id = i.duracao_unidade_duracao_tratamento_id
        WHERE i.receita_medica_id = ? ORDER BY i.sequencia`,
      [r['origem']],
    );
    expect(ls).toHaveLength(2);
    expect(Number(ls[0]!['sequencia'])).toBe(1);
    expect(Number(ls[0]!['catalogo'])).toBe(1);
    expect(ls[0]!['codigo']).toBe(`${P}amx`);
    expect(ls[0]).toMatchObject({
      concentracao: '500 mg',
      forma_farmaceutica: 'cápsula',
      via_descricao: 'oral',
      quantidade_descricao: '21 cápsulas',
      origem: 'sistema',
    });
    expect(Number(ls[0]!['quantidade'])).toBe(21);
    expect(Number(ls[0]!['duracao_tratamento'])).toBe(7);
    expect(Number(ls[0]!['dias_equivalentes'])).toBe(1);
    expect(Number(ls[0]!['autor'])).toBe(1);
    // Fora do catálogo: sem ligação; quantidade por extenso vira número.
    expect(Number(ls[1]!['catalogo'])).toBe(0);
    expect(Number(ls[1]!['quantidade'])).toBe(1);
    expect(Number(ls[1]!['duracao_tratamento'])).toBe(3);
    // Os itens voltam como dado estruturado ao lado do documento.
    const lidos = await nucleo.lerSomente({ cliente: CLIENTE, correlacao: `${P}-conf` }, (l) =>
      lerItensReceita(l, Number(r['origem'])),
    );
    expect(lidos.map((i) => i.medicamento)).toEqual([ATB.toLowerCase(), 'PARACETAMOL SINTETICO']);
    expect(lidos[0]!.duracao).toBe('7 dias');
    // receita_medica.conteudo guarda o documento emitido, em 2 vias; a leitura da porta própria (lerReceita) serve
    // exatamente o gravado, sem remontar.
    const gravado = await uma('SELECT conteudo FROM receita_medica WHERE id = ?', [r['origem']]);
    expect(gravado?.['conteudo']).toBe(emitido);
    const lida = await lerReceita(nucleo, CLIENTE, C(), Number(r['origem']));
    expect(lida).toMatchObject({ titulo: 'Receita de antimicrobiano', rtf: emitido });
    const texto = textoCorrido(rtfParaTexto(lida!.rtf!));
    expect(texto).toMatch(/1ª via: retenção da farmácia/);
    expect(texto).toMatch(/2ª via: paciente/);
    expect(texto.split(ATB.toLowerCase()).length - 1).toBe(2);
  });

  it('receita (C2-021): antimicrobiano na simples, antimicrobiano e controle especial sem quantidade em número e controlado (pela lista do princípio ou pela marca) fora do controle especial recusam sem gravar', async () => {
    const antes = await uma('SELECT COUNT(*) AS n FROM receita_medica WHERE paciente_id = ?', [ids.paciente]);
    expect(
      await codigo(
        ops()['pep.emitirDocumento']!(
          C(),
          {
            ...baseDoc(),
            familia: 'receita',
            tipo: 'receita',
            itens: [{ ...ITEM_RX, medicamento: ATB }],
            rtf: '{\\rtf1 recusa sintetica}',
          },
          ctx('rx-rec'),
        ),
      ),
    ).toBe('receituario-incompativel');
    expect(
      await codigo(
        ops()['pep.emitirDocumento']!(
          C(),
          {
            ...baseDoc(),
            familia: 'receita',
            tipo: 'receita-antimicrobiano',
            itens: [{ ...ITEM_RX, medicamento: ATB, quantidade: 'caixa' }],
            rtf: '{\\rtf1 recusa sintetica}',
          },
          ctx('rx-rec2'),
        ),
      ),
    ).toBe('receituario-incompativel');
    const recusa = async (tipo: string, medicamento: string, quantidade: string, n: string) =>
      codigo(
        ops()['pep.emitirDocumento']!(
          C(),
          {
            ...baseDoc(),
            familia: 'receita',
            tipo,
            itens: [{ ...ITEM_RX, medicamento, quantidade }],
            rtf: '{\\rtf1 recusa sintetica}',
          },
          ctx(n),
        ),
      );
    expect(await recusa('receita-controlada', CTRL_LISTA, 'caixa', 'rx-rec3')).toBe(
      'receituario-incompativel',
    );
    expect(await recusa('receita', CTRL_LISTA, '30 comprimidos', 'rx-rec4')).toBe('receituario-incompativel');
    expect(
      await recusa('receita-antimicrobiano', CTRL_LISTA.toLowerCase(), '30 comprimidos', 'rx-rec5'),
    ).toBe('receituario-incompativel');
    expect(await recusa('receita', CTRL_MARCA, '10 ampolas', 'rx-rec6')).toBe('receituario-incompativel');
    const depois = await uma('SELECT COUNT(*) AS n FROM receita_medica WHERE paciente_id = ?', [
      ids.paciente,
    ]);
    expect(Number(depois?.['n'])).toBe(Number(antes?.['n']));
    // No receituário de controle especial o controlado pela lista do princípio grava, com o documento em 2 vias.
    const itensCe = [{ ...ITEM_RX, medicamento: CTRL_LISTA, quantidade: '30 comprimidos' }];
    const emitido = rtfDaReceitaEmVias('controle-especial', itensCe);
    const ce = await ops()['pep.emitirDocumento']!(
      C(),
      { ...baseDoc(), familia: 'receita', tipo: 'receita-controlada', itens: itensCe, rtf: emitido },
      ctx('rx-ce'),
    );
    const lida = await lerReceita(nucleo, CLIENTE, C(), Number(ce['origem']));
    expect(lida).toMatchObject({ titulo: 'Receita de controle especial', rtf: emitido });
    expect(textoCorrido(rtfParaTexto(lida!.rtf!)).split(CTRL_LISTA).length - 1).toBe(2);
  });

  it('atestado: exige os dias; emite com a versão "emissao" e o vínculo ao documento', async () => {
    const at = {
      ...baseDoc(),
      familia: 'atestado',
      tipo: 'atestado',
      modeloNome: 'Atestado médico',
      conteudoXml: '<atestado>sintetico</atestado>',
    };
    // Sem os dias, o atestado é entrada inválida (esquema comum, como o CHECK do banco).
    expect(await codigo(ops()['pep.emitirDocumento']!(C(), at, ctx('at0')))).toBe('entrada-invalida');
    expect(
      await codigo(ops()['pep.emitirDocumento']!(C(), { ...at, cid: 'A09', diasAfastamento: 2 }, ctx('at1'))),
    ).toBe('cid-sem-autorizacao');
    const r = await ops()['pep.emitirDocumento']!(C(), { ...at, diasAfastamento: 2 }, ctx('at'));
    const l = await uma(
      `SELECT d.dias_afastamento, d.documento_prontuario_id, d.situacao,
              (SELECT COUNT(*) FROM documento_emitido_versao v WHERE v.documento_emitido_id = d.id AND v.acao = 'emissao') AS v
         FROM documento_emitido d WHERE d.id = ?`,
      [r['origem']],
    );
    expect(Number(l?.['dias_afastamento'])).toBe(2);
    expect(Number(l?.['documento_prontuario_id'])).toBe(Number(r['documento']));
    expect(l?.['situacao']).toBe('valido');
    expect(Number(l?.['v'])).toBe(1);
  });

  it('idempotência: mesma chave e mesma entrada devolve o mesmo resultado sem segunda linha; outra entrada recusa', async () => {
    const c = ctx('idem');
    const ex = {
      ...baseDoc(),
      realizadoEm: agoraLocal(-30),
      nomeExame: 'Glicemia sintética',
      rtf: '{\\rtf1 idem sintetico}',
      itens: [],
    };
    const r1 = await ops()['pep.lancarExameExterno']!(C(), ex, c);
    const r2 = await ops()['pep.lancarExameExterno']!(C(), ex, c);
    expect(r2).toEqual(r1);
    const n = await uma(
      `SELECT COUNT(*) AS n FROM exame_lancado_prontuario WHERE paciente_id = ? AND nome_exame = 'Glicemia sintética'`,
      [ids.paciente],
    );
    expect(Number(n?.['n'])).toBe(1);
    expect(
      await codigo(ops()['pep.lancarExameExterno']!(C(), { ...ex, nomeExame: 'Outro exame sintético' }, c)),
    ).toBe('idempotencia-divergente');
  });

  it('validade da receita: data local da emissão + validade_dias do tipo', async () => {
    const r = await ops()['pep.emitirDocumento']!(
      C(),
      {
        ...baseDoc(),
        familia: 'receita',
        tipo: 'receita',
        itens: [ITEM_RX],
        rtf: '{\\rtf1 validade sintetica}',
      },
      ctx('rxv'),
    );
    const l = await uma(
      `SELECT DATE_FORMAT(r.validade_ate, '%Y-%m-%d') AS v, t.validade_dias AS d, r.emitida_em AS e
         FROM receita_medica r JOIN tipo_receita t ON t.id = r.tipo_receita_id WHERE r.id = ?`,
      [r['origem']],
    );
    const local = (dataHora(new Date(l?.['e'] as Date), fuso) ?? '').slice(0, 10);
    const [a, m, d] = local.split('-').map(Number);
    const esperado = new Date(Date.UTC(a!, m! - 1, d! + Number(l?.['d']))).toISOString().slice(0, 10);
    expect(l?.['v']).toBe(esperado);
  });

  it('exame externo: lança com o resultado; feito no futuro recusa', async () => {
    const ex = {
      ...baseDoc(),
      realizadoEm: agoraLocal(-60),
      dataHoraClinica: agoraLocal(),
      nomeExame: 'Hemograma sintético',
      rtf: '{\\rtf1 resultado sintetico}',
      itens: [],
    };
    const r = await ops()['pep.lancarExameExterno']!(C(), ex, ctx('ex'));
    const l = await uma(
      'SELECT nome_exame, resultado, situacao, profissional_id FROM exame_lancado_prontuario WHERE id = ?',
      [r['origem']],
    );
    expect(l?.['nome_exame']).toBe('Hemograma sintético');
    expect(l?.['situacao']).toBe('ativo');
    expect(Number(l?.['profissional_id'])).toBe(ids.prof);
    expect(
      await codigo(
        ops()['pep.lancarExameExterno']!(
          C(),
          { ...ex, realizadoEm: agoraLocal(120), dataHoraClinica: agoraLocal(180) },
          ctx('ex2'),
        ),
      ),
    ).toBe('horario-futuro');
  });

  it('sumário de alta: finaliza a versão seguinte com as linhas por seção; de novo é "sumario-finalizado"', async () => {
    const s = {
      ...baseDoc(),
      modeloNome: 'Sumário de alta',
      conteudoXml: '<sumario>sintetico</sumario>',
      versao: 1,
      sumario: '{"motivo":"sintetico"}',
      fhir: '{"resourceType":"Bundle"}',
      perfilFhir: 'sumario-alta',
      // F3.3 (L124): linhas na ordem das seções vigentes, com o título do cadastro (regra linhasDoSumario).
      linhas: [
        {
          sequencia: 1,
          grupo: 'condicao_alta',
          secao: 'cond',
          titulo: 'Como sai',
          texto: 'Estável',
          cid10: null,
        },
        {
          sequencia: 2,
          grupo: 'diagnosticos',
          secao: 'dx',
          titulo: 'Hipóteses',
          texto: 'Sintético',
          cid10: 'I210',
        },
        {
          sequencia: 3,
          grupo: 'outros',
          secao: 'orient',
          titulo: 'Orientações',
          texto: 'Repouso',
          cid10: null,
        },
      ],
    };
    expect(
      await codigo(
        ops()['pep.finalizarSumarioAlta']!(
          C(),
          { ...s, linhas: [{ ...s.linhas[0]!, grupo: 'inexistente' }] },
          ctx('sa-grupo'),
        ),
      ),
    ).toBe('entrada-invalida');
    expect(await codigo(ops()['pep.finalizarSumarioAlta']!(C(), { ...s, versao: 2 }, ctx('sa0')))).toBe(
      'conflito-versao',
    );
    const r = await ops()['pep.finalizarSumarioAlta']!(C(), s, ctx('sa'));
    const l = await uma(
      'SELECT situacao, finalizado_em IS NOT NULL AS f, documento_prontuario_id FROM sumario_alta WHERE id = ?',
      [r['origem']],
    );
    expect(l?.['situacao']).toBe('finalizado');
    expect(Number(l?.['f'])).toBe(1);
    expect(Number(l?.['documento_prontuario_id'])).toBe(Number(r['documento']));
    const linhas = await consultar(
      `SELECT sequencia, secao, titulo, texto, codigo_cid10, JSON_VALUE(conteudo, '$.secao') AS cod, origem,
              criado_em IS NOT NULL AS c, versao
         FROM sumario_alta_secao WHERE sumario_alta_id = ? AND excluido_em IS NULL ORDER BY sequencia`,
      [r['origem']],
    );
    expect(
      linhas.map((x) => [
        Number(x['sequencia']),
        x['secao'],
        x['titulo'],
        x['texto'],
        x['codigo_cid10'],
        x['cod'],
        x['origem'],
        Number(x['c']),
        Number(x['versao']),
      ]),
    ).toEqual([
      [1, 'condicao_alta', 'Como sai', 'Estável', null, 'cond', 'sistema', 1, 1],
      [2, 'diagnosticos', 'Hipóteses', 'Sintético', 'I210', 'dx', 'sistema', 1, 1],
      [3, 'outros', 'Orientações', 'Repouso', null, 'orient', 'sistema', 1, 1],
    ]);
    expect(await codigo(ops()['pep.finalizarSumarioAlta']!(C(), { ...s, versao: 2 }, ctx('sa2')))).toBe(
      'sumario-finalizado',
    );
  });

  it('rascunho de alergia (recusas da carga, fase 3): retirar, retirada sem alergia, confirmar, duplicada e outro autor', async () => {
    const agora = new Date();
    const rr = await nucleo.escrever({ cliente: CLIENTE, correlacao: `${P}-rr` }, (e) =>
      garantir(
        e,
        'SELECT id FROM alergeno WHERE codigo = ?',
        [`${P}rr`],
        "INSERT INTO alergeno (codigo, descricao, natureza, criado_em) VALUES (?, 'Agente sintético do rascunho', 'medicamento', ?)",
        [`${P}rr`, agora],
      ),
    );
    let n = 0;
    // O rascunho sintético nasce como alergia livre e vira rascunho do alérgeno, como o migrado (só a massa do lote).
    const rascunho = async (retirada: boolean, autor?: number) => {
      n += 1;
      const r = await ops()['pep.registrarAlergia']!(
        C(),
        { ...baseAlergia(), descricaoLivre: `Rascunho sintético ${P} ${n}`, versao: await versao() },
        ctx(`rr${n}`),
      );
      const id = Number(r['alergia']);
      await nucleo.escrever({ cliente: CLIENTE, correlacao: `${P}-rr${n}` }, (e) =>
        e.executar(
          `UPDATE alergia_paciente SET alergeno_id = ?, descricao_livre = NULL, situacao_registro = 'rascunho',
                  retirada_proposta = ?, registrado_profissional_id = COALESCE(?, registrado_profissional_id)
            WHERE id = ?`,
          [rr, retirada, autor ?? null, id],
        ),
      );
      return id;
    };
    const finalizar = async (id: number, v?: string) =>
      ops()['pep.finalizarRascunhoAlergia']!(
        C(),
        { paciente: ids.paciente, rascunho: id, versao: v ?? (await versao()) },
        ctx(`fr${id}`),
      );
    const ativasDoAgente = async () =>
      Number(
        (
          await uma(
            `SELECT COUNT(*) AS n FROM alergia_paciente WHERE paciente_id = ? AND alergeno_id = ? AND ativa = TRUE
                AND situacao_registro = 'confirmado' AND excluido_em IS NULL`,
            [ids.paciente, rr],
          )
        )?.['n'],
      );

    // A confirmada do alérgeno que o rascunho migrado propõe retirar.
    const confirmada = Number(
      (
        await ops()['pep.registrarAlergia']!(
          C(),
          { ...baseAlergia(), agente: rr, versao: await versao() },
          ctx('rr-conf'),
        )
      )['alergia'],
    );
    expect(await ativasDoAgente()).toBe(1);

    // Retirar: inativa a confirmada (nova versão, motivo e evento 'inativacao') e descarta o rascunho.
    const retirar = await rascunho(true);
    const r = await finalizar(retirar);
    expect(Number(r['alergia'])).toBe(confirmada);
    const c = await uma(
      'SELECT ativa, motivo_inativacao, inativado_em, versao FROM alergia_paciente WHERE id = ?',
      [confirmada],
    );
    expect(Number(c?.['ativa'])).toBe(0);
    expect(String(c?.['motivo_inativacao'] ?? '').length).toBeGreaterThan(0);
    expect(c?.['inativado_em']).not.toBeNull();
    expect(Number(c?.['versao'])).toBe(2);
    const ev = await uma(
      `SELECT COUNT(*) AS n FROM alergia_paciente_evento WHERE alergia_paciente_id = ? AND evento = 'inativacao'`,
      [confirmada],
    );
    expect(Number(ev?.['n'])).toBe(1);
    const d = await uma('SELECT situacao_registro, encerrado_em FROM alergia_paciente WHERE id = ?', [
      retirar,
    ]);
    expect(d?.['situacao_registro']).toBe('descartado');
    expect(d?.['encerrado_em']).not.toBeNull();
    expect(await ativasDoAgente()).toBe(0);

    // Retirada sem a alergia ativa: recusada, e o rascunho fica como estava.
    const semAlergia = await rascunho(true);
    expect(await codigo(finalizar(semAlergia))).toBe('retirada-sem-alergia');
    expect(
      (await uma('SELECT situacao_registro FROM alergia_paciente WHERE id = ?', [semAlergia]))?.[
        'situacao_registro'
      ],
    ).toBe('rascunho');

    // Rascunho de outro autor: só o autor finaliza.
    const outro = await uma(
      'SELECT id FROM profissional WHERE id <> ? AND excluido_em IS NULL ORDER BY id LIMIT 1',
      [ids.prof],
    );
    expect(outro).toBeDefined();
    const deOutro = await rascunho(false, Number(outro?.['id']));
    expect(await codigo(finalizar(deOutro))).toBe('rascunho-de-outro-autor');

    // Versão velha da lista: conflito, nada gravado.
    const confirmar = await rascunho(false);
    expect(await codigo(finalizar(confirmar, 'versao-velha'))).toBe('conflito-versao');

    // Confirmar: o rascunho comum vira a alergia ativa, com o evento 'confirmacao'.
    await finalizar(confirmar);
    const k = await uma('SELECT situacao_registro, ativa, encerrado_em FROM alergia_paciente WHERE id = ?', [
      confirmar,
    ]);
    expect(k?.['situacao_registro']).toBe('confirmado');
    expect(Number(k?.['ativa'])).toBe(1);
    expect(k?.['encerrado_em']).not.toBeNull();
    const evc = await uma(
      `SELECT COUNT(*) AS n FROM alergia_paciente_evento WHERE alergia_paciente_id = ? AND evento = 'confirmacao'`,
      [confirmar],
    );
    expect(Number(evc?.['n'])).toBe(1);
    expect(await ativasDoAgente()).toBe(1);

    // Duplicada: o alérgeno já está ativo, o segundo rascunho comum é recusado.
    const dup = await rascunho(false);
    expect(await codigo(finalizar(dup))).toBe('duplicada');
  });
});
