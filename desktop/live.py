"""Assinatura do fluxo SSE /events: avisa a interface quando a IA ou outro cliente altera dados."""
import json
import threading
import time
import urllib.error
import urllib.request


def events_url(mcp_url):
    base = mcp_url.rstrip('/')
    if base.endswith('/mcp'):
        base = base[:-4]
    return base + '/events'


class LiveEvents(threading.Thread):
    """Mantém uma conexão SSE com reconexão automática.

    on_change(payload) é chamado a cada alteração e também após (re)conectar, para ressincronizar.
    on_state(bool) informa se o canal está ativo. Ambos rodam na thread de fundo: use GLib.idle_add.
    """

    def __init__(self, mcp_url, token, on_change, on_state):
        super().__init__(daemon=True)
        self.url, self.token = events_url(mcp_url), token
        self.on_change, self.on_state = on_change, on_state
        self._stop = threading.Event()
        self._response = None

    def stop(self):
        self._stop.set()
        response = self._response
        if response is not None:
            try:
                response.close()
            except Exception:
                pass

    def run(self):
        delay = 2
        first = True
        while not self._stop.is_set():
            try:
                request = urllib.request.Request(self.url, headers={'Authorization': 'Bearer ' + self.token, 'Accept': 'text/event-stream'})
                # O servidor envia keep-alive a cada 15 s; 45 s sem bytes indica conexão morta.
                with urllib.request.urlopen(request, timeout=45) as response:
                    self._response = response
                    event = 'message'
                    for raw in response:
                        if self._stop.is_set():
                            return
                        line = raw.decode('utf-8', 'replace').rstrip('\r\n')
                        if line.startswith('event:'):
                            event = line[6:].strip()
                        elif line.startswith('data:'):
                            try:
                                payload = json.loads(line[5:].strip())
                            except ValueError:
                                payload = {}
                            if event == 'conectado':
                                delay = 2
                                self.on_state(True)
                                # Na primeira conexão os dados acabaram de ser carregados; nas seguintes, ressincroniza.
                                if not first:
                                    self.on_change({'ressincronizar': True})
                                first = False
                            else:
                                self.on_change(payload)
                        elif not line:
                            event = 'message'
            except urllib.error.HTTPError as exc:
                # 404: servidor antigo sem /events. Tenta de novo raramente.
                delay = 120 if exc.code == 404 else min(delay * 2, 60)
            except Exception:
                delay = min(delay * 2, 60)
            finally:
                self._response = None
            if self._stop.is_set():
                return
            self.on_state(False)
            self._stop.wait(delay)
