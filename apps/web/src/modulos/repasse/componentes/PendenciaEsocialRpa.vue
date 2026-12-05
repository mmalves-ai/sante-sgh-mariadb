<script setup lang="ts">
// P10-resto P02: a pendência do RPA no eSocial que a porta lê (rpa.pendencia_esocial): o pagamento desfeito depois do
// S-1210 nunca fica em silêncio na lista dos RPAs. Descartar (o S-1210 gerado não saiu) ou retificar/excluir (já saiu);
// o código desconhecido aparece como veio (nada presumido).
import { computed } from 'vue';
import { useI18n } from 'vue-i18n';

const props = defineProps<{ rpa: number; pendencia?: string | null }>();
const { t } = useI18n();
const texto = computed(() => {
  const p = props.pendencia;
  if (!p) return null;
  return p === 'descartar_s1210' || p === 'retificar_s1210'
    ? t(`repasse.rpa.pendenciasEsocial.${p}`)
    : t('repasse.rpa.pendenciaEsocialOutra', { codigo: p });
});
</script>

<template>
  <small v-if="texto" class="secundario" role="status" :data-testid="`rp-pendencia-esocial-${rpa}`">
    <br />{{ texto }}
  </small>
</template>
