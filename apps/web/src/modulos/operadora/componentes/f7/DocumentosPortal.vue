<script setup lang="ts">
// P10 (08-SGO L113, F7): a fila dos documentos exigidos que o prestador envia pelo portal, do lado da operadora (rede
// credenciada: `operadora.prestador.ler` para ver e abrir, `.editar` para decidir). Abrir traz o arquivo pela rota
// interna (só o do estabelecimento da sessão) e mostra num endereço local do navegador; aceitar ou recusar com o motivo
// obrigatório segue a regra do domínio (`analisarDocumentoDoPortal`: só o não analisado é decidido, decidido não volta).
// O servidor confere tudo de novo e grava a trilha na mesma transação.
import { analisarDocumentoDoPortal, type AcaoAnaliseDocumento } from '@sgh/dominio-operadora';
import { SanteBotao, SanteCampoTexto, SanteSelecao } from '@sgh/ui';
import { useQuery, useQueryClient } from '@tanstack/vue-query';
import { computed, onBeforeUnmount, ref } from 'vue';
import { useI18n } from 'vue-i18n';
import { mensagemDoErro } from '../../../../casca/erros/problem-details.js';
import { pode as podeNaSessao } from '../../../../casca/sessao/pode.js';
import {
  analisarDocumentoPortal,
  type DocumentoFila,
  lerArquivoDocumento,
  lerDocumentosPortal,
  SITUACOES_DOCUMENTO_PORTAL,
  type SituacaoDocumentoFila,
} from '../../api-portal-pedidos.js';
import { mensagensDocumentosPortal } from '../../i18n-documentos-portal.js';
import { nomeSeguroDoArquivo, tipoQueAbreNoNavegador } from './arquivo-do-portal.js';

const { t } = useI18n({ useScope: 'local', messages: { 'pt-BR': mensagensDocumentosPortal } });
const { t: tg } = useI18n({ useScope: 'global' });
const textoDoErro = (e: unknown) => mensagemDoErro(e).motivo ?? tg(mensagemDoErro(e).titulo);

const cliente = useQueryClient();
const podeEditar = computed(() => podeNaSessao('operadora.prestador.editar'));
const data = (d: string | null) => (d ? d.slice(0, 10).split('-').reverse().join('/') : '—');

const filtro = ref<SituacaoDocumentoFila | null>('recebido');
const opcoesFiltro = computed(() => [
  { valor: null, rotulo: t('todas') },
  ...SITUACOES_DOCUMENTO_PORTAL.map((s) => ({ valor: s, rotulo: t(`situacoes.${s}`) })),
]);
const documentos = useQuery({
  queryKey: computed(() => ['operadora', 'portal-prestador', 'documentos', filtro.value]),
  queryFn: () => lerDocumentosPortal(filtro.value),
});

const mensagem = ref<string | null>(null);
const erro = ref<string | null>(null);
const gravando = ref(false);

// ── Abrir o arquivo ─────────────────────────────────────────────────────────────────────────
// O arquivo vem de fora: só PDF, PNG e JPEG abrem numa aba; qualquer outro tipo sai como download (octet-stream e
// nome seguro), para que um XML/HTML com script nunca rode na origem do SGH.
const abrindo = ref<number | null>(null);
const aberto = ref<{ id: number; nome: string; url: string; baixar: boolean } | null>(null);
function liberar() {
  if (aberto.value) URL.revokeObjectURL(aberto.value.url);
  aberto.value = null;
}
onBeforeUnmount(liberar);

function baixar(url: string, nome: string): void {
  const a = document.createElement('a');
  a.href = url;
  a.download = nome;
  a.rel = 'noopener';
  a.style.display = 'none';
  document.body.appendChild(a);
  a.click();
  a.remove();
}

async function abrir(d: DocumentoFila): Promise<void> {
  abrindo.value = d.id;
  erro.value = null;
  try {
    const a = await lerArquivoDocumento(d.id);
    const bytes = Uint8Array.from(atob(a.base64), (c) => c.charCodeAt(0));
    const tipo = tipoQueAbreNoNavegador(a.tipoMime);
    const nome = nomeSeguroDoArquivo(a.nome);
    liberar();
    aberto.value = {
      id: d.id,
      nome,
      url: URL.createObjectURL(new Blob([bytes], { type: tipo ?? 'application/octet-stream' })),
      baixar: tipo === null,
    };
    if (tipo === null) baixar(aberto.value.url, nome);
    else window.open(aberto.value.url, '_blank', 'noopener');
  } catch (e) {
    erro.value = textoDoErro(e);
  } finally {
    abrindo.value = null;
  }
}

// ── Aceitar ou recusar ──────────────────────────────────────────────────────────────────────
const decidivel = (d: DocumentoFila) => 'situacao' in analisarDocumentoDoPortal(d.situacao, 'aceitar', null);
const recusando = ref<DocumentoFila | null>(null);
const motivo = ref('');

async function decidir(d: DocumentoFila, acao: AcaoAnaliseDocumento): Promise<void> {
  const m = acao === 'recusar' ? motivo.value.trim() : null;
  const r = analisarDocumentoDoPortal(d.situacao, acao, m);
  erro.value = null;
  mensagem.value = null;
  if ('problema' in r) {
    erro.value = t(`problemas.${r.problema.codigo}`);
    return;
  }
  gravando.value = true;
  try {
    await analisarDocumentoPortal(d.id, d.versao, acao, m);
    mensagem.value = t(acao === 'aceitar' ? 'aceito' : 'recusado', { nome: d.nome });
    recusando.value = null;
    motivo.value = '';
    await cliente.invalidateQueries({ queryKey: ['operadora', 'portal-prestador', 'documentos'] });
  } catch (e) {
    erro.value = textoDoErro(e);
  } finally {
    gravando.value = false;
  }
}
function comecarRecusa(d: DocumentoFila) {
  recusando.value = d;
  motivo.value = '';
}
</script>

<template>
  <section class="bloco" aria-labelledby="pp-op-docs-titulo" data-testid="pp-op-documentos">
    <h2 id="pp-op-docs-titulo">{{ t('titulo') }}</h2>
    <p v-if="mensagem" role="status" data-testid="pp-op-doc-mensagem">{{ mensagem }}</p>
    <p v-if="erro" role="alert" class="erro" data-testid="pp-op-doc-erro">{{ erro }}</p>
    <SanteSelecao
      v-model="filtro"
      :rotulo="t('filtro')"
      :opcoes="opcoesFiltro"
      data-testid="pp-op-doc-filtro"
    />
    <p v-if="documentos.error.value" role="alert" class="erro" data-testid="pp-op-doc-erro-lista">
      {{ textoDoErro(documentos.error.value) }}
    </p>
    <p v-else-if="documentos.isLoading.value" class="secundario">{{ t('carregando') }}</p>
    <p v-else-if="documentos.data.value && documentos.data.value.length === 0" class="secundario">
      {{ t('nenhum') }}
    </p>
    <table v-else-if="documentos.data.value" data-testid="pp-op-lista-documentos">
      <thead>
        <tr>
          <th scope="col">{{ t('documento') }}</th>
          <th scope="col">{{ t('prestador') }}</th>
          <th scope="col">{{ t('arquivo') }}</th>
          <th scope="col">{{ t('situacao') }}</th>
          <th scope="col">{{ t('recebido') }}</th>
          <th scope="col">{{ t('acoes') }}</th>
        </tr>
      </thead>
      <tbody>
        <tr v-for="d in documentos.data.value" :key="d.id" :data-testid="`pp-op-doc-${d.id}`">
          <td>{{ d.regraDescricao ?? t('semRegra') }}</td>
          <td>{{ d.prestadorNome }}</td>
          <td>
            {{ d.nome }}
            <a
              v-if="aberto && aberto.id === d.id"
              :href="aberto.url"
              :target="aberto.baixar ? undefined : '_blank'"
              :download="aberto.baixar ? aberto.nome : undefined"
              rel="noopener"
              :data-testid="`pp-op-doc-link-${d.id}`"
              >{{ t('abrirDeNovo', { nome: aberto.nome }) }}</a
            >
          </td>
          <td>
            {{ t(`situacoes.${d.situacao}`) }}
            <span v-if="d.mensagem" class="secundario"> — {{ d.mensagem }}</span>
          </td>
          <td>{{ data(d.recebidoEm) }}</td>
          <td>
            <div class="acoes">
              <SanteBotao
                variante="texto"
                :rotulo="abrindo === d.id ? t('abrindo') : t('abrir')"
                :desabilitado="abrindo !== null"
                :data-testid="`pp-op-doc-abrir-${d.id}`"
                @acionar="abrir(d)"
              />
              <template v-if="podeEditar && decidivel(d)">
                <SanteBotao
                  variante="texto"
                  :rotulo="t('aceitar')"
                  :desabilitado="gravando"
                  :data-testid="`pp-op-doc-aceitar-${d.id}`"
                  @acionar="decidir(d, 'aceitar')"
                />
                <SanteBotao
                  variante="texto"
                  :rotulo="t('recusar')"
                  :desabilitado="gravando"
                  :data-testid="`pp-op-doc-recusar-${d.id}`"
                  @acionar="comecarRecusa(d)"
                />
              </template>
            </div>
          </td>
        </tr>
      </tbody>
    </table>
    <div v-if="recusando" class="recusa" data-testid="pp-op-doc-recusa">
      <SanteCampoTexto
        id="pp-op-doc-motivo"
        v-model="motivo"
        :rotulo="`${t('motivo')} · ${recusando.nome}`"
        :max-bytes="500"
        obrigatorio
      />
      <SanteBotao
        :rotulo="t('confirmarRecusa')"
        :desabilitado="gravando || motivo.trim() === ''"
        data-testid="pp-op-doc-confirmar-recusa"
        @acionar="decidir(recusando, 'recusar')"
      />
      <SanteBotao
        variante="texto"
        :rotulo="t('cancelar')"
        data-testid="pp-op-doc-cancelar"
        @acionar="recusando = null"
      />
    </div>
  </section>
</template>

<style scoped src="../../estilo-operadora.css"></style>
