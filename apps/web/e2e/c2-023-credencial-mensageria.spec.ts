// E2E @C2-023 (08-INTG L133): a credencial da Hal-AI pela tela. O administrador emite a credencial de mensageria com o
// usuário técnico; o identificador e a chave aparecem uma vez, a lista mostra só o prefixo do resumo e o escopo
// vigente; a conta de pessoa como usuário técnico é recusada com a mensagem do domínio; trocar a chave preenche o
// formulário e a nova emissão substitui a anterior. axe sem violação séria. Fonte sintética (nomes fictícios).
// O E2E padrão roda sem banco: as rotas das mensagens só têm a porta própria e responderiam 503. A resposta da API é
// simulada aqui pelo contrato de comunicacao.controller.ts (GET/POST mensagens/credenciais); a gravação no banco é do
// contrato de efeito da porta própria.
import { expect, test, type Page, type Route } from '@playwright/test';
import { semViolacaoAxe, vigiarExternas } from './ajuda.js';

const SENHA = 'Sintetico#2026';

const json = (rota: Route, corpo: unknown, status = 200) =>
  rota.fulfill({ status, contentType: 'application/json', body: JSON.stringify(corpo) });

async function simularApi(page: Page): Promise<void> {
  const credenciais: Record<string, unknown>[] = [];
  let emissoes = 0;
  await page.route(/\/api\/integracoes\/mensagens\//, async (rota) => {
    const req = rota.request();
    const caminho = new URL(req.url()).pathname.replace(/^.*\/api\/integracoes\/mensagens\//, '');
    const metodo = req.method();
    if (metodo === 'GET' && caminho === 'credenciais') return json(rota, { itens: credenciais });
    if (metodo === 'POST' && caminho === 'credenciais') {
      const corpo = (req.postDataJSON() as Record<string, unknown> | null) ?? {};
      if (corpo['usuarioTecnico'] === 'SINT.ADMIN')
        return json(
          rota,
          {
            // Como a API devolve a recusa da regra (problemaDoCadastro: 422 vira recusa-de-negocio com o código).
            type: 'urn:sgh:problema:recusa-de-negocio',
            title: 'Credencial recusada',
            status: 422,
            detail:
              'O usuário técnico tem de ser uma conta de serviço ou de integração, nunca a de uma pessoa.',
            codigo: 'usuario-nao-tecnico',
            campos: ['usuarioTecnico'],
          },
          422,
        );
      emissoes += 1;
      const identificadorCliente = `${String(corpo['codigo'])}.sint${emissoes}`;
      const segredo = `segredo-sintetico-${emissoes}-0123456789abcdef`;
      const linha = {
        id: 1,
        codigo: corpo['codigo'],
        nome: corpo['nome'],
        identificadorCliente,
        situacao: 'ativo',
        usuarioTecnico: corpo['usuarioTecnico'],
        sistemaAtivo: true,
        prefixoChave: `abcdef012345678${emissoes}`,
        chaveDesde: '2026-12-01T12:00:00.000Z',
        comEscopo: true,
      };
      credenciais.splice(0, credenciais.length, linha);
      return json(rota, { id: 1, identificadorCliente, segredo }, 201);
    }
    if (metodo === 'GET') return json(rota, { itens: [] });
    return json(rota, { title: 'Não simulado', detail: `${metodo} ${caminho}` }, 404);
  });
}

async function entrar(page: Page, login: string): Promise<void> {
  await page.goto('/entrar');
  await page.getByTestId('campo-login').fill(login);
  await page.getByTestId('campo-senha').fill(SENHA);
  await page.getByTestId('botao-entrar').click();
  await expect(page).toHaveURL(/\/inicio/);
}

test.describe('Credencial da plataforma de mensageria @C2-023', () => {
  test('emite a credencial com usuário técnico, mostra a chave uma vez e troca a chave', async ({ page }) => {
    const externas = vigiarExternas(page);
    await simularApi(page);
    await entrar(page, 'SINT.ADMIN');
    await page.goto('/admin/integracoes/mensagens');
    const painel = page.getByTestId('credencial-mensageria');
    await expect(painel).toBeVisible();
    await expect(page.getByTestId('credencial-vazia')).toBeVisible();

    // A conta de pessoa não serve de usuário técnico: a recusa do domínio aparece e nada é emitido.
    await page.getByTestId('credencial-usuario').fill('SINT.ADMIN');
    await page.getByTestId('credencial-emitir').click();
    await expect(painel).toContainText('nunca a de uma pessoa');
    await expect(page.getByTestId('credencial-emitida')).toHaveCount(0);

    // Com a conta de integração, a credencial sai: identificador e chave mostrados uma vez.
    await page.getByTestId('credencial-usuario').fill('SINT.INTEGRACAO');
    await page.getByTestId('credencial-emitir').click();
    await expect(page.getByTestId('credencial-segredo')).toHaveText('segredo-sintetico-1-0123456789abcdef');
    await expect(page.getByTestId('credencial-identificador')).toHaveText('hal-ai.sint1');
    const linha = page.getByTestId('credencial-hal-ai');
    await expect(linha).toContainText('SINT.INTEGRACAO');
    await expect(linha).toContainText('vigente');
    await expect(linha).not.toContainText('segredo-sintetico');
    await page.getByTestId('credencial-fechar').click();
    await expect(page.getByTestId('credencial-emitida')).toHaveCount(0);

    // Trocar a chave: o formulário vem preenchido e a nova emissão substitui a anterior.
    await page.getByTestId('credencial-trocar-hal-ai').click();
    await expect(page.getByTestId('credencial-usuario')).toHaveValue('SINT.INTEGRACAO');
    await page.getByTestId('credencial-emitir').click();
    await expect(page.getByTestId('credencial-segredo')).toHaveText('segredo-sintetico-2-0123456789abcdef');
    await expect(linha).toContainText('abcdef0123456782');

    await semViolacaoAxe(page, '/admin/integracoes/mensagens');
    expect(externas).toEqual([]);
  });
});
