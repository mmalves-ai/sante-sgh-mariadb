// E2E @C2-081 (06-FAT linha 27): dados oncológicos do pedido de quimioterapia e de radioterapia (anexo clínico da guia
// eletrônica, DadosOncologicosCampos na AutorizacaoPreviaTela). O faturista abre o paciente, escolhe Quimioterapia
// ligada à guia principal de SP/SADT e preenche peso, altura (a superfície corporal aparece na hora), diagnóstico,
// estadiamento, TNM, ECOG, linha, plano, ciclos e as drogas; cada regra do domínio (conferirDadosOncologicos) recusa
// na hora e o botão só habilita quando tudo confere. Depois, a Radioterapia troca os campos (sem peso nem drogas;
// imagem, campos, doses, dias e início) e recusa a dose total menor que a dose por campo. As rotas
// /api/tiss/autorizacoes exigem o banco próprio e o E2E roda com a fonte sintética (sem núcleo): as respostas da API
// são simuladas pelo Playwright com massa SINTÉTICA. O efeito no banco (solicitacao_autorizacao_oncologia e
// solicitacao_autorizacao_droga) está em apps/api/src/modulos/tiss/autorizacao-previa-propria.int.spec.ts.
import { expect, type Locator, type Page, type Route, test } from '@playwright/test';
import { semViolacaoAxe } from './ajuda.js';
import { escolher, esperarSemSelectNativo } from './combos.js';

const SENHA = 'Sintetico#2026';
const PACIENTE = 7482;

async function entrar(page: Page, login: string): Promise<void> {
  await page.context().clearCookies();
  await page.goto('/entrar');
  await page.getByTestId('campo-login').fill(login);
  await page.getByTestId('campo-senha').fill(SENHA);
  await page.getByTestId('botao-entrar').click();
  await expect(page).toHaveURL(/\/inicio/);
}

const json = (rota: Route, corpo: unknown, status = 200) =>
  rota.fulfill({ status, contentType: 'application/json', body: JSON.stringify(corpo) });

/** Campo de texto da biblioteca: o data-testid fica no invólucro; o controle é input ou textarea. */
const campo = (raiz: Page | Locator, id: string) => raiz.getByTestId(id).locator('input, textarea').first();

function pedidoBase(id: number, tipo: string, oncologia: unknown) {
  return {
    id,
    numero: `SA0000${id}`,
    tipo,
    situacao: tipo === 'sp_sadt' ? 'enviada' : 'rascunho',
    canal: 'webservice',
    fontePagadora: 'Operadora sintética',
    carteira: '0000555566668888',
    conta: null,
    solicitadaEm: '2026-11-25T10:00:00.000Z',
    enviadaEm: tipo === 'sp_sadt' ? '2026-11-25T10:05:00.000Z' : null,
    observacao: null,
    xmlGuardado: tipo === 'sp_sadt',
    transmissaoModo: null,
    protocoloTransmissao: null,
    falhaTransmissao: null,
    versao: 1,
    itensDaContaCobertos: 0,
    diagnosticos: [],
    oncologia,
    itens: [
      {
        sequencia: 1,
        codigoTabela: '22',
        codigoProcedimento: '31003079',
        descricao: 'Procedimento sintético',
        quantidade: 1,
        quantidadeAutorizada: null,
        opme: false,
      },
    ],
    respostas: [],
    consultas: [],
  };
}

test.describe('Dados oncológicos da autorização prévia @C2-081 @fase7', () => {
  test.setTimeout(180_000);
  test('quimioterapia e radioterapia conferidas na hora pelo domínio, enviadas com o anexo e resumidas na lista; axe', async ({
    page,
  }) => {
    const criados: Record<string, unknown>[] = [];
    const pedidos: unknown[] = [pedidoBase(90, 'sp_sadt', null)];
    await page.route('**/api/tiss/autorizacoes**', (rota) => {
      const req = rota.request();
      const caminho = new URL(req.url()).pathname.replace(/^\/api\/tiss\/autorizacoes\/?/, '');
      if (req.method() === 'GET') {
        if (caminho === `pacientes/${PACIENTE}`)
          return json(rota, {
            coberturas: [
              {
                id: 34,
                fontePagadora: 'Operadora sintética',
                carteira: '0000555566668888',
                validade: '2027-12-31',
              },
            ],
            pedidos,
          });
        return rota.fallback();
      }
      if (req.method() === 'POST' && caminho === '') {
        const corpo = (req.postDataJSON() ?? {}) as Record<string, unknown>;
        criados.push(corpo);
        const id = 91 + criados.length;
        const onc = corpo.oncologia as Record<string, unknown>;
        const drogas = (onc.drogas as { codigo: string }[]).map((g) => ({ codigo: g.codigo }));
        const peso = onc.pesoKg as number | null;
        const altura = onc.alturaCm as number | null;
        pedidos.push(
          pedidoBase(id, corpo.tipo as string, {
            estadio: onc.estadio,
            ecog: onc.ecog,
            superficieCorporal: peso && altura ? Math.sqrt((peso * altura) / 3600) : null,
            idade: null,
            sexo: null,
            drogas,
            numeroCampos: onc.numeroCampos,
            doseTotal: onc.doseTotal,
          }),
        );
        return json(rota, { id, numero: `SA0000${id}`, liberacao: null }, 201);
      }
      return json(rota, { codigo: 'nao-simulado' }, 500);
    });

    await entrar(page, 'SINT.FIN.GESTOR');
    const menu = page.getByRole('navigation', { name: 'Menu principal' });
    await menu.locator('#menu-buscar').fill('Autorização prévia à operadora');
    await menu.getByRole('link', { name: 'Autorização prévia à operadora' }).click();
    await expect(page).toHaveURL(/\/faturamento\/autorizacoes/);
    const tela = page.getByTestId('autorizacao-previa');
    await expect(tela).toBeVisible();
    await campo(page, 'aut-paciente').fill(String(PACIENTE));
    await page.getByTestId('aut-abrir').click();
    await expect(page).toHaveURL(new RegExp(`paciente=${PACIENTE}`));
    await esperarSemSelectNativo(tela);

    const falta = page.getByTestId('aut-falta');
    const criar = page.getByTestId('aut-criar');
    const preencherItem = async () => {
      const item = page.getByTestId('aut-item-0');
      await campo(item, 'aut-item-codigo').fill('31003079');
      await campo(item, 'aut-item-descricao').fill('Procedimento sintético');
      await campo(item, 'aut-item-quantidade').fill('1');
    };

    // ---- Quimioterapia: os campos aparecem; sem a guia principal e sem os dados, a regra recusa na hora.
    await escolher(page.getByTestId('aut-tipo'), { rotulo: 'Quimioterapia' });
    const onc = page.getByTestId('aut-oncologia');
    await expect(onc).toBeVisible();
    await expect(onc.getByTestId('onc-imagem')).toHaveCount(0);
    await expect(falta).toContainText('pedem a guia principal ou o atendimento');
    await expect(falta).toContainText('Informe o peso em kg.');
    await expect(falta).toContainText('O ECOG vai de 0 a 4.');
    await expect(falta).toContainText('Informe o estadiamento TNM');
    // A tela já abre com a linha da droga 1 em branco: o domínio confere cada campo dela (a mensagem 'ao menos uma
    // droga' só vale para a lista vazia, que a tela não manda).
    await expect(falta).toContainText('Droga 1: a data provável é AAAA-MM-DD.');
    await expect(falta).toContainText('Droga 1: falta a descrição.');
    await expect(criar).toBeDisabled();

    await escolher(page.getByTestId('aut-principal'), { rotulo: 'SA000090 · SP/SADT' });
    await campo(page, 'aut-solicitante').fill('15');
    await preencherItem();

    // Peso e altura: a superfície corporal (Mosteller) aparece na hora.
    await campo(onc, 'onc-peso').fill('70');
    await campo(onc, 'onc-altura').fill('170');
    await expect(onc.getByTestId('onc-superficie')).toContainText('1.82');
    await campo(onc, 'onc-data-diagnostico').fill('2026-10-01');
    await escolher(onc.getByTestId('onc-estadio'), 'II');
    await escolher(onc.getByTestId('onc-finalidade'), 'curativa');
    await escolher(onc.getByTestId('onc-ecog'), '1');
    await campo(onc, 'onc-histopatologico').fill('Achado histopatológico sintético');
    await escolher(onc.getByTestId('onc-tumor'), 'T2');
    await escolher(onc.getByTestId('onc-nodulo'), 'N1');
    await escolher(onc.getByTestId('onc-metastase'), 'M0');
    await escolher(onc.getByTestId('onc-linha'), '1');
    await campo(onc, 'onc-plano').fill('Plano terapêutico sintético');
    await campo(onc, 'onc-ciclos').fill('6');
    // Ciclo atual acima do número de ciclos: recusado na hora.
    await campo(onc, 'onc-ciclo-atual').fill('7');
    await expect(falta).toContainText('O ciclo atual vai de 1 ao número de ciclos.');
    await campo(onc, 'onc-ciclo-atual').fill('1');
    await campo(onc, 'onc-dias-ciclo').fill('1');
    await campo(onc, 'onc-intervalo').fill('21');

    // Drogas: cada uma conferida pela regra do domínio, com o número da droga na mensagem.
    const droga1 = onc.getByTestId('onc-droga-0');
    await campo(droga1, 'onc-droga-data').fill('2026-12-10');
    await campo(droga1, 'onc-droga-codigo').fill('90000001');
    await campo(droga1, 'onc-droga-descricao').fill('Droga sintética A');
    await campo(droga1, 'onc-droga-dose').fill('120');
    await campo(droga1, 'onc-droga-via').fill('01');
    await expect(falta).toContainText('Droga 1: a unidade de medida tem três dígitos.');
    await campo(droga1, 'onc-droga-unidade').fill('036');
    await expect(falta).toHaveCount(0);

    await onc.getByTestId('onc-mais-droga').click();
    await expect(falta).toContainText('Droga 2: falta a descrição.');
    await expect(criar).toBeDisabled();
    const droga2 = onc.getByTestId('onc-droga-1');
    await campo(droga2, 'onc-droga-data').fill('2026-12-10');
    await campo(droga2, 'onc-droga-codigo').fill('90000002');
    await campo(droga2, 'onc-droga-descricao').fill('Droga sintética B');
    await campo(droga2, 'onc-droga-dose').fill('2,5');
    await campo(droga2, 'onc-droga-unidade').fill('036');
    await campo(droga2, 'onc-droga-via').fill('01');
    await expect(falta).toHaveCount(0);
    await semViolacaoAxe(page, '/faturamento/autorizacoes (quimioterapia)');

    await criar.click();
    await expect(page.getByTestId('aut-aviso')).toHaveText('Pedido SA000092 criado.');
    expect(criados[0]).toMatchObject({
      tipo: 'quimioterapia',
      cobertura: 34,
      canal: 'webservice',
      principal: 90,
      solicitanteProfissional: 15,
      oncologia: {
        pesoKg: 70,
        alturaCm: 170,
        dataDiagnostico: '2026-10-01',
        estadio: 'II',
        finalidade: 'curativa',
        ecog: 1,
        diagnosticoHistopatologico: 'Achado histopatológico sintético',
        tumor: 'T2',
        nodulo: 'N1',
        metastase: 'M0',
        linhaTratamento: 1,
        planoTerapeutico: 'Plano terapêutico sintético',
        numeroCiclos: 6,
        cicloAtual: 1,
        diasCicloAtual: 1,
        intervaloCiclos: 21,
        drogas: [
          {
            dataProvavel: '2026-12-10',
            codigoTabela: '20',
            codigo: '90000001',
            descricao: 'Droga sintética A',
            dose: 120,
            unidadeMedida: '036',
            viaAdministracao: '01',
            frequencia: 1,
          },
          { codigo: '90000002', dose: 2.5 },
        ],
        diagnosticoImagem: null,
        numeroCampos: null,
      },
    });
    await expect(page.getByTestId('aut-oncologia-92')).toHaveText(
      'Estádio II · ECOG 1 · SC 1.82 m² · 2 droga(s)',
    );

    // ---- Radioterapia: os campos trocam (sem peso, TNM nem drogas) e a dose total não pode ficar abaixo da por campo.
    await escolher(page.getByTestId('aut-tipo'), { rotulo: 'Radioterapia' });
    await expect(onc.getByTestId('onc-imagem')).toBeVisible();
    await expect(onc.getByTestId('onc-peso')).toHaveCount(0);
    await expect(onc.getByTestId('onc-drogas')).toHaveCount(0);
    await expect(falta).toContainText('O número de campos vai de 1 a 999.');
    await expect(falta).not.toContainText('Informe o peso em kg.');
    await expect(criar).toBeDisabled();
    await preencherItem();
    await campo(onc, 'onc-data-diagnostico').fill('2026-09-15');
    await escolher(onc.getByTestId('onc-estadio'), 'III');
    await escolher(onc.getByTestId('onc-finalidade'), 'paliativa');
    await escolher(onc.getByTestId('onc-ecog'), '2');
    await escolher(onc.getByTestId('onc-imagem'), 'tomografia');
    await campo(onc, 'onc-campos').fill('2');
    await campo(onc, 'onc-dose-campo').fill('200');
    await campo(onc, 'onc-dose-total').fill('100');
    await campo(onc, 'onc-dias').fill('20');
    await campo(onc, 'onc-inicio').fill('2026-12-15');
    await expect(falta).toContainText('não é menor que a dose por campo');
    await campo(onc, 'onc-dose-total').fill('4000');
    await expect(falta).toHaveCount(0);
    await semViolacaoAxe(page, '/faturamento/autorizacoes (radioterapia)');

    await criar.click();
    await expect(page.getByTestId('aut-aviso')).toHaveText('Pedido SA000093 criado.');
    expect(criados[1]).toMatchObject({
      tipo: 'radioterapia',
      principal: 90,
      oncologia: {
        pesoKg: null,
        alturaCm: null,
        tumor: null,
        drogas: [],
        estadio: 'III',
        finalidade: 'paliativa',
        ecog: 2,
        diagnosticoImagem: 'tomografia',
        numeroCampos: 2,
        doseCampo: 200,
        doseTotal: 4000,
        numeroDias: 20,
        dataPrevistaInicio: '2026-12-15',
      },
    });
    await expect(page.getByTestId('aut-oncologia-93')).toHaveText(
      'Estádio III · ECOG 2 · SC — m² · 0 droga(s)',
    );
  });
});
