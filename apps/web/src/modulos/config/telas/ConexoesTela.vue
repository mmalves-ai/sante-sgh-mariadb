<script setup lang="ts">
// "Conexões e avisos de colisão" (config.conexao.ler; só leitura): as conexões deste sistema por estabelecimento, as
// do banco por sistema (quando a conta permite ver), as transações acima do limite, as esperas por trava e os avisos
// de colisão (409 de versão e trava ocupada) por operação.
import type { PainelConexoes } from '@sgh/contratos';
import { onMounted, ref } from 'vue';
import { useI18n } from 'vue-i18n';
import { buscarPainelConexoes, totalColisoes } from '../api.js';
import SaudeVigia from '../../internacao/componentes/SaudeVigia.vue';

const { t } = useI18n();
const { t: aqui } = useI18n({
  useScope: 'local',
  messages: {
    'pt-BR': {
      texto:
        'Conexões abertas por estabelecimento e por sistema, transações demoradas, esperas e avisos de colisão (duas pessoas alterando o mesmo registro). Só consulta.',
    },
  },
});
const dados = ref<PainelConexoes | null>(null);
const erro = ref<string | null>(null);

onMounted(async () => {
  try {
    dados.value = await buscarPainelConexoes();
  } catch (e) {
    erro.value = e instanceof Error ? e.message : String(e);
  }
});
</script>

<template>
  <section aria-labelledby="titulo-conexoes">
    <h1 id="titulo-conexoes">{{ t('config.conexoes.titulo') }}</h1>
    <p>{{ aqui('texto') }}</p>
    <p v-if="erro" role="alert">{{ t('config.conexoes.erro', { erro }) }}</p>
    <template v-if="dados">
      <table data-testid="tabela-pools">
        <caption>
          {{
            t('config.conexoes.pools')
          }}
        </caption>
        <thead>
          <tr>
            <th scope="col">{{ t('config.conexoes.estabelecimento') }}</th>
            <th scope="col">{{ t('config.conexoes.abertas') }}</th>
            <th scope="col">{{ t('config.conexoes.livres') }}</th>
            <th scope="col">{{ t('config.conexoes.emUso') }}</th>
            <th scope="col">{{ t('config.conexoes.esperando') }}</th>
            <th scope="col">{{ t('config.conexoes.contaDev') }}</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="p in dados.pools" :key="p.estabelecimento">
            <td>{{ p.estabelecimento }}</td>
            <td>{{ p.abertas }}</td>
            <td>{{ p.livres }}</td>
            <td>{{ p.emUso }}</td>
            <td>{{ p.esperando }}</td>
            <td>{{ p.sysdbaDev ? t('config.conexoes.sim') : t('config.conexoes.nao') }}</td>
          </tr>
        </tbody>
      </table>
      <section
        v-for="(c, e) in dados.coletas"
        :key="e"
        :aria-label="`${t('config.conexoes.porSistema')} ${e}`"
      >
        <h2>{{ t('config.conexoes.porSistema') }}: {{ e }}</h2>
        <p v-if="!c">{{ t('config.conexoes.indisponivel') }}</p>
        <template v-else>
          <table>
            <caption>
              {{
                t('config.conexoes.porSistema')
              }}
              {{
                e
              }}
            </caption>
            <thead>
              <tr>
                <th scope="col">{{ t('config.conexoes.sistema') }}</th>
                <th scope="col">{{ t('config.conexoes.abertas') }}</th>
                <th scope="col">{{ t('config.conexoes.transacoes') }}</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="s in c.porSistema" :key="s.sistema">
                <td>{{ s.sistema }}</td>
                <td>{{ s.conexoes }}</td>
                <td>{{ s.transacoes }}</td>
              </tr>
            </tbody>
          </table>
          <p>
            {{
              t('config.conexoes.resumoColeta', {
                acima: c.transacoesAcimaDoLimite,
                esperas: c.esperasPorTrava,
              })
            }}
          </p>
        </template>
      </section>
      <h2>{{ t('config.conexoes.colisoes') }}</h2>
      <p v-if="dados.colisoes.length === 0">{{ t('config.conexoes.semColisoes') }}</p>
      <table v-else data-testid="tabela-colisoes">
        <caption>
          {{
            t('config.conexoes.colisoes')
          }}
        </caption>
        <thead>
          <tr>
            <th scope="col">{{ t('config.gravacao.operacao') }}</th>
            <th scope="col">{{ t('config.conexoes.estabelecimento') }}</th>
            <th scope="col">{{ t('config.conexoes.total') }}</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="x in dados.colisoes" :key="`${x.operacao}-${x.estabelecimento}`">
            <td>{{ x.operacao }}</td>
            <td>{{ x.estabelecimento }}</td>
            <td>{{ totalColisoes(x.porHora) }}</td>
          </tr>
        </tbody>
      </table>
      <p v-if="dados.limitacao">{{ dados.limitacao }}</p>
    </template>
    <!-- M16: saúde do vigia de mudanças (canais, atraso, consultas por ciclo). -->
    <SaudeVigia />
  </section>
</template>
