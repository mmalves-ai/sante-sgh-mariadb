// Textos da tela "Pendências da migração", na chave `pendenciasMigracao`.
export const mensagensPendenciasMigracao = {
  titulo: 'Pendências da migração',
  explicacao:
    'Cadastros que a migração apontou para corrigir. Abra o paciente, corrija o dado e salve: a pendência sai da lista sozinha. Se não se aplica, marque com o motivo.',
  regra: 'Pendência',
  regras: {
    cns_invalido: 'CNS inválido (Cartão Nacional de Saúde)',
    cpf_invalido: 'CPF inválido',
  },
  nenhuma: 'Nenhuma pendência desta regra para corrigir.',
  paciente: 'Paciente',
  prontuario: 'Prontuário',
  apontadaEm: 'Apontada em',
  corrigir: 'Corrigir cadastro',
  total: '{n} paciente(s) para corrigir',
  anterior: 'Anterior',
  proxima: 'Próxima',
  pagina: 'Página {p} de {t}',
  naoSeAplica: 'Não se aplica',
  naoSeAplicaTitulo: 'Pendência que não se aplica: {nome}',
  naoSeAplicaExplicacao: 'Diga por que a pendência não se aplica (ex.: paciente sem CNS). Ela sai da lista.',
  motivo: 'Motivo',
  motivoObrigatorio: 'Escreva o motivo (ao menos 3 letras).',
  confirmar: 'Confirmar',
  cancelar: 'Cancelar',
};
