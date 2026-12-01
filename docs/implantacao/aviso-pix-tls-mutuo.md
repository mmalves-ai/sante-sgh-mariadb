# Aviso Pix do prestador: TLS mútuo na borda (C2-045)

O prestador Pix avisa o pagamento por `POST {url cadastrada}/pix`, sem sessão. A API recebe em
`POST /api/financeiro/pix/webhook/pix` (rota pública, `apps/api/src/modulos/financeiro/pix-aviso.controller.ts`) e
exige, em produção, duas provas (falha fechada):

1. **TLS mútuo na borda.** O Caddy do cliente publica um endereço próprio para o aviso, pede o certificado do
   prestador e o confere pela cadeia que o prestador indicar. Só então repassa o pedido com o cabeçalho
   `X-Aviso-Pix-Certificado` (que ele apaga quando vem de fora). Sem o cabeçalho, a API responde 401.
2. **Segredo do aviso**, na credencial `segredo-aviso` da entrada `pix` da central de integrações (cofre). Vai na URL
   cadastrada no prestador (`?segredo=`) ou no cabeçalho `X-Aviso-Pix-Segredo`, quando o prestador permitir.

O contexto de gravação sem sessão vem dos parâmetros da mesma entrada: `estabelecimento-aviso` (onde a baixa é
lançada) e `usuario-aviso` (a conta de integração que assina a baixa; precisa de escopo de movimentação nas contas que
recebem o Pix). Sem eles, 503 e a falha aparece na central ("real com falha"). Certificado, cadeia e credenciais vêm
do cliente e do prestador (decisão 53).

Trecho do Caddyfile (modelo; a cadeia e o endereço são do cliente):

```
aviso-pix.{$DOMINIO_CLIENTE} {
	tls {
		client_auth {
			mode require_and_verify
			trust_pool file /etc/caddy/aviso-pix/cadeia-prestador.pem
		}
	}
	log {
		format filter {
			request>uri query {
				replace segredo REDACTED
			}
		}
	}
	@aviso path /api/financeiro/pix/webhook/pix
	handle @aviso {
		reverse_proxy api:3000 {
			header_up -X-Aviso-Pix-Certificado
			header_up X-Aviso-Pix-Certificado {http.request.tls.client.fingerprint}
		}
	}
	handle {
		respond 404
	}
}
```

No endereço principal do sistema, a borda apaga o cabeçalho (`request_header -X-Aviso-Pix-Certificado`), para que só
o endereço com TLS mútuo o possa pôr.

Fora de produção não há borda: o segredo é o do ambiente (`PIX_AVISO_SEGREDO_SIMULADO`); sem ele, a rota responde 404.
