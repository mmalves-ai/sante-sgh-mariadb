// E2E @P10 (08-SGO L113): "Pedir credenciamento" no portal do prestador, tela pública (sem sessão), com respostas
// simuladas (fonte sintética; o contrato de efeito e o limitador estão no p10-credenciamento-publico.int.spec da API).
// Escrito, não rodado (janela pesada). Quem ainda não é da rede escolhe a natureza, vê a validação na hora (CPF com
// dígito, especialidade obrigatória), escolhe tipo, conselho, UF e especialidade nos combos, confere no painel e envia;
// o pedido recebido mostra o número. Outro caso: o limite de taxa (429) mostra "Muitas tentativas" em pt-BR. Axe sem
// violação grave. Nenhuma saída externa.
import { expect, test } from '@playwright/test';
import { semViolacaoAxe, vigiarExternas } from './ajuda.js';
import { escolher } from './combos.js';

const apoio = {
  tiposPrestador: [
    { id: 1, descricao: 'Médico', natureza: 'fisica' },
    { id: 2, descricao: 'Clínica', natureza: 'juridica' },
  ],
  conselhos: [{ id: 10, sigla: 'CRM', descricao: 'Conselho de Medicina', porUf: true }],
  ufs: [{ id: 35, sigla: 'SP' }],
  especialidades: [{ id: 100, descricao: 'Cardiologia', conselho: 10 }],
};
// CPF sintético com dígito válido (base 123456789).
const CPF = '12345678909';

async function preencher(page: import('@playwright/test').Page): Promise<void> {
  const tela = page.getByTestId('portal-prestador-credenciamento');
  await escolher(tela.getByTestId('pp-cred-pessoa'), { rotulo: 'Pessoa física' });
  await page.locator('#pp-cred-nome').fill('Pessoa Sintética');
  await page.locator('#pp-cred-documento').fill('12345678900');
  await page.locator('#pp-cred-email').fill('pessoa@exemplo.test');
  await tela.getByTestId('pp-cred-revisar').click();
  const problemas = tela.getByTestId('pp-cred-problemas');
  await expect(problemas).toContainText('CPF inválido');
  await expect(problemas).toContainText('ao menos uma especialidade');
  await page.locator('#pp-cred-documento').fill(CPF);
  await escolher(tela.getByTestId('pp-cred-tipo'), { rotulo: 'Médico' });
  await escolher(tela.getByTestId('pp-cred-conselho'), { rotulo: /CRM/ });
  await page.locator('#pp-cred-numero-conselho').fill('123456');
  await escolher(tela.getByTestId('pp-cred-uf'), { rotulo: 'SP' });
  await escolher(tela.getByTestId('pp-cred-especialidade'), { rotulo: 'Cardiologia' });
  await tela.getByTestId('pp-cred-adicionar').click();
  await expect(tela.getByTestId('pp-cred-especialidades')).toContainText('Cardiologia');
  await expect(problemas).toHaveCount(0);
  await tela.getByTestId('pp-cred-revisar').click();
  await expect(tela.getByTestId('pp-cred-confirmacao')).toBeVisible();
}

test('@P10 pedido público de credenciamento: validação na hora, confirmação e pedido recebido', async ({
  page,
}) => {
  const externas = vigiarExternas(page);
  const corpos: unknown[] = [];
  await page.route('**/api/portal-prestador/h1/credenciamento/apoio', (r) => r.fulfill({ json: apoio }));
  await page.route('**/api/portal-prestador/h1/credenciamento', async (r) => {
    corpos.push(r.request().postDataJSON());
    await r.fulfill({
      json: {
        ok: true,
        numero: 'PW00000042',
        mensagem:
          'Pedido de credenciamento PW00000042 recebido. A operadora vai analisar e responder pelo e-mail informado.',
      },
    });
  });
  await page.goto('/prestador/credenciamento?estabelecimento=h1');
  await expect(page.getByRole('heading', { name: 'Pedir credenciamento' })).toBeVisible();
  await semViolacaoAxe(page, 'credenciamento público vazio');
  await preencher(page);
  await semViolacaoAxe(page, 'credenciamento público na confirmação');
  await page.getByTestId('pp-cred-enviar').click();
  await expect(page.getByTestId('pp-cred-recebido')).toContainText('PW00000042');
  expect(corpos).toEqual([
    expect.objectContaining({
      pessoa: 'fisica',
      cpf: CPF,
      cnpj: null,
      tipoPrestador: 1,
      conselho: { classe: 10, numero: '123456', uf: 35 },
      especialidades: [100],
      email: 'pessoa@exemplo.test',
    }),
  ]);
  expect(externas).toEqual([]);
});

test('@P10 pedido público de credenciamento: o limite de taxa (429) mostra "Muitas tentativas"', async ({
  page,
}) => {
  await page.route('**/api/portal-prestador/h1/credenciamento/apoio', (r) => r.fulfill({ json: apoio }));
  await page.route('**/api/portal-prestador/h1/credenciamento', (r) =>
    r.fulfill({
      status: 429,
      contentType: 'application/problem+json',
      json: {
        type: 'muitas-tentativas',
        title: 'Muitos pedidos',
        status: 429,
        detail: 'Já recebemos vários pedidos de credenciamento. Aguarde antes de enviar outro.',
      },
    }),
  );
  await page.goto('/prestador/credenciamento?estabelecimento=h1');
  await preencher(page);
  await page.getByTestId('pp-cred-enviar').click();
  await expect(page.getByTestId('pp-cred-falha')).toContainText('Muitas tentativas');
  await expect(page.getByTestId('pp-cred-recebido')).toHaveCount(0);
  await semViolacaoAxe(page, 'credenciamento público com 429');
});
