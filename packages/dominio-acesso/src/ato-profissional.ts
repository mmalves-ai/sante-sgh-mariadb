// O que o administrador da plataforma NÃO registra: o ato clínico (de quem tem conselho profissional) e o que é da
// própria pessoa (certificado, termo, segundo fator). Ele pode tudo o mais (ADR 0002), pela conta técnica do cliente,
// que não tem profissional, CPF nem certificado. Puro: a API aplica a toda escrita da sessão da plataforma.

/** Ações de leitura: consultar por POST (busca, prévia, impressão) não é ato. */
const LEITURA = /\.(ler\w*|consultar|exportar|imprimir|pesquisar|visualizar)$/;

/** Clínicas no catálogo, mas de cadastro, configuração ou expediente: não são ato de um profissional. */
export const CLINICAS_DE_GESTAO: ReadonlySet<string> = new Set([
  'atendimento.fila.conduzir',
  'cadastro.acessoRestrito.editar',
  'cadastro.linhaCuidado.coordenar',
  'cirurgia.cme.operar',
  'cirurgia.rastreio.mover',
  'enfermagem.limiteSinal.editar',
  'enfermagem.regraEscore.publicar',
  'enfermagem.regraRiscoRede.publicar',
  'enfermagem.sae.terminologia',
  'faturamento.susTransplante.registrar',
  'operadora.autorizacao.registrar',
  'operadora.conta.analisar',
  'operadora.conta.receber',
  'pep.dieta.editar',
  'pep.equipe.gerenciar',
  'pep.especialidadeOncologia.publicarProtocolo',
  'pep.gradeHorario.editar',
  'pep.painel.configurar',
  'pep.pesquisa.gerir',
  'pep.prontuarioRestrito.configurar',
  'pep.regraAlerta.editar',
  'qualidade.analise.registrar',
  'qualidade.competencia.fechar',
  'qualidade.competencia.reabrir',
  'qualidade.notificacao.triar',
  'qualidade.tecnovigilancia.registrar',
  'recepcao.protocolo.publicar',
  'sadt.catalogo.editar',
  'sadt.lancamento.lancar',
  'sadt.lancamento.receber',
  'sadt.pacs.reenviar',
  'sadt.valorCritico.editar',
  'suprimentos.lote.rastrear',
]);

/** Da própria pessoa, mesmo fora da categoria clínica do catálogo. */
export const PESSOAIS: ReadonlySet<string> = new Set([
  'acesso.emergencia.solicitar',
  'acesso.termo.aceitar',
  'documento.certificado.vincular',
]);

/** A escrita com esta permissão exige uma pessoa do hospital (profissional ou titular)? */
export function exigePessoaDoHospital(codigo: string, categoria: string | null | undefined): boolean {
  if (PESSOAIS.has(codigo)) return true;
  return categoria === 'clinica' && !LEITURA.test(codigo) && !CLINICAS_DE_GESTAO.has(codigo);
}
