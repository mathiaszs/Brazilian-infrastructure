"""Testa o cliente do Comex Stat contra um servidor local que falha de propósito."""
import gzip
import json
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer
from unittest import mock

from coletor import api, rede

LINHAS = [{"year": "2026", "metricFOB": "10", "metricKG": "2"}]


class Servidor(BaseHTTPRequestHandler):
    falhas, pedidos = [], []

    def do_GET(self):
        self.responde({"updated": "2026-12-04", "year": "2026", "monthNumber": "11"})

    def do_POST(self):
        self.pedidos.append(json.loads(self.rfile.read(int(self.headers["Content-Length"]))))
        falha = self.falhas.pop(0) if self.falhas else None
        if falha == "cortada":
            corpo = gzip.compress(json.dumps({"success": True, "data": {"list": LINHAS}}).encode())
            return self.envia(200, corpo[:-12], {"Content-Encoding": "gzip"})
        if falha == "sem sucesso":
            return self.envia(200, b'{"success": false, "message": "tente depois", "data": null}')
        if falha:
            return self.envia(falha, b"{}", {"Retry-After": "30"} if falha == 429 else {})
        self.responde({"list": LINHAS})

    def responde(self, dados):
        self.envia(200, gzip.compress(json.dumps({"success": True, "data": dados}).encode()), {"Content-Encoding": "gzip"})

    def envia(self, codigo, corpo, cabecalhos=None):
        self.send_response(codigo)
        for k, v in {"Content-Length": len(corpo), **(cabecalhos or {})}.items():
            self.send_header(k, str(v))
        self.end_headers()
        self.wfile.write(corpo)

    def log_message(self, *_):
        pass


class Cliente(unittest.TestCase):
    def setUp(self):
        Servidor.falhas, Servidor.pedidos = [], []
        self.srv = HTTPServer(("127.0.0.1", 0), Servidor)
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()
        self.pasta = tempfile.TemporaryDirectory()
        self.esperas = []
        for m in (mock.patch.object(api, "ENDERECO", f"http://127.0.0.1:{self.srv.server_port}"),
                  mock.patch.object(rede.time, "sleep", self.esperas.append),
                  mock.patch.dict("os.environ", {"no_proxy": "127.0.0.1"})):
            m.start()
            self.addCleanup(m.stop)
        self.addCleanup(self.pasta.cleanup)
        self.addCleanup(self.srv.server_close)
        self.addCleanup(self.srv.shutdown)

    def cliente(self, **k):
        return api.ComexStat(self.pasta.name, avisa=lambda *_: None, **k)

    def test_insiste_quando_o_servidor_falha(self):
        Servidor.falhas = [503, "cortada", "sem sucesso"]
        self.assertEqual(self.cliente().consulta("exp", 2026, 1, 11), LINHAS)
        self.assertEqual(len(Servidor.pedidos), 4)

    def test_respeita_o_tempo_pedido_pelo_servidor(self):
        Servidor.falhas = [429]
        self.cliente().consulta("exp", 2026, 1, 11)
        self.assertEqual(self.esperas, [30])

    def test_nao_insiste_em_pedido_recusado(self):
        Servidor.falhas = [400]
        with self.assertRaises(rede.SemResposta):
            self.cliente().consulta("exp", 2026, 1, 11)
        self.assertEqual(len(Servidor.pedidos), 1)

    def test_desiste_depois_de_varias_tentativas(self):
        Servidor.falhas = [500] * 20
        with self.assertRaisesRegex(rede.SemResposta, "HTTP 500"):
            self.cliente().consulta("exp", 2026, 1, 11)
        self.assertEqual(len(Servidor.pedidos), rede.TENTATIVAS)

    def test_nao_baixa_duas_vezes_e_funciona_sem_internet(self):
        self.cliente().consulta("imp", 2025, 12, 12, ("heading", "via"), True)
        self.assertEqual(Servidor.pedidos[0]["period"], {"from": "2025-12", "to": "2025-12"})
        self.cliente().consulta("imp", 2025, 12, 12, ("heading", "via"), True)
        self.assertEqual(self.cliente(baixar=False).consulta("imp", 2025, 12, 12, ("heading", "via"), True), LINHAS)
        self.assertEqual(len(Servidor.pedidos), 1)
        with self.assertRaisesRegex(rede.SemResposta, "Falta"):
            self.cliente(baixar=False).consulta("exp", 2024, 1, 12)


if __name__ == "__main__":
    unittest.main()
