// E2E @W1-04 (parte 9b): os cadastros da recepção, sem faixa "só consulta": a recepção com o texto da senha (incluir,
// alterar o texto, desativar e reativar), o painel de chamada (incluir, alterar, revogar), o painel de TV de setor
// (incluir, alterar, ativar, suspender e inativar), o motivo de exclusão (incluir, alterar; excluir é recusado e inativa
// no lugar) e a procedência (alterar); o aparelho de painel muda o nome sem reemitir o token (o começo do token continua
// o mesmo). O que sai de uso nunca é apagado. Sessão real sobre a fonte sintética de dev (SINT.ADMIN e SINT.SENHAS), em
// MEMÓRIA; nenhum dado real.
import { expect, test, type Page } from '@playwright/test';
import { semViolacaoAxe, vigiarExternas } from './ajuda.js';
import { chamar } from './acesso-ajuda.js';
import { escolher } from './combos.js';

const SENHA = 'Sintetico#2026';

async function entrar(page: Page, login: string): Promise<void> {
  await page.goto('/entrar');
  await page.getByTestId('campo-login').fill(login);
  await page.getByTestId('campo-senha').fill(SENHA);
  await page.getByTestId('botao-entrar').click();
  await expect(page).toHaveURL(/\/inicio/);
}

async function gravacao(page: Page, motivo: string, senha: boolean): Promise<void> {
  const dialogo = page.getByTestId('form-gravacao');
  await expect(dialogo).toBeVisible();
  await dialogo.getByTestId('dialogo-motivo').fill(motivo);
  if (senha) await dialogo.getByTestId('dialogo-senha').fill(SENHA);
  await dialogo.getByTestId('dialogo-confirmar').click();
}

test.describe('Recepção: cadastros, painéis, domínios e aparelhos @W1-04', () => {
  test.setTimeout(150_000);

  test('recepção com o texto da senha: incluir, alterar, desativar e reativar; axe', async ({ page }) => {
    const externas = vigiarExternas(page);
    await entrar(page, 'SINT.SENHAS');
    await page.goto('/recepcao/recepcoes');
    await expect(page.getByTestId('estrutura-recepcao')).toBeVisible();
    await expect(page.getByText(/só consulta/i)).toHaveCount(0);
    await page.getByTestId('nova-recepcao').click();
    // Sem o nome a inclusão não sai (campo obrigatório).
    await expect(page.getByTestId('gravar-estrutura')).toBeDisabled();
    const dialogo = page.getByRole('dialog', { name: 'Nova recepção' });
    await dialogo.getByLabel('Nome').fill('Recepção sintética E2E');
    await expect(dialogo.getByLabel('Código')).toHaveValue('RECEPCAO-SINTETICA-E2E');
    const TEXTO = 'SANTE\nSENHA {SENHA}\nAGUARDE A CHAMADA';
    await dialogo.getByLabel('Texto impresso na senha').fill(TEXTO);
    await semViolacaoAxe(page, 'inclusão da recepção');
    await page.getByTestId('gravar-estrutura').click();
    await expect(page.getByTestId('mensagem-estrutura')).toContainText('Recepção cadastrada');
    const cartao = page.getByTestId('ponto-RECEPCAO-SINTETICA-E2E');
    // Alterar: o texto vem carregado, com as quebras de linha, e a mudança fica.
    const editado = page.getByRole('dialog').getByLabel('Texto impresso na senha');
    await page.getByTestId('alterar-ponto-RECEPCAO-SINTETICA-E2E').click();
    await expect(editado).toHaveValue(TEXTO);
    await editado.fill('SANTE\nSENHA {SENHA}\nAGUARDE NO SAGUÃO');
    await page.getByTestId('gravar-estrutura').click();
    await expect(page.getByRole('dialog')).toHaveCount(0);
    await page.reload();
    await page.getByTestId('alterar-ponto-RECEPCAO-SINTETICA-E2E').click();
    await expect(editado).toHaveValue('SANTE\nSENHA {SENHA}\nAGUARDE NO SAGUÃO');
    await page.getByRole('dialog').getByRole('button', { name: 'Cancelar' }).click();
    // Nada se apaga: a recepção é desativada com o motivo, continua na lista e pode voltar.
    await page.getByTestId('desativar-ponto-RECEPCAO-SINTETICA-E2E').click();
    await expect(page.getByTestId('confirmar-desativar')).toBeDisabled();
    await page.getByRole('dialog').getByLabel('Motivo').fill('Setor fechado na reforma (teste E2E)');
    await page.getByTestId('confirmar-desativar').click();
    await expect(cartao).toContainText('Inativ');
    await page.getByTestId('reativar-ponto-RECEPCAO-SINTETICA-E2E').click();
    await expect(cartao).not.toContainText('Inativ');
    expect(externas).toEqual([]);
  });

  test('painel de chamada: incluir com a recepção, alterar a recepção e revogar; axe', async ({ page }) => {
    await entrar(page, 'SINT.SENHAS');
    await page.goto('/recepcao/senhas/paineis');
    await expect(page.getByTestId('tela-paineis-chamada')).toBeVisible();
    const itens = page.getByTestId('dispositivos-painel').locator('[data-testid^="dispositivo-"]');
    const antes = await itens.count();
    await page.getByTestId('novo-painel').click();
    const incluir = page.getByRole('dialog', { name: 'Cadastrar aparelho' });
    await incluir.getByLabel('Nome do aparelho').fill('PAINEL DE CHAMADA E2E');
    await escolher(incluir.getByLabel('Recepção', { exact: true }), '2');
    await page.getByTestId('gravar-painel').click();
    await expect(page.getByTestId('endereco-aparelho')).toContainText('#token=');
    await page.getByTestId('fechar-token').click();
    await expect(itens).toHaveCount(antes + 1);
    const item = itens.filter({ hasText: 'PAINEL DE CHAMADA E2E' });
    await expect(item).toContainText('AMBULATORIO SINTETICO');
    // Alterar: a recepção vem escolhida; o nome muda e a recepção continua a mesma.
    await item.getByRole('button', { name: 'Alterar' }).click();
    const alterar = page.getByRole('dialog', { name: 'Alterar o aparelho' });
    await expect(alterar.getByLabel('Recepção', { exact: true })).toContainText('AMBULATORIO SINTETICO');
    await alterar.getByLabel('Nome do aparelho').fill('PAINEL DE CHAMADA E2E SALA 2');
    await page.getByTestId('gravar-painel').click();
    await expect(item).toContainText('PAINEL DE CHAMADA E2E SALA 2');
    await expect(item).toContainText('AMBULATORIO SINTETICO');
    await semViolacaoAxe(page, '/recepcao/senhas/paineis');
    // O aparelho que sai de uso é revogado e continua na lista, com a data.
    await item.getByRole('button', { name: 'Revogar' }).click();
    await page.getByTestId('confirmacao').getByRole('button', { name: 'Confirmar' }).click();
    await expect(item).toContainText('Revogado em');
    await expect(itens).toHaveCount(antes + 1);
  });

  test('painel de TV de setor: incluir, alterar o nome, ativar, suspender e inativar; axe', async ({
    page,
  }) => {
    // O cadastro do painel de TV só existe no banco do cliente (sem ele, 503): a API é simulada no contrato, com massa
    // SINTÉTICA. O efeito no banco está em relatorio/painel-tv-propria.int.spec.ts.
    const API = '**/api/relatorios/paineis-tv';
    const tipo = { id: 1, codigo: 'uti', descricao: 'Ocupação da terapia intensiva' };
    const painel = {
      id: 7,
      codigo: '',
      nome: '',
      situacao: 'rascunho',
      tipo,
      tempoRotacaoSegundos: 30,
      atualizacaoSegundos: 60,
      versao: 1,
      blocos: [] as unknown[],
      televisores: [] as unknown[],
    };
    const situacoes: string[] = [];
    await page.route(`${API}/catalogo`, (r) =>
      r.fulfill({
        json: {
          tipos: [{ ...tipo, categoria: 'ocupacao_leitos', atualizacaoPadraoSegundos: 60 }],
          unidadesIntensivas: [{ id: 11, nome: 'UTI adulto sintética' }],
          salas: [],
          televisores: [],
        },
      }),
    );
    await page.route(API, (r) => {
      if (r.request().method() === 'POST') {
        Object.assign(painel, r.request().postDataJSON(), { tipo });
        return r.fulfill({ status: 201, json: { id: 7, versao: 1 } });
      }
      const { id, codigo, nome, situacao, versao } = painel;
      const itens = [
        {
          id,
          codigo,
          nome,
          situacao,
          versao,
          tipo: tipo.descricao,
          blocos: painel.blocos.length,
          televisores: 0,
          noAr: false,
        },
      ];
      return r.fulfill({ json: { itens: codigo ? itens : [] } });
    });
    await page.route(`${API}/7`, (r) => {
      if (r.request().method() === 'PUT') {
        const { nome, blocos } = r.request().postDataJSON() as { nome: string; blocos: unknown[] };
        Object.assign(painel, { nome, blocos, versao: painel.versao + 1 });
        return r.fulfill({ json: { id: 7, versao: painel.versao } });
      }
      return r.fulfill({ json: painel });
    });
    await page.route(`${API}/7/situacao`, (r) => {
      const { situacao } = r.request().postDataJSON() as { situacao: string };
      situacoes.push(situacao);
      Object.assign(painel, { situacao, versao: painel.versao + 1 });
      return r.fulfill({ json: { id: 7, situacao, versao: painel.versao } });
    });
    await entrar(page, 'SINT.ADMIN');
    await page.goto('/relatorios/paineis-tv');
    await expect(page.getByTestId('tela-paineis-tv-operacionais')).toBeVisible();
    await page.getByTestId('ptv-novo-codigo').fill('TV-E2E');
    await page.getByTestId('ptv-novo-nome').fill('PAINEL TV NOVO E2E');
    await escolher(page.getByTestId('ptv-novo-tipo'), { rotulo: 'Ocupação da terapia intensiva' });
    await semViolacaoAxe(page, 'inclusão do painel de TV');
    await page.getByTestId('ptv-criar').click();
    await expect(page.getByTestId('ptv-editor')).toBeVisible();
    // Sem bloco nenhum o painel não vai ao ar.
    await expect(page.getByTestId('ptv-ativar')).toBeDisabled();
    await page.getByTestId('ptv-nome').fill('PAINEL TV SINTETICO E2E');
    await page.getByTestId('ptv-incluir-bloco').click();
    await escolher(page.getByTestId('ptv-bloco-0-unidade'), { rotulo: 'UTI adulto sintética' });
    await page.getByTestId('ptv-salvar').click();
    await expect(page.getByTestId('ptv-salvo')).toBeVisible();
    expect(painel).toMatchObject({ codigo: 'TV-E2E', nome: 'PAINEL TV SINTETICO E2E', versao: 2 });
    await expect(page.getByTestId('tela-paineis-tv-operacionais')).toContainText('PAINEL TV SINTETICO E2E');
    await page.getByTestId('ptv-ativar').click();
    await page.getByTestId('ptv-suspender').click();
    await expect(page.getByTestId('ptv-ativar')).toBeVisible();
    await page.getByTestId('ptv-editor').getByRole('button', { name: 'Inativar' }).click();
    await expect.poll(() => situacoes).toEqual(['ativo', 'suspenso', 'inativo']);
    await semViolacaoAxe(page, '/relatorios/paineis-tv');
  });

  test('motivo de exclusão (incluir, alterar, exclusão física recusada e inativar) e procedência (alterar)', async ({
    page,
  }) => {
    await entrar(page, 'SINT.ADMIN');
    await page.goto('/cadastros/dominios/administracao/motivoExclusaoRegistro');
    await expect(page.getByTestId('tabela-dominio')).toBeVisible();
    await page.getByTestId('botao-incluir').click();
    const form = page.getByTestId('form-dominio');
    await form.getByLabel('Código').fill('E2E-901');
    await form.getByLabel('Descrição').fill('MOTIVO SINTETICO E2E');
    await escolher(form.getByTestId('campo-escopo'), { rotulo: 'Atendimento' });
    await form.getByTestId('botao-salvar').click();
    await expect(page.getByTestId('mensagem-dominio')).toContainText('Incluído com o código E2E-901');
    await page.getByTestId('alterar-E2E-901').click();
    await form.getByLabel('Descrição').fill('MOTIVO SINTETICO E2E ALTERADO');
    await form.getByTestId('botao-salvar').click();
    await expect(page.getByTestId('item-E2E-901')).toContainText('ALTERADO');
    // O motivo não se apaga (o registro excluído guarda o motivo): a tela não oferece, a API recusa e diz o que fazer.
    await expect(page.locator('[data-testid^="excluir-"]')).toHaveCount(0);
    const r = await chamar(
      page,
      'POST',
      '/api/cadastros/dominios/administracao/motivoExclusaoRegistro/itens/E2E-901/excluir',
      { versao: '2', motivo: 'Motivo incluído por engano (teste E2E)', senha: SENHA },
    );
    expect(r.status).toBe(409);
    expect(r.corpo['codigo']).toBe('exclusao-nao-permitida');
    expect(String(r.corpo['detail'])).toContain('inative o item');
    await expect(page.getByTestId('item-E2E-901')).toHaveCount(1);
    await page.getByTestId('inativar-E2E-901').click();
    await gravacao(page, 'Inativado no lugar da exclusão (teste E2E)', false);
    await expect(page.getByTestId('mensagem-dominio')).toContainText('Inativado');
    await expect(page.getByTestId('item-E2E-901')).toHaveCount(0);

    await page.goto('/cadastros/dominios/recepcao/procedencia');
    await expect(page.getByTestId('tabela-dominio')).toBeVisible();
    await page.getByTestId('alterar-RESID').click();
    await form.getByLabel('Descrição').fill('PROCEDENCIA SINTETICA E2E');
    await form.getByTestId('botao-salvar').click();
    await expect(page.getByTestId('mensagem-dominio')).toContainText('Alterado');
    await expect(page.getByTestId('item-RESID')).toContainText('PROCEDENCIA SINTETICA E2E');
  });

  test('aparelho de painel: alterar o nome não reemite o token; axe', async ({ page }) => {
    await entrar(page, 'SINT.SENHAS');
    await page.goto('/recepcao/senhas/paineis');
    await expect(page.getByTestId('tela-paineis-chamada')).toBeVisible();
    await page.getByTestId('novo-painel').click();
    const dialogo = page.getByRole('dialog', { name: 'Cadastrar aparelho' });
    await dialogo.getByLabel('Nome do aparelho').fill('TV SINTETICA E2E');
    await page.getByTestId('gravar-painel').click();
    const endereco = page.getByTestId('endereco-aparelho');
    await expect(endereco).toContainText('#token=');
    const token = new URL((await endereco.textContent())!.trim()).hash.replace('#token=', '');
    await page.getByTestId('fechar-token').click();
    const item = page.getByTestId('dispositivos-painel').locator('li', { hasText: 'TV SINTETICA E2E' });
    await expect(item).toContainText(`Token começa com ${token.slice(0, 8)}`);
    const id = ((await item.getAttribute('data-testid')) ?? '').replace(/^dispositivo-/, '');
    await page.getByTestId(`alterar-${id}`).click();
    const alterar = page.getByRole('dialog', { name: 'Alterar o aparelho' });
    await expect(alterar).toContainText('O token do aparelho continua o mesmo');
    await expect(alterar.getByLabel('Nome do aparelho')).toHaveValue('TV SINTETICA E2E');
    await semViolacaoAxe(page, 'alteração do aparelho');
    await alterar.getByLabel('Nome do aparelho').fill('TV SINTETICA E2E SALA 2');
    await page.getByTestId('gravar-painel').click();
    await expect(page.getByTestId('dispositivos-painel')).toContainText(
      'Aparelho alterado; o token continua o mesmo.',
    );
    await expect(page.getByTestId('endereco-aparelho')).toHaveCount(0);
    const alterado = page.getByTestId(`dispositivo-${id}`);
    await expect(alterado).toContainText('TV SINTETICA E2E SALA 2');
    await expect(alterado).toContainText(`Token começa com ${token.slice(0, 8)}`);
  });
});
