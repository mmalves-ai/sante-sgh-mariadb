// Contrato de efeito do paciente com acesso restrito (F8, 02-CAD linha 10) contra o MariaDB real, no cliente de teste
// f22_o1, com a massa SINTÉTICA do lote 01-02 (prefixo F22L0102; nenhuma pessoa real). Prova o que fica no banco: a marca
// em `paciente_acesso_restrito` (tipo, motivo, abrangência, exibição, quem marcou; a repetida e o pseudônimo ausente
// recusados), a liberação nominal em `liberacao_acesso_restrito` (profissional, justificativa, autorizador; o destino
// duplo recusado), a revogação (fim gravado, linha mantida), o encerramento da marca (situação e fim, linha mantida) e
// a decisão de acesso que o filtro das rotas clínicas usa: sem liberação, quebra de vidro; liberado, entra; revogado,
// volta à quebra de vidro; liberação por equipe vale só com o membro em vigor; quem atende agora (atendimento aberto do
// profissional) entra; quebra de vidro vigente, entra; marca encerrada, livre. E a rota real do prontuário
// (GET /api/pep/paciente/:p/cabecalho, pelos metadados do controller) recusa 403 sem rodar o método. C2-011: a gravação por
// id genérico sem resolvedor (POST /api/enfermagem/contencao/:id/inativar) num paciente marcado não deixa nada gravado
// (a escrita retida é desfeita), sai 403 e a tentativa fica na trilha. C2-011 fase 2: uma rota de gravação por fatia do
// registro de resolvedores (sadt-a, sadt-b, enfermagem, cirurgia, internação, pep) num recurso do paciente marcado sai 403
// ANTES do método (o resolvedor leva ao paciente), sem gravar nada. SGH_NUCLEO_SEM_BANCO=1 pula.
import type { ExecutionContext } from '@nestjs/common';
import { NucleoProprio } from '@sgh/nucleo';
import { from, lastValueFrom, of } from 'rxjs';
import { afterAll, beforeAll, describe, expect, it } from 'vitest';
import { RegistradorTrilhaPropria } from '../../autorizacao/trilha-propria.js';
import { PreInternacaoPlanoController } from '../adt/pre-internacao-plano.controller.js';
import { CirurgiaController } from '../cirurgia/cirurgia.controller.js';
import { ContencaoController } from '../enfermagem/contencao.controller.js';
import { AnotacoesAdministrativasController } from '../pep/anotacoes-administrativas.controller.js';
import { DocumentosPepController } from '../pep/documentos.controller.js';
import { OrcamentoExamesController } from '../sadt/orcamento-exames.controller.js';
import { PedidoSadtController } from '../sadt/pedido.controller.js';
import { InterceptadorAcessoRestrito } from './acesso-restrito.interceptor.js';
import { AcessoRestritoProprio, type EntradaMarcaTela } from './acesso-restrito-proprio.js';
import {
  CEP_TESTE,
  CLIENTE_F22,
  contextoGravacao,
  contextoPorta,
  cpfSintetico,
  MARCA,
  type Massa,
  prepararMassa,
  SEM_BANCO,
} from './massa.spec-util.js';
import { PortaCadastroPropria } from './porta-propria.js';
import type { RegistroTrilhaTela } from './tipos.js';

const COR = 'f8-02-10-restrito';
const CPF = cpfSintetico('990810111');

describe.skipIf(SEM_BANCO)('paciente com acesso restrito no banco próprio (f22_o1)', () => {
  let nucleo: NucleoProprio;
  let s: AcessoRestritoProprio;
  let m: Massa | null = null;
  let paciente = 0;
  let marca = 0;
  let liberacao = 0;
  let profissional = 0;
  let vinculoCriado = 0;
  let emergencia = 0;
  let hospital = '';
  let equipe = 0;
  const NUM_ATD = `${MARCA}-AR1`;

  const um = <T extends Record<string, unknown>>(sql: string, p: readonly unknown[]) =>
    nucleo.lerSomente({ cliente: CLIENTE_F22, correlacao: COR }, (l) => l.uma<T>(sql, p));
  const t = (entidade: string): RegistroTrilhaTela => ({
    estabelecimento: m!.estabelecimento,
    usuario: m!.usuario,
    acao: 'operacao',
    entidade,
    entidadeId: null,
    dadosDepois: { evento: 'teste', recurso: 'cadastro.acessoRestrito', paciente },
    correlacao: COR,
  });
  const c = () => contextoPorta(m!, COR);
  const codigo = async (p: Promise<unknown>) => {
    try {
      await p;
      return 'gravou';
    } catch (e) {
      return (e as { problema?: { codigo?: string } }).problema?.codigo ?? String(e);
    }
  };
  const entrada = (p: Partial<EntradaMarcaTela> = {}): EntradaMarcaTela => ({
    paciente,
    todosEstabelecimentos: false,
    tipo: 'confidencial',
    motivo: 'Pedido formal do paciente (sintético)',
    exibicao: 'iniciais',
    pseudonimo: null,
    exigeQuebraVidro: true,
    inicio: '2026-01-01T00:00',
    fim: null,
    ...p,
  });
  const decidir = (plataforma = false) =>
    s.decidir({ hospital, login: m!.login, paciente, plataforma }).then((d) => d.desfecho);

  async function limparMinhas(): Promise<void> {
    await nucleo.escrever({ cliente: CLIENTE_F22, correlacao: COR }, async (e) => {
      const ms = 'SELECT id FROM paciente_acesso_restrito WHERE paciente_id = ?';
      await e.executar(
        `DELETE FROM liberacao_acesso_restrito WHERE paciente_acesso_restrito_id IN (SELECT id FROM (${ms}) x)`,
        [paciente],
      );
      await e.executar('DELETE FROM paciente_acesso_restrito WHERE paciente_id = ?', [paciente]);
      await e.executar('DELETE FROM acesso_emergencial WHERE paciente_id = ? AND justificativa LIKE ?', [
        paciente,
        `${MARCA}%`,
      ]);
      if (vinculoCriado) await e.executar('DELETE FROM usuario_profissional WHERE id = ?', [vinculoCriado]);
      await e.executar('DELETE FROM atendimento WHERE numero = ? AND paciente_id = ?', [NUM_ATD, paciente]);
      const eq = 'SELECT id FROM equipe_profissional WHERE codigo = ?';
      await e.executar(
        `DELETE FROM equipe_profissional_membro WHERE equipe_profissional_id IN (SELECT id FROM (${eq}) x)`,
        [`${MARCA}-RESTR`],
      );
      await e.executar('DELETE FROM equipe_profissional WHERE codigo = ?', [`${MARCA}-RESTR`]);
    });
  }

  beforeAll(async () => {
    nucleo = new NucleoProprio();
    m = await prepararMassa(nucleo);
    s = new AcessoRestritoProprio(nucleo, CLIENTE_F22, undefined, () => '2026-06-15T10:00:00');
    const est = await um<{ codigo: unknown }>('SELECT codigo FROM estabelecimento WHERE id = ?', [
      m.estabelecimento,
    ]);
    hospital = String(est!.codigo);
    const cadastro = new PortaCadastroPropria(nucleo, CLIENTE_F22);
    const existente = await um<{ id: unknown }>(
      'SELECT p.id FROM paciente p JOIN pessoa_fisica f ON f.id = p.pessoa_fisica_id WHERE f.cpf = ? AND p.excluido_em IS NULL',
      [CPF],
    );
    paciente = existente
      ? Number(existente.id)
      : (
          await cadastro.cadastrar(
            contextoPorta(m),
            {
              nome: `PACIENTE RESTRITO ${MARCA}`,
              nascimento: '1970-03-10',
              sexo: 'M',
              cpf: CPF,
              nomeMae: `MAE ${MARCA}`,
              naturalidade: 'BELO HORIZONTE',
              ufNaturalidade: 'MG',
              cep: CEP_TESTE,
              numero: 110,
              celular: '31999991011',
              contatoNome: `CONTATO ${MARCA}`,
              contatoTelefone: '3133331011',
            },
            contextoGravacao(m),
          )
        ).resultado.idPaciente;
    await limparMinhas();
    // A conta da massa representa um profissional (o que já tiver, ou o da massa, criado aqui e apagado no fim).
    const vig = await um<{ profissional_id: unknown }>(
      'SELECT profissional_id FROM usuario_profissional WHERE usuario_vigente_id = ?',
      [m.usuario],
    );
    if (vig) profissional = Number(vig.profissional_id);
    else {
      profissional = m.profissional;
      vinculoCriado = await nucleo.escrever({ cliente: CLIENTE_F22, correlacao: COR }, (e) =>
        e.inserir(
          'INSERT INTO usuario_profissional (usuario_id, profissional_id, vigencia_inicio, criado_em) VALUES (?, ?, ?, NOW(3))',
          [m!.usuario, m!.profissional, '2026-01-01'],
        ),
      );
    }
  }, 120_000);

  afterAll(async () => {
    if (m && paciente) await limparMinhas();
    await nucleo?.encerrar?.();
  });

  it('sem marca, o acesso é livre', async () => {
    expect(await decidir()).toBe('livre');
  });

  it('marca o paciente: grava a marca com quem marcou; repetida e pseudônimo ausente recusados', async () => {
    marca = await s.marcar(c(), entrada(), t('paciente_acesso_restrito'));
    expect(
      await um(
        `SELECT tipo_marca, estabelecimento_id, exibicao_nome, situacao, exige_quebra_vidro AS q, solicitante_usuario_id AS u,
                origem, versao FROM paciente_acesso_restrito WHERE id = ?`,
        [marca],
      ),
    ).toMatchObject({
      tipo_marca: 'confidencial',
      estabelecimento_id: m!.estabelecimento,
      exibicao_nome: 'iniciais',
      situacao: 'ativa',
      q: 1,
      u: m!.usuario,
      origem: 'sistema',
      versao: 1,
    });
    expect(await codigo(s.marcar(c(), entrada(), t('paciente_acesso_restrito')))).toBe('marca-repetida');
    expect(
      await codigo(
        s.marcar(c(), entrada({ tipo: 'vip', exibicao: 'pseudonimo' }), t('paciente_acesso_restrito')),
      ),
    ).toBe('pseudonimo-ausente');
    const v = await s.visao(c(), paciente);
    expect(v.marcas).toHaveLength(1);
    expect(v.marcas[0]).toMatchObject({ id: marca, viva: true, liberacoes: [] });
    expect((await s.pacientes(c())).some((x) => x.paciente === paciente)).toBe(true);
  });

  it('marca viva sem liberação: o profissional da conta cai na quebra de vidro; a plataforma entra', async () => {
    expect(await decidir()).toBe('quebra-de-vidro');
    expect(await decidir(true)).toBe('liberado');
  });

  it('libera o profissional nominalmente (com autorizador) e recusa o destino duplo', async () => {
    expect(
      await codigo(
        s.liberar(
          c(),
          {
            marca,
            profissionalId: profissional,
            equipeId: 1,
            justificativa: 'Assistente do caso',
            inicio: '2026-01-01',
            fim: null,
          },
          t('liberacao_acesso_restrito'),
        ),
      ),
    ).toBe('destino-unico');
    liberacao = await s.liberar(
      c(),
      {
        marca,
        profissionalId: profissional,
        equipeId: null,
        justificativa: 'Médico assistente do caso (sintético)',
        inicio: '2026-01-01',
        fim: null,
      },
      t('liberacao_acesso_restrito'),
    );
    expect(
      await um(
        `SELECT paciente_acesso_restrito_id AS m, profissional_id AS p, equipe_profissional_id AS e, autorizador_usuario_id AS a,
                vigencia_fim AS fim FROM liberacao_acesso_restrito WHERE id = ?`,
        [liberacao],
      ),
    ).toMatchObject({ m: marca, p: profissional, e: null, a: m!.usuario, fim: null });
    expect(await decidir()).toBe('liberado');
  });

  it('revoga a liberação: o fim fica gravado, a linha fica, e o acesso volta à quebra de vidro', async () => {
    const v = (await s.visao(c(), paciente)).marcas[0]!.liberacoes[0]!;
    await s.revogar(c(), { id: liberacao, versao: v.versao }, t('liberacao_acesso_restrito'));
    const l = await um<{ fim: unknown; versao: unknown }>(
      'SELECT vigencia_fim AS fim, versao FROM liberacao_acesso_restrito WHERE id = ?',
      [liberacao],
    );
    expect(l!.fim).not.toBeNull();
    expect(Number(l!.versao)).toBe(v.versao + 1);
    expect(
      await codigo(s.revogar(c(), { id: liberacao, versao: v.versao + 1 }, t('liberacao_acesso_restrito'))),
    ).toBe('ja-revogada');
    // A decisão usa a hora real do banco para a quebra de vidro e a hora fixa do teste para as vigências.
    expect(await decidir()).toBe('quebra-de-vidro');
  });

  it('rota real do prontuário (cabeçalho por :p): paciente marcado, 403 paciente-restrito e o método não roda', async () => {
    const req = {
      method: 'GET',
      originalUrl: `/api/pep/paciente/${paciente}/cabecalho`,
      url: `/api/pep/paciente/${paciente}/cabecalho`,
      params: { p: String(paciente) },
      query: {},
      headers: {},
      sgh: {
        sessao: {
          estabelecimentoAtivo: hospital,
          rede: '',
          usuario: { id: String(m!.usuario), login: m!.login, ator: 'cliente' },
        },
      },
    };
    const ctx = {
      getType: () => 'http',
      getClass: () => DocumentosPepController,
      getHandler: () => DocumentosPepController.prototype.cabecalho,
      switchToHttp: () => ({ getRequest: () => req }),
    } as unknown as ExecutionContext;
    let rodou = false;
    const r = await lastValueFrom(
      new InterceptadorAcessoRestrito(s).intercept(ctx, {
        handle: () => {
          rodou = true;
          return of('cabeçalho');
        },
      }),
    ).then(
      () => 'passou',
      (e: { getStatus?: () => number; extensoes?: { codigo?: string } }) => e.getStatus?.() ?? String(e),
    );
    expect(r).toBe(403);
    expect(rodou).toBe(false);
  });

  it('C2-011: gravação por id genérico (contenção :id) num paciente marcado: nada gravado, 403 e a trilha da tentativa', async () => {
    const motivoAntes = await um<{ motivo: string }>(
      'SELECT motivo FROM paciente_acesso_restrito WHERE id = ?',
      [marca],
    );
    const contarTrilha = async () =>
      Number(
        (
          await um<{ n: number }>(
            "SELECT COUNT(*) AS n FROM trilha_auditoria WHERE entidade = 'paciente_acesso_restrito' AND dados_depois LIKE ?",
            ['%paciente-restrito:quebra-de-vidro%'],
          )
        )?.n ?? 0,
      );
    const trilhaAntes = await contarTrilha();
    const req: Record<string, unknown> = {
      method: 'POST',
      originalUrl: '/api/enfermagem/contencao/77/inativar',
      url: '/api/enfermagem/contencao/77/inativar',
      params: { id: '77' },
      query: {},
      body: { motivo: 'Lançamento errado (sintético)' },
      headers: {},
      sgh: {
        sessao: {
          estabelecimentoAtivo: hospital,
          rede: '',
          usuario: { id: String(m!.usuario), login: m!.login, ator: 'cliente' },
        },
      },
    };
    const ctx = {
      getType: () => 'http',
      getClass: () => ContencaoController,
      getHandler: () => ContencaoController.prototype.inativar,
      switchToHttp: () => ({ getRequest: () => req }),
    } as unknown as ExecutionContext;
    // O método grava (pelo núcleo real) e só então declara o paciente do recurso, como as rotas por id genérico fazem.
    const r = await lastValueFrom(
      new InterceptadorAcessoRestrito(s, new RegistradorTrilhaPropria(nucleo, CLIENTE_F22)).intercept(ctx, {
        handle: () =>
          from(
            nucleo
              .escrever({ cliente: CLIENTE_F22, correlacao: COR }, (e) =>
                e.executar('UPDATE paciente_acesso_restrito SET motivo = ? WHERE id = ?', [
                  'Gravado pela rota genérica (não pode ficar)',
                  marca,
                ]),
              )
              .then(() => {
                req['sghAlvo'] = { paciente, tabelaAlvo: 'contencao_paciente' };
                return { ok: true };
              }),
          ),
      }),
    ).then(
      () => 'passou',
      (e: { getStatus?: () => number }) => e.getStatus?.() ?? String(e),
    );
    expect(r).toBe(403);
    expect(
      await um<{ motivo: string }>('SELECT motivo FROM paciente_acesso_restrito WHERE id = ?', [marca]),
    ).toEqual(motivoAntes);
    expect(await contarTrilha()).toBe(trilhaAntes + 1);
  });

  it('C2-011 fase 2: uma gravação por fatia do registro (recurso do paciente marcado): 403 antes do método, nada gravado', async () => {
    const W = { cliente: CLIENTE_F22, correlacao: COR };
    const id1 = async (sql: string, p: readonly unknown[] = []) =>
      Number((await um<{ id: unknown }>(sql, p))!.id);
    const ins = (sql: string, p: readonly unknown[]) => nucleo.escrever(W, (e) => e.inserir(sql, p));
    // Outro profissional no atendimento: o da conta não "atende agora" (a decisão fica na quebra de vidro).
    const outro = await id1('SELECT id FROM profissional WHERE id <> ? ORDER BY id LIMIT 1', [profissional]);
    const criados: Array<[string, number]> = [];
    const criar = async (tabela: string, sql: string, p: readonly unknown[]) => {
      const id = await ins(sql, p);
      criados.unshift([tabela, id]);
      return id;
    };
    const motivoAntes = await um<{ motivo: string }>(
      'SELECT motivo FROM paciente_acesso_restrito WHERE id = ?',
      [marca],
    );
    // O caráter da cirurgia é cadastro do hospital, sem semente: o banco sintético pode não ter nenhum.
    const caraterCirurgia = async () =>
      Number(
        (await um<{ id: unknown }>('SELECT id FROM carater_cirurgia ORDER BY id LIMIT 1', []))?.id ??
          (await criar(
            'carater_cirurgia',
            "INSERT INTO carater_cirurgia (codigo, descricao, criado_em) VALUES (?, 'CARATER SINTETICO', NOW(3))",
            [`${MARCA}-CC`],
          )),
      );
    try {
      const est = m!.estabelecimento;
      const atd = await criar(
        'atendimento',
        `INSERT INTO atendimento (estabelecimento_id, numero, paciente_id, categoria_atendimento_id, carater_atendimento_tiss_id,
           fonte_pagadora_id, profissional_id, entrada_em, situacao, criado_em) VALUES (?, ?, ?, ?, ?, ?, ?, NOW(3), 'aberto', NOW(3))`,
        [
          est,
          `${MARCA}-AR2`,
          paciente,
          await id1('SELECT id FROM categoria_atendimento ORDER BY id LIMIT 1'),
          await id1('SELECT id FROM carater_atendimento_tiss ORDER BY id LIMIT 1'),
          m!.fonte,
          outro,
        ],
      );
      const orc = await criar(
        'orcamento_particular',
        `INSERT INTO orcamento_particular (estabelecimento_id, numero, paciente_id, data_orcamento, validade_ate, criado_em)
           VALUES (?, ?, ?, '2026-06-01', '2026-07-01', NOW(3))`,
        [est, `${MARCA}-OR2`, paciente],
      );
      const cont = await criar(
        'contencao_paciente',
        `INSERT INTO contencao_paciente (estabelecimento_id, atendimento_id, paciente_id, prescritor_profissional_id, motivo, tipo,
           prazo_horas, intervalo_checagem_minutos, membro_superior_direito, inicio_em, vence_em, criado_em)
           VALUES (?, ?, ?, ?, 'agitacao', 'leito', 4, 30, 1, NOW(3), NOW(3) + INTERVAL 4 HOUR, NOW(3))`,
        [est, atd, paciente, outro],
      );
      const agc = await criar(
        'agendamento_cirurgico',
        `INSERT INTO agendamento_cirurgico (estabelecimento_id, numero, paciente_id, cirurgiao_profissional_id, carater_cirurgia_id,
           fonte_pagadora_id, solicitado_em, criado_em) VALUES (?, ?, ?, ?, ?, ?, NOW(3), NOW(3))`,
        [est, `${MARCA}-AC2`, paciente, outro, await caraterCirurgia(), m!.fonte],
      );
      const agi = await criar(
        'agendamento_internacao',
        `INSERT INTO agendamento_internacao (estabelecimento_id, numero, paciente_id, solicitado_em, previsto_para, carater_admissao_id,
           medico_profissional_id, fonte_pagadora_id, criado_em) VALUES (?, ?, ?, NOW(3), NOW(3) + INTERVAL 1 DAY, ?, ?, ?, NOW(3))`,
        [
          est,
          `${MARCA}-AI2`,
          paciente,
          await id1('SELECT id FROM carater_admissao ORDER BY id LIMIT 1'),
          outro,
          m!.fonte,
        ],
      );
      const ano = await criar(
        'anotacao_administrativa_caso',
        `INSERT INTO anotacao_administrativa_caso (estabelecimento_id, atendimento_id, paciente_id, categoria_anotacao_administrativa_id,
           registrado_em, registrado_por_usuario_id, texto, criado_em) VALUES (?, ?, ?, ?, NOW(3), ?, ?, NOW(3))`,
        [
          est,
          atd,
          paciente,
          // Categoria da anotação é cadastro do hospital, sem semente: o banco sintético pode não ter nenhuma.
          Number(
            (
              await um<{ id: unknown }>(
                'SELECT id FROM categoria_anotacao_administrativa ORDER BY id LIMIT 1',
                [],
              )
            )?.id ??
              (await criar(
                'categoria_anotacao_administrativa',
                "INSERT INTO categoria_anotacao_administrativa (codigo, descricao, criado_em) VALUES (?, 'CATEGORIA SINTETICA', NOW(3))",
                [`${MARCA}-CA`],
              )),
          ),
          m!.usuario,
          `Anotação sintética ${MARCA}`,
        ],
      );
      // fatia → [controller, método, url, params]: o modelo da rota sai dos metadados, como na requisição real.
      const casos: Array<[string, object, string, string, Record<string, string>]> = [
        [
          'sadt-a',
          PedidoSadtController,
          'lancarNaConta',
          `/api/sadt/pedidos/atendimentos/${atd}/conta`,
          { id: `${atd}` },
        ],
        [
          'sadt-b',
          OrcamentoExamesController,
          'avaliar',
          `/api/sadt/orcamentos-exames/${orc}/avaliar`,
          { id: `${orc}` },
        ],
        [
          'enfermagem',
          ContencaoController,
          'inativar',
          `/api/enfermagem/contencao/${cont}/inativar`,
          { id: `${cont}` },
        ],
        [
          'cirurgia',
          CirurgiaController,
          'andamento',
          `/api/cirurgia/estados/${agc}/andamento`,
          { id: `${agc}` },
        ],
        [
          'internacao',
          PreInternacaoPlanoController,
          'priorizar',
          `/api/internacao/pre-internacao/${agi}/prioridade`,
          { id: `${agi}` },
        ],
        [
          'pep',
          AnotacoesAdministrativasController,
          'marcarLida',
          `/api/pep/anotacoes-administrativas/${ano}/lida`,
          { anotacao: `${ano}` },
        ],
      ];
      const interceptador = new InterceptadorAcessoRestrito(
        s,
        new RegistradorTrilhaPropria(nucleo, CLIENTE_F22),
      );
      const resultado: Record<string, unknown> = {};
      for (const [fatia, classe, metodo, url, params] of casos) {
        let rodou = false;
        const req: Record<string, unknown> = {
          method: 'POST',
          originalUrl: url,
          url,
          params,
          query: {},
          body: {},
          headers: {},
          sgh: {
            sessao: {
              estabelecimentoAtivo: hospital,
              rede: '',
              usuario: { id: String(m!.usuario), login: m!.login, ator: 'cliente' },
            },
          },
        };
        const ctx = {
          getType: () => 'http',
          getClass: () => classe,
          getHandler: () => (classe as { prototype: Record<string, unknown> }).prototype[metodo],
          switchToHttp: () => ({ getRequest: () => req }),
        } as unknown as ExecutionContext;
        resultado[fatia] = await lastValueFrom(
          interceptador.intercept(ctx, {
            handle: () => {
              rodou = true;
              return from(
                nucleo.escrever(W, (e) =>
                  e.executar('UPDATE paciente_acesso_restrito SET motivo = ? WHERE id = ?', [
                    `Gravado pela rota ${fatia} (não pode ficar)`,
                    marca,
                  ]),
                ),
              );
            },
          }),
        ).then(
          () => (rodou ? 'passou' : 'passou sem o método'),
          (e: { getStatus?: () => number }) => (rodou ? 'método rodou' : (e.getStatus?.() ?? String(e))),
        );
      }
      expect(resultado).toEqual({
        'sadt-a': 403,
        'sadt-b': 403,
        enfermagem: 403,
        cirurgia: 403,
        internacao: 403,
        pep: 403,
      });
      expect(
        await um<{ motivo: string }>('SELECT motivo FROM paciente_acesso_restrito WHERE id = ?', [marca]),
      ).toEqual(motivoAntes);
    } finally {
      for (const [tabela, id] of criados)
        await nucleo.escrever(W, (e) => e.executar(`DELETE FROM ${tabela} WHERE id = ?`, [id]));
    }
  });

  it('porta comum do nome: a lista clínica mostra o paciente marcado pelas iniciais; o liberado da rota, por inteiro', async () => {
    const exib = await s.exibicoesRestritas(hospital, [paciente, 999_999_999]);
    expect([...exib.entries()]).toEqual([[paciente, { exibicao: 'iniciais', pseudonimo: null }]]);
    expect((await s.exibicoesRestritas(hospital, [999_999_999])).size).toBe(0);
    const pf = await um<{ nome: string }>(
      'SELECT pf.nome FROM paciente p JOIN pessoa_fisica pf ON pf.id = p.pessoa_fisica_id WHERE p.id = ?',
      [paciente],
    );
    const nome = pf!.nome;
    const iniciais = nome
      .split(/\s+/)
      .filter((x) => x.length > 2)
      .map((x) => `${x[0]!.toUpperCase()}.`)
      .join(' ');
    const lista = {
      leitos: [{ leito: 'F8-101', pacienteId: paciente, pacienteNome: nome }, { leito: 'F8-102' }],
    };
    const req = (params: Record<string, string>) => ({
      method: 'GET',
      originalUrl: '/api/enfermagem/central-comando',
      url: '/api/enfermagem/central-comando',
      params,
      query: {},
      headers: {},
      sgh: {
        sessao: {
          estabelecimentoAtivo: hospital,
          rede: '',
          usuario: { id: String(m!.usuario), login: m!.login, ator: 'plataforma' },
        },
      },
    });
    const rodar = (r: ReturnType<typeof req>) =>
      lastValueFrom(
        new InterceptadorAcessoRestrito(s).intercept(
          {
            getType: () => 'http',
            getClass: () => Object,
            getHandler: () => () => undefined,
            switchToHttp: () => ({ getRequest: () => r }),
          } as unknown as ExecutionContext,
          { handle: () => of(lista) },
        ),
      ) as Promise<typeof lista>;
    const painel = await rodar(req({}));
    expect(painel.leitos[0]!.pacienteNome).toBe(iniciais);
    expect(painel.leitos[0]!.pacienteNome).not.toBe(nome);
    expect(lista.leitos[0]!.pacienteNome).toBe(nome);
    // A plataforma abre o prontuário (rota por :p): o paciente liberado pela decisão aparece por inteiro.
    const aberto = await rodar(req({ p: String(paciente) }));
    expect(aberto.leitos[0]!.pacienteNome).toBe(nome);
  });

  it('liberação por equipe: vale com o membro em vigor; com o membro fora de vigência, volta à quebra de vidro', async () => {
    equipe = await nucleo.escrever({ cliente: CLIENTE_F22, correlacao: COR }, (e) =>
      e.inserir(
        `INSERT INTO equipe_profissional (estabelecimento_id, codigo, nome, tipo, vigencia_inicio, criado_em)
           VALUES (?, ?, ?, 'assistencial', '2026-01-01', NOW(3))`,
        [m!.estabelecimento, `${MARCA}-RESTR`, `Equipe assistente ${MARCA}`],
      ),
    );
    const membro = await nucleo.escrever({ cliente: CLIENTE_F22, correlacao: COR }, (e) =>
      e.inserir(
        `INSERT INTO equipe_profissional_membro (equipe_profissional_id, profissional_id, vigencia_inicio, criado_em)
           VALUES (?, ?, '2026-01-01', NOW(3))`,
        [equipe, profissional],
      ),
    );
    expect(await decidir()).toBe('quebra-de-vidro');
    const lib = await s.liberar(
      c(),
      {
        marca,
        profissionalId: null,
        equipeId: equipe,
        justificativa: 'Equipe do caso (sintético)',
        inicio: '2026-01-01',
        fim: null,
      },
      t('liberacao_acesso_restrito'),
    );
    expect(
      await um(
        'SELECT profissional_id AS p, equipe_profissional_id AS e FROM liberacao_acesso_restrito WHERE id = ?',
        [lib],
      ),
    ).toMatchObject({ p: null, e: equipe });
    expect(await decidir()).toBe('liberado');
    await nucleo.escrever({ cliente: CLIENTE_F22, correlacao: COR }, (e) =>
      e.executar("UPDATE equipe_profissional_membro SET vigencia_fim = '2026-03-01' WHERE id = ?", [membro]),
    );
    expect(await decidir()).toBe('quebra-de-vidro');
    const v = (await s.visao(c(), paciente)).marcas[0]!.liberacoes.find((x) => x.id === lib)!;
    await s.revogar(c(), { id: lib, versao: v.versao }, t('liberacao_acesso_restrito'));
  });

  it('quem atende agora (atendimento aberto do profissional) entra; sem o atendimento, quebra de vidro', async () => {
    const cat = await um<{ id: unknown }>('SELECT id FROM categoria_atendimento ORDER BY id LIMIT 1', []);
    const car = await um<{ id: unknown }>('SELECT id FROM carater_atendimento_tiss ORDER BY id LIMIT 1', []);
    const atd = await nucleo.escrever({ cliente: CLIENTE_F22, correlacao: COR }, (e) =>
      e.inserir(
        `INSERT INTO atendimento (estabelecimento_id, numero, paciente_id, categoria_atendimento_id, carater_atendimento_tiss_id,
           fonte_pagadora_id, profissional_id, entrada_em, situacao, criado_em)
           VALUES (?, ?, ?, ?, ?, ?, ?, NOW(3), 'aberto', NOW(3))`,
        [m!.estabelecimento, NUM_ATD, paciente, Number(cat!.id), Number(car!.id), m!.fonte, profissional],
      ),
    );
    expect(await decidir()).toBe('atende');
    expect(await s.pacienteDoRecurso('atendimento', atd)).toBe(paciente);
    await nucleo.escrever({ cliente: CLIENTE_F22, correlacao: COR }, (e) =>
      e.executar('DELETE FROM atendimento WHERE id = ?', [atd]),
    );
    expect(await decidir()).toBe('quebra-de-vidro');
  });

  it('quebra de vidro vigente do usuário abre o paciente marcado', async () => {
    const mot = await um<{ id: unknown }>(
      'SELECT id FROM motivo_acesso_emergencial WHERE ativo ORDER BY id LIMIT 1',
      [],
    );
    if (!mot) return;
    emergencia = await nucleo.escrever({ cliente: CLIENTE_F22, correlacao: COR }, (e) =>
      e.inserir(
        `INSERT INTO acesso_emergencial (estabelecimento_id, usuario_id, paciente_id, motivo_acesso_emergencial_id, justificativa,
           inicio_em, fim_em, situacao, criado_em) VALUES (?, ?, ?, ?, ?, NOW(3), NOW(3) + INTERVAL 30 MINUTE, 'ativo', NOW(3))`,
        [m!.estabelecimento, m!.usuario, paciente, Number(mot.id), `${MARCA} emergência sintética`],
      ),
    );
    expect(emergencia).toBeGreaterThan(0);
    expect(await decidir()).toBe('emergencia');
    await nucleo.escrever({ cliente: CLIENTE_F22, correlacao: COR }, (e) =>
      e.executar("UPDATE acesso_emergencial SET situacao = 'encerrado', encerrado_em = NOW(3) WHERE id = ?", [
        emergencia,
      ]),
    );
  });

  it('encerra a marca com motivo: situação e fim gravados, linha mantida, acesso livre', async () => {
    const v = (await s.visao(c(), paciente)).marcas[0]!;
    expect(await codigo(s.encerrar(c(), { id: marca, versao: v.versao, motivo: 'curto' }, t('x')))).toBe(
      'motivo-curto',
    );
    await s.encerrar(
      c(),
      { id: marca, versao: v.versao, motivo: 'Pedido do paciente revogado' },
      t('paciente_acesso_restrito'),
    );
    expect(
      await um(
        'SELECT situacao, vigencia_fim IS NOT NULL AS fim, versao, excluido_em FROM paciente_acesso_restrito WHERE id = ?',
        [marca],
      ),
    ).toMatchObject({ situacao: 'encerrada', fim: 1, versao: v.versao + 1, excluido_em: null });
    expect(await decidir()).toBe('livre');
    expect(
      await codigo(
        s.liberar(
          c(),
          {
            marca,
            profissionalId: profissional,
            equipeId: null,
            justificativa: 'Depois do encerramento',
            inicio: '2026-07-01',
            fim: null,
          },
          t('liberacao_acesso_restrito'),
        ),
      ),
    ).toBe('marca-encerrada');
  });
});
