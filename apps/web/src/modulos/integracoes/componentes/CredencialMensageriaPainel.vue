<script setup lang="ts">
// C2-023 (08-INTG L133): a credencial da Hal-AI no estabelecimento. Emite (ou troca) o cliente da API de mensageria com
// o usuário técnico (conta de serviço ou de integração, que assina a trilha das gravações da Hal-AI), a chave e o escopo
// das mensagens ao paciente. O identificador e a chave aparecem UMA vez, logo depois da emissão; a lista mostra só o
// prefixo do resumo da chave ativa. Trocar a chave revoga a anterior.
import { useQuery, useQueryClient } from '@tanstack/vue-query';
import { reactive, ref } from 'vue';
import { useI18n } from 'vue-i18n';
import MensagemErro from '../../../casca/MensagemErro.vue';
import { emitirCredencialMensageria, lerCredenciaisMensageria } from '../api-comunicacao.js';

const { t } = useI18n({
  useScope: 'local',
  messages: {
    'pt-BR': {
      titulo: 'Credencial da plataforma de mensageria',
      texto:
        'A plataforma entra no sistema por esta credencial para ler os pedidos pendentes e devolver o envio e os retornos. O usuário técnico assina as gravações dela na trilha de auditoria.',
      codigo: 'Código',
      nome: 'Nome',
      usuario: 'Usuário técnico (login de uma conta de serviço ou de integração)',
      emitir: 'Emitir credencial',
      trocar: 'Trocar a chave',
      emitindo: 'Emitindo…',
      vazia: 'Nenhuma credencial de mensageria neste estabelecimento.',
      identificador: 'Identificador do cliente',
      chave: 'Chave',
      umaVez:
        'Copie agora o identificador e a chave e guarde-os no cofre da plataforma: a chave não será mostrada de novo.',
      situacao: 'Situação',
      prefixo: 'Chave ativa (início do resumo)',
      desde: 'Desde',
      escopo: 'Escopo das mensagens',
      comEscopo: 'vigente',
      semEscopo: 'sem o escopo',
      semChave: 'sem chave ativa',
      fechar: 'Já guardei',
      daRede: 'da rede',
      daRedeDica: 'Credencial da rede: vale para todos os estabelecimentos.',
    },
  },
});

const fila = useQueryClient();
const lista = useQuery({
  queryKey: ['integracoes', 'mensagens', 'credenciais'],
  queryFn: () => lerCredenciaisMensageria(),
});
const f = reactive({ codigo: 'hal-ai', nome: 'Plataforma Hal-AI', usuarioTecnico: '' });
const emitindo = ref(false);
const erro = ref<unknown>(null);
const emitida = ref<{ identificadorCliente: string; segredo: string } | null>(null);

async function emitir(): Promise<void> {
  emitindo.value = true;
  erro.value = null;
  try {
    const r = await emitirCredencialMensageria({ ...f });
    emitida.value = { identificadorCliente: r.identificadorCliente, segredo: r.segredo };
    await fila.invalidateQueries({ queryKey: ['integracoes', 'mensagens', 'credenciais'] });
  } catch (e) {
    erro.value = e;
  } finally {
    emitindo.value = false;
  }
}

function trocar(c: { codigo: string; nome: string; usuarioTecnico: string | null }): void {
  f.codigo = c.codigo;
  f.nome = c.nome;
  f.usuarioTecnico = c.usuarioTecnico ?? '';
}
</script>

<template>
  <section class="painel" aria-labelledby="credencial-mensageria-titulo" data-testid="credencial-mensageria">
    <h2 id="credencial-mensageria-titulo">{{ t('titulo') }}</h2>
    <p>{{ t('texto') }}</p>
    <MensagemErro v-if="lista.isError.value" :erro="lista.error.value" />
    <p v-else-if="lista.data.value && !lista.data.value.itens.length" data-testid="credencial-vazia">
      {{ t('vazia') }}
    </p>
    <table v-else-if="lista.data.value" data-testid="credencial-lista">
      <thead>
        <tr>
          <th>{{ t('codigo') }}</th>
          <th>{{ t('identificador') }}</th>
          <th>{{ t('usuario') }}</th>
          <th>{{ t('situacao') }}</th>
          <th>{{ t('prefixo') }}</th>
          <th>{{ t('escopo') }}</th>
          <th></th>
        </tr>
      </thead>
      <tbody>
        <tr v-for="c in lista.data.value.itens" :key="c.id" :data-testid="`credencial-${c.codigo}`">
          <td>
            {{ c.codigo }} — {{ c.nome }}
            <span
              v-if="c.daRede"
              class="selo"
              :title="t('daRedeDica')"
              :data-testid="`credencial-da-rede-${c.codigo}`"
              >{{ t('daRede') }}</span
            >
          </td>
          <td>{{ c.identificadorCliente }}</td>
          <td>{{ c.usuarioTecnico ?? '—' }}</td>
          <td>{{ c.situacao }}</td>
          <td>{{ c.prefixoChave ?? t('semChave') }}</td>
          <td>{{ c.comEscopo ? t('comEscopo') : t('semEscopo') }}</td>
          <td>
            <button type="button" :data-testid="`credencial-trocar-${c.codigo}`" @click="trocar(c)">
              {{ t('trocar') }}
            </button>
          </td>
        </tr>
      </tbody>
    </table>
    <form data-testid="credencial-form" @submit.prevent="emitir">
      <label class="campo"
        >{{ t('codigo') }} <input v-model="f.codigo" required maxlength="30" data-testid="credencial-codigo"
      /></label>
      <label class="campo"
        >{{ t('nome') }} <input v-model="f.nome" required maxlength="150" data-testid="credencial-nome"
      /></label>
      <label class="campo"
        >{{ t('usuario') }}
        <input v-model="f.usuarioTecnico" required maxlength="60" data-testid="credencial-usuario"
      /></label>
      <button type="submit" :disabled="emitindo" data-testid="credencial-emitir">
        {{ emitindo ? t('emitindo') : t('emitir') }}
      </button>
    </form>
    <MensagemErro v-if="erro" :erro="erro" />
    <div v-if="emitida" role="alert" data-testid="credencial-emitida">
      <p>{{ t('umaVez') }}</p>
      <p>
        {{ t('identificador') }}:
        <code data-testid="credencial-identificador">{{ emitida.identificadorCliente }}</code>
      </p>
      <p>
        {{ t('chave') }}: <code data-testid="credencial-segredo">{{ emitida.segredo }}</code>
      </p>
      <button type="button" data-testid="credencial-fechar" @click="emitida = null">{{ t('fechar') }}</button>
    </div>
  </section>
</template>

<style scoped>
.campo {
  display: grid;
  gap: var(--sgh-espaco-1);
  margin-block-end: var(--sgh-espaco-2);
}
.selo {
  display: inline-block;
  margin-inline-start: var(--sgh-espaco-1);
  padding: 0 var(--sgh-espaco-2);
  border: 1px solid var(--sgh-borda);
  border-radius: 999px;
  font-size: var(--sgh-fonte-pequena);
}
</style>
