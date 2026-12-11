<script setup lang="ts">
// Atendimentos externos do dia e a requisição de exames. A requisição abre com os exames pelo pedido de exames (tela
// /sadt/pedido, POST /api/sadt/pedidos), com o atendimento já escolhido; aqui fica o protocolo do portal do paciente.
import { SanteBotao } from '@sgh/ui';
import { useQuery } from '@tanstack/vue-query';
import { computed, ref } from 'vue';
import { useI18n } from 'vue-i18n';
import { useRouter } from 'vue-router';
import { usarSessao } from '../../../casca/sessao/sessao.js';
import { emitirProtocolo, listarRequisicoes, novaChave } from '../api-sadt.js';
import ErroSadt from '../componentes/ErroSadt.vue';
import PacienteSadt from '../componentes/PacienteSadt.vue';
import { hojeLocal, usarSadt } from '../usar-sadt.js';

const { t } = useI18n();
const roteador = useRouter();
const { permissoes } = usarSessao();
const data = ref(hojeLocal());
const termo = ref('');
const buscado = ref('');
const { pode } = usarSadt();
const lista = useQuery({
  queryKey: computed(() => ['sadt', 'requisicoes', data.value, buscado.value]),
  queryFn: () => listarRequisicoes(data.value, buscado.value || null),
});
/** A mesma permissão da tela do pedido (rota /sadt/pedido). */
const podePedir = computed(() => permissoes.value.has('sadt.requisicao.criar'));
const podeProtocolo = computed(() => pode('portal', 'protocolo'));
const protocolo = ref<string | null>(null);
const ocupado = ref(false);
const erro = ref<unknown>(null);
function pedir(reg: number): void {
  void roteador.push({ name: 'sadt.pedido', query: { atendimento: String(reg) } });
}
async function gerarProtocolo(reg: number): Promise<void> {
  erro.value = null;
  protocolo.value = null;
  ocupado.value = true;
  try {
    const r = await emitirProtocolo(reg, novaChave('protocolo'));
    protocolo.value = r.protocolo;
  } catch (x) {
    erro.value = x;
  } finally {
    ocupado.value = false;
  }
}
</script>

<template>
  <section class="tela-agenda" aria-labelledby="atd-sadt-titulo" data-testid="tela-sadt-atendimentos">
    <h1 id="atd-sadt-titulo">{{ t('sadt.atendimentos.titulo') }}</h1>
    <p>{{ t('sadt.atendimentos.texto') }}</p>
    <div class="filtros">
      <span class="campo">
        <label for="atd-sadt-data">{{ t('sadt.data') }}</label>
        <input id="atd-sadt-data" v-model="data" type="date" />
      </span>
      <span class="campo">
        <label for="atd-sadt-termo">{{ t('sadt.termo') }}</label>
        <input id="atd-sadt-termo" v-model="termo" type="search" @keyup.enter="buscado = termo" />
      </span>
      <SanteBotao variante="secundario" :rotulo="t('sadt.buscar')" @acionar="buscado = termo" />
    </div>
    <ErroSadt v-if="lista.isError.value" :erro="lista.error.value" />
    <p v-else-if="!lista.data.value" role="status">{{ t('sadt.carregando') }}</p>
    <p v-else-if="lista.data.value.itens.length === 0">{{ t('sadt.nenhum') }}</p>
    <table v-else class="tabela" data-testid="tabela-requisicoes">
      <caption>
        {{
          t('sadt.atendimentos.titulo')
        }}
      </caption>
      <thead>
        <tr>
          <th scope="col">{{ t('sadt.atendimento') }}</th>
          <th scope="col">{{ t('sadt.paciente') }}</th>
          <th scope="col">{{ t('sadt.convenio') }}</th>
          <th scope="col">{{ t('sadt.atendimentos.conta') }}</th>
          <th scope="col">{{ t('sadt.acoes') }}</th>
        </tr>
      </thead>
      <tbody>
        <tr v-for="r in lista.data.value.itens" :key="r.reg" :data-testid="`requisicao-${r.reg}`">
          <td>{{ r.reg }}</td>
          <td><PacienteSadt :paciente="r.paciente" /></td>
          <td>{{ r.convenio.nome }}</td>
          <td>
            {{
              r.conta
                ? `${r.conta.numero} · ${r.exames} ${t('sadt.examesRotulo').toLowerCase()}`
                : t('sadt.atendimentos.semConta')
            }}
          </td>
          <td class="acoes">
            <SanteBotao
              v-if="podePedir"
              variante="secundario"
              :rotulo="t('sadt.atendimentos.abrir')"
              :data-testid="`requisicao-abrir-${r.reg}`"
              @acionar="pedir(r.reg)"
            />
            <SanteBotao
              v-if="podeProtocolo"
              variante="texto"
              :rotulo="t('sadt.atendimentos.protocolo')"
              :desabilitado="ocupado"
              :data-testid="`requisicao-protocolo-${r.reg}`"
              @acionar="gerarProtocolo(r.reg)"
            />
          </td>
        </tr>
      </tbody>
    </table>
    <p v-if="protocolo" role="status" data-testid="requisicao-protocolo">
      {{ t('sadt.atendimentos.protocoloEmitido', { codigo: protocolo }) }}
    </p>
    <ErroSadt v-if="erro" :erro="erro" />
  </section>
</template>

<style src="../../agenda/componentes/estilo-agenda.css"></style>
