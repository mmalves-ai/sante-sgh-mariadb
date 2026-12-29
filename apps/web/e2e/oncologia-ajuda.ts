// O registro oncológico (o tumor do paciente e os cadastros da oncologia) só existe no banco do cliente: na fonte sintética
// a API responde 503. O ciclo 1 abre o tratamento e pede o diagnóstico e a intenção; a leitura dos dois é simulada no
// contrato do servidor, com massa SINTÉTICA. O efeito no banco está em especialidades/registro-oncologico.int.spec.ts.
import type { Page } from '@playwright/test';

const E = '**/api/especialidades/oncologia';
const HOJE = new Intl.DateTimeFormat('en-CA', { timeZone: 'America/Sao_Paulo' }).format(new Date());
const TUMOR = {
  id: 9001,
  versao: 1,
  cid: 'C50.4',
  cidDescricao: 'C2090 NEOPLASIA SINTETICA',
  topografia: 'C50.4',
  topografiaDescricao: 'QUADRANTE SINTETICO',
  morfologia: null,
  morfologiaDescricao: null,
  lateralidade: 'esquerda',
  diagnosticadoEm: '2026-01-10',
  baseDiagnostica: 'histologia_primario',
  ecog: 1,
  situacao: 'ativo',
  estadiamentos: [] as unknown[],
  metastases: [] as unknown[],
};

export async function simularRegistroOncologico(page: Page, reg: number): Promise<void> {
  await page.route(`${E}/internacoes/${reg}/registro`, (r) =>
    r.fulfill({ json: { hoje: HOJE, tumores: [TUMOR], planos: [] } }),
  );
  await page.route(`${E}/registro/cadastros`, (r) =>
    r.fulfill({
      json: {
        intencoes: [
          { id: 1, codigo: 'curativa', descricao: 'Curativa' },
          { id: 2, codigo: 'paliativa', descricao: 'Paliativa' },
        ],
        regioes: [],
        aparelhos: [],
        estadios: [],
        fisicos: [],
      },
    }),
  );
}
