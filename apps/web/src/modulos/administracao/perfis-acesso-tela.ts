// Regras da tela dos perfis de acesso (sem Vue): nomes dos módulos, o código sugerido e o que mudou nas ações.
const MODULOS: Readonly<Record<string, string>> = {
  acesso: 'Acesso e usuários',
  agenda: 'Agenda',
  atendimento: 'Atendimento',
  auditoria: 'Auditoria e privacidade',
  cadastro: 'Cadastros',
  catalogo: 'Catálogos',
  cirurgia: 'Centro cirúrgico',
  config: 'Configurações',
  contabil: 'Contabilidade',
  convenio: 'Convênios',
  custos: 'Custos',
  documento: 'Documentos e impressão',
  enfermagem: 'Enfermagem',
  faturamento: 'Faturamento',
  financeiro: 'Financeiro',
  fiscal: 'Fiscal',
  hemoterapia: 'Banco de sangue',
  hotelaria: 'Hotelaria',
  implantacao: 'Implantação',
  integracao: 'Integrações',
  internacao: 'Internação',
  leitos: 'Leitos',
  manutencao: 'Manutenção',
  operadora: 'Operadora de plano de saúde',
  orcamento: 'Orçamento',
  organizacao: 'Organização e estrutura',
  pa: 'Pronto atendimento',
  painel: 'Painéis',
  patrimonio: 'Patrimônio',
  pep: 'Prontuário do paciente',
  pessoas: 'Pessoas e folha',
  portal: 'Portal',
  portaria: 'Portaria',
  preco: 'Preços',
  qualidade: 'Qualidade',
  recepcao: 'Recepção',
  rede: 'Rede de estabelecimentos',
  regulacao: 'Regulação',
  relatorio: 'Relatórios',
  repasse: 'Repasse médico',
  sac: 'Ouvidoria',
  sadt: 'Exames e laudos',
  same: 'Arquivo do prontuário',
  sistema: 'Sistema',
  sms: 'Mensagens',
  suprimentos: 'Suprimentos e farmácia',
};
export const nomeDoModulo = (m: string): string => MODULOS[m] ?? `${m.charAt(0).toUpperCase()}${m.slice(1)}`;

/** Código curto a partir do nome: sem acento, maiúsculas, até 30. */
export const codigoSugerido = (nome: string): string =>
  nome
    .normalize('NFD')
    .replace(/[\u0300-\u036f]/g, '')
    .toUpperCase()
    .replace(/[^A-Z0-9]+/g, ' ')
    .trim()
    .slice(0, 30)
    .trim();

/** Ação que só consulta (o verbo é a última parte do código). */
export const soConsulta = (codigo: string): boolean =>
  ['ler', 'acessar', 'listagem', 'consultar'].includes(codigo.split('.').at(-1) ?? '');

export function mudancas(
  antes: ReadonlySet<string>,
  agora: ReadonlySet<string>,
): { incluir: string[]; retirar: string[] } {
  return {
    incluir: [...agora].filter((x) => !antes.has(x)).sort(),
    retirar: [...antes].filter((x) => !agora.has(x)).sort(),
  };
}
