<script setup lang="ts">
// Ficha do usuário > "Profissional de saúde": a ligação da conta com o cadastro do profissional. Sem ela a pessoa entra
// no sistema, mas não assina, não evolui e não prescreve. Ligar e encerrar pedem a senha no diálogo único; encerrar
// pede também o motivo e guarda o histórico. As recusas (outra pessoa, login já ligado) vêm do servidor.
import { useQuery, useQueryClient } from '@tanstack/vue-query';
import { SanteAlerta, SanteBotao, SanteCampoTexto, SanteDialogoGravacao, type PedidoGravacao } from '@sgh/ui';
import { RECUSA_PESSOA_NAO_CONFERIDA } from '@sgh/contratos';
import { computed, nextTick, ref, watch } from 'vue';
import { useI18n } from 'vue-i18n';
import MensagemErro from '../../../casca/MensagemErro.vue';
import { ErroApi } from '../../../casca/erros/problem-details.js';
import {
  buscarProfissionais,
  type CandidatoProfissional,
  encerrarProfissional,
  lerProfissionalDaConta,
  ligarProfissional,
} from '../api-perfis-acesso.js';

const props = defineProps<{ login: string }>();
const emit = defineEmits<{ gravado: [] }>();
const { t } = useI18n({
  useScope: 'local',
  messages: {
    'pt-BR': {
      titulo: 'Profissional de saúde',
      texto:
        'Médico, enfermeiro e outros profissionais só assinam, evoluem e prescrevem com a conta ligada ao cadastro deles.',
      nenhum: 'Esta conta não está ligada a um profissional.',
      ligado: '{nome}{registro}, desde {desde}.',
      buscar: 'Buscar o profissional pelo nome ou pelo número do conselho',
      procurando: 'Procurando…',
      vazio: 'Nenhum profissional ativo encontrado. Cadastre o profissional primeiro.',
      emUso: 'já ligado a {login}',
      ligar: 'Ligar',
      ligarA: 'Ligar a {nome}',
      encerrar: 'Encerrar a ligação',
      dialogoLigar: 'Ligar {login} a {nome}',
      dialogoLigarTexto:
        'A pessoa passa a assinar e a prescrever como este profissional. Confira o nome e o registro.',
      confirmarPessoa: 'É a mesma pessoa: ligar',
      dialogoEncerrar: 'Encerrar a ligação de {login}',
      dialogoEncerrarTexto:
        'A pessoa deixa de assinar e de prescrever. O que ela já assinou continua no prontuário.',
      motivo: 'Motivo',
      feitoLigar: 'Conta ligada ao profissional.',
      feitoEncerrar: 'Ligação encerrada.',
    },
  },
});
const cliente = useQueryClient();
const chave = computed(() => ['adm', 'usuario', props.login, 'profissional']);
const consulta = useQuery({ queryKey: chave, queryFn: () => lerProfissionalDaConta(props.login) });
const atual = computed(() => consulta.data.value?.atual ?? null);
const busca = ref('');
const termo = ref('');
let espera: ReturnType<typeof setTimeout> | undefined;
watch(busca, (v) => {
  clearTimeout(espera);
  espera = setTimeout(() => (termo.value = v.trim()), 300);
});
const candidatos = useQuery({
  queryKey: computed(() => ['adm', 'profissionais-da-conta', props.login, termo.value]),
  queryFn: () => buscarProfissionais(props.login, termo.value),
  enabled: computed(() => termo.value.length >= 2),
});
const dialogo = ref(false);
const pedido = ref<PedidoGravacao | null>(null);
const erro = ref<unknown>(null);
const aviso = ref('');
let ok = '';
const dia = (x: string) => x.split('-').reverse().join('/');
const comRegistro = (r: string | null) => (r ? ` (${r})` : '');

function abrir(p: PedidoGravacao, mensagem: string): void {
  erro.value = null;
  aviso.value = '';
  ok = mensagem;
  pedido.value = p;
  dialogo.value = true;
}
let ligando: CandidatoProfissional | null = null;
/** `alerta`: o servidor não tem CPF para comparar; a pessoa confirma que é a mesma e a confirmação fica no histórico. */
function pedirLigar(c: CandidatoProfissional, alerta?: string): void {
  ligando = c;
  abrir(
    {
      titulo: t('dialogoLigar', { login: props.login, nome: `${c.nome}${comRegistro(c.registro)}` }),
      texto: t('dialogoLigarTexto'),
      senha: true,
      confirmar: alerta ? t('confirmarPessoa') : t('ligar'),
      ...(alerta ? { alerta } : {}),
      gravar: ({ senha }) => ligarProfissional(props.login, c.id, senha, alerta !== undefined),
    },
    t('feitoLigar'),
  );
}
function pedirEncerrar(): void {
  abrir(
    {
      titulo: t('dialogoEncerrar', { login: props.login }),
      texto: t('dialogoEncerrarTexto'),
      motivo: t('motivo'),
      senha: true,
      confirmar: t('encerrar'),
      gravar: ({ motivo, senha }) => encerrarProfissional(props.login, motivo, senha),
    },
    t('feitoEncerrar'),
  );
}
async function falhou(e: unknown): Promise<void> {
  const p = e instanceof ErroApi ? e.problema : null;
  if (ligando && p?.codigo === RECUSA_PESSOA_NAO_CONFERIDA) {
    // O diálogo fecha antes de reabrir, para a senha voltar vazia.
    await nextTick();
    pedirLigar(ligando, p.detail ?? p.title);
  } else erro.value = e;
}
async function concluido(): Promise<void> {
  aviso.value = ok;
  busca.value = '';
  termo.value = '';
  await cliente.invalidateQueries({ queryKey: chave.value });
  await cliente.invalidateQueries({ queryKey: ['adm', 'profissionais-da-conta'] });
  emit('gravado');
}
</script>

<template>
  <section
    v-if="consulta.isError.value || consulta.data.value?.disponivel"
    class="cartao profissional"
    aria-labelledby="ficha-prof-titulo"
    data-testid="ficha-profissional-ligacao"
  >
    <h2 id="ficha-prof-titulo" class="cartao__titulo">{{ t('titulo') }}</h2>
    <p class="nota">{{ t('texto') }}</p>
    <MensagemErro v-if="consulta.isError.value" :erro="consulta.error.value" />
    <MensagemErro v-if="erro" :erro="erro" />
    <SanteAlerta v-if="aviso" :texto="aviso" variante="info" anunciar data-testid="prof-aviso" />
    <div v-if="atual" class="linha">
      <span data-testid="prof-atual">{{
        t('ligado', { nome: atual.nome, registro: comRegistro(atual.registro), desde: dia(atual.desde) })
      }}</span>
      <SanteBotao
        :rotulo="t('encerrar')"
        variante="secundario"
        data-testid="prof-encerrar"
        @acionar="pedirEncerrar"
      />
    </div>
    <template v-else-if="consulta.data.value">
      <p data-testid="prof-nenhum">{{ t('nenhum') }}</p>
      <SanteCampoTexto v-model="busca" :rotulo="t('buscar')" :max-bytes="80" data-testid="prof-busca" />
      <p v-if="candidatos.isFetching.value" role="status">{{ t('procurando') }}</p>
      <MensagemErro v-else-if="candidatos.isError.value" :erro="candidatos.error.value" />
      <p v-else-if="candidatos.data.value?.length === 0" role="status">{{ t('vazio') }}</p>
      <ul v-if="candidatos.data.value?.length" class="lista">
        <li v-for="c in candidatos.data.value" :key="c.id" class="linha">
          <span>{{ c.nome }}{{ comRegistro(c.registro) }}</span>
          <span v-if="c.login" class="nota">{{ t('emUso', { login: c.login }) }}</span>
          <SanteBotao
            v-else
            :rotulo="t('ligar')"
            :aria-label="t('ligarA', { nome: c.nome })"
            variante="secundario"
            :data-testid="`prof-ligar-${c.id}`"
            @acionar="pedirLigar(c)"
          />
        </li>
      </ul>
    </template>
    <SanteDialogoGravacao v-model:visivel="dialogo" :pedido="pedido" @feito="concluido" @falha="falhou" />
  </section>
</template>

<style scoped>
.profissional {
  display: grid;
  gap: var(--sgh-espaco-2);
  min-width: 0;
}
.nota {
  color: var(--sgh-texto-secundario);
  margin: 0;
}
.linha {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: var(--sgh-espaco-2);
}
.lista {
  display: grid;
  gap: var(--sgh-espaco-1);
  list-style: none;
  margin: 0;
  padding: 0;
}
</style>
