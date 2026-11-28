#!/usr/bin/env bash
# Uso: tools/obra/rede-estavel.sh. Sai 0 se nenhum contêiner da máquina está em laço de reinício; senão lista os
# culpados e sai 1. Roda antes do E2E (e2e-vm.sh e ci-sim.sh).
#
# Causa medida (e2e-estavel, 28/11/2026): o @jornada falhava às vezes com uma tela que não aparecia depois do
# page.goto ('campo-login', 'dia-data', h1 da grade). O trace da falha mostra 351 a 375 pedidos do servidor de
# desenvolvimento do web abortados no MESMO décimo de segundo com net::ERR_NETWORK_CHANGED, e a página fica sem
# os módulos (em branco). O instante bate com o 'die' de um contêiner de outro projeto em laço de reinício
# (restart unless-stopped, 7144 reinícios, um a cada ~67 s): a saída dele tira a interface virtual da ponte, o
# Chrome no Linux recebe a mudança de rede pelo netlink e derruba todas as conexões, inclusive as do loopback.
# Não há opção do Chrome que ignore isso; o E2E só é confiável com a rede da máquina parada. Este script troca
# a falha intermitente e muda (tempo-limite numa tela qualquer) por uma recusa com o nome do contêiner.
# Contêiner de outro projeto não é parado por aqui (AGENTS.md): quem decide é o dono.
set -uo pipefail
command -v docker >/dev/null 2>&1 || exit 0
agora=$(date +%s)
achados=""
while read -r id; do
  [[ -n "$id" ]] || continue
  linha=$(docker inspect "$id" --format '{{.Name}}|{{.State.Status}}|{{.RestartCount}}|{{.State.StartedAt}}|{{.HostConfig.RestartPolicy.Name}}|{{index .Config.Labels "com.docker.compose.project.working_dir"}}' 2>/dev/null) || continue
  IFS='|' read -r nome estado reinicios inicio politica pasta <<<"$linha"
  [[ "$politica" == "no" || -z "$politica" ]] && continue
  desde=$(( agora - $(date -d "$inicio" +%s 2>/dev/null || echo 0) ))
  # Em laço: reiniciando agora, ou muitos reinícios com o último há menos de 3 min.
  if [[ "$estado" == "restarting" ]] || { [[ "$reinicios" -ge 5 ]] && [[ "$desde" -lt 180 ]]; }; then
    achados+="  ${nome#/}: estado=$estado reinicios=$reinicios politica=$politica compose=${pasta:-?}"$'\n'
  fi
done < <(docker ps -aq 2>/dev/null)
[[ -z "$achados" ]] && { echo "rede-estavel: nenhum contêiner em laço de reinício"; exit 0; }
echo "rede-estavel: RECUSADO. Contêiner em laço de reinício muda a rede da máquina a cada reinício; o Chrome do E2E" >&2
echo "  aborta os pedidos com net::ERR_NETWORK_CHANGED e a tela não aparece (tools/obra/rede-estavel.sh)." >&2
printf '%s' "$achados" >&2
echo "  Corrija ou pare o contêiner (de outro projeto: só com o dono) e rode de novo." >&2
exit 1
