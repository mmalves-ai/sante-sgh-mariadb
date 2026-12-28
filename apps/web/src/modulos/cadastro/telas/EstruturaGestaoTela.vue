<script setup lang="ts">
// Estrutura do estabelecimento (F3.1, 02-CAD linhas 26 e 27): dados do estabelecimento, unidades assistenciais e
// setores com os ramais, numa tela só por abas. O setor é editado com os ramais no mesmo formulário (uma gravação);
// a árvore mostra o superior; o CNPJ e a regra "lança na conta exige centro de custo" são conferidos na hora.
// Inativar pede motivo e nunca apaga. A recusa da API aparece junto do formulário.
import { SanteBotao, SanteSelecao } from '@sgh/ui';
import { useQuery, useQueryClient } from '@tanstack/vue-query';
import { computed, ref, watch } from 'vue';
import { useI18n } from 'vue-i18n';
import { tipoDoProblema } from '@sgh/contratos';
import MensagemErro from '../../../casca/MensagemErro.vue';
import IdentidadeLogotipos from '../componentes/IdentidadeLogotipos.vue';
import IdentidadeMantenedora from '../componentes/IdentidadeMantenedora.vue';
import { ErroApi } from '../../../casca/erros/problem-details.js';
import {
  alterarEstabelecimento,
  buscarProfissionais,
  type Corpo,
  gravarSetor,
  gravarUnidade,
  lerEstrutura,
  type Opcao,
  type Ramal,
  type Setor,
  situacaoSetor,
  situacaoUnidade,
  type Unidade,
} from '../api-estrutura.js';

const { t, te } = useI18n();
const cliente = useQueryClient();
const consulta = useQuery({ queryKey: ['cadastro', 'estrutura-gestao'], queryFn: lerEstrutura });
const dados = computed(() => consulta.data.value);
const aba = ref<'estabelecimento' | 'unidades' | 'setores' | 'logotipos' | 'mantenedora'>('estabelecimento');
const erro = ref<unknown>(null);
const ok = ref(false);
/**
 * O que resolver antes, com TODOS os motivos da recusa de uma vez (setor com subordinados, leitos ativos e paciente
 * no leito aparece com os três). A mensagem vem da API (`regras`, a mesma fonte dos códigos); sem ela, vale o texto
 * da tela pelo código, depois o detalhe da recusa e, por fim, um texto de reserva: a recusa nunca fica sem motivo.
 */
const recusas = computed<string[]>(() => {
  const p = erro.value instanceof ErroApi ? erro.value.problema : null;
  if (!p || tipoDoProblema(p) !== 'recusa-de-negocio') return [];
  const doCodigo = (codigo: string | undefined): string | null => {
    const chave = `estruturaGestao.recusas.${codigo}`;
    return codigo && te(chave) ? t(chave) : null;
  };
  const lista = (p.regras ?? []).map((r) => r.mensagem.trim() || doCodigo(r.codigo) || '').filter(Boolean);
  if (lista.length) return [...new Set(lista)];
  return [doCodigo(p.codigo) ?? (p.detail?.trim() || t('estruturaGestao.recusas.reserva'))];
});

async function fazer(fn: () => Promise<unknown>, depois?: () => void): Promise<void> {
  erro.value = null;
  ok.value = false;
  try {
    await fn();
    ok.value = true;
    depois?.();
    await cliente.invalidateQueries({ queryKey: ['cadastro', 'estrutura-gestao'] });
  } catch (e) {
    erro.value = e;
  }
}

// Validação na hora (a mesma regra do domínio volta da API se passar).
function cnpjConfere(c: string): boolean {
  if (!/^\d{14}$/.test(c) || /^(\d)\1{13}$/.test(c)) return false;
  const dv = (b: string) => {
    let s = 0;
    let p = b.length - 7;
    for (const x of b) {
      s += Number(x) * p;
      p = p === 2 ? 9 : p - 1;
    }
    const r = s % 11;
    return r < 2 ? 0 : 11 - r;
  };
  const d1 = dv(c.slice(0, 12));
  return c.endsWith(`${d1}${dv(c.slice(0, 12) + d1)}`);
}
const so = (v: unknown) => String(v ?? '').replace(/\D+/g, '');

// ── Estabelecimento ──
const est = ref<Corpo>({});
watch(dados, (d) => d && (est.value = { ...d.estabelecimento }), { immediate: true });
const cnpjRuim = computed(() => so(est.value['cnpj']) !== '' && !cnpjConfere(so(est.value['cnpj'])));
const CAMPOS_EST = [
  'razaoSocial',
  'nomeFantasia',
  'cnpj',
  'inscricaoEstadual',
  'inscricaoMunicipal',
  'cnes',
  'cep',
  'logradouro',
  'numero',
  'complemento',
  'bairro',
  'telefone',
  'email',
  'site',
] as const;

// ── Unidades ──
const tiposUnidade = [
  'ambulatorio',
  'pronto_atendimento',
  'internacao',
  'diagnostico',
  'centro_cirurgico',
  'hospital_dia',
  'atencao_domiciliar',
  'outra',
];
const unidade = ref<Corpo | null>(null);
const novaUnidade = (): Corpo => ({ id: null, codigo: '', nome: '', tipo: 'ambulatorio', ativo: true });
const motivo = ref('');
const dataSituacao = ref('');

// ── Setores ──
const tiposSetor = ['assistencial', 'apoio_diagnostico', 'apoio_tecnico', 'administrativo', 'logistico'];
const setor = ref<(Corpo & { ramais: Ramal[] }) | null>(null);
const novoSetor = () => ({
  id: null,
  codigo: '',
  nome: '',
  tipo: 'assistencial',
  superior: null,
  unidade: null,
  centroCusto: null,
  responsavel: null,
  responsavelNome: '',
  ramais: [] as Ramal[],
});
const editarSetor = (s: Setor) => (setor.value = { ...s, ramais: s.ramais.map((r) => ({ ...r })) });
const semCentroCusto = computed(
  () =>
    !!setor.value &&
    (setor.value['aceitaLancamentoConta'] === true || setor.value['producaoFaturada'] === true) &&
    !setor.value['centroCusto'],
);
const termo = ref('');
const achados = ref<Opcao[]>([]);
watch(termo, async (x) => {
  achados.value = x.trim().length >= 3 ? await buscarProfissionais(x.trim()).catch(() => []) : [];
});
function marcarUnico(campo: 'principal' | 'responsavel', i: number): void {
  if (!setor.value) return;
  setor.value.ramais.forEach((r, j) => {
    if (j !== i) r[campo] = false;
  });
}
/** Árvore: cada setor com o nível (recuo) pelo superior. */
const arvore = computed(() => {
  const s = dados.value?.setores ?? [];
  const filhos = (p: number | null): Setor[] => s.filter((x) => x.superior === p);
  const saida: { s: Setor; nivel: number }[] = [];
  const andar = (p: number | null, nivel: number, vistos: Set<number>) => {
    for (const x of filhos(p)) {
      if (vistos.has(x.id)) continue;
      vistos.add(x.id);
      saida.push({ s: x, nivel });
      andar(x.id, nivel + 1, vistos);
    }
  };
  const vistos = new Set<number>();
  andar(null, 0, vistos);
  for (const x of s) if (!vistos.has(x.id)) saida.push({ s: x, nivel: 0 });
  return saida;
});
const nomeUnidade = (id: number | null) =>
  dados.value?.unidades.find((u: Unidade) => u.id === id)?.nome ?? '—';
</script>

<template>
  <section class="tela" aria-labelledby="estrutura-gestao-titulo">
    <h1 id="estrutura-gestao-titulo">{{ t('estruturaGestao.estabelecimento.titulo') }}</h1>
    <div class="abas" role="tablist">
      <button
        v-for="a in ['estabelecimento', 'unidades', 'setores'] as const"
        :key="a"
        type="button"
        role="tab"
        :aria-selected="aba === a"
        :data-testid="`aba-${a}`"
        @click="aba = a"
      >
        {{ t(`estruturaGestao.abas.${a}`) }}
      </button>
      <!-- F3.1 (02-CAD linha 26): logotipos e mantenedora, cada um com a sua leitura e as suas mensagens. -->
      <button
        v-for="a in ['logotipos', 'mantenedora'] as const"
        :key="a"
        type="button"
        role="tab"
        :aria-selected="aba === a"
        :data-testid="`aba-${a}`"
        @click="((aba = a), (erro = null), (ok = false))"
      >
        {{ t(`identidadeEstabelecimento.abas.${a}`) }}
      </button>
    </div>
    <MensagemErro v-if="consulta.isError.value" :erro="consulta.error.value" />
    <MensagemErro v-if="erro" :erro="erro" />
    <!-- O papel de alerta fica no invólucro: na própria lista ele apagava a semântica de lista dos itens (axe listitem). -->
    <div v-if="recusas.length" role="alert" data-testid="recusa-motivo">
      <ul class="recusas">
        <li v-for="r in recusas" :key="r">{{ r }}</li>
      </ul>
    </div>
    <p v-if="ok" role="status" data-testid="gravado">{{ t('estruturaGestao.comum.gravado') }}</p>
    <IdentidadeLogotipos v-if="aba === 'logotipos'" />
    <IdentidadeMantenedora v-else-if="aba === 'mantenedora'" />
    <p v-else-if="consulta.isPending.value">{{ t('estruturaGestao.comum.carregando') }}</p>

    <template v-else-if="dados">
      <!-- Estabelecimento -->
      <form
        v-if="aba === 'estabelecimento'"
        class="grade"
        @submit.prevent="fazer(() => alterarEstabelecimento(est))"
      >
        <label v-for="c in CAMPOS_EST" :key="c">
          {{ t(`estruturaGestao.estabelecimento.${c}`) }}
          <input v-model="est[c] as string" :name="c" :aria-invalid="c === 'cnpj' && cnpjRuim" />
          <small v-if="c === 'cnpj' && cnpjRuim" class="aviso">{{
            t('estruturaGestao.estabelecimento.cnpjNaoConfere')
          }}</small>
        </label>
        <SanteSelecao
          v-for="c in ['tipo', 'porte', 'esfera'] as const"
          :key="c"
          v-model="est[c] as number | null"
          :rotulo="t(`estruturaGestao.estabelecimento.${c}`)"
          :opcoes="[
            { valor: null, rotulo: t('estruturaGestao.comum.escolha') },
            ...dados.opcoes[c === 'tipo' ? 'tipos' : c === 'porte' ? 'portes' : 'esferas'].map((o) => ({
              valor: o.id,
              rotulo: o.nome,
            })),
          ]"
        />
        <label v-for="c in ['inicioAtividade', 'fimAtividade'] as const" :key="c">
          {{ t(`estruturaGestao.estabelecimento.${c}`) }}
          <input v-model="est[c] as string" type="date" :name="c" />
        </label>
        <label class="marca"
          ><input v-model="est['hospitalDia']" type="checkbox" />
          {{ t('estruturaGestao.estabelecimento.hospitalDia') }}</label
        >
        <SanteBotao
          tipo="submit"
          :rotulo="t('estruturaGestao.comum.gravar')"
          :desabilitado="cnpjRuim"
          data-testid="gravar-estabelecimento"
        />
      </form>

      <!-- Unidades -->
      <div v-else-if="aba === 'unidades'">
        <SanteBotao
          :rotulo="t('estruturaGestao.comum.novo')"
          data-testid="nova-unidade"
          @acionar="unidade = novaUnidade()"
        />
        <table>
          <tbody>
            <tr v-for="u in dados.unidades" :key="u.id" :data-testid="`unidade-${u.codigo}`">
              <td>{{ u.codigo }}</td>
              <td>{{ u.nome }}</td>
              <td>{{ t(`estruturaGestao.unidade.tipos.${u.tipo}`) }}</td>
              <td>{{ u.ativo ? t('estruturaGestao.comum.ativo') : t('estruturaGestao.comum.inativo') }}</td>
              <td>
                <button type="button" @click="unidade = { ...u }">
                  {{ t('estruturaGestao.comum.editar') }}
                </button>
              </td>
            </tr>
          </tbody>
        </table>
        <form
          v-if="unidade"
          class="grade"
          @submit.prevent="
            fazer(
              () => gravarUnidade(unidade!['id'] as number | null, unidade!),
              () => (unidade = null),
            )
          "
        >
          <label
            v-for="c in [
              'codigo',
              'nome',
              'nomeCompleto',
              'sigla',
              'cnes',
              'cnpj',
              'cep',
              'telefone',
            ] as const"
            :key="c"
          >
            {{
              c in { codigo: 1, nome: 1, nomeCompleto: 1, sigla: 1 }
                ? t(`estruturaGestao.unidade.${c}`)
                : t(`estruturaGestao.estabelecimento.${c}`)
            }}
            <input v-model="unidade[c] as string" :name="`unidade-${c}`" />
          </label>
          <SanteSelecao
            v-model="unidade['tipo'] as string"
            :rotulo="t('estruturaGestao.unidade.tipo')"
            :opcoes="tiposUnidade.map((x) => ({ valor: x, rotulo: t(`estruturaGestao.unidade.tipos.${x}`) }))"
          />
          <label class="largo">
            {{ t('estruturaGestao.unidade.orientacaoAcesso') }}
            <textarea v-model="unidade['orientacaoAcesso'] as string" rows="2" />
          </label>
          <SanteBotao
            tipo="submit"
            :rotulo="t('estruturaGestao.comum.gravar')"
            data-testid="gravar-unidade"
          />
          <template v-if="unidade['id']">
            <label
              >{{ t('estruturaGestao.comum.motivo') }}<input v-model="motivo" name="motivo-unidade"
            /></label>
            <SanteBotao
              :rotulo="
                unidade['ativo'] ? t('estruturaGestao.comum.inativar') : t('estruturaGestao.comum.reativar')
              "
              :desabilitado="motivo.trim().length < 10"
              @acionar="
                fazer(
                  () =>
                    situacaoUnidade(unidade!['id'] as number, {
                      versao: unidade!['versao'],
                      ativo: !unidade!['ativo'],
                      motivo,
                    }),
                  () => ((unidade = null), (motivo = '')),
                )
              "
            />
          </template>
        </form>
      </div>

      <!-- Setores -->
      <div v-else>
        <SanteBotao
          :rotulo="t('estruturaGestao.comum.novo')"
          data-testid="novo-setor"
          @acionar="setor = novoSetor()"
        />
        <ul class="arvore" data-testid="arvore-setores">
          <li
            v-for="{ s, nivel } in arvore"
            :key="s.id"
            :style="{ paddingLeft: `${nivel * 1.5}rem` }"
            :data-testid="`setor-${s.codigo}`"
          >
            <button type="button" class="link" @click="editarSetor(s)">{{ s.codigo }} — {{ s.nome }}</button>
            <span> · {{ t(`estruturaGestao.setor.tipos.${s.tipo}`) }} · {{ nomeUnidade(s.unidade) }}</span>
            <span v-if="s.ramalPrincipal">{{
              ` · ${t('estruturaGestao.setor.ramal')} ${s.ramalPrincipal}`
            }}</span>
            <span v-if="s.responsavelNome"> · {{ s.responsavelNome }}</span>
            <em v-if="!s.ativo"> · {{ t('estruturaGestao.comum.inativo') }} {{ s.dataInativacao }}</em>
          </li>
        </ul>
        <form
          v-if="setor"
          class="grade"
          @submit.prevent="
            fazer(
              () => gravarSetor(setor!['id'] as number | null, setor!),
              () => (setor = null),
            )
          "
        >
          <label v-for="c in ['codigo', 'nome', 'sigla'] as const" :key="c">
            {{ t(`estruturaGestao.setor.${c}`) }}<input v-model="setor[c] as string" :name="`setor-${c}`" />
          </label>
          <SanteSelecao
            v-model="setor['tipo'] as string"
            :rotulo="t('estruturaGestao.setor.tipo')"
            :opcoes="tiposSetor.map((x) => ({ valor: x, rotulo: t(`estruturaGestao.setor.tipos.${x}`) }))"
          />
          <SanteSelecao
            v-model="setor['superior'] as number | null"
            :rotulo="t('estruturaGestao.setor.superior')"
            :opcoes="[
              { valor: null, rotulo: '—' },
              ...dados.setores
                .filter((y) => y.id !== setor!['id'] && y.ativo)
                .map((x) => ({ valor: x.id, rotulo: x.nome })),
            ]"
          />
          <SanteSelecao
            v-model="setor['unidade'] as number | null"
            :rotulo="t('estruturaGestao.setor.unidade')"
            :opcoes="[
              { valor: null, rotulo: '—' },
              ...dados.unidades.filter((y) => y.ativo).map((x) => ({ valor: x.id, rotulo: x.nome })),
            ]"
          />
          <span>
            <SanteSelecao
              v-model="setor['centroCusto'] as number | null"
              :rotulo="t('estruturaGestao.setor.centroCusto')"
              obrigatorio
              :opcoes="[
                { valor: null, rotulo: '—' },
                ...dados.opcoes.centrosCusto.map((x) => ({ valor: x.id, rotulo: x.nome })),
              ]"
            />
            <small v-if="semCentroCusto" class="aviso">{{
              t('estruturaGestao.setor.precisaCentroCusto')
            }}</small>
          </span>
          <!-- A lista dos achados fica fora do rótulo da busca: dentro dele, o clique na lista voltava o foco ao campo. -->
          <span class="busca-responsavel">
            <label>
              {{ t('estruturaGestao.setor.responsavel') }}
              <input
                v-model="termo"
                :placeholder="(setor['responsavelNome'] as string) || ''"
                name="setor-responsavel"
              />
            </label>
            <SanteSelecao
              v-if="achados.length"
              v-model="setor['responsavel'] as number | null"
              :rotulo="t('estruturaGestao.setor.responsavelAchado')"
              ocultar-rotulo
              data-testid="setor-responsavel-achado"
              :opcoes="achados.map((p) => ({ valor: p.id, rotulo: p.nome }))"
            />
          </span>
          <label v-for="c in ['responsavelInicio', 'responsavelFim'] as const" :key="c">
            {{ t(`estruturaGestao.setor.${c}`)
            }}<input v-model="setor[c] as string" type="date" :name="`setor-${c}`" />
          </label>
          <div
            v-if="((setor['responsaveis'] as Setor['responsaveis'] | undefined) ?? []).length"
            class="historico-responsaveis"
            data-testid="setor-historico-responsaveis"
          >
            <strong>{{ t('estruturaGestao.setor.historicoResponsaveis') }}</strong>
            <ul>
              <li v-for="r in setor['responsaveis'] as Setor['responsaveis']" :key="r.id">
                {{
                  t('estruturaGestao.setor.periodoResponsavel', {
                    nome: r.nome ?? String(r.profissional),
                    inicio: r.inicio,
                    fim: r.fim ?? t('estruturaGestao.setor.semFim'),
                  })
                }}
              </li>
            </ul>
          </div>
          <label
            v-for="c in [
              'podeSolicitarExames',
              'aceitaLancamentoConta',
              'producaoFaturada',
              'exigeProfissionalAgendamento',
              'exigeRecursoAgendamento',
            ] as const"
            :key="c"
            class="marca"
          >
            <input v-model="setor[c]" type="checkbox" :name="`setor-${c}`" />
            {{ t(`estruturaGestao.setor.${c}`) }}
          </label>
          <label v-for="c in ['siglaAgendamento', 'observacaoAgendamento'] as const" :key="c">
            {{ t(`estruturaGestao.setor.${c}`) }}<input v-model="setor[c] as string" :name="`setor-${c}`" />
          </label>
          <fieldset class="largo">
            <legend>{{ t('estruturaGestao.setor.ramais') }}</legend>
            <div v-for="(r, i) in setor.ramais" :key="i" class="ramal">
              <input
                v-model="r.ramal"
                :aria-label="t('estruturaGestao.setor.ramal')"
                inputmode="numeric"
                :name="`ramal-${i}`"
              />
              <input
                v-model="r.contato"
                :aria-label="t('estruturaGestao.setor.contato')"
                :placeholder="t('estruturaGestao.setor.contato')"
              />
              <input
                v-model="r.telefoneExterno"
                :aria-label="t('estruturaGestao.setor.telefoneExterno')"
                :placeholder="t('estruturaGestao.setor.telefoneExterno')"
              />
              <label class="marca"
                ><input
                  v-model="r.principal"
                  type="checkbox"
                  @change="r.principal && marcarUnico('principal', i)"
                />
                {{ t('estruturaGestao.setor.principal') }}</label
              >
              <label class="marca"
                ><input
                  v-model="r.responsavel"
                  type="checkbox"
                  @change="r.responsavel && marcarUnico('responsavel', i)"
                />
                {{ t('estruturaGestao.setor.doResponsavel') }}</label
              >
              <button type="button" @click="setor!.ramais.splice(i, 1)">
                {{ t('estruturaGestao.setor.retirar') }}
              </button>
            </div>
            <button
              type="button"
              data-testid="incluir-ramal"
              @click="
                setor!.ramais.push({
                  id: null,
                  ramal: '',
                  contato: null,
                  principal: setor!.ramais.length === 0,
                  responsavel: false,
                  telefoneExterno: null,
                  observacao: null,
                })
              "
            >
              {{ t('estruturaGestao.setor.incluirRamal') }}
            </button>
          </fieldset>
          <SanteBotao
            tipo="submit"
            :rotulo="t('estruturaGestao.comum.gravar')"
            :desabilitado="semCentroCusto"
            data-testid="gravar-setor"
          />
          <template v-if="setor['id']">
            <label
              >{{ t('estruturaGestao.comum.motivo') }}<input v-model="motivo" name="motivo-setor"
            /></label>
            <label v-if="setor['ativo']"
              >{{ t('estruturaGestao.comum.data') }}<input v-model="dataSituacao" type="date"
            /></label>
            <SanteBotao
              :rotulo="
                setor['ativo'] ? t('estruturaGestao.comum.inativar') : t('estruturaGestao.comum.reativar')
              "
              :desabilitado="motivo.trim().length < 10"
              data-testid="situacao-setor"
              @acionar="
                fazer(
                  () =>
                    situacaoSetor(setor!['id'] as number, {
                      versao: setor!['versao'],
                      ativo: !setor!['ativo'],
                      data: dataSituacao || null,
                      motivo,
                    }),
                  () => ((setor = null), (motivo = '')),
                )
              "
            />
          </template>
        </form>
      </div>
    </template>
  </section>
</template>

<style scoped>
.abas {
  display: flex;
  flex-wrap: wrap;
  gap: var(--sgh-espaco-2);
  margin-bottom: var(--sgh-espaco-3);
}
.abas [aria-selected='true'] {
  font-weight: 700;
  border-bottom: 2px solid currentColor;
}
.grade {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(16rem, 1fr));
  gap: var(--sgh-espaco-2) var(--sgh-espaco-3);
  margin-top: var(--sgh-espaco-3);
}
.grade label {
  display: flex;
  flex-direction: column;
}
.grade .marca {
  flex-direction: row;
  align-items: center;
  gap: var(--sgh-espaco-1);
}
.largo {
  grid-column: 1 / -1;
}
.ramal {
  display: flex;
  flex-wrap: wrap;
  gap: var(--sgh-espaco-2);
  align-items: center;
}
.aviso {
  color: var(--sgh-alerta);
}
/* Campo da busca e a lista dos achados empilhados com folga: colados, o campo ficava abaixo do alvo mínimo (axe target-size). */
.busca-responsavel {
  display: flex;
  flex-direction: column;
  gap: var(--sgh-espaco-2);
}
.busca-responsavel input {
  min-block-size: 1.5rem;
}
.recusas {
  margin: 0;
  padding-left: var(--sgh-espaco-3);
}
.arvore {
  list-style: none;
  padding: 0;
}
.link {
  background: none;
  border: 0;
  text-decoration: underline;
  cursor: pointer;
}
</style>
