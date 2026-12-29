// O dia do hospital nas consultas da operadora. A sessão do banco é UTC: das 21 h às 24 h de Brasília, a data corrente
// do banco já é a do dia seguinte, e a vigência, o prazo e a carência saíam com um dia a mais. Os instantes gravados
// continuam em UTC: aqui só o dia é o do hospital.
// O deslocamento é o do fuso padrão do sistema (sem horário de verão desde 2019), fixo no texto para não depender das
// tabelas de fuso do MariaDB, que a instalação pode não ter carregado.
const DESLOCAMENTO = '-03:00';

/** O dia, no hospital, do instante UTC gravado na coluna (ou expressão) dada. */
export const diaNoHospital = (instante: string): string =>
  `DATE(CONVERT_TZ(${instante}, '+00:00', '${DESLOCAMENTO}'))`;

/** Hoje no hospital, para usar dentro da consulta no lugar da data corrente do banco. */
export const HOJE_SQL = diaNoHospital('NOW()');
