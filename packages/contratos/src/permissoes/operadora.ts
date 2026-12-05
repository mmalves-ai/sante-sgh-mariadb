// Permissões da operadora própria (M56; ficha, seção 7; convencoes.md §12). A operadora é empresa distinta na
// hierarquia da Rede, com perfis e trilha próprios (regra 3; cap-07 §7.4): nenhuma permissão vem de opção do outro
// sistema. No retrato pc (tools/verificadores/dados/acesso-legado.pc.json) os 15 módulos do sistema de operadora em
// módulos de origem têm 233 opções (abertura 53, controle financeiro 177, gerador de relatórios 3) e NENHUMA concessão a grupo
// ou papel; o catálogo do M06 já as deixa de fora (motivo `sistema-sgo-sgs`). Por isso tudo aqui é recurso do novo,
// concedido por perfil próprio da operadora (D-PERM-56, POL-5). A consulta somente leitura dos domínios do M14
// (`operadora.consulta.ler`, opção 4134) continua como está.
import type { DeclaracaoPermissao } from './tipos.js';

/** Perfis da operadora (concedidos pelo gestor de acessos, com a trilha da operadora; ficha, seção 13). */
export const PERFIS_OPERADORA = [
  'operadora-gestor',
  'operadora-cadastro',
  'operadora-cobranca',
  'operadora-credenciamento',
  'operadora-auditor',
  'operadora-atendimento',
  'operadora-ans',
] as const;
export type PerfilOperadora = (typeof PERFIS_OPERADORA)[number];

/** Perfil especial do portal do prestador (cap-08 §8.3.5): identidade própria em SGH_, nunca usuário interno. */
export const PERFIL_PORTAL_PRESTADOR = 'portal-prestador' as const;

/**
 * Perfis dos usuários externos dos portais da operadora (08-SGO L114, C3-027): o beneficiário, a empresa contratante e o
 * corretor entram com a conta do portal (conta_portal_*) e só recebem operadora.portal.acessar; nunca usuário interno.
 */
export const PERFIS_PORTAIS_OPERADORA = [
  'portal-beneficiario',
  'portal-contratante',
  'portal-corretor',
] as const;

const p = (
  codigo: string,
  descricao: string,
  perfis: readonly string[],
  extra: Partial<DeclaracaoPermissao> = {},
): DeclaracaoPermissao => ({
  codigo,
  descricao,

  concessaoPorPerfil: 'por-perfil',
  perfis,
  categoria: 'administrativa',
  criticidade: 'normal',
  escopos: [],
  ...extra,
});

const GESTOR = 'operadora-gestor';

export const PERMISSOES_OPERADORA_M56: readonly DeclaracaoPermissao[] = [
  // Beneficiários, planos e contratos (F1).
  p(
    'operadora.beneficiario.ler',
    'Consultar produtos, planos, contratos, beneficiários e carteirinhas da operadora',
    [GESTOR, 'operadora-cadastro', 'operadora-cobranca', 'operadora-atendimento', 'operadora-auditor'],
  ),
  p(
    'operadora.beneficiario.editar',
    'Incluir e alterar produto, plano, contrato e beneficiário da operadora; emitir carteirinha e segunda via',
    [GESTOR, 'operadora-cadastro'],
    { criticidade: 'sensivel' },
  ),
  // A operadora como empresa distinta (F1, regra 3; D-EMPRESA-56): registro na ANS, CNPJ e modalidade, só do gestor.
  p(
    'operadora.empresa.editar',
    'Incluir e alterar a operadora (registro na ANS, CNPJ, razão social e modalidade)',
    [GESTOR],
    { criticidade: 'sensivel' },
  ),
  // Cobrança e mensalidades (F2).
  p(
    'operadora.cobranca.ler',
    'Consultar mensalidades, coparticipações, cobranças avulsas, acordos e inadimplência da operadora',
    [GESTOR, 'operadora-cobranca', 'operadora-atendimento'],
    { categoria: 'financeira' },
  ),
  p(
    'operadora.cobranca.gerar',
    'Gerar a cobrança da competência, reajustar contrato, fazer acordo e baixar inadimplência da operadora',
    [GESTOR, 'operadora-cobranca'],
    { categoria: 'financeira', criticidade: 'sensivel' },
  ),
  // Rede credenciada e prestadora (F3).
  p(
    'operadora.prestador.ler',
    'Consultar a rede credenciada, os contratos e os modelos de remuneração dos prestadores',
    [GESTOR, 'operadora-credenciamento', 'operadora-auditor', 'operadora-atendimento'],
  ),
  p(
    'operadora.prestador.editar',
    'Credenciar, alterar e descredenciar prestador da operadora, com contrato e remuneração',
    [GESTOR, 'operadora-credenciamento'],
    { criticidade: 'sensivel' },
  ),
  // Autorização de guias e auditoria médica (F4): a guia traz diagnóstico e procedimento (conteúdo clínico).
  p(
    'operadora.autorizacao.ler',
    'Consultar as guias pedidas à operadora, com a análise e o parecer da auditoria',
    ['operadora-auditor', 'operadora-atendimento'],
    { categoria: 'clinica' },
  ),
  p(
    'operadora.autorizacao.decidir',
    'Autorizar, negar ou pedir complemento de guia como auditor da operadora',
    ['operadora-auditor'],
    { categoria: 'clinica', criticidade: 'sensivel', exigeConselho: true },
  ),
  // M56.5 (F4; D-PERM-AUT-56): registrar o pedido que o prestador faz (com o protocolo), responder o complemento e
  // cancelar o pedido não é decidir: atendimento e auditor. Designar os auditores é da diretoria da operadora (gestor),
  // sem ver o conteúdo clínico das guias.
  p(
    'operadora.autorizacao.registrar',
    'Registrar o pedido de autorização do prestador, com o protocolo, o complemento enviado e o cancelamento',
    ['operadora-atendimento', 'operadora-auditor'],
    { categoria: 'clinica', criticidade: 'sensivel' },
  ),
  p(
    'operadora.auditor.designar',
    'Designar e encerrar os médicos e enfermeiros auditores da operadora',
    [GESTOR],
    { criticidade: 'sensivel' },
  ),
  // 08-SGO L103 (P10): as regras de cobertura do rol por procedimento (sexo, idade, quantidade, junta, perícia) que a
  // autorização transforma em críticas automáticas. Consultar é de quem analisa a guia; manter é da diretoria (gestor).
  // As alçadas do autorizador e a ligação ao auditor ficam com operadora.auditor.designar.
  p('operadora.regraRol.ler', 'Consultar as regras de cobertura do rol da operadora por procedimento', [
    GESTOR,
    'operadora-auditor',
    'operadora-atendimento',
  ]),
  p(
    'operadora.regraRol.editar',
    'Incluir e encerrar as regras de cobertura do rol da operadora por procedimento',
    [GESTOR],
    { criticidade: 'sensivel' },
  ),
  // Atendimento ao beneficiário com protocolo (F7; D-PERM-56: a ficha põe o protocolo na mesma tela da autorização,
  // mas registrar o contato não é decidir guia).
  p(
    'operadora.protocolo.ler',
    'Consultar os protocolos de atendimento ao beneficiário e os prazos de resposta',
    [GESTOR, 'operadora-atendimento', 'operadora-auditor'],
  ),
  p(
    'operadora.protocolo.registrar',
    'Registrar o contato do beneficiário com número de protocolo e responder no prazo',
    ['operadora-atendimento'],
  ),
  // Contas médicas recebidas (F5; D-PERM-56: a ficha não nomeia permissão para elas).
  // M56.6 (F5; D-PERM-CONTA-56): o atendimento da operadora recebe o lote em XML e registra o recurso de glosa do
  // prestador (não analisa); o auditor designado glosa, conclui e decide o recurso; o pagamento ao prestador é da área
  // financeira da operadora (gestor e cobrança), que vê só os valores, sem o conteúdo clínico das guias.
  p(
    'operadora.conta.ler',
    'Consultar as contas médicas recebidas dos prestadores, com a análise e a glosa',
    ['operadora-auditor', 'operadora-atendimento'],
    { categoria: 'clinica' },
  ),
  p(
    'operadora.conta.receber',
    'Receber o lote de contas médicas do prestador em XML TISS e registrar o recurso de glosa',
    ['operadora-atendimento', 'operadora-auditor'],
    { categoria: 'clinica', criticidade: 'sensivel' },
  ),
  p(
    'operadora.conta.analisar',
    'Analisar conta médica recebida, glosar item e liberar para pagamento ao prestador',
    ['operadora-auditor'],
    { categoria: 'clinica', criticidade: 'sensivel', exigeConselho: true },
  ),
  p(
    'operadora.conta.pagar',
    'Registrar o pagamento ao prestador das contas médicas liberadas pela auditoria',
    [GESTOR, 'operadora-cobranca'],
    { categoria: 'financeira', criticidade: 'sensivel' },
  ),
  // Reembolso ao beneficiário (08-SGO linha 106, C2-047; F7; RN ANS 566/2022): o atendimento registra o pedido com os
  // comprovantes; o auditor mantém a tabela de referência e a regra do plano e analisa com glosa por item; a área
  // financeira paga (crédito na conta corrente do beneficiário) ou cancela.
  p(
    'operadora.reembolso.ler',
    'Consultar os pedidos de reembolso, as tabelas de referência e as regras dos planos',
    [GESTOR, 'operadora-atendimento', 'operadora-auditor', 'operadora-cobranca'],
  ),
  p(
    'operadora.reembolso.registrar',
    'Registrar o pedido de reembolso do beneficiário com os comprovantes',
    [GESTOR, 'operadora-atendimento'],
    { criticidade: 'sensivel' },
  ),
  p(
    'operadora.reembolso.analisar',
    'Analisar o pedido de reembolso com glosa por item e manter a tabela de referência e a regra do plano',
    [GESTOR, 'operadora-auditor'],
    { criticidade: 'sensivel' },
  ),
  p(
    'operadora.reembolso.pagar',
    'Pagar o reembolso aprovado (crédito na conta do beneficiário) ou cancelar o pedido',
    [GESTOR, 'operadora-cobranca'],
    { categoria: 'financeira', criticidade: 'sensivel' },
  ),
  // Comercial da operadora (08-SGO linha 100, C2-095; F8): a área comercial cadastra a força de venda, registra a proposta
  // de adesão (RN ANS 195/2009) e acompanha metas e campanhas; a área financeira mantém a regra de comissão e apura,
  // fecha e paga o lote de comissão (só sobre parcela paga, com estorno no cancelamento ou na inadimplência).
  p(
    'operadora.comercial.ler',
    'Consultar propostas de adesão, força de venda, metas, campanhas e lotes de comissão',
    [GESTOR, 'operadora-cadastro', 'operadora-cobranca'],
  ),
  p(
    'operadora.comercial.registrar',
    'Cadastrar corretoras, vendedores e equipes, registrar e conduzir a proposta de adesão, metas e campanhas',
    [GESTOR, 'operadora-cadastro'],
    { criticidade: 'sensivel' },
  ),
  p(
    'operadora.comissao.apurar',
    'Manter a regra de comissão e apurar, fechar, pagar ou cancelar o lote de comissão de venda',
    [GESTOR, 'operadora-cobranca'],
    { categoria: 'financeira', criticidade: 'sensivel' },
  ),
  // Promoção da saúde e gestão de crônicos (08-SGO linha 115, C2-102; F8; RN ANS 264 e 265/2011): a coordenação
  // configura o programa, os critérios de elegibilidade, a bonificação, os grupos de risco e os questionários; a equipe
  // do programa inclui e encerra participantes, agenda e registra os contatos e aplica a avaliação de risco.
  p(
    'operadora.promocao.ler',
    'Consultar programas de saúde, elegíveis, participantes, agenda de visitas, custo do crônico e bonificação',
    [GESTOR, 'operadora-auditor', 'operadora-cadastro'],
    { criticidade: 'sensivel' },
  ),
  p(
    'operadora.promocao.configurar',
    'Cadastrar programas de saúde, critérios de elegibilidade, bonificações, grupos de risco e questionários de risco',
    [GESTOR, 'operadora-auditor'],
    { criticidade: 'sensivel' },
  ),
  p(
    'operadora.promocao.registrar',
    'Incluir e encerrar participantes, agendar e registrar contatos e aplicar a avaliação de risco do programa',
    [GESTOR, 'operadora-auditor'],
    { criticidade: 'sensivel' },
  ),
  // Envios à ANS (F6): gerar o arquivo da competência; o envio real só em produção. Os catálogos da ANS ficam em
  // `catalogo.ans.ler` (catalogos.ts), do hospital e destes perfis (D-ANS-HOSPITAL-56).
  p('operadora.ans.ler', 'Consultar os envios à ANS (SIB, SIP, DIOPS, TPS), com arquivo, hash e recibo', [
    GESTOR,
    'operadora-ans',
  ]),
  p(
    'operadora.ans.gerar',
    'Gerar o arquivo de envio à ANS da competência e enviá-lo (só em produção)',
    ['operadora-ans'],
    { criticidade: 'critica' },
  ),
  // Contabilidade regulatória (08-SGO L111, C3-026): plano de contas padrão da ANS, mapa das contas e provisões técnicas.
  p(
    'operadora.provisaoTecnica.ler',
    'Consultar o plano de contas padrão da ANS, o mapa das contas, o balancete no padrão da ANS e as provisões técnicas',
    [GESTOR, 'operadora-ans'],
  ),
  p(
    'operadora.provisaoTecnica.editar',
    'Cadastrar contas do plano padrão da ANS e ligar as contas contábeis a elas',
    ['operadora-ans'],
    { criticidade: 'sensivel' },
  ),
  p(
    'operadora.provisaoTecnica.calcular',
    'Calcular, contabilizar e cancelar as provisões técnicas da competência',
    ['operadora-ans'],
    { criticidade: 'critica' },
  ),
  // Domínios da operadora e do plano próprio (CRUD genérico do grupo `operadora`).
  p('operadora.dominio.ler', 'Consultar os domínios da operadora e do plano próprio', [...PERFIS_OPERADORA]),
  p(
    'operadora.dominio.editar',
    'Incluir, alterar e inativar domínios da operadora e do plano próprio',
    [GESTOR],
    {
      criticidade: 'sensivel',
    },
  ),
  // Interface com sistema de operadora contratado (F8).
  p('operadora.interface.ler', 'Consultar os lotes trocados com o sistema de operadora contratado', [
    GESTOR,
    'operadora-cadastro',
  ]),
  p(
    'operadora.interface.editar',
    'Configurar a interface com o sistema de operadora contratado e reenviar lote',
    [GESTOR],
    { categoria: 'tecnica', criticidade: 'sensivel' },
  ),
  // Portal do prestador (F7) e portais do beneficiário, da contratante e do corretor (C3-027): a permissão nunca vem de
  // usuário interno; vem só dos perfis externos dos portais.
  p(
    'operadora.portal.acessar',
    'Entrar no portal do prestador credenciado, do beneficiário, da empresa contratante ou do corretor',
    [PERFIL_PORTAL_PRESTADOR, ...PERFIS_PORTAIS_OPERADORA],
  ),
];
