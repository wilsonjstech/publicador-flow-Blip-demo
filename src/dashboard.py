from __future__ import annotations

import json
import argparse
import subprocess
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse


ROOT = Path(__file__).resolve().parent
LEGACY_BOTS_FILE = ROOT / "project_ids.txt"
REMOTE_CONFIG_FILE = ROOT / "config_remote_screen.json"
DIRECT_CONFIG_FILE = ROOT / "config_browser.json"
REMOTE_SCRIPT_FILE = ROOT / "screen_runner.py"
DIRECT_SCRIPT_FILE = ROOT / "browser_runner.py"
SETTINGS_FILE = ROOT / "local_settings.json"
LOG_DIR = ROOT / "logs"

RUN_LOCK = threading.Lock()
RUN_PROCESS: subprocess.Popen[str] | None = None
RUN_STATE = {
    "running": False,
    "exit_code": None,
    "started_at": None,
    "finished_at": None,
    "output": "",
    "command": "",
}


HTML = r"""<!doctype html>
<html lang="pt-BR">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>Batch Flow Publisher</title>
  <style>
    :root {
      color-scheme: dark;
      --bg: #101214;
      --panel: #1a1d21;
      --panel-2: #22262c;
      --text: #f3f5f7;
      --muted: #a8b0ba;
      --line: #343a43;
      --blue: #2f80ed;
      --green: #22a06b;
      --red: #e5534b;
      --amber: #c58a20;
    }
    * { box-sizing: border-box; }
    body {
      margin: 0;
      background: var(--bg);
      color: var(--text);
      font-family: Segoe UI, Arial, sans-serif;
      font-size: 14px;
    }
    header {
      display: flex;
      align-items: center;
      justify-content: space-between;
      padding: 14px 20px;
      border-bottom: 1px solid var(--line);
      background: #14171a;
    }
    h1 { margin: 0; font-size: 18px; font-weight: 650; letter-spacing: 0; }
    main {
      display: grid;
      grid-template-columns: minmax(340px, 0.9fr) minmax(420px, 1.1fr);
      gap: 16px;
      padding: 16px;
      max-width: 1280px;
      margin: 0 auto;
    }
    section {
      border: 1px solid var(--line);
      background: var(--panel);
      border-radius: 8px;
      overflow: hidden;
    }
    .section-head {
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 10px;
      padding: 12px 14px;
      border-bottom: 1px solid var(--line);
      background: var(--panel-2);
    }
    h2 { margin: 0; font-size: 14px; font-weight: 650; }
    .content { padding: 14px; }
    textarea {
      width: 100%;
      min-height: 330px;
      resize: vertical;
      border: 1px solid var(--line);
      border-radius: 6px;
      padding: 10px;
      background: #0d0f11;
      color: var(--text);
      font: 13px Consolas, monospace;
      line-height: 1.45;
    }
    label { display: block; color: var(--muted); font-size: 12px; margin-bottom: 6px; }
    input[type="number"], input[type="text"], select {
      width: 100%;
      border: 1px solid var(--line);
      border-radius: 6px;
      padding: 9px 10px;
      background: #0d0f11;
      color: var(--text);
      font: inherit;
    }
    input[type="checkbox"] { width: 16px; height: 16px; }
    .grid {
      display: grid;
      grid-template-columns: repeat(3, 1fr);
      gap: 12px;
    }
    .row {
      display: flex;
      align-items: center;
      gap: 8px;
      margin-top: 12px;
    }
    button {
      border: 1px solid transparent;
      border-radius: 6px;
      padding: 9px 12px;
      color: white;
      background: var(--blue);
      font-weight: 650;
      cursor: pointer;
      min-height: 36px;
    }
    button.secondary { background: transparent; border-color: var(--line); color: var(--text); }
    button.success { background: var(--green); }
    button.warning { background: var(--amber); }
    button.danger { background: var(--red); }
    button:disabled { opacity: 0.55; cursor: not-allowed; }
    .status {
      display: inline-flex;
      align-items: center;
      min-height: 28px;
      padding: 4px 9px;
      border-radius: 999px;
      background: #0d0f11;
      border: 1px solid var(--line);
      color: var(--muted);
      white-space: nowrap;
    }
    pre {
      min-height: 360px;
      max-height: 520px;
      overflow: auto;
      margin: 0;
      padding: 12px;
      border: 1px solid var(--line);
      border-radius: 6px;
      background: #090a0c;
      color: #d7dde5;
      font: 12px Consolas, monospace;
      line-height: 1.45;
    }
    .hint {
      margin-top: 10px;
      color: var(--muted);
      line-height: 1.45;
      font-size: 12px;
    }
    .stack { display: grid; gap: 12px; }
    .footer-actions {
      display: flex;
      flex-wrap: wrap;
      gap: 10px;
      align-items: center;
      justify-content: space-between;
      margin-top: 12px;
    }
    @media (max-width: 880px) {
      main { grid-template-columns: 1fr; }
      .grid { grid-template-columns: 1fr; }
    }
  </style>
</head>
<body>
  <header>
    <h1>Batch Flow Publisher</h1>
    <span id="status" class="status">Carregando</span>
  </header>
  <main>
    <section>
      <div class="section-head">
        <h2>IDs dos Bots</h2>
        <span id="count" class="status">0 IDs</span>
      </div>
      <div class="content">
        <textarea id="bots" spellcheck="false"></textarea>
        <div class="hint">Um ID por linha. Linhas iniciadas com # sao ignoradas.</div>
        <div class="footer-actions">
          <button id="saveBots">Salvar IDs</button>
          <button id="reload" class="secondary">Recarregar</button>
        </div>
      </div>
    </section>

    <section>
      <div class="section-head">
        <h2>Execucao</h2>
        <span id="lastRun" class="status">Aguardando</span>
      </div>
      <div class="content stack">
        <div class="grid">
          <div>
            <label for="mode">Modo</label>
            <select id="mode">
              <option value="remote">Tela remota</option>
              <option value="direct">Navegador direto</option>
            </select>
          </div>
          <div>
            <label for="startDelay">Contagem inicial (s)</label>
            <input id="startDelay" type="number" min="1" max="60" />
          </div>
          <div>
            <label for="limit">Limite</label>
            <input id="limit" type="number" min="0" placeholder="0 = todos" />
          </div>
        </div>

        <div class="grid">
          <div>
            <label for="waitUrl">Espera apos URL (s)</label>
            <input id="waitUrl" type="number" min="1" max="120" />
          </div>
          <div class="direct-only">
            <label for="popupWait">Pausa para pop-up (s)</label>
            <input id="popupWait" type="number" min="0" max="120" />
          </div>
          <div class="direct-only">
            <label for="inspectWait">Pausa para inspeÃ§Ã£o (s)</label>
            <input id="inspectWait" type="number" min="0" max="600" />
          </div>
          <div class="remote-only">
            <label for="clickX">Clique X</label>
            <input id="clickX" type="number" />
          </div>
          <div class="remote-only">
            <label for="clickY">Clique Y</label>
            <input id="clickY" type="number" />
          </div>
        </div>

        <div class="grid">
          <div>
            <label for="baseUrl">URL base</label>
            <input id="baseUrl" type="text" />
          </div>
        </div>

        <div class="row remote-only">
          <input id="focusEnabled" type="checkbox" />
          <label for="focusEnabled" style="margin:0">Clicar para focar navegador antes de cada URL</label>
        </div>

        <div class="grid remote-only">
          <div>
            <label for="focusX">Foco X</label>
            <input id="focusX" type="number" />
          </div>
          <div>
            <label for="focusY">Foco Y</label>
            <input id="focusY" type="number" />
          </div>
          <div>
            <label>&nbsp;</label>
            <button id="copyPublishToFocus" class="secondary" type="button">Usar X/Y do publicar</button>
          </div>
        </div>

        <div class="row">
          <input id="dryRun" type="checkbox" />
          <label for="dryRun" style="margin:0">Dry-run: troca URL, mas nao clica em publicar</label>
        </div>

        <div class="footer-actions">
          <div class="row" style="margin:0">
            <button id="saveConfig">Salvar Config</button>
            <button id="runTest" class="warning">Rodar 1</button>
            <button id="runAll" class="success">Rodar</button>
            <button id="cancelRun" class="danger" disabled>Cancelar</button>
          </div>
          <span id="modeHint" class="hint" style="margin:0"></span>
        </div>

        <pre id="output"></pre>
      </div>
    </section>
  </main>

  <script>
    const $ = (id) => document.getElementById(id);
    let stateTimer = null;

    async function api(path, options = {}) {
      const res = await fetch(path, options);
      const data = await res.json();
      if (!res.ok) throw new Error(data.error || 'Falha na requisicao');
      return data;
    }

    function botCount(text) {
      return text.split(/\r?\n/).map(x => x.trim()).filter(x => x && !x.startsWith('#')).length;
    }

    function setRunning(running) {
      $('runTest').disabled = running;
      $('runAll').disabled = running;
      $('cancelRun').disabled = !running;
      $('saveBots').disabled = running;
      $('saveConfig').disabled = running;
    }

    function syncModeUi() {
      const direct = $('mode').value === 'direct';
      document.querySelectorAll('.remote-only').forEach(el => {
        el.style.display = direct ? 'none' : '';
      });
      document.querySelectorAll('.direct-only').forEach(el => {
        el.style.display = direct ? '' : 'none';
      });
      $('modeHint').textContent = direct
        ? 'O robÃ´ vai abrir/controlar um Chrome local pelo DOM.'
        : 'Depois de clicar em rodar, foque o navegador antes da contagem acabar.';
    }

    async function loadAll() {
      const data = await api('/api/state');
      $('bots').value = data.bots;
      $('count').textContent = `${botCount(data.bots)} IDs`;
      $('mode').value = data.settings.mode || 'remote';
      const config = data.config;
      $('startDelay').value = config.start_delay_seconds || 5;
      $('waitUrl').value = config.wait_after_url_seconds || Math.round((config.wait_after_open_ms || 15000) / 1000);
      $('popupWait').value = config.popup_wait_seconds || 0;
      $('inspectWait').value = config.inspect_wait_seconds || 0;
      $('clickX').value = config.publish_click ? config.publish_click.x : '';
      $('clickY').value = config.publish_click ? config.publish_click.y : '';
      $('focusEnabled').checked = Boolean(config.focus_click && config.focus_click.enabled);
      $('focusX').value = config.focus_click ? config.focus_click.x : '';
      $('focusY').value = config.focus_click ? config.focus_click.y : '';
      $('baseUrl').value = config.base_url;
      $('dryRun').checked = config.dry_run;
      syncModeUi();
      renderRun(data.run);
    }

    function configPayload() {
      return {
        mode: $('mode').value,
        base_url: $('baseUrl').value,
        start_delay_seconds: Number($('startDelay').value),
        wait_after_url_seconds: Number($('waitUrl').value),
        popup_wait_seconds: Number($('popupWait').value),
        inspect_wait_seconds: Number($('inspectWait').value),
        publish_click: {
          x: Number($('clickX').value),
          y: Number($('clickY').value)
        },
        focus_click: {
          enabled: $('focusEnabled').checked,
          x: Number($('focusX').value),
          y: Number($('focusY').value)
        },
        dry_run: $('dryRun').checked
      };
    }

    function renderRun(run) {
      setRunning(run.running);
      $('status').textContent = run.running ? 'Executando' : 'Pronto';
      $('lastRun').textContent = run.running ? 'Rodando' : (run.exit_code === null ? 'Aguardando' : `Finalizado: ${run.exit_code}`);
      $('output').textContent = run.output || '';
      $('output').scrollTop = $('output').scrollHeight;
      if (run.running && !stateTimer) stateTimer = setInterval(refreshRun, 1000);
      if (!run.running && stateTimer) {
        clearInterval(stateTimer);
        stateTimer = null;
      }
    }

    async function refreshRun() {
      const data = await api('/api/run-state');
      renderRun(data.run);
    }

    $('bots').addEventListener('input', () => {
      $('count').textContent = `${botCount($('bots').value)} IDs`;
    });
    $('mode').addEventListener('change', async () => {
      await api('/api/settings', {
        method: 'POST',
        headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({mode: $('mode').value})
      });
      await loadAll();
    });

    $('saveBots').addEventListener('click', async () => {
      await api('/api/bots', {
        method: 'POST',
        headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({bots: $('bots').value})
      });
      await loadAll();
    });

    $('saveConfig').addEventListener('click', async () => {
      await api('/api/config', {
        method: 'POST',
        headers: {'Content-Type': 'application/json'},
        body: JSON.stringify(configPayload())
      });
      await loadAll();
    });

    $('reload').addEventListener('click', loadAll);
    $('copyPublishToFocus').addEventListener('click', () => {
      $('focusX').value = $('clickX').value;
      $('focusY').value = $('clickY').value;
      $('focusEnabled').checked = true;
    });

    async function run(limit) {
      await api('/api/config', {
        method: 'POST',
        headers: {'Content-Type': 'application/json'},
        body: JSON.stringify(configPayload())
      });
      await api('/api/run', {
        method: 'POST',
        headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({mode: $('mode').value, limit, dry_run: $('dryRun').checked})
      });
      await refreshRun();
    }

    $('runTest').addEventListener('click', () => run(1));
    $('runAll').addEventListener('click', () => run(Number($('limit').value || 0)));
    $('cancelRun').addEventListener('click', async () => {
      await api('/api/stop', {method: 'POST'});
      await refreshRun();
    });

    loadAll().catch(err => {
      $('status').textContent = 'Erro';
      $('output').textContent = err.message;
    });
  </script>
</body>
</html>
"""


def read_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def write_json(path: Path, data: dict) -> None:
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def read_settings() -> dict:
    if not SETTINGS_FILE.exists():
        return {"mode": "remote"}
    settings = read_json(SETTINGS_FILE)
    if settings.get("mode") not in {"remote", "direct"}:
        settings["mode"] = "remote"
    return settings


def write_settings(settings: dict) -> None:
    write_json(SETTINGS_FILE, settings)


def config_path_for_mode(mode: str) -> Path:
    return DIRECT_CONFIG_FILE if mode == "direct" else REMOTE_CONFIG_FILE


def script_path_for_mode(mode: str) -> Path:
    return DIRECT_SCRIPT_FILE if mode == "direct" else REMOTE_SCRIPT_FILE


def normalize_config_for_ui(mode: str, config: dict) -> dict:
    if mode == "direct":
        config = dict(config)
        config.setdefault("start_delay_seconds", 5)
        config["wait_after_url_seconds"] = round(int(config.get("wait_after_open_ms", 15000)) / 1000)
        config.setdefault("popup_wait_seconds", 10)
        config.setdefault("inspect_wait_seconds", 0)
        config.setdefault("publish_click", {"x": 0, "y": 0})
        config.setdefault("focus_click", {"enabled": False, "x": 0, "y": 0})
    return config


def ids_file_from_config(config_file: Path, config: dict) -> Path:
    ids_file = Path(config.get("ids_file", "Flow Builder_bots.txt"))
    if ids_file.is_absolute():
        return ids_file
    return config_file.parent / ids_file


def ensure_ids_file(path: Path) -> None:
    if path.exists():
        return
    path.write_text("# Coloque um ID de bot por linha.\n", encoding="utf-8")


def json_response(handler: BaseHTTPRequestHandler, payload: dict, status: int = 200) -> None:
    body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    handler.send_response(status)
    handler.send_header("Content-Type", "application/json; charset=utf-8")
    handler.send_header("Content-Length", str(len(body)))
    handler.end_headers()
    handler.wfile.write(body)


def request_json(handler: BaseHTTPRequestHandler) -> dict:
    size = int(handler.headers.get("Content-Length", "0"))
    if size <= 0:
        return {}
    return json.loads(handler.rfile.read(size).decode("utf-8"))


def run_worker(command: list[str]) -> None:
    global RUN_PROCESS
    with RUN_LOCK:
        RUN_STATE.update(
            {
                "running": True,
                "exit_code": None,
                "started_at": datetime_string(),
                "finished_at": None,
                "output": "",
                "command": " ".join(command),
            }
        )

    process = subprocess.Popen(
        command,
        cwd=str(ROOT),
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        encoding="utf-8",
        errors="replace",
        bufsize=1,
    )
    with RUN_LOCK:
        RUN_PROCESS = process

    assert process.stdout is not None
    for line in process.stdout:
        with RUN_LOCK:
            RUN_STATE["output"] += line

    exit_code = process.wait()
    with RUN_LOCK:
        RUN_STATE["running"] = False
        RUN_STATE["exit_code"] = exit_code
        RUN_STATE["finished_at"] = datetime_string()
        RUN_PROCESS = None


def datetime_string() -> str:
    return time.strftime("%Y-%m-%d %H:%M:%S")


class Handler(BaseHTTPRequestHandler):
    def log_message(self, format: str, *args: object) -> None:
        return

    def do_GET(self) -> None:
        parsed = urlparse(self.path)
        if parsed.path == "/":
            body = HTML.encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return

        if parsed.path == "/api/state":
            with RUN_LOCK:
                run = dict(RUN_STATE)
            settings = read_settings()
            mode = settings.get("mode", "remote")
            config_file = config_path_for_mode(mode)
            config = normalize_config_for_ui(mode, read_json(config_file))
            ids_file = ids_file_from_config(config_file, config)
            ensure_ids_file(ids_file)
            json_response(
                self,
                {
                    "bots": ids_file.read_text(encoding="utf-8"),
                    "settings": settings,
                    "config": config,
                    "run": run,
                },
            )
            return

        if parsed.path == "/api/run-state":
            with RUN_LOCK:
                run = dict(RUN_STATE)
            json_response(self, {"run": run})
            return

        json_response(self, {"error": "Nao encontrado"}, 404)

    def do_POST(self) -> None:
        parsed = urlparse(self.path)
        try:
            if parsed.path == "/api/bots":
                data = request_json(self)
                settings = read_settings()
                mode = settings.get("mode", "remote")
                config_file = config_path_for_mode(mode)
                config = read_json(config_file)
                ids_file = ids_file_from_config(config_file, config)
                ensure_ids_file(ids_file)
                ids_file.write_text(str(data.get("bots", "")), encoding="utf-8")
                json_response(self, {"ok": True})
                return

            if parsed.path == "/api/config":
                data = request_json(self)
                mode = data.get("mode") or read_settings().get("mode", "remote")
                write_settings({"mode": mode})
                config_file = config_path_for_mode(mode)
                config = read_json(config_file)
                if "base_url" in data:
                    config["base_url"] = data["base_url"]
                if "dry_run" in data:
                    config["dry_run"] = data["dry_run"]
                if mode == "direct":
                    if "wait_after_url_seconds" in data:
                        config["wait_after_open_ms"] = int(data["wait_after_url_seconds"]) * 1000
                    if "popup_wait_seconds" in data:
                        config["popup_wait_seconds"] = int(data["popup_wait_seconds"])
                    if "inspect_wait_seconds" in data:
                        config["inspect_wait_seconds"] = int(data["inspect_wait_seconds"])
                else:
                    for key in ["start_delay_seconds", "wait_after_url_seconds"]:
                        if key in data:
                            config[key] = data[key]
                    for key in ["publish_click", "focus_click"]:
                        if key in data:
                            config[key] = data[key]
                write_json(config_file, config)
                json_response(self, {"ok": True, "config": config})
                return

            if parsed.path == "/api/settings":
                data = request_json(self)
                mode = data.get("mode", "remote")
                if mode not in {"remote", "direct"}:
                    json_response(self, {"error": "Modo invalido"}, 400)
                    return
                write_settings({"mode": mode})
                json_response(self, {"ok": True, "settings": {"mode": mode}})
                return

            if parsed.path == "/api/run":
                with RUN_LOCK:
                    if RUN_STATE["running"]:
                        json_response(self, {"error": "Ja existe uma execucao em andamento"}, 409)
                        return

                data = request_json(self)
                mode = data.get("mode") or read_settings().get("mode", "remote")
                if mode not in {"remote", "direct"}:
                    json_response(self, {"error": "Modo invalido"}, 400)
                    return
                write_settings({"mode": mode})
                command = [sys.executable, "-u", str(script_path_for_mode(mode))]
                limit = int(data.get("limit") or 0)
                if limit > 0:
                    command.extend(["--limit", str(limit)])
                if data.get("dry_run"):
                    command.append("--dry-run")

                thread = threading.Thread(target=run_worker, args=(command,), daemon=True)
                thread.start()
                json_response(self, {"ok": True})
                return

            if parsed.path == "/api/stop":
                with RUN_LOCK:
                    process = RUN_PROCESS
                    if not RUN_STATE["running"] or process is None:
                        json_response(self, {"ok": True, "message": "Nenhuma execucao em andamento"})
                        return
                    RUN_STATE["output"] += "\nCancelamento solicitado pelo painel.\n"

                process.terminate()
                json_response(self, {"ok": True})
                return

            json_response(self, {"error": "Nao encontrado"}, 404)
        except Exception as exc:
            json_response(self, {"error": str(exc)}, 500)


def main() -> int:
    parser = argparse.ArgumentParser(description="Local dashboard for batch flow publishing.")
    parser.add_argument("--port", type=int, default=8797, help="Porta local do painel.")
    args = parser.parse_args()

    port = args.port
    server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    print(f"Painel aberto em: http://127.0.0.1:{port}")
    print("Use Ctrl+C para encerrar o servidor.")
    server.serve_forever()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

