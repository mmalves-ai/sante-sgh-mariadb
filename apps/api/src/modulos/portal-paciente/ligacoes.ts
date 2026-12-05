// Ligações do portal do paciente com os outros módulos (W0-10, M1 e M3), refeitas na montagem por módulos (F2.2):
//   - o pacote de portabilidade FHIR/IPS: a identificação pelo cadastro, o estabelecimento pela identificação da SBIS e o
//     resumo clínico pelos leitores do PEP (problemas vigentes, alergias e os medicamentos da última prescrição do
//     atendimento mais recente). Sem ela, a portabilidade atendida nunca libera o pacote (503 portabilidade-indisponivel);
//   - na sessão sintética (memória), a área de privacidade vê e trata os pedidos abertos pelo portal, e a ouvidoria
//     interna recebe as manifestações do portal (a mesma linha nas duas telas, como no banco);
//   - o PDF assinado dos documentos do titular (download e pacote IPS), pela emissão do módulo de assinatura (global).
import type { MedicamentoIps } from '@sgh/dominio-integracao';
import { rtfParaTexto, textoCorrido } from '@sgh/dominio-pep';
import { ErroProblema } from '../../problema.filter.js';
import { estadoM10Sintetico } from '../administracao/fonte-memoria.js';
import type { PortaSbis } from '../administracao/sbis/porta.js';
import type { ServicoAssinaturaDocumentos } from '../assinatura/aplicacao/documentos.js';
import type { PortaCadastro } from '../cadastro/porta.js';
import type { PortaDocumentos } from '../pep/documentos-porta.js';
import type { ServicoDocumentos } from '../pep/documentos-servico.js';
import type { PortaProntuario } from '../pep/porta.js';
import type { PortaPrescricao } from '../pep/prescricao-porta.js';
import { gestaoQualidadeSintetica } from '../qualidade/porta-gestao-memoria.js';
import type { FonteDadosIps, GeradorPdfAssinado, LeitorProntuarioCopia } from './aplicacao/servico.js';
import type { PortaPortalPaciente } from './porta.js';
import { PortaPortalMemoria } from './porta-memoria.js';

export interface LeitoresIps {
  readonly porta: PortaPortalPaciente;
  readonly cadastro: PortaCadastro;
  readonly sbis: PortaSbis | null;
  readonly documentos: PortaDocumentos;
  readonly servicoDocumentos: ServicoDocumentos;
  readonly prescricao: PortaPrescricao;
  readonly produto: string;
}

const data = (t: string | null | undefined): Date | null =>
  t ? new Date(t.length === 10 ? `${t}T00:00:00Z` : t) : null;

/** Os dados do titular para o pacote FHIR/IPS, pelos leitores do cadastro, da SBIS e do PEP. */
export function fonteIpsDosLeitores(l: LeitoresIps): FonteDadosIps {
  return async (cp, paciente) => {
    const c = await l.porta.contexto(cp);
    const [p] = await l.cadastro.lerPacientes(c, [paciente]);
    if (!p)
      throw new ErroProblema('nao-encontrado', 404, 'Paciente não encontrado', 'Paciente não encontrado.');
    const est = l.sbis ? await l.sbis.identificacao(c.hospital).catch(() => null) : null;
    const [problemas, alergias, atendimentos] = await Promise.all([
      l.servicoDocumentos.problemas(c, paciente),
      l.documentos.alergias(c, paciente),
      l.prescricao.atendimentos(c, paciente),
    ]);
    const medicamentos: MedicamentoIps[] = [];
    const at = atendimentos[0];
    const ultima = at
      ? (await l.prescricao.prescricoes(c, at.id)).filter((x) => x.dataHora).at(-1)
      : undefined;
    if (ultima) {
      const desde = data(ultima.inicio ?? ultima.dataHora) ?? new Date(0);
      const ativa = ultima.suspensaoEm === null && (ultima.fim === null || new Date(ultima.fim) > new Date());
      for (const i of await l.prescricao.itens(c, ultima.id)) {
        if (i.detalhe.tipo !== 'medicamento') continue;
        const d = i.detalhe;
        medicamentos.push({
          id: String(i.id),
          descricao: d.produtoNome ?? `Medicamento ${d.produto ?? d.id}`,
          posologia:
            [d.dose !== null ? `${d.dose} ${d.unidade ?? ''}`.trim() : null, i.via, i.frequenciaNome]
              .filter(Boolean)
              .join(' · ') || null,
          desde,
          ativo: ativa,
        });
      }
    }
    return {
      paciente: {
        id: p.id,
        cpf: p.cpf,
        cns: p.cns,
        nome: p.nome,
        nascimento: data(p.nascimento),
        sexo: p.sexo,
      },
      estabelecimento: {
        cnes: est?.cnes ?? '0',
        cnpj: est?.cnpj ?? null,
        nome: est?.nome ?? l.produto,
        apelido: c.hospital,
        cidade: '',
        uf: '',
      },
      problemas: problemas
        .filter((x) => x.situacao !== 'descartado')
        .map((x) => ({
          id: String(x.id),
          descricao: x.descricao,
          cid10: x.cid,
          desde: data(x.inicio),
          ativo: x.situacao === 'ativo',
        })),
      alergias: alergias
        .filter((x) => x.ativa)
        .map((x) => ({ id: String(x.id), descricao: x.agente, reacao: null, critica: false })),
      medicamentos,
    };
  };
}

/** Teto de registros do prontuário por cópia (os mais antigos ficam para outra cópia). */
export const TETO_REGISTROS_COPIA = 500;

/**
 * W0-10 (M2): o texto dos registros do prontuário na cópia pedida pelo portal, pelo leitor do PEP (o mesmo da tela, com a
 * mesma visibilidade do prontuário restrito), no estabelecimento da sessão do titular.
 */
export function leitorProntuarioCopia(
  porta: PortaPortalPaciente,
  prontuario: PortaProntuario,
): LeitorProntuarioCopia {
  return async (cp, paciente) => {
    const c = await porta.contexto(cp);
    const r = await prontuario.textos(c, paciente, {}, TETO_REGISTROS_COPIA);
    const linhas = r.registros.map((x) => {
      let texto: string;
      try {
        texto = x.rtf ? textoCorrido(rtfParaTexto(x.rtf)) : '';
      } catch {
        texto = '(texto formatado ilegível)';
      }
      return `${(x.dataHora ?? '').replace('T', ' ').slice(0, 16)} · ${x.modelo ?? 'Registro'}: ${texto}`;
    });
    if (r.truncado)
      linhas.push(
        `(os registros mais antigos ficam para outra cópia: teto de ${TETO_REGISTROS_COPIA} por cópia)`,
      );
    return [{ titulo: 'Registros do prontuário', linhas: linhas.length ? linhas : ['Nenhum registro.'] }];
  };
}

/**
 * W0-10: o PDF assinado (ICP-Brasil) dos documentos do titular, pela emissão do módulo de assinatura. Sem ela, nulo: o
 * portal segue sem o arquivo (temPdf falso, pacote IPS sem os PDFs), sem erro.
 */
export function geradorPdfAssinado(
  emissao: Pick<ServicoAssinaturaDocumentos, 'gerarPdfAssinado'> | null,
): GeradorPdfAssinado | null {
  return emissao ? (c, assinatura) => emissao.gerarPdfAssinado(c, assinatura) : null;
}

/** Sessão sintética: os pedidos do portal na privacidade e as manifestações do portal na ouvidoria interna. */
export function ligarPortalSintetico(porta: PortaPortalPaciente): void {
  if (!(porta instanceof PortaPortalMemoria)) return;
  estadoM10Sintetico().pedidosDoPortal = porta.pedidosParaPrivacidade();
  porta.ouvidoriaInterna ??= gestaoQualidadeSintetica().ouvidoriaDoPortal();
}
