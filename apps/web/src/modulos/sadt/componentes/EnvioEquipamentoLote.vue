<script setup lang="ts">
// Envio do lote da bancada ao equipamento do laboratório (F3.5, 05-SADT linha 13, C3-004). Dentro do lote do mapa de
// trabalho: o analista escolhe a interface (só as ativas que enviam lista de trabalho) e envia os exames a processar e
// a repetir; o servidor põe uma mensagem por amostra na fila de saída com os códigos do de-para e devolve os exames que
// ficaram fora por falta de código, que a tela avisa pelo nome. Sem permissão de ler as interfaces, o bloco não
// aparece. As recusas (interface inativa, de mão única, nenhum exame com código) vêm do domínio pela API.
import { SanteBotao, SanteSelecao } from '@sgh/ui';
import { useQuery, useQueryClient } from '@tanstack/vue-query';
import { computed, ref } from 'vue';
import { useI18n } from 'vue-i18n';
import {
  enviarPedidoEquipamento,
  listarInterfacesEquipamento,
} from '../../integracoes/api-interfaces-equipamento.js';
import { novaChave } from '../api-sadt.js';
import type { LoteDeTrabalho } from '../api-lote-trabalho.js';
import { examesAEnviar, interfacesQueEnviam, nomesSemDePara } from '../envio-equipamento.js';
import ErroSadt from './ErroSadt.vue';

const props = defineProps<{ lote: LoteDeTrabalho }>();
const { t } = useI18n();
const cliente = useQueryClient();
const interfaces = useQuery({
  queryKey: ['sadt', 'interfaces-equipamento'],
  queryFn: listarInterfacesEquipamento,
  retry: false,
});
const elegiveis = computed(() => interfacesQueEnviam(interfaces.data.value ?? []));
const opcoes = computed(() => [{ valor: 0, rotulo: t('sadt.lote.equipamento.escolha') }, ...elegiveis.value]);
const escolhida = ref(0);
const aEnviar = computed(() => examesAEnviar(props.lote.itens));
const ocupado = ref(false);
const erro = ref<unknown>(null);
const mensagem = ref<string | null>(null);
const aviso = ref<string | null>(null);

async function enviarAoEquipamento(): Promise<void> {
  ocupado.value = true;
  erro.value = null;
  mensagem.value = null;
  aviso.value = null;
  try {
    const r = await enviarPedidoEquipamento(escolhida.value, aEnviar.value, novaChave('lote-equipamento'));
    mensagem.value = t('sadt.lote.equipamento.enviadoOk', {
      n: r.enviados,
      numero: props.lote.numero,
      mensagens: r.mensagens.length,
    });
    const fora = nomesSemDePara(props.lote.itens, r.semDePara);
    if (fora.length > 0) aviso.value = t('sadt.lote.equipamento.semDePara', { nomes: fora.join(', ') });
    await cliente.invalidateQueries({ queryKey: ['sadt', 'interfaces-equipamento'] });
  } catch (e) {
    erro.value = e;
  } finally {
    ocupado.value = false;
  }
}
</script>

<template>
  <div v-if="interfaces.isSuccess.value" class="envio-equipamento" data-testid="lote-equipamento">
    <p v-if="elegiveis.length === 0" class="secundario" data-testid="lote-equipamento-nenhuma">
      {{ t('sadt.lote.equipamento.nenhumaInterface') }}
    </p>
    <template v-else>
      <SanteSelecao
        v-model="escolhida"
        :rotulo="t('sadt.lote.equipamento.interface')"
        :opcoes="opcoes"
        data-testid="lote-equipamento-interface"
      />
      <SanteBotao
        :rotulo="t('sadt.lote.equipamento.enviar')"
        :desabilitado="ocupado || escolhida === 0 || aEnviar.length === 0"
        :title="
          aEnviar.length === 0
            ? t('sadt.lote.equipamento.nadaAEnviar')
            : t('sadt.lote.equipamento.enviarDica')
        "
        data-testid="lote-equipamento-enviar"
        @acionar="enviarAoEquipamento()"
      />
    </template>
    <p v-if="mensagem" role="status" data-testid="lote-equipamento-mensagem">{{ mensagem }}</p>
    <p v-if="aviso" role="status" class="secundario" data-testid="lote-equipamento-aviso">{{ aviso }}</p>
    <ErroSadt v-if="erro" :erro="erro" />
  </div>
</template>
