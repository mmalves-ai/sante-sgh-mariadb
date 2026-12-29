// Integração da porta PRÓPRIA do atendimento contra o MariaDB real (cliente f22_o1 da onda 1). Contrato de efeito:
// abertura (número pela sequência do estabelecimento, histórico da situação, cobertura, procedimento principal, trilha e
// saída), condução no consultório, desfecho, exclusão lógica com motivo e a ocupação do leito de observação; recusas
// (encerrado, exclusão sem reautenticação, leito ocupado, outro estabelecimento). Massa SINTÉTICA, limpa no fim.
import { EVENTOS_AUDITAVEIS } from '@sgh/contratos';
import { NucleoProprio } from '@sgh/nucleo';
import { readFileSync } from 'node:fs';
import { afterAll, beforeAll, describe, expect, it } from 'vitest';
import {
  CEP_TESTE,
  CLIENTE_F22,
  CODIGO_ESTAB_OUTRO,
  contextoGravacao,
  contextoPorta,
  cpfSintetico,
  garantir,
  limparMassa,
  MARCA,
  type Massa,
  prepararMassa,
  SEM_BANCO,
} from '../cadastro/massa.spec-util.js';
import { PortaCadastroPropria } from '../cadastro/porta-propria.js';
import { GRAUS_PARENTESCO_RESPONSAVEL } from './parentesco-responsavel.js';
import { PortaAtendimentoPropria } from './porta-propria.js';

describe.skipIf(SEM_BANCO)('porta própria do atendimento contra o MariaDB (cliente f22_o1)', () => {
  let nucleo: NucleoProprio;
  let porta: PortaAtendimentoPropria;
  let m: Massa | null = null;
  let paciente = 0;
  let gerador = 0;
  let senhas = { hoje: 0, ontem: 0 };
  let comSenha = 0;

  const contar = (sql: string, p: readonly unknown[]) =>
    nucleo.lerSomente({ cliente: CLIENTE_F22, correlacao: 'f22-0102-conta' }, async (l) =>
      Number((await l.uma<{ n: unknown }>(sql, p))?.n ?? 0),
    );
  const ler = (sql: string, p: readonly unknown[]) =>
    nucleo.lerSomente({ cliente: CLIENTE_F22, correlacao: 'f22-0102-conta' }, (l) => l.uma(sql, p));

  beforeAll(async () => {
    nucleo = new NucleoProprio();
    m = await prepararMassa(nucleo);
    await limparMassa(nucleo, m);
    porta = new PortaAtendimentoPropria(nucleo, CLIENTE_F22);
    // A própria semente nativa (idempotente): os graus de parentesco que a abertura procura.
    const semente = readFileSync(
      new URL(
        '../../../../../db/migracoes/16_SGO/99zzc_graus_parentesco_nativos_tabelas.sql',
        import.meta.url,
      ),
      'utf8',
    );
    await nucleo.escrever({ cliente: CLIENTE_F22, correlacao: 'f22-0102-graus' }, (w) =>
      w.executar(
        semente
          .replace(/^--.*$/gm, '')
          .trim()
          .replace(/;$/, ''),
        [],
      ),
    );
    const cad = new PortaCadastroPropria(nucleo, CLIENTE_F22);
    const r = await cad.cadastrar(
      contextoPorta(m),
      {
        nome: `PACIENTE ATENDIDO ${MARCA}`,
        nascimento: '1975-02-03',
        sexo: 'M',
        cpf: cpfSintetico('990102101'),
        naturalidade: 'BELO HORIZONTE',
        ufNaturalidade: 'MG',
        cep: CEP_TESTE,
      },
      contextoGravacao(m),
    );
    paciente = r.resultado.idPaciente;
  });

  afterAll(async () => {
    if (gerador)
      await nucleo
        .escrever({ cliente: CLIENTE_F22, correlacao: 'f22-0102-senha' }, async (w) => {
          const doGerador = 'SELECT id FROM senha_emitida WHERE gerador_senha_id = ?';
          for (const t of ['atendimento_senha', 'chamada_painel'])
            await w.executar(`DELETE FROM ${t} WHERE senha_emitida_id IN (SELECT id FROM (${doGerador}) x)`, [
              gerador,
            ]);
          await w.executar('DELETE FROM senha_emitida WHERE gerador_senha_id = ?', [gerador]);
          await w.executar('DELETE FROM gerador_senha WHERE id = ?', [gerador]);
        })
        .catch(() => undefined);
    // As etapas do PA (só de acréscimo) saem antes dos atendimentos da massa (a chave estrangeira).
    if (m)
      await nucleo
        .escrever({ cliente: CLIENTE_F22, correlacao: 'f22-0102-etapas' }, (w) =>
          w.executar(
            'DELETE e FROM atendimento_etapa_pa e JOIN atendimento a ON a.id = e.atendimento_id WHERE a.estabelecimento_id = ?',
            [m!.estabelecimento],
          ),
        )
        .catch(() => undefined);
    await limparMassa(nucleo, m).catch(() => undefined);
    await nucleo?.encerrar();
  });

  const abertura = (mm: Massa) => ({
    tipo: 'consulta',
    paciente,
    convenio: mm.fonte,
    matricula: '123456',
    profissional: mm.profissional,
    especialidade: mm.especialidade,
    unidade: mm.unidade,
    centroCusto: mm.centroCusto,
    procedimento: mm.procedimento,
    cidPrincipal: mm.cid,
    carater: 'eletivo',
    local: mm.local,
  });

  let reg = 0;

  it('abre o atendimento: número da sequência, histórico, cobertura, procedimento principal, trilha e saída', async () => {
    const mm = m!;
    const r = await porta.executar(
      contextoPorta(mm),
      'atendimento.abrirAtendimento',
      abertura(mm),
      contextoGravacao(mm),
    );
    reg = Number(r.resultado['reg']);
    expect(reg).toBeGreaterThan(0);
    expect(String(r.resultado['cabecalho'])).toMatch(/^AT-\d+$/);
    expect(r.repetida).toBe(false);
    expect(
      await ler('SELECT situacao, estabelecimento_id, versao FROM atendimento WHERE id = ?', [reg]),
    ).toMatchObject({
      situacao: 'aberto',
      versao: 1,
    });
    expect(
      await contar(
        "SELECT COUNT(*) AS n FROM atendimento_situacao_historico WHERE atendimento_id = ? AND situacao_nova = 'aberto'",
        [reg],
      ),
    ).toBe(1);
    expect(
      await contar(
        "SELECT COUNT(*) AS n FROM cobertura_atendimento WHERE atendimento_id = ? AND numero_carteira = '123456'",
        [reg],
      ),
    ).toBe(1);
    expect(
      await contar(
        'SELECT COUNT(*) AS n FROM atendimento_procedimento WHERE atendimento_id = ? AND principal',
        [reg],
      ),
    ).toBe(1);
    expect(
      await contar(
        "SELECT COUNT(*) AS n FROM trilha_auditoria WHERE id = ? AND entidade = 'atendimento' AND entidade_id = ?",
        [r.trilha, reg],
      ),
    ).toBe(1);
    expect(
      await contar(
        "SELECT COUNT(*) AS n FROM integracao_mensagem WHERE ponto = 'atendimento.aberto' AND entidade_id = ?",
        [reg],
      ),
    ).toBe(1);
  });

  it('o dia, o detalhe e o histórico do paciente leem o atendimento; outro estabelecimento não o vê', async () => {
    const mm = m!;
    const c = contextoPorta(mm);
    const { hoje } = await porta.relogio(c);
    const dia = await porta.atendimentosDoDia(c, { data: hoje });
    expect(dia.itens.map((x) => x.reg)).toContain(reg);
    const d = await porta.detalhe(c, reg);
    expect(d).toMatchObject({
      reg,
      tipo: 'consulta',
      carater: 'eletivo',
      paciente: { id: paciente },
      convenio: { codigo: mm.fonte },
      profissional: { crm: 990102 },
      matricula: '123456',
      procedimento: { codigo: mm.procedimento },
      versao: 'v1',
    });
    expect((await porta.historico(c, paciente)).historico.map((x) => x.reg)).toContain(reg);
    const outro = { ...c, estabelecimento: mm.outroEstabelecimento, hospital: CODIGO_ESTAB_OUTRO };
    expect(await porta.detalhe(outro, reg)).toBeNull();
    expect((await porta.atendimentosDoDia(outro, { data: hoje })).itens).toEqual([]);
  });

  it('não identificado: marca com as características, lista a pendência e a identificação abre o par na fila de duplicidades', async () => {
    const mm = m!;
    const c = contextoPorta(mm);
    const cad = new PortaCadastroPropria(nucleo, CLIENTE_F22);
    const temporario = (
      await cad.cadastrar(
        contextoPorta(mm),
        {
          nome: `NAO IDENTIFICADO ${MARCA}`,
          nascimento: '1970-01-01',
          sexo: 'F',
          cpf: cpfSintetico('990102111'),
          naturalidade: 'BELO HORIZONTE',
          ufNaturalidade: 'MG',
          cep: CEP_TESTE,
        },
        { ...contextoGravacao(mm), chaveIdempotencia: `nao-ident-${Date.now()}` },
      )
    ).resultado.idPaciente;
    const trilha = {
      evento: EVENTOS_AUDITAVEIS.atendimentoNaoIdentificado.codigo,
      entidade: 'paciente',
      entidadeId: temporario,
      dadosDepois: { evento: EVENTOS_AUDITAVEIS.atendimentoNaoIdentificado.codigo },
    } as unknown as Parameters<PortaAtendimentoPropria['gravarSgh']>[1];
    // No limite do contrato (200): a identificação não pode perder o fim do texto.
    const caracteristicas = `${'Mulher idosa, cicatriz no braço, ação à noite (sintético) '.padEnd(182, '.')}tatuagem de âncora`;
    expect(caracteristicas).toHaveLength(200);
    const marcar = () =>
      porta.gravarSgh(c, trilha, (g) =>
        g.marcarNaoIdentificado({
          paciente: temporario,
          prontuario: 0,
          caracteristicas,
          usuario: 'X',
        }),
      );
    const identificar = () =>
      porta.gravarSgh(c, trilha, (g) =>
        g.identificarPaciente({ paciente: temporario, destino: paciente, usuario: 'X' }),
      );
    try {
      await expect(identificar()).rejects.toMatchObject({ problema: { codigo: 'nao-marcado' } });
      await marcar();
      await expect(marcar()).rejects.toMatchObject({ problema: { codigo: 'ja-marcado' } });
      const { hoje } = await porta.relogio(c);
      const pendente = (await porta.naoIdentificados(c)).find((x) => x.paciente === temporario);
      expect(pendente).toMatchObject({
        caracteristicas,
        identificadoEm: null,
      });
      expect(pendente?.prontuario).toBeGreaterThan(0);
      expect(pendente?.marcadoEm.slice(0, 10)).toBe(hoje);
      await identificar();
      expect((await porta.naoIdentificados(c)).some((x) => x.paciente === temporario)).toBe(false);
      expect(
        await contar(
          "SELECT COUNT(*) AS n FROM suspeita_duplicidade WHERE primeiro_paciente_id = ? AND segundo_paciente_id = ? AND situacao = 'aberto' AND escore = 100 AND justificativa = ?",
          [Math.min(paciente, temporario), Math.max(paciente, temporario), caracteristicas],
        ),
      ).toBe(1);
      await expect(identificar()).rejects.toMatchObject({ problema: { codigo: 'nao-marcado' } });
    } finally {
      await nucleo.escrever({ cliente: CLIENTE_F22, correlacao: 'f22-0102-nao-ident' }, async (w) => {
        await w.executar('DELETE FROM suspeita_duplicidade WHERE segundo_paciente_id = ?', [temporario]);
        await w.executar(
          'UPDATE paciente SET motivo_ausencia_documento_paciente_id = NULL, justificativa_ausencia_documento = NULL WHERE id = ?',
          [temporario],
        );
      });
    }
  });

  it('consultório: atender exige a chamada; a chamada fica registrada; local de outro estabelecimento recusa', async () => {
    const mm = m!;
    const c = contextoPorta(mm);
    await expect(
      porta.executar(
        c,
        'atendimento.conduzirNoConsultorio',
        { atendimento: reg, local: mm.local, evento: 'atender' },
        contextoGravacao(mm),
      ),
    ).rejects.toMatchObject({ problema: { codigo: 'paciente-nao-chamado' } });
    await expect(
      porta.executar(
        c,
        'atendimento.conduzirNoConsultorio',
        { atendimento: reg, local: mm.localOutro, evento: 'chamar' },
        contextoGravacao(mm),
      ),
    ).rejects.toMatchObject({ problema: { codigo: 'local-inexistente' } });
    await porta.executar(
      c,
      'atendimento.conduzirNoConsultorio',
      { atendimento: reg, local: mm.local, evento: 'chamar' },
      contextoGravacao(mm),
    );
    expect(
      await contar(
        'SELECT COUNT(*) AS n FROM chamada_painel WHERE atendimento_id = ? AND local_atendimento_id = ? AND repeticao = 0',
        [reg, mm.local],
      ),
    ).toBe(1);
    const { hoje } = await porta.relogio(c);
    const fila = await porta.fila(c, { local: mm.local, hoje });
    expect(fila.itens.find((x) => x.reg === reg)).toMatchObject({
      situacaoNovo: 'chamado',
      chamadas: 1,
      prioridade: '2',
    });
    await porta.executar(
      c,
      'atendimento.conduzirNoConsultorio',
      { atendimento: reg, local: mm.local, evento: 'atender' },
      contextoGravacao(mm),
    );
    expect(await ler('SELECT situacao, versao FROM atendimento WHERE id = ?', [reg])).toMatchObject({
      situacao: 'em_atendimento',
      versao: 2,
    });
  });

  it('desfecho clínico só por médico (CBO 225 ou CRM ativo): a enfermagem é recusada; o encerrado recusa novo desfecho e a exclusão', async () => {
    const mm = m!;
    const c = contextoPorta(mm);
    await expect(
      porta.executar(
        c,
        'atendimento.encerrarAtendimento',
        { atendimento: reg, desfecho: 'alta', profissional: mm.enfermeira },
        contextoGravacao(mm),
      ),
    ).rejects.toMatchObject({ problema: { codigo: 'categoria-nao-permitida' } });
    const fim = await porta.executar(
      c,
      'atendimento.encerrarAtendimento',
      { atendimento: reg, desfecho: 'alta', profissional: mm.profissional },
      contextoGravacao(mm),
    );
    expect(fim.resultado).toMatchObject({ reg, desfecho: 'alta' });
    const a = await ler('SELECT situacao, desfecho, saida_em, versao FROM atendimento WHERE id = ?', [reg]);
    expect(a).toMatchObject({ situacao: 'encerrado', desfecho: 'alta', versao: 3 });
    expect(a?.['saida_em']).toBeTruthy();
    expect(
      await contar('SELECT COUNT(*) AS n FROM atendimento_situacao_historico WHERE atendimento_id = ?', [
        reg,
      ]),
    ).toBe(3);
    await expect(
      porta.executar(
        c,
        'atendimento.encerrarAtendimento',
        { atendimento: reg, desfecho: 'evasao' },
        contextoGravacao(mm),
      ),
    ).rejects.toMatchObject({ problema: { codigo: 'atendimento-encerrado' } });
    expect(await porta.previaCancelamento(c, reg)).toMatchObject({ pode: false });
    await expect(
      porta.executar(
        c,
        'atendimento.cancelarAtendimento',
        { atendimento: reg, motivo: mm.motivoCancelamento, justificativa: 'Teste de exclusão do encerrado' },
        contextoGravacao(mm, { reautenticadoEm: Date.now() }),
      ),
    ).rejects.toMatchObject({ problema: { codigo: 'exclusao-recusada' } });
  });

  it('abertura: senha do dia na fila abre e não serve a outro atendimento; senha de outro dia, marcação inexistente e local de outro estabelecimento recusam', async () => {
    const mm = m!;
    const c = contextoPorta(mm);
    const { hoje } = await porta.relogio(c);
    const ontem = new Date(Date.parse(`${hoje}T12:00:00Z`) - 86_400_000).toISOString().slice(0, 10);
    senhas = await nucleo.escrever({ cliente: CLIENTE_F22, correlacao: 'f22-0102-senha' }, async (w) => {
      const agora = new Date();
      const ponto = await w.uma<{ id: unknown }>(
        'SELECT id FROM ponto_recepcao WHERE estabelecimento_id = ? AND codigo = ?',
        [mm.estabelecimento, MARCA],
      );
      gerador = await w.inserir(
        'INSERT INTO gerador_senha (ponto_recepcao_id, descricao, prefixo, criado_em) VALUES (?, ?, ?, ?)',
        [Number(ponto?.id), `GERADOR ${MARCA}`, 'T', agora],
      );
      const sql =
        'INSERT INTO senha_emitida (estabelecimento_id, gerador_senha_id, data_referencia, numero, codigo_exibicao, emitida_em, criado_em) VALUES (?, ?, ?, ?, ?, ?, ?)';
      return {
        hoje: await w.inserir(sql, [mm.estabelecimento, gerador, hoje, 1, 'T001', agora, agora]),
        ontem: await w.inserir(sql, [
          mm.estabelecimento,
          gerador,
          ontem,
          1,
          'T001',
          new Date(agora.getTime() - 86_400_000),
          agora,
        ]),
      };
    });
    await expect(
      porta.executar(
        c,
        'atendimento.abrirAtendimento',
        { ...abertura(mm), senha: senhas.ontem },
        contextoGravacao(mm),
      ),
    ).rejects.toMatchObject({ problema: { codigo: 'senha-de-outro-dia' } });
    await expect(
      porta.executar(
        c,
        'atendimento.abrirAtendimento',
        { ...abertura(mm), marcacao: 999_999_999 },
        contextoGravacao(mm),
      ),
    ).rejects.toMatchObject({ problema: { codigo: 'marcacao-inexistente' } });
    await expect(
      porta.executar(
        c,
        'atendimento.abrirAtendimento',
        { ...abertura(mm), local: mm.localOutro },
        contextoGravacao(mm),
      ),
    ).rejects.toMatchObject({ problema: { codigo: 'local-inexistente' } });
    const r = await porta.executar(
      c,
      'atendimento.abrirAtendimento',
      {
        ...abertura(mm),
        senha: senhas.hoje,
        local: mm.local,
        responsavel: { nome: `RESPONSAVEL ${MARCA}`, parentesco: 1, telefone: '31988887777' },
      },
      contextoGravacao(mm),
    );
    comSenha = Number(r.resultado['reg']);
    expect(
      await ler(
        'SELECT responsavel_nome, responsavel_telefone, local_atendimento_id FROM atendimento WHERE id = ?',
        [comSenha],
      ),
    ).toMatchObject({
      responsavel_nome: `RESPONSAVEL ${MARCA}`,
      responsavel_telefone: '31988887777',
      local_atendimento_id: mm.local,
    });
    // A ficha lida devolve o responsável gravado (antes voltava sempre vazio).
    expect((await porta.detalhe(c, comSenha))?.responsavel).toEqual({
      nome: `RESPONSAVEL ${MARCA}`,
      parentesco: 1,
      telefone: '31988887777',
    });
    // Todo parentesco da lista da tela tem o grau no cadastro e volta igual na correção da ficha.
    for (const parentesco of GRAUS_PARENTESCO_RESPONSAVEL.keys()) {
      const versao = (await ler('SELECT versao FROM atendimento WHERE id = ?', [comSenha]))?.['versao'];
      await porta.executar(
        c,
        'atendimento.alterarAtendimento',
        {
          atendimento: comSenha,
          responsavel: { nome: `RESPONSÁVEL ${MARCA}`, parentesco, telefone: '31977776666' },
          justificativa: 'Correção do responsável no teste',
          versao: `v${Number(versao)}`,
        },
        contextoGravacao(mm),
      );
      expect((await porta.detalhe(c, comSenha))?.responsavel).toEqual({
        nome: `RESPONSÁVEL ${MARCA}`,
        parentesco,
        telefone: '31977776666',
      });
    }
    // O procedimento sugerido pela tela é um item do hospital, que a gravação aceita (e não o código TUSS solto).
    for (const p of (await porta.apoio(c)).procedimentosPadrao ?? [{ codigo: 10101012 }])
      expect(
        await ler("SELECT COUNT(*) AS n FROM item_faturavel WHERE id = ? AND tipo_item = 'procedimento'", [
          p.codigo,
        ]),
      ).toMatchObject({ n: 1 });
    expect(
      await ler('SELECT situacao, paciente_id, versao FROM senha_emitida WHERE id = ?', [senhas.hoje]),
    ).toMatchObject({
      situacao: 'em_atendimento',
      paciente_id: paciente,
      versao: 2,
    });
    await expect(
      porta.executar(
        c,
        'atendimento.abrirAtendimento',
        { ...abertura(mm), senha: senhas.hoje },
        contextoGravacao(mm),
      ),
    ).rejects.toMatchObject({ problema: { codigo: 'senha-ja-atendida' } });
  });

  it('exclui com motivo e reautenticação: registro do cancelamento, a senha do dia volta à fila; sem reautenticação, recusa', async () => {
    const mm = m!;
    const c = contextoPorta(mm);
    const entrada = {
      atendimento: comSenha,
      motivo: mm.motivoCancelamento,
      justificativa: 'Aberto por engano no teste',
    };
    await expect(
      porta.executar(c, 'atendimento.cancelarAtendimento', entrada, contextoGravacao(mm)),
    ).rejects.toMatchObject({
      problema: { codigo: 'reautenticacao-necessaria' },
    });
    await porta.executar(
      c,
      'atendimento.cancelarAtendimento',
      entrada,
      contextoGravacao(mm, { reautenticadoEm: Date.now() }),
    );
    expect(await ler('SELECT situacao, excluido_em FROM atendimento WHERE id = ?', [comSenha])).toMatchObject(
      { situacao: 'cancelado', excluido_em: null },
    );
    expect(
      await contar(
        'SELECT COUNT(*) AS n FROM cancelamento_atendimento WHERE atendimento_id = ? AND motivo_cancelamento_operacao_id = ?',
        [comSenha, mm.motivoCancelamento],
      ),
    ).toBe(1);
    expect(await ler('SELECT situacao FROM senha_emitida WHERE id = ?', [senhas.hoje])).toMatchObject({
      situacao: 'aguardando',
    });
    expect(await porta.previaCancelamento(c, comSenha)).toMatchObject({ pode: false });
  });

  it('etapas manuais do PA: fato só de acréscimo com a hora e a conta; a ficha lê na ordem; etapa fora do vocabulário recusa', async () => {
    const mm = m!;
    const c = contextoPorta(mm);
    const a = await porta.executar(c, 'atendimento.abrirAtendimento', abertura(mm), contextoGravacao(mm));
    const cab = String(a.resultado['cabecalho']);
    const r = Number(a.resultado['reg']);
    const trilha = {
      estabelecimento: mm.estabelecimento,
      usuario: mm.usuario,
      acao: 'operacao' as const,
      entidade: 'atendimento',
      entidadeId: r,
      correlacao: 'f22-0102-etapa',
    };
    const etapa = (e: string) =>
      porta.gravarSgh(c, trilha, (g) =>
        g.registrarEtapa({ cabecalho: cab, reg: r, senha: null, etapa: e, usuario: mm.login }),
      );
    const i1 = await etapa('atendimentoMedico');
    const i2 = await etapa('exames');
    expect(i2).toBeGreaterThan(i1);
    expect(
      await contar(
        'SELECT COUNT(*) AS n FROM atendimento_etapa_pa WHERE atendimento_id = ? AND usuario_id = ?',
        [r, mm.usuario],
      ),
    ).toBe(2);
    await expect(etapa('inexistente')).rejects.toMatchObject({ problema: { codigo: 'etapa-invalida' } });
    const d = await porta.detalhe(c, r);
    expect(d?.etapas.map((x) => x.etapa)).toEqual(['atendimentoMedico', 'exames']);
    expect(d?.etapas[0]).toMatchObject({ rotulo: 'Em atendimento médico' });
    expect(d?.etapas[0]?.em).toMatch(/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}$/);
  });

  it('etapas automáticas do PA (como a memória): abertura, chamada, atendimento médico, observação, decisão e saída; a consulta não ganha etapa automática', async () => {
    const mm = m!;
    const c = contextoPorta(mm);
    const etapasDe = async (r: number) => (await porta.detalhe(c, r))?.etapas.map((x) => x.etapa);
    const consulta = Number(
      (await porta.executar(c, 'atendimento.abrirAtendimento', abertura(mm), contextoGravacao(mm))).resultado[
        'reg'
      ],
    );
    expect(await etapasDe(consulta)).toEqual([]);
    const a = await porta.executar(
      c,
      'atendimento.abrirAtendimento',
      { ...abertura(mm), tipo: 'pa' },
      contextoGravacao(mm),
    );
    const r = Number(a.resultado['reg']);
    const cab = String(a.resultado['cabecalho']);
    expect(await etapasDe(r)).toEqual(['abertura']);
    for (const evento of ['chamar', 'atender'] as const)
      await porta.executar(
        c,
        'atendimento.conduzirNoConsultorio',
        { atendimento: r, local: mm.local, evento },
        contextoGravacao(mm),
      );
    const trilha = {
      estabelecimento: mm.estabelecimento,
      usuario: mm.usuario,
      acao: 'operacao' as const,
      entidade: 'atendimento',
      entidadeId: r,
      correlacao: 'f22-0102-etapa-auto',
    };
    const ocupacao = await porta.gravarSgh(c, trilha, async (g) => {
      const n = await g.alocarObservacao({
        cabecalho: cab,
        reg: r,
        leito: mm.leitos[2] ?? mm.leitos[0]!,
        usuario: mm.login,
      });
      expect(
        await g.registrarEtapa({
          cabecalho: cab,
          reg: r,
          senha: null,
          etapa: 'observacao',
          usuario: mm.login,
        }),
      ).toBe(n);
      return n;
    });
    expect(ocupacao).toBeGreaterThan(0);
    await porta.executar(
      c,
      'atendimento.encerrarAtendimento',
      { atendimento: r, desfecho: 'alta', profissional: mm.profissional },
      contextoGravacao(mm),
    );
    const d = await porta.detalhe(c, r);
    expect(d?.etapas.map((x) => x.etapa)).toEqual([
      'abertura',
      'chamada',
      'atendimentoMedico',
      'observacao',
      'decisao',
      'saida',
    ]);
    // Divergência intencional registrada: o rótulo é o legível do vocabulário do produto (a memória devolve o código).
    expect(d?.etapas[0]).toMatchObject({ rotulo: 'Ficha aberta' });
    expect(
      await contar(
        'SELECT COUNT(*) AS n FROM atendimento_etapa_pa WHERE atendimento_id = ? AND usuario_id = ?',
        [r, mm.usuario],
      ),
    ).toBe(6);
  });

  it('observação pela mesma sequência da rota (alocar + etapa): um leito por paciente, transferência mantém a entrada, saída volta a em atendimento, exclusão fecha o leito', async () => {
    const mm = m!;
    const c = contextoPorta(mm);
    const a1 = await porta.executar(c, 'atendimento.abrirAtendimento', abertura(mm), contextoGravacao(mm));
    const a2 = await porta.executar(c, 'atendimento.abrirAtendimento', abertura(mm), contextoGravacao(mm));
    const [l1, l2] = [mm.leitos[0]!, mm.leitos[1]!];
    const cab1 = String(a1.resultado['cabecalho']);
    const reg1 = Number(a1.resultado['reg']);
    const trilha = {
      estabelecimento: mm.estabelecimento,
      usuario: mm.usuario,
      acao: 'operacao' as const,
      entidade: 'atendimento',
      entidadeId: reg1,
      correlacao: 'f22-0102-obs',
    };
    const id = await porta.gravarSgh(c, trilha, async (g) => {
      const n = await g.alocarObservacao({ cabecalho: cab1, reg: reg1, leito: l1, usuario: mm.login });
      expect(
        await g.registrarEtapa({
          cabecalho: cab1,
          reg: reg1,
          senha: null,
          etapa: 'observacao',
          usuario: mm.login,
        }),
      ).toBe(n);
      return n;
    });
    expect(id).toBeGreaterThan(0);
    expect((await ler('SELECT situacao FROM atendimento WHERE id = ?', [reg1]))?.['situacao']).toBe(
      'em_observacao',
    );
    await expect(
      porta.gravarSgh(c, trilha, (g) =>
        g.alocarObservacao({ cabecalho: cab1, reg: reg1, leito: l2, usuario: mm.login }),
      ),
    ).rejects.toMatchObject({ problema: { codigo: 'ja-em-observacao' } });
    await expect(
      porta.gravarSgh(c, trilha, (g) =>
        g.alocarObservacao({
          cabecalho: String(a2.resultado['cabecalho']),
          reg: Number(a2.resultado['reg']),
          leito: l1,
          usuario: mm.login,
        }),
      ),
    ).rejects.toMatchObject({ problema: { codigo: 'leito-ocupado' } });
    const entrada1 = (
      await ler('SELECT data_hora_entrada AS e FROM ocupacao_leito_observacao WHERE id = ?', [id])
    )?.['e'];
    const novo = await porta.gravarSgh(c, trilha, async (g) => {
      const saida = await g.liberarObservacao({
        cabecalho: cab1,
        usuario: mm.login,
        justificativa: 'Transferência de leito: teste',
        limiteHoras: 24,
        transferencia: true,
      });
      return g.alocarObservacao({
        cabecalho: cab1,
        reg: reg1,
        leito: l2,
        usuario: mm.login,
        anterior: saida.id,
        motivoTransferencia: 'teste',
      });
    });
    expect(
      (await ler('SELECT data_hora_entrada AS e FROM ocupacao_leito_observacao WHERE id = ?', [novo]))?.['e'],
    ).toEqual(entrada1);
    const mapa = await porta.observacao(c);
    expect(mapa.leitos.find((x) => x.id === l2)?.ocupacao?.reg).toBe(reg1);
    const lib = await porta.gravarSgh(c, trilha, (g) =>
      g.liberarObservacao({ cabecalho: cab1, usuario: mm.login, justificativa: null, limiteHoras: 24 }),
    );
    expect(lib).toEqual({ horas: 0, id: novo });
    expect((await ler('SELECT situacao FROM atendimento WHERE id = ?', [reg1]))?.['situacao']).toBe(
      'em_atendimento',
    );
    expect((await porta.observacao(c)).leitos.find((x) => x.id === l2)?.ocupacao).toBeNull();
    // A exclusão do atendimento em observação fecha a ocupação (o leito não fica preso).
    const reg2 = Number(a2.resultado['reg']);
    await porta.gravarSgh(c, { ...trilha, entidadeId: reg2 }, (g) =>
      g.alocarObservacao({
        cabecalho: String(a2.resultado['cabecalho']),
        reg: reg2,
        leito: l1,
        usuario: mm.login,
      }),
    );
    await porta.executar(
      c,
      'atendimento.cancelarAtendimento',
      { atendimento: reg2, motivo: mm.motivoCancelamento, justificativa: 'Aberto por engano no teste' },
      contextoGravacao(mm, { reautenticadoEm: Date.now() }),
    );
    expect(
      await contar(
        "SELECT COUNT(*) AS n FROM ocupacao_leito_observacao WHERE atendimento_id = ? AND situacao = 'cancelada' AND data_hora_saida IS NOT NULL",
        [reg2],
      ),
    ).toBe(1);
    expect((await porta.observacao(c)).leitos.find((x) => x.id === l1)?.ocupacao).toBeNull();
  });

  it('ADR 0009, decisão 25 na abertura: alerta sem credenciamento; bloqueio recusa sem gravar; credenciado no plano superior abre o subplano', async () => {
    const mm = m!;
    const c = contextoPorta(mm);
    const escrever = <T>(fn: (w: Parameters<Parameters<NucleoProprio['escrever']>[1]>[0]) => Promise<T>) =>
      nucleo.escrever({ cliente: CLIENTE_F22, correlacao: 'f22-0102-cred' }, fn);
    const op = await escrever(async (w) => {
      const um = async (sel: string, p: unknown[], ins: string, pi: unknown[]) => {
        const l = await w.uma<{ id: number }>(sel, p);
        return l ? Number(l.id) : w.inserir(ins, pi);
      };
      const fonte = await um(
        'SELECT id FROM fonte_pagadora WHERE codigo = ?',
        [`${MARCA}-OP`],
        "INSERT INTO fonte_pagadora (codigo, nome, tipo, situacao, criado_em) VALUES (?, ?, 'operadora', 'ativa', CURRENT_TIMESTAMP(3))",
        [`${MARCA}-OP`, `OPERADORA ${MARCA}`],
      );
      const plano = (codigo: string, sup: number | null) =>
        um(
          'SELECT id FROM plano_fonte_pagadora WHERE fonte_pagadora_id = ? AND codigo = ?',
          [fonte, codigo],
          'INSERT INTO plano_fonte_pagadora (fonte_pagadora_id, plano_superior_id, codigo, descricao, criado_em) VALUES (?, ?, ?, ?, CURRENT_TIMESTAMP(3))',
          [fonte, sup, codigo, codigo],
        );
      const raiz = await plano(`${MARCA}-PR`, null);
      await plano(`${MARCA}-PS`, raiz);
      await w.executar('DELETE FROM profissional_fonte_pagadora WHERE fonte_pagadora_id = ?', [fonte]);
      await w.executar('UPDATE fonte_pagadora SET bloqueia_sem_credenciamento = 0 WHERE id = ?', [fonte]);
      return { fonte, raiz };
    });
    const atendimentos = () =>
      contar('SELECT COUNT(*) AS n FROM atendimento WHERE fonte_pagadora_id = ? AND excluido_em IS NULL', [
        op.fonte,
      ]);
    const abrir = (extra: Record<string, unknown> = {}) =>
      porta.executar(
        c,
        'atendimento.abrirAtendimento',
        { ...abertura(mm), convenio: op.fonte, ...extra },
        contextoGravacao(mm),
      );
    try {
      // Sem credenciamento e sem bloqueio: abre, com o alerta no resultado.
      const a = await abrir();
      expect(a.resultado).toMatchObject({ alerta: 'profissional-nao-credenciado' });
      expect(String(a.resultado['alertaMotivo'])).toMatch(/credenciamento/);
      // Com o bloqueio do convênio: recusa antes do INSERT (nenhum atendimento novo).
      await escrever((w) =>
        w.executar('UPDATE fonte_pagadora SET bloqueia_sem_credenciamento = 1 WHERE id = ?', [op.fonte]),
      );
      const antes = await atendimentos();
      await expect(abrir({ plano: `${MARCA}-PS` })).rejects.toMatchObject({
        problema: { codigo: 'profissional-nao-credenciado' },
      });
      expect(await atendimentos()).toBe(antes);
      // Credenciado no plano superior: o subplano do paciente abre sem alerta, mesmo com o bloqueio ligado.
      await escrever((w) =>
        w.executar(
          `INSERT INTO profissional_fonte_pagadora (profissional_id, fonte_pagadora_id, plano_fonte_pagadora_id, vigencia_inicio,
             credenciado, criado_em) VALUES (?, ?, ?, '2020-01-01', TRUE, CURRENT_TIMESTAMP(3))`,
          [mm.profissional, op.fonte, op.raiz],
        ),
      );
      const b = await abrir({ plano: `${MARCA}-PS` });
      expect(b.resultado['alerta']).toBeUndefined();
      expect(await atendimentos()).toBe(antes + 1);
    } finally {
      await escrever(async (w) => {
        await w.executar('DELETE FROM profissional_fonte_pagadora WHERE fonte_pagadora_id = ?', [op.fonte]);
        await w.executar('UPDATE fonte_pagadora SET bloqueia_sem_credenciamento = 0 WHERE id = ?', [
          op.fonte,
        ]);
      });
    }
  });

  it('abrir atendimento → lançar procedimento extra na conta da entrada: o item entra na MESMA conta, sem conta nova', async () => {
    const mm = m!;
    const c = contextoPorta(mm);
    // Catálogo e tabela do convênio da massa (sintéticos, reaproveitados entre execuções): o código é numérico.
    const CODIGO = 99_010_201;
    await nucleo.escrever({ cliente: CLIENTE_F22, correlacao: 'f22-0102-extra' }, async (w) => {
      const agora = new Date();
      const id = async (sel: string, p: unknown[], ins: string, pi: unknown[]) => {
        const l = await w.uma<{ id: number }>(sel, p);
        return l ? Number(l.id) : w.inserir(ins, pi);
      };
      const grupo = Number(
        (await w.uma<{ id: number }>('SELECT MIN(id) AS id FROM grupo_faturamento', []))?.id,
      );
      const item = await id(
        'SELECT id FROM item_faturavel WHERE codigo = ?',
        [String(CODIGO)],
        "INSERT INTO item_faturavel (codigo, descricao, tipo_item, grupo_faturamento_id, situacao, criado_em) VALUES (?, 'PROCEDIMENTO EXTRA SINTETICO', 'procedimento', ?, 'ativo', ?)",
        [String(CODIGO), grupo, agora],
      );
      const tabela = await id(
        'SELECT id FROM tabela_preco WHERE codigo = ?',
        [`${MARCA}-EXTRA`.slice(0, 30)],
        "INSERT INTO tabela_preco (estabelecimento_id, codigo, descricao, tipo_item, referencia, fonte_pagadora_id, situacao, criado_em) VALUES (?, ?, 'TABELA SINTETICA EXTRA', 'honorario', 'propria', ?, 'ativa', ?)",
        [mm.estabelecimento, `${MARCA}-EXTRA`.slice(0, 30), mm.fonte, agora],
      );
      const pp = await id(
        'SELECT id FROM preco_procedimento WHERE tabela_preco_id = ? AND item_faturavel_id = ?',
        [tabela, item],
        "INSERT INTO preco_procedimento (tabela_preco_id, sequencia, item_faturavel_id, modelo_valor, criado_em) VALUES (?, 1, ?, 'valor', ?)",
        [tabela, item, agora],
      );
      await id(
        'SELECT id FROM preco_procedimento_valor WHERE preco_procedimento_id = ?',
        [pp],
        "INSERT INTO preco_procedimento_valor (preco_procedimento_id, vigencia_inicio, valor_total, ocorrido_em, criado_em) VALUES (?, '2020-01-01', 80, ?, ?)",
        [pp, agora, agora],
      );
    });
    const a = await porta.executar(c, 'atendimento.abrirAtendimento', abertura(mm), contextoGravacao(mm));
    const reg = Number(a.resultado['reg']);
    expect(a.resultado['alertaConta']).toBeUndefined();
    const contas = () =>
      contar(
        "SELECT COUNT(*) AS n FROM conta_hospitalar WHERE atendimento_id = ? AND situacao <> 'cancelada' AND excluido_em IS NULL",
        [reg],
      );
    expect(await contas()).toBe(1);
    const conta = Number(
      (
        await ler('SELECT conta_hospitalar_id AS id FROM atendimento_conta WHERE atendimento_id = ?', [reg])
      )?.['id'],
    );
    expect(conta).toBeGreaterThan(0);
    const itens = () =>
      contar(
        'SELECT COUNT(*) AS n FROM conta_hospitalar_item WHERE conta_hospitalar_id = ? AND excluido_em IS NULL',
        [conta],
      );
    const antes = await itens();
    const r = await porta.executar(
      c,
      'atendimento.lancarProcedimentoExtra',
      { atendimento: reg, procedimento: CODIGO, quantidade: 1 },
      contextoGravacao(mm),
    );
    expect(Number(r.resultado['conta'])).toBe(conta);
    expect(Number(r.resultado['valor'])).toBe(80);
    expect(await itens()).toBe(antes + 1);
    expect(await contas()).toBe(1);

    // F3.2 (02-REC linha 30): o extra fica na ficha pela sua sequência, ligado ao item que gerou na conta.
    const seq = Number(r.resultado['seq']);
    const totalConta = async () =>
      Number((await ler('SELECT valor_total FROM conta_hospitalar WHERE id = ?', [conta]))?.['valor_total']);
    const totalAntes = await totalConta();
    const ligado = await ler(
      'SELECT ap.quantidade, ap.conta_hospitalar_item_id AS item, ap.principal FROM atendimento_procedimento ap WHERE ap.atendimento_id = ? AND ap.sequencia = ?',
      [reg, seq],
    );
    const item = Number(ligado?.['item']);
    expect(item).toBeGreaterThan(0);
    expect(Number(ligado?.['principal'])).toBe(0);
    const det = await porta.detalhe(c, reg);
    expect(det?.extras.find((x) => x.seq === seq)).toMatchObject({ quantidade: 1, valor: 80 });

    // Correção da quantidade: item e ficha juntos, total da conta e memória do cálculo na mesma transação.
    const corr = await porta.executar(
      c,
      'atendimento.corrigirProcedimentoExtra',
      { atendimento: reg, sequencia: seq, quantidade: 3, justificativa: 'Quantidade digitada errada' },
      contextoGravacao(mm),
    );
    expect(corr.resultado).toMatchObject({ quantidadeAntes: 1, quantidade: 3, valorAntes: 80, valor: 240 });
    expect(
      await ler('SELECT quantidade, valor_total, situacao FROM conta_hospitalar_item WHERE id = ?', [item]),
    ).toMatchObject({ valor_total: '240.00', situacao: 'lancado' });
    expect(
      Number(
        (
          await ler('SELECT quantidade FROM atendimento_procedimento WHERE conta_hospitalar_item_id = ?', [
            item,
          ])
        )?.['quantidade'],
      ),
    ).toBe(3);
    expect(await totalConta()).toBeCloseTo(totalAntes + 160, 2);
    expect(
      await contar(
        "SELECT COUNT(*) AS n FROM conta_hospitalar_item_memoria WHERE conta_hospitalar_item_id = ? AND operacao = 'alteracao'",
        [item],
      ),
    ).toBe(1);
    expect(corr.trilha).toBeTruthy();
    // Recusas do domínio: nada a corrigir e data antes do atendimento.
    await expect(
      porta.executar(
        c,
        'atendimento.corrigirProcedimentoExtra',
        { atendimento: reg, sequencia: seq, quantidade: 3, justificativa: 'Quantidade digitada errada' },
        contextoGravacao(mm),
      ),
    ).rejects.toMatchObject({ problema: { codigo: 'nada-a-corrigir' } });
    await expect(
      porta.executar(
        c,
        'atendimento.corrigirProcedimentoExtra',
        { atendimento: reg, sequencia: seq, data: '2020-01-01', justificativa: 'Data digitada errada' },
        contextoGravacao(mm),
      ),
    ).rejects.toMatchObject({ problema: { codigo: 'data-fora-do-atendimento' } });

    // Estorno: operação crítica (sem reautenticação recusa); marca o item como estornado e encerra o extra da
    // ficha sem apagar; o total da conta volta.
    const estorno = { atendimento: reg, sequencia: seq, justificativa: 'Lançado no paciente errado' };
    await expect(
      porta.executar(c, 'atendimento.estornarProcedimentoExtra', estorno, contextoGravacao(mm)),
    ).rejects.toBeTruthy();
    expect(await ler('SELECT situacao FROM conta_hospitalar_item WHERE id = ?', [item])).toMatchObject({
      situacao: 'lancado',
    });
    await porta.executar(
      c,
      'atendimento.estornarProcedimentoExtra',
      estorno,
      contextoGravacao(mm, { reautenticadoEm: Date.now() }),
    );
    expect(await ler('SELECT situacao FROM conta_hospitalar_item WHERE id = ?', [item])).toMatchObject({
      situacao: 'estornado',
    });
    const encerrado = await ler(
      'SELECT excluido_em FROM atendimento_procedimento WHERE conta_hospitalar_item_id = ?',
      [item],
    );
    expect(encerrado?.['excluido_em']).toBeTruthy();
    expect(await totalConta()).toBeCloseTo(totalAntes - 80, 2);
    expect((await porta.detalhe(c, reg))?.extras.some((x) => x.seq === seq)).toBe(false);
    await expect(
      porta.executar(
        c,
        'atendimento.estornarProcedimentoExtra',
        estorno,
        contextoGravacao(mm, { reautenticadoEm: Date.now() }),
      ),
    ).rejects.toMatchObject({ problema: { codigo: 'procedimento-inexistente' } });

    // Segurado: grava a cobertura e sobe a versão da ficha; a versão velha recusa com 409.
    const v1 = (await porta.detalhe(c, reg))!.versao;
    const seg = await porta.executar(
      c,
      'atendimento.alterarSegurado',
      { atendimento: reg, matricula: '654321', guia: 'G-77', versao: v1 },
      contextoGravacao(mm),
    );
    expect(
      await ler(
        'SELECT numero_carteira, numero_guia FROM cobertura_atendimento WHERE atendimento_id = ? AND ordem = 1',
        [reg],
      ),
    ).toMatchObject({ numero_carteira: '654321', numero_guia: 'G-77' });
    expect(String(seg.resultado['versao'])).not.toBe(v1);
    await expect(
      porta.executar(
        c,
        'atendimento.alterarSegurado',
        { atendimento: reg, matricula: '111', versao: v1 },
        contextoGravacao(mm),
      ),
    ).rejects.toMatchObject({ problema: { status: 409 } });

    // Correção da ficha: observação e caráter gravados; convênio com conta vai ao faturamento; nada a alterar recusa.
    const v2 = (await porta.detalhe(c, reg))!.versao;
    await porta.executar(
      c,
      'atendimento.alterarAtendimento',
      {
        atendimento: reg,
        observacao: 'RETORNO EM 30 DIAS',
        carater: 'urgencia',
        justificativa: 'Correção pedida pelo médico',
        versao: v2,
      },
      contextoGravacao(mm),
    );
    expect(await ler('SELECT observacao FROM atendimento WHERE id = ?', [reg])).toMatchObject({
      observacao: 'RETORNO EM 30 DIAS',
    });
    expect((await porta.detalhe(c, reg))?.carater).toBe('urgencia');
    const v3 = (await porta.detalhe(c, reg))!.versao;
    await expect(
      porta.executar(
        c,
        'atendimento.alterarAtendimento',
        {
          atendimento: reg,
          observacao: 'RETORNO EM 30 DIAS',
          justificativa: 'Correção pedida pelo médico',
          versao: v3,
        },
        contextoGravacao(mm),
      ),
    ).rejects.toMatchObject({ problema: { codigo: 'nada-a-alterar' } });
    const outra = await ler(
      "SELECT id FROM fonte_pagadora WHERE id <> ? AND situacao = 'ativa' AND excluido_em IS NULL ORDER BY id LIMIT 1",
      [mm.fonte],
    );
    if (outra)
      await expect(
        porta.executar(
          c,
          'atendimento.alterarAtendimento',
          {
            atendimento: reg,
            convenio: Number(outra['id']),
            justificativa: 'Convênio escolhido errado',
            versao: v3,
          },
          contextoGravacao(mm),
        ),
      ).rejects.toMatchObject({ problema: { codigo: 'troca-de-conta' } });
  });

  it('02-CAD 20: o atendimento pedido (ou corrigido) com o solicitante unificado em outro grava o cadastro que continua', async () => {
    const mm = m!;
    const c = contextoPorta(mm);
    const NUMEROS = ['F3110AT1', 'F3110AT2'];
    const limpar = () =>
      nucleo.escrever({ cliente: CLIENTE_F22, correlacao: 'f3-1-10-abertura' }, async (w) => {
        const doTeste = 'SELECT id FROM solicitante_externo WHERE numero_conselho IN (?, ?)';
        await w.executar(
          `UPDATE atendimento SET solicitante_externo_id = NULL WHERE solicitante_externo_id IN (SELECT id FROM (${doTeste}) x)`,
          NUMEROS,
        );
        await w.executar(
          'UPDATE solicitante_externo SET sucessor_solicitante_externo_id = NULL, unificado_em = NULL, unificado_por = NULL, ativo_antes_unificacao = NULL WHERE numero_conselho IN (?, ?)',
          NUMEROS,
        );
        await w.executar('DELETE FROM solicitante_externo WHERE numero_conselho IN (?, ?)', NUMEROS);
      });
    await limpar();
    try {
      // Massa sintética: o cadastro que continua e o duplicado já unificado nele (inativo, com o ponteiro).
      const [continua, duplicado] = await nucleo.escrever(
        { cliente: CLIENTE_F22, correlacao: 'f3-1-10-abertura' },
        async (w) => {
          const novo = (nome: string, numero: string) =>
            w.inserir(
              `INSERT INTO solicitante_externo (nome, conselho_classe_id, numero_conselho, conselho_unidade_federativa_id,
                 data_inscricao, ativo, criado_em) VALUES (?, ?, ?, ?, '2026-01-01', TRUE, NOW(3))`,
              [nome, mm.conselho, numero, mm.uf],
            );
          const a = await novo(`SOLICITANTE QUE CONTINUA ${MARCA}`, NUMEROS[0]!);
          const b = await novo(`SOLICITANTE DUPLICADO ${MARCA}`, NUMEROS[1]!);
          await w.executar(
            `UPDATE solicitante_externo SET ativo = FALSE, data_inativacao = CURRENT_DATE, ativo_antes_unificacao = TRUE,
               sucessor_solicitante_externo_id = ?, unificado_em = NOW(3), unificado_por = ? WHERE id = ?`,
            [a, mm.usuario, b],
          );
          return [a, b] as const;
        },
      );
      const r = await porta.executar(
        c,
        'atendimento.abrirAtendimento',
        { ...abertura(mm), solicitante: duplicado },
        contextoGravacao(mm),
      );
      const reg = Number(r.resultado['reg']);
      expect(reg).toBeGreaterThan(0);
      // O que fica no banco: o atendimento aponta para o cadastro que continua, nunca para o duplicado.
      expect(
        Number((await ler('SELECT solicitante_externo_id AS s FROM atendimento WHERE id = ?', [reg]))?.['s']),
      ).toBe(continua);
      expect(
        await contar('SELECT COUNT(*) AS n FROM atendimento WHERE solicitante_externo_id = ?', [duplicado]),
      ).toBe(0);
      // O duplicado segue como estava: inativo e com o ponteiro.
      expect(
        await ler(
          'SELECT ativo, sucessor_solicitante_externo_id AS s FROM solicitante_externo WHERE id = ?',
          [duplicado],
        ),
      ).toMatchObject({ ativo: 0, s: continua });
      // Correção da ficha (atendimento.alterarAtendimento) com o id do duplicado: grava o cadastro que continua.
      const outro = Number(
        (await porta.executar(c, 'atendimento.abrirAtendimento', abertura(mm), contextoGravacao(mm)))
          .resultado['reg'],
      );
      await porta.executar(
        c,
        'atendimento.alterarAtendimento',
        {
          atendimento: outro,
          solicitante: duplicado,
          justificativa: 'Solicitante corrigido',
          versao: (await porta.detalhe(c, outro))!.versao,
        },
        contextoGravacao(mm),
      );
      expect(
        Number(
          (await ler('SELECT solicitante_externo_id AS s FROM atendimento WHERE id = ?', [outro]))?.['s'],
        ),
      ).toBe(continua);
      expect(
        await contar('SELECT COUNT(*) AS n FROM atendimento WHERE solicitante_externo_id = ?', [duplicado]),
      ).toBe(0);
    } finally {
      await limpar().catch(() => undefined);
    }
  });

  it('a marcação traz os dados da abertura e a conta fechada aparece fechada', async () => {
    const mm = m!;
    const c = contextoPorta(mm);
    const cor = { cliente: CLIENTE_F22, correlacao: 'f22-0102-marcacao' };
    const agora = new Date();
    const cods = ['F22MARC'] as const;
    const apagar = () =>
      nucleo.escrever(cor, async (w) => {
        const ags = "SELECT id FROM agenda_servico WHERE nome = 'AGENDA F22MARC'";
        await w.executar("DELETE FROM marcacao_horario WHERE numero = 'F22MARC-1'");
        await w.executar(`DELETE FROM horario_agenda WHERE agenda_servico_id IN (${ags})`);
        await w.executar("DELETE FROM agenda_servico WHERE nome = 'AGENDA F22MARC'");
        for (const t of ['categoria_agenda', 'tipo_marcacao', 'situacao_marcacao', 'canal_marcacao'])
          await w.executar(`DELETE FROM ${t} WHERE codigo = ?`, cods);
      });
    await apagar();
    try {
      const inicio = new Date(Math.floor(agora.getTime() / 60_000) * 60_000);
      const dia = new Intl.DateTimeFormat('en-CA', { timeZone: 'America/Sao_Paulo' }).format(inicio);
      const marcacao = await nucleo.escrever(cor, async (w) => {
        const cat = await w.inserir(
          "INSERT INTO categoria_agenda (codigo, descricao, natureza, criado_em) VALUES (?, 'CONSULTA', 'consulta', ?)",
          [...cods, agora],
        );
        const tipo = await w.inserir(
          "INSERT INTO tipo_marcacao (codigo, descricao, natureza, criado_em) VALUES (?, 'CONSULTA', 'primeira_vez', ?)",
          [...cods, agora],
        );
        const sit = await w.inserir(
          "INSERT INTO situacao_marcacao (codigo, descricao, significado, criado_em) VALUES (?, 'AGUARDANDO', 'aguardando', ?)",
          [...cods, agora],
        );
        const canal = await w.inserir(
          "INSERT INTO canal_marcacao (codigo, descricao, criado_em) VALUES (?, 'BALCAO', ?)",
          [...cods, agora],
        );
        const ag = await w.inserir(
          `INSERT INTO agenda_servico (estabelecimento_id, nome, categoria_agenda_id, duracao_horario_minutos, profissional_id, unidade_assistencial_id, criado_em)
           VALUES (?, 'AGENDA F22MARC', ?, 30, ?, ?, ?)`,
          [mm.estabelecimento, cat, mm.profissional, mm.unidade, agora],
        );
        const ha = await w.inserir(
          'INSERT INTO horario_agenda (estabelecimento_id, agenda_servico_id, data_referencia, inicio_em, fim_em, criado_em) VALUES (?, ?, ?, ?, ?, ?)',
          [mm.estabelecimento, ag, dia, inicio, new Date(inicio.getTime() + 1_800_000), agora],
        );
        return w.inserir(
          `INSERT INTO marcacao_horario (estabelecimento_id, numero, horario_agenda_id, tipo_marcacao_id, situacao_marcacao_id,
             canal_marcacao_id, fonte_pagadora_id, especialidade_medica_id, duracao_minutos, marcado_em, responsavel_usuario_id, paciente_id, criado_em)
           VALUES (?, 'F22MARC-1', ?, ?, ?, ?, ?, ?, 30, ?, ?, ?, ?)`,
          [
            mm.estabelecimento,
            ha,
            tipo,
            sit,
            canal,
            mm.fonte,
            mm.especialidade,
            agora,
            mm.usuario,
            paciente,
            agora,
          ],
        );
      });
      const lida = await porta.marcacao(c, marcacao);
      expect(lida).toMatchObject({
        id: marcacao,
        data: dia,
        hoje: true,
        registro: 0,
        paciente: { id: paciente, nascimento: '1975-02-03' },
        convenio: mm.fonte,
        especialidade: mm.especialidade,
        unidade: mm.unidade,
        procedimento: 0,
        retorno: false,
      });
      expect(lida!.crm).toBeGreaterThan(0);
      expect(await porta.marcacao(c, 999_999_999)).toBeNull();
    } finally {
      await apagar();
    }
    const aberto = Number(
      (await porta.executar(c, 'atendimento.abrirAtendimento', abertura(mm), contextoGravacao(mm))).resultado[
        'reg'
      ],
    );
    const situacao = async () => (await porta.detalhe(c, aberto))!.conta.situacao;
    // A conta da entrada só nasce quando o cliente tem um tipo de conta que serve: sem ela, o teste cria a sua.
    if ((await situacao()) === 'semConta')
      await nucleo.escrever(cor, async (w) => {
        const tipo = await garantir(
          w,
          'SELECT id FROM tipo_conta ORDER BY id LIMIT 1',
          [],
          "INSERT INTO tipo_conta (codigo, descricao, natureza, criado_em) VALUES ('F22CT', 'CONTA', 'ambulatorial', ?)",
          [agora],
        );
        const conta = await w.inserir(
          `INSERT INTO conta_hospitalar (estabelecimento_id, numero, fonte_pagadora_id, tipo_conta_id, natureza, atendimento_id, paciente_id, competencia, inicio_em, criado_em)
           VALUES (?, 'F22CT-1', ?, ?, 'ambulatorial', ?, ?, '2026-01-01', ?, ?)`,
          [mm.estabelecimento, mm.fonte, tipo, aberto, paciente, agora, agora],
        );
        await w.inserir(
          'INSERT INTO atendimento_conta (atendimento_id, conta_hospitalar_id, criado_em) VALUES (?, ?, ?)',
          [aberto, conta, agora],
        );
      });
    expect(await situacao()).toBe('aberta');
    const mudar = (para: string) =>
      nucleo.escrever(cor, (w) =>
        w.executar(
          `UPDATE conta_hospitalar c JOIN atendimento_conta ac ON ac.conta_hospitalar_id = c.id
              SET c.situacao = ?, c.fechada_em = ?, c.fechada_por_usuario_id = ? WHERE ac.atendimento_id = ?`,
          [para, agora, mm.usuario, aberto],
        ),
      );
    await mudar('fechada');
    expect(await situacao()).toBe('fechada');
    await mudar('faturada');
    expect(await situacao()).toBe('apresentada');
  });

  it('escore do PA: grava, lê, estorna e relança; recusa o relançamento fora de ordem', async () => {
    const mm = m!;
    const c = contextoPorta(mm);
    const a = await porta.executar(c, 'atendimento.abrirAtendimento', abertura(mm), contextoGravacao(mm));
    const at = Number(a.resultado['reg']);
    const cabecalho = String(a.resultado['cabecalho']);
    const trilha = {
      evento: EVENTOS_AUDITAVEIS.atendimentoNaoIdentificado.codigo,
      entidade: 'atendimento',
      entidadeId: at,
      dadosDepois: { evento: EVENTOS_AUDITAVEIS.atendimentoNaoIdentificado.codigo },
    } as unknown as Parameters<PortaAtendimentoPropria['gravarSgh']>[1];
    const novo = (substitui: number | null, fc: number) =>
      porta.gravarSgh(c, trilha, (g) =>
        g.registrarEscorePa({
          cabecalho,
          reg: at,
          origem: substitui === null ? 'classificacao' : 'relancamento',
          sinais: {
            fr: 24,
            spo2: 91,
            o2: 0,
            pas: 98,
            fc,
            consciencia: 'A',
            temperatura: 38.6,
            leucocitos: null,
            bastoes10: null,
          },
          news2: 9,
          news2Completo: true,
          qsofa: 2,
          qsofaCompleto: true,
          sirs: 3,
          sirsCompleto: false,
          nivel: 'alto',
          sugereSepse: true,
          limiarNews2: 5,
          limiarQsofa: 2,
          substitui,
          motivo: substitui === null ? null : 'Frequência digitada errada',
          usuario: 'x',
        } as Parameters<typeof g.registrarEscorePa>[0]),
      );
    const estornar = (id: number) =>
      porta.gravarSgh(c, trilha, (g) =>
        g.estornarEscorePa({ cabecalho, id, motivo: 'Frequência digitada errada', usuario: 'x' }),
      );
    const codigoDe = (p: Promise<unknown>) =>
      p.then(
        () => 'gravou',
        (e: unknown) => String((e as { problema?: { codigo?: string } }).problema?.codigo),
      );
    try {
      const primeiro = await novo(null, 210);
      expect(await porta.escoresPa(c, [cabecalho])).toMatchObject([
        {
          id: primeiro,
          cabecalho,
          reg: at,
          sinais: { fr: 24, fc: 210, temperatura: 38.6, leucocitos: null, bastoes10: null },
          news2: 9,
          qsofa: 2,
          sirsCompleto: false,
          sugereSepse: true,
          usuario: mm.login,
          estorno: null,
        },
      ]);
      expect(await codigoDe(novo(primeiro, 110))).toBe('escore-nao-estornado');
      await estornar(primeiro);
      expect(await codigoDe(estornar(primeiro))).toBe('escore-ja-estornado');
      const certo = await novo(primeiro, 110);
      expect(await codigoDe(novo(primeiro, 100))).toBe('escore-ja-relancado');
      expect(await porta.escoresPa(c, [cabecalho])).toMatchObject([
        { id: certo, substitui: primeiro, sinais: { fc: 110 }, estorno: null },
        { id: primeiro, estorno: { motivo: 'Frequência digitada errada', usuario: mm.login } },
      ]);
      expect(await porta.escoresPa({ ...c, estabelecimento: mm.outroEstabelecimento }, [cabecalho])).toEqual(
        [],
      );
    } finally {
      await nucleo.escrever({ cliente: CLIENTE_F22, correlacao: 'f22-0102-escore' }, async (w) => {
        await w.executar(
          'UPDATE escore_pronto_atendimento SET substitui_escore_id = NULL, motivo_relancamento = NULL, momento = ? WHERE atendimento_id = ? AND substitui_escore_id IS NOT NULL',
          ['classificacao', at],
        );
        await w.executar('DELETE FROM escore_pronto_atendimento WHERE atendimento_id = ?', [at]);
      });
    }
  });
});
