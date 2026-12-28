<script setup lang="ts">
// Endereço digitado: quando o CEP não está no cadastro de CEPs, a pessoa escreve a rua e o bairro nos campos de sempre
// e escolhe aqui o município (o cadastro nacional exige o código dele).
import { useQuery } from '@tanstack/vue-query';
import { SanteCampoTexto, SanteSelecao } from '@sgh/ui';
import { computed, ref, watch } from 'vue';
import { useI18n } from 'vue-i18n';
import MensagemErro from '../../../casca/MensagemErro.vue';
import { lerMunicipiosFicha } from '../api-ficha-complementar.js';

const municipio = defineModel<number | null>({ required: true });
const { t } = useI18n({
  useScope: 'local',
  messages: {
    'pt-BR': {
      aviso:
        'CEP não encontrado no cadastro de CEPs. Confira o CEP; se estiver certo, digite a rua e o bairro e escolha o município.',
      busca: 'Buscar o município (2 letras ou mais)',
      municipio: 'Município',
      escolha: 'Escolha',
      nenhum: 'Nenhum município com este nome.',
    },
  },
});
const termo = ref('');
const municipios = useQuery({
  queryKey: computed(() => ['cadastro', 'ficha-municipios', termo.value.trim()]),
  queryFn: () => lerMunicipiosFicha(termo.value.trim()),
  enabled: computed(() => termo.value.trim().length >= 2),
});
const opcoes = computed(() => [
  { valor: null, rotulo: t('escolha') },
  ...(municipios.data.value ?? []).map((m) => ({ valor: m.id, rotulo: `${m.nome}/${m.uf}` })),
]);
// Outra busca: a escolha que saiu da lista não fica valendo escondida.
watch(opcoes, (o) => {
  if (municipio.value !== null && !o.some((x) => x.valor === municipio.value)) municipio.value = null;
});
</script>

<template>
  <div class="sem-cep" data-testid="endereco-sem-cep">
    <p class="aviso" role="status" data-testid="cep-inexistente">{{ t('aviso') }}</p>
    <SanteCampoTexto
      v-model="termo"
      :rotulo="t('busca')"
      :max-bytes="80"
      data-testid="sem-cep-municipio-busca"
    />
    <MensagemErro v-if="municipios.isError.value" :erro="municipios.error.value" />
    <p v-else-if="municipios.data.value?.length === 0" role="status">{{ t('nenhum') }}</p>
    <SanteSelecao
      id="sem-cep-municipio"
      v-model="municipio"
      obrigatorio
      :rotulo="t('municipio')"
      :opcoes="opcoes"
      data-testid="sem-cep-municipio"
    />
  </div>
</template>

<style scoped>
.sem-cep {
  display: grid;
  gap: var(--sgh-espaco-2);
  min-width: 0;
}
.aviso {
  margin: 0;
}
</style>
