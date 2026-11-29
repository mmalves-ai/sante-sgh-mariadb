// Caráter do atendimento da conta (decisão 72): o atendimento migrado sem caráter mostra o aviso na conta; o faturista
// abre o diálogo, a confirmação sem escolha é recusada na tela, escolhe o caráter (combo) e confirma; o aviso some. O
// E2E roda com a fonte sintética (conta 9001 da porta em memória) e o caráter simulado pelo contrato (@sgh/contratos),
// com massa SINTÉTICA. O efeito no banco está nos testes da operação, da porta e do controller.
import {
  type CaraterAtendimentoConta,
  esquemaCaraterAtendimentoConta,
  esquemaInformarCaraterAtendimento,
} from '@sgh/contratos';
import { expect, type Page, type Route, test } from '@playwright/test';
import { semViolacaoAxe } from './ajuda.js';
import { escolher } from './combos.js';

const SENHA = 'Sintetico#2026';
const CONTA = 9001;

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

async function simular(page: Page, informados: string[]): Promise<void> {
  const opcoes = [
    { codigo: '1', descricao: 'Eletivo' },
    { codigo: '2', descricao: 'Urgência/Emergência' },
  ];
  await page.route(`**/api/faturamento/contas/${CONTA}/carater-atendimento`, (rota) => {
    if (rota.request().method() === 'POST') {
      const corpo = esquemaInformarCaraterAtendimento.safeParse(rota.request().postDataJSON());
      if (!corpo.success)
        return json(rota, { type: 'about:blank', title: 'Dados inválidos', status: 400 }, 400);
      informados.push(corpo.data.codigo);
      return json(rota, { contaId: CONTA, atendimentoId: 77, codigo: corpo.data.codigo });
    }
    const codigo = informados[0];
    const r: CaraterAtendimentoConta = esquemaCaraterAtendimentoConta.parse({
      contaId: CONTA,
      atendimentoId: 77,
      carater: codigo ? opcoes.find((o) => o.codigo === codigo) : null,
      opcoes,
    });
    return json(rota, r);
  });
}

test.describe('Faturamento > Conta > Caráter do atendimento (migração)', () => {
  test('aviso, diálogo com escolha obrigatória, confirmação e o aviso some; axe', async ({ page }) => {
    const informados: string[] = [];
    await simular(page, informados);
    await entrar(page, 'SINT.CONTAS');
    await page.goto(`/faturamento/contas/${CONTA}`);

    const aviso = page.getByTestId('cta-carater-aviso');
    await expect(aviso).toContainText('Caráter do atendimento não informado (migração)');
    await page.getByTestId('cta-carater-informar').click();
    await expect(page.getByTestId('cta-carater-dialogo')).toBeVisible();
    await page.getByTestId('cta-carater-confirmar').click();
    await expect(page.getByTestId('cta-carater-erro')).toBeVisible();
    expect(informados).toEqual([]);

    await escolher(page.getByTestId('cta-carater-escolha'), { rotulo: /Urgência/ });
    await semViolacaoAxe(page, `/faturamento/contas/${CONTA} (caráter)`);
    await page.getByTestId('cta-carater-confirmar').click();
    await expect(aviso).toBeHidden();
    await expect(page.getByTestId('cta-carater-informado')).toBeVisible();
    expect(informados).toEqual(['2']);
  });
});
