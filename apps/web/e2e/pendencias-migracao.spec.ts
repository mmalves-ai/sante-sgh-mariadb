// Pendências de cadastro da migração (decisão 77): a recepção vê a lista paginada das pendências que a carga publicou
// no banco do cliente (CNS inválido primeiro), troca a regra, tem o atalho para corrigir a ficha e marca "não se aplica"
// com motivo obrigatório (diálogo); a pendência sai da lista. O E2E roda com a fonte sintética: a API é simulada pelo
// contrato (@sgh/contratos), com massa SINTÉTICA. O efeito no banco está nos testes da porta e do controller.
import {
  esquemaNaoSeAplicaPendencia,
  esquemaPaginaPendenciasCadastro,
  type PaginaPendenciasCadastro,
} from '@sgh/contratos';
import { expect, type Page, type Route, test } from '@playwright/test';
import { semViolacaoAxe } from './ajuda.js';
import { escolher } from './combos.js';

const SENHA = 'Sintetico#2026';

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

const item = (id: number, nome: string, regra: 'cns_invalido' | 'cpf_invalido' = 'cns_invalido') => ({
  id,
  regra,
  gravidade: 'media' as const,
  pacienteId: 7400 + id,
  prontuario: String(9000 + id),
  nome,
  apontadaEm: '2026-11-28T10:00:00.000Z',
});

async function simular(page: Page, marcados: { id: number; motivo: string }[]): Promise<void> {
  const abertas = [
    item(1, 'ANA SINTETICA'),
    item(2, 'BRUNO SINTETICO'),
    item(3, 'CARLA SINTETICA', 'cpf_invalido'),
  ];
  await page.route('**/api/cadastros/pendencias-migracao?*', (rota) => {
    const q = new URL(rota.request().url()).searchParams;
    const regra = (q.get('regra') ?? 'cns_invalido') as 'cns_invalido' | 'cpf_invalido';
    const vivas = abertas.filter((x) => !marcados.some((m) => m.id === x.id));
    const daRegra = vivas.filter((x) => x.regra === regra);
    const pagina: PaginaPendenciasCadastro = esquemaPaginaPendenciasCadastro.parse({
      regra,
      pagina: 1,
      tamanho: Number(q.get('tamanho') ?? 50),
      total: daRegra.length,
      porRegra: {
        cns_invalido: vivas.filter((x) => x.regra === 'cns_invalido').length,
        cpf_invalido: vivas.filter((x) => x.regra === 'cpf_invalido').length,
      },
      itens: daRegra,
    });
    return json(rota, pagina);
  });
  await page.route('**/api/cadastros/pendencias-migracao/*/nao-se-aplica', (rota) => {
    const id = Number(new URL(rota.request().url()).pathname.split('/').at(-2));
    const corpo = esquemaNaoSeAplicaPendencia.safeParse(rota.request().postDataJSON());
    if (!corpo.success)
      return json(rota, { type: 'about:blank', title: 'Dados inválidos', status: 400 }, 400);
    marcados.push({ id, motivo: corpo.data.motivo });
    return json(rota, { id, situacao: 'nao_se_aplica' });
  });
}

test.describe('Cadastros > Pacientes > Pendências da migração', () => {
  test('lista por regra, atalho para corrigir e "não se aplica" com motivo; axe', async ({ page }) => {
    const marcados: { id: number; motivo: string }[] = [];
    await simular(page, marcados);
    await entrar(page, 'SINT.RECEPCAO');
    await page.goto('/cadastros/pacientes/pendencias-migracao');

    const lista = page.getByTestId('pendencias-lista');
    await expect(lista).toContainText('ANA SINTETICA');
    await expect(lista).toContainText('BRUNO SINTETICO');
    await expect(page.getByTestId('pendencia-corrigir').first()).toHaveAttribute(
      'href',
      '/cadastros/pacientes/7401',
    );

    await escolher(page.getByTestId('pendencias-regra'), { rotulo: /CPF/ });
    await expect(lista).toContainText('CARLA SINTETICA');
    await expect(lista).not.toContainText('ANA SINTETICA');
    await escolher(page.getByTestId('pendencias-regra'), { rotulo: /CNS/ });
    await expect(lista).toContainText('ANA SINTETICA');

    await page.getByTestId('pendencia-nao-se-aplica').first().click();
    const dialogo = page.getByTestId('pendencia-nao-se-aplica-dialogo');
    await expect(dialogo).toBeVisible();
    await page.getByTestId('pendencia-confirmar').click();
    await expect(page.getByTestId('pendencia-motivo-erro')).toBeVisible();
    expect(marcados).toEqual([]);

    await page.getByTestId('pendencia-motivo').fill('Paciente sem CNS');
    await semViolacaoAxe(page, '/cadastros/pacientes/pendencias-migracao');
    await page.getByTestId('pendencia-confirmar').click();
    await expect(dialogo).toBeHidden();
    expect(marcados).toEqual([{ id: 1, motivo: 'Paciente sem CNS' }]);
    await expect(lista).not.toContainText('ANA SINTETICA');
    await expect(lista).toContainText('BRUNO SINTETICO');
  });
});
