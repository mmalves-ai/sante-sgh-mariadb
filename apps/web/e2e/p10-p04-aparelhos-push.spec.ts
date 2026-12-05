// E2E @P10-P04 (08-INTG L133): canal push da comunicação com o paciente. Na visão por paciente da tela de mensagens, o
// administrador vê os aparelhos cadastrados pela Hal-AI (só o final do identificador) e revoga um, com o motivo. axe
// sem violação séria. Fonte sintética (identificadores fictícios); nada sai da VM.
// Como no @C2-023, o E2E padrão roda sem banco: a resposta da API é simulada pelo contrato de comunicacao.controller.ts
// (GET mensagens/aparelhos/paciente/:p e POST mensagens/aparelhos/:id/revogar); as regras do banco ficam no contrato
// de efeito comunicacao-pacotes-triagem-propria.int.spec.ts (teste "canal push").
import { expect, test, type Page, type Route } from '@playwright/test';
import { semViolacaoAxe, vigiarExternas } from './ajuda.js';

const SENHA = 'Sintetico#2026';

const json = (rota: Route, corpo: unknown, status = 200) =>
  rota.fulfill({ status, contentType: 'application/json', body: JSON.stringify(corpo) });

async function simularApi(page: Page): Promise<{ revogacoes: Record<string, unknown>[] }> {
  const revogacoes: Record<string, unknown>[] = [];
  const aparelhos = [
    {
      id: 7,
      identificadorFinal: 'ab1234',
      plataforma: 'android',
      aceitaComunicacao: true,
      principal: false,
      cadastradoEm: '2026-12-01T12:00:00.000Z',
      revogadoEm: null as string | null,
      motivoRevogacao: null as string | null,
    },
  ];
  await page.route(/\/api\/integracoes\/mensagens\//, async (rota) => {
    const req = rota.request();
    const caminho = new URL(req.url()).pathname.replace(/^.*\/api\/integracoes\/mensagens\//, '');
    const metodo = req.method();
    if (metodo === 'GET' && (caminho === 'modelos' || caminho === 'regras')) return json(rota, { itens: [] });
    if (metodo === 'GET' && caminho.startsWith('aparelhos/paciente/'))
      return json(rota, { itens: aparelhos });
    if (metodo === 'GET' && caminho.startsWith('paciente/')) return json(rota, { itens: [] });
    const rev = /^aparelhos\/(\d+)\/revogar$/.exec(caminho);
    if (metodo === 'POST' && rev) {
      const corpo = (req.postDataJSON() as Record<string, unknown> | null) ?? {};
      const a = aparelhos.find((x) => x.id === Number(rev[1]));
      if (!a) return json(rota, { title: 'Não encontrado', detail: 'Aparelho do paciente' }, 404);
      revogacoes.push(corpo);
      a.revogadoEm = '2026-12-05T12:00:00.000Z';
      a.motivoRevogacao = String(corpo['motivo'] ?? '');
      return json(rota, { id: a.id });
    }
    return json(rota, { title: 'Não simulado', detail: `${metodo} ${caminho}` }, 404);
  });
  return { revogacoes };
}

async function entrar(page: Page, login: string): Promise<void> {
  await page.goto('/entrar');
  await page.getByTestId('campo-login').fill(login);
  await page.getByTestId('campo-senha').fill(SENHA);
  await page.getByTestId('botao-entrar').click();
  await expect(page).toHaveURL(/\/inicio/);
}

test.describe('Aparelhos do paciente para o push @P10-P04', () => {
  test('lista o aparelho pelo final do identificador e revoga com o motivo', async ({ page }) => {
    const externas = vigiarExternas(page);
    const api = await simularApi(page);
    await entrar(page, 'SINT.ADMIN');
    await page.goto('/admin/integracoes/mensagens');
    await page.getByTestId('mensagens-paciente').fill('1');
    const quadro = page.getByTestId('mensagens-aparelhos');
    await expect(quadro).toBeVisible();
    const linha = quadro.getByTestId('mensagens-aparelho');
    await expect(linha).toContainText('ab1234');
    await expect(linha).toContainText('Ativo');
    const botao = linha.getByRole('button', { name: 'Revogar' });
    await expect(botao).toBeDisabled();
    await linha.getByPlaceholder('Motivo da revogação').fill('Paciente pediu na recepção');
    await botao.click();
    await expect(quadro.getByRole('status')).toContainText('Aparelho revogado.');
    await expect(linha).toContainText('Revogado: Paciente pediu na recepção');
    expect(api.revogacoes).toEqual([{ motivo: 'Paciente pediu na recepção' }]);
    await semViolacaoAxe(page, '/admin/integracoes/mensagens');
    expect(externas).toEqual([]);
  });
});
