<script setup lang="ts">
// A escolha do segundo fator da própria conta (família acesso-ligacao): o código do aplicativo autenticador ou o
// código enviado ao e-mail a cada entrada. O servidor exige a senha confirmada há pouco (reautenticação) e o CSRF.
import { SanteAlerta } from '@sgh/ui';
import { computed, onMounted, ref, watch } from 'vue';
import { useI18n } from 'vue-i18n';
import { ErroApi } from '../../../casca/erros/problem-details.js';
import {
  escolherMetodoSegundoFator,
  lerMetodoSegundoFator,
  type MetodoSegundoFatorTela,
} from '../api-acesso-email.js';

const props = defineProps<{
  /** A situação do aplicativo na tela: mudou, o método é lido de novo. */ situacao?: string;
}>();
const { t } = useI18n();
const estado = ref<MetodoSegundoFatorTela | null>(null);
const aviso = ref('');
const erro = ref('');
const ocupado = ref(false);

// O método que a próxima entrada pede: o aplicativo ativo (ou exigido) prevalece sobre a escolha gravada.
const emVigor = computed(() => (estado.value?.aplicativoPrevalece ? 'aplicativo' : estado.value?.metodo));
const soAplicativo = computed(() => !!estado.value?.motivoSoAplicativo);

async function carregar(): Promise<void> {
  estado.value = await lerMetodoSegundoFator().catch(() => null);
}
onMounted(carregar);
watch(
  () => props.situacao,
  (_nova, antes) => {
    if (antes === undefined) return;
    aviso.value = '';
    erro.value = '';
    void carregar();
  },
);

async function escolher(metodo: MetodoSegundoFatorTela['metodo']): Promise<void> {
  if (ocupado.value || !estado.value || estado.value.metodo === metodo) return;
  ocupado.value = true;
  aviso.value = '';
  erro.value = '';
  try {
    estado.value = await escolherMetodoSegundoFator(metodo);
    aviso.value = t('acessoEmail.metodo.salvo');
  } catch (e) {
    erro.value =
      e instanceof ErroApi && e.status === 401
        ? t('acessoEmail.metodo.confirmeSenha')
        : (e instanceof ErroApi ? e.problema?.detail : null) || t('acessoEmail.metodo.erro');
  } finally {
    ocupado.value = false;
  }
}
</script>

<template>
  <section v-if="estado" class="metodo" aria-labelledby="metodo-titulo" data-testid="metodo-segundo-fator">
    <h2 id="metodo-titulo">{{ t('acessoEmail.metodo.titulo') }}</h2>
    <fieldset :disabled="ocupado">
      <label>
        <input
          type="radio"
          name="metodo-segundo-fator"
          value="aplicativo"
          :checked="emVigor === 'aplicativo'"
          data-testid="metodo-aplicativo"
          @change="escolher('aplicativo')"
        />
        {{ t('acessoEmail.metodo.aplicativo') }}
      </label>
      <label>
        <input
          type="radio"
          name="metodo-segundo-fator"
          value="email"
          :checked="emVigor === 'email'"
          :disabled="!estado.emailDisponivel || soAplicativo"
          data-testid="metodo-email"
          @change="escolher('email')"
        />
        {{ t('acessoEmail.metodo.email') }}
      </label>
      <label>
        <input
          type="radio"
          name="metodo-segundo-fator"
          value="dispositivo"
          :checked="emVigor === 'dispositivo'"
          :disabled="soAplicativo"
          data-testid="metodo-dispositivo"
          @change="escolher('dispositivo')"
        />
        {{ t('acessoEmail.metodo.dispositivo') }}
      </label>
    </fieldset>
    <SanteAlerta
      v-if="estado.motivoSoAplicativo"
      variante="info"
      :texto="estado.motivoSoAplicativo"
      data-testid="metodo-so-aplicativo"
    />
    <small>{{ t('acessoEmail.metodo.dispositivoAjuda') }}</small>
    <small>{{
      estado.emailDisponivel ? t('acessoEmail.metodo.ajuda') : t('acessoEmail.metodo.emailIndisponivel')
    }}</small>
    <SanteAlerta v-if="aviso" variante="info" :texto="aviso" anunciar />
    <p v-if="erro" role="alert" data-testid="metodo-erro">{{ erro }}</p>
  </section>
</template>

<style scoped>
.metodo fieldset {
  display: grid;
  gap: var(--sgh-espaco-2);
  border: 0;
  padding: 0;
}
</style>
