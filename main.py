#!/usr/bin/env python3
"""
Ideal Cooler — Agente de Estoque Baixo + Sugestão de Recompra
Consulta a API v2 do Tiny ERP (Olist), identifica produtos com saldo abaixo
do estoque mínimo cadastrado, calcula uma quantidade sugerida de recompra
(estoque_minimo - saldo) e envia um e-mail de relatório.

Variáveis de ambiente esperadas (configuradas no Railway):
  TINY_API_TOKEN   - token da API v2 do Tiny
  GMAIL_USER       - conta remetente (ex: ads.idealcooler@gmail.com)
  GMAIL_APP_PASSWORD - senha de app do Gmail dessa conta
  EMAIL_DESTINO    - destinatário do relatório (ex: compras.idealcooler@gmail.com)
"""

import os
import sys
import time
import smtplib
import requests
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from datetime import datetime

TINY_BASE = "https://api.tiny.com.br/api2"
RATE_DELAY = 0.35  # segundos entre chamadas, respeita limite da API do Tiny


def tiny_get(endpoint, params, token):
    params = dict(params)
    params["token"] = token
    params["formato"] = "json"
    resp = requests.get(f"{TINY_BASE}/{endpoint}", params=params, timeout=30)
    resp.raise_for_status()
    return resp.json().get("retorno", {})


def listar_produtos_ativos(token):
    produtos = []
    pagina = 1
    while True:
        retorno = tiny_get(
            "produtos.pesquisa.php",
            {"situacao": "A", "pesquisa": "", "pagina": pagina},
            token,
        )
        if retorno.get("status") != "OK":
            break
        for item in retorno.get("produtos", []):
            p = item.get("produto", {})
            produtos.append({"id": p.get("id"), "nome": p.get("nome"), "codigo": p.get("codigo")})
        numero_paginas = int(retorno.get("numero_paginas", 1))
        if pagina >= numero_paginas:
            break
        pagina += 1
        time.sleep(RATE_DELAY)
    return produtos


def obter_estoque_e_minimo(produto, token):
    """Retorna (saldo, estoque_minimo) para um produto, ou (None, None) em erro."""
    try:
        r1 = tiny_get("produto.obter.estoque.php", {"id": produto["id"]}, token)
        time.sleep(RATE_DELAY)
        if r1.get("status") != "OK":
            return None, None
        saldo = float(r1.get("produto", {}).get("saldo", 0) or 0)

        r2 = tiny_get("produto.obter.php", {"id": produto["id"]}, token)
        time.sleep(RATE_DELAY)
        if r2.get("status") != "OK":
            return None, None
        estoque_minimo = float(r2.get("produto", {}).get("estoque_minimo", 0) or 0)

        return saldo, estoque_minimo
    except Exception as e:
        print(f"  erro no produto {produto.get('codigo')}: {e}", file=sys.stderr)
        return None, None


def montar_relatorio(token):
    produtos = listar_produtos_ativos(token)
    total_analisados = len(produtos)
    itens = []
    erros = []

    for i, p in enumerate(produtos, 1):
        saldo, estoque_minimo = obter_estoque_e_minimo(p, token)
        if saldo is None:
            erros.append(p.get("codigo") or p.get("id"))
            continue
        if estoque_minimo and estoque_minimo > 0 and saldo < estoque_minimo:
            gap = estoque_minimo - saldo
            qtd_sugerida = max(1, round(gap))
            itens.append({
                "sku": p.get("codigo"),
                "nome": p.get("nome"),
                "saldo_atual": saldo,
                "estoque_minimo": estoque_minimo,
                "quantidade_sugerida": qtd_sugerida,
                "gap": gap,
            })
        if i % 50 == 0:
            print(f"  progresso: {i}/{total_analisados}", file=sys.stderr)

    itens.sort(key=lambda x: x["gap"], reverse=True)
    return total_analisados, itens, erros


def montar_email_html(total_analisados, itens, erros):
    hoje = datetime.now().strftime("%d/%m/%Y")
    if not itens:
        corpo = "<p>Nenhum produto está abaixo do estoque mínimo hoje. Nada para recomprar.</p>"
    else:
        linhas = "".join(
            f"<tr><td>{i['sku']}</td><td>{i['nome']}</td><td>{i['saldo_atual']:.0f}</td>"
            f"<td>{i['estoque_minimo']:.0f}</td><td><b>{i['quantidade_sugerida']}</b></td></tr>"
            for i in itens
        )
        corpo = f"""
        <p><b>{len(itens)}</b> produto(s) abaixo do estoque mínimo, de {total_analisados} analisados.</p>
        <table border="1" cellpadding="6" cellspacing="0" style="border-collapse:collapse;font-family:sans-serif;font-size:13px">
          <tr style="background:#eee"><th>SKU</th><th>Produto</th><th>Estoque atual</th><th>Estoque mínimo</th><th>Sugestão de recompra</th></tr>
          {linhas}
        </table>
        """
    aviso_erros = f"<p style='color:#a00'>{len(erros)} produto(s) não puderam ser verificados (erro na API).</p>" if erros else ""
    return f"""
    <html><body style="font-family:sans-serif">
    <h2>Ideal Cooler — Estoque baixo e sugestão de recompra ({hoje})</h2>
    {corpo}
    {aviso_erros}
    </body></html>
    """


def enviar_email(assunto, corpo_html):
    gmail_user = os.environ["GMAIL_USER"]
    gmail_pass = os.environ["GMAIL_APP_PASSWORD"]
    destino = os.environ["EMAIL_DESTINO"]

    msg = MIMEMultipart("alternative")
    msg["Subject"] = assunto
    msg["From"] = gmail_user
    msg["To"] = destino
    msg.attach(MIMEText(corpo_html, "html"))

    with smtplib.SMTP_SSL("smtp.gmail.com", 465) as server:
        server.login(gmail_user, gmail_pass)
        server.sendmail(gmail_user, destino, msg.as_string())


def main():
    token = os.environ["TINY_API_TOKEN"]
    print("Consultando catálogo no Tiny...", file=sys.stderr)
    total_analisados, itens, erros = montar_relatorio(token)
    print(f"Concluído: {total_analisados} analisados, {len(itens)} abaixo do mínimo, {len(erros)} erros.", file=sys.stderr)
    corpo_html = montar_email_html(total_analisados, itens, erros)
    enviar_email(
        f"Ideal Cooler — Estoque baixo e recompra ({datetime.now().strftime('%d/%m/%Y')})",
        corpo_html,
    )
    print("E-mail enviado.", file=sys.stderr)


if __name__ == "__main__":
    main()

