<script setup lang="ts">
// Conselhos profissionais e siglas (M11): só consulta. Os conselhos vêm da terminologia oficial da ANS (padrão TISS),
// carregada com o produto; ninguém inclui nem altera por aqui.
import { useQuery } from '@tanstack/vue-query';
import { useI18n } from 'vue-i18n';
import MensagemErro from '../../../casca/MensagemErro.vue';
import { lerSiglas } from '../api-cadastro.js';

const { t } = useI18n();
const siglas = useQuery({ queryKey: ['cadastro', 'siglas'], queryFn: () => lerSiglas() });
</script>

<template>
  <div data-testid="tela-conselhos">
    <section class="tela" aria-labelledby="conselhos-titulo">
      <h1 id="conselhos-titulo">{{ t('cadastro.conselhos.titulo') }}</h1>
      <h2>{{ t('cadastro.conselhos.siglas') }}</h2>
      <MensagemErro v-if="siglas.isError.value" :erro="siglas.error.value" />
      <p v-else-if="!siglas.data.value">{{ t('cadastro.carregando') }}</p>
      <table v-else data-testid="tabela-siglas">
        <thead>
          <tr>
            <th scope="col">{{ t('cadastro.conselhos.conselho') }}</th>
            <th scope="col">{{ t('cadastro.profissionais.sigla') }}</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="s in siglas.data.value.itens" :key="`${s.conselho}-${s.sigla}`">
            <td>{{ s.nome ?? s.conselho }}</td>
            <td>{{ s.sigla }}</td>
          </tr>
        </tbody>
      </table>
    </section>
  </div>
</template>

<style scoped>
table {
  border-collapse: collapse;
  width: 100%;
}
th,
td {
  text-align: left;
  padding: var(--sgh-espaco-1) var(--sgh-espaco-2);
  border-bottom: 1px solid var(--sgh-borda);
}
</style>
