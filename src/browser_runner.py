from __future__ import annotations

import argparse
import csv
import json
import re
import sys
import time
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from playwright.sync_api import BrowserContext, Error, Page, TimeoutError, sync_playwright


ROOT = Path(__file__).resolve().parent
DEFAULT_CONFIG = ROOT / "config_browser.json"
PROFILE_DIR = ROOT / ".browser_profile"
LOG_DIR = ROOT / "logs"


@dataclass
class Config:
    base_url: str
    ids_file: Path
    headless: bool
    slow_mo_ms: int
    timeout_ms: int
    wait_after_open_ms: int
    popup_wait_seconds: int
    inspect_wait_seconds: int
    wait_after_publish_ms: int
    stop_on_error: bool
    dry_run: bool
    fallback_publish_xy: dict[str, object]
    publish_selectors: list[str]
    publish_triggers: list[str]
    confirm_triggers: list[str]


def load_config(path: Path) -> Config:
    data = json.loads(path.read_text(encoding="utf-8"))
    ids_file = Path(data["ids_file"])
    if not ids_file.is_absolute():
        ids_file = path.parent / ids_file

    return Config(
        base_url=data["base_url"],
        ids_file=ids_file,
        headless=bool(data.get("headless", False)),
        slow_mo_ms=int(data.get("slow_mo_ms", 100)),
        timeout_ms=int(data.get("timeout_ms", 45000)),
        wait_after_open_ms=int(data.get("wait_after_open_ms", 5000)),
        popup_wait_seconds=int(data.get("popup_wait_seconds", 0)),
        inspect_wait_seconds=int(data.get("inspect_wait_seconds", 0)),
        wait_after_publish_ms=int(data.get("wait_after_publish_ms", 8000)),
        stop_on_error=bool(data.get("stop_on_error", False)),
        dry_run=bool(data.get("dry_run", False)),
        fallback_publish_xy=dict(data.get("fallback_publish_xy", {})),
        publish_selectors=list(data.get("publish_selectors", [])),
        publish_triggers=list(data.get("publish_triggers", [])),
        confirm_triggers=list(data.get("confirm_triggers", [])),
    )


def load_bot_ids(path: Path) -> list[str]:
    if not path.exists():
        raise FileNotFoundError(f"Arquivo de IDs nao encontrado: {path}")

    ids: list[str] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        clean = line.strip()
        if not clean or clean.startswith("#"):
            continue
        ids.append(clean)

    if not ids:
        raise ValueError(f"Nenhum ID encontrado em {path}")

    return ids


def text_pattern(label: str) -> re.Pattern[str]:
    return re.compile(rf"^\s*{re.escape(label)}\s*$", re.IGNORECASE)


def click_first_match(page: Page, labels: list[str], timeout_ms: int) -> str:
    candidates = []
    for label in labels:
        pattern = text_pattern(label)
        candidates.extend(
            [
                ("button", label, page.get_by_role("button", name=pattern)),
                ("text", label, page.get_by_text(pattern)),
                ("title", label, page.locator(f"[title='{label}']")),
                ("aria-label", label, page.locator(f"[aria-label='{label}']")),
            ]
        )

    deadline = time.monotonic() + timeout_ms / 1000
    last_error = ""
    while time.monotonic() < deadline:
        for kind, label, locator in candidates:
            try:
                first = locator.first
                if first.count() == 0:
                    continue
                first.click(timeout=1200)
                return f"{kind}: {label}"
            except (TimeoutError, Error) as exc:
                last_error = str(exc).splitlines()[0]
        page.wait_for_timeout(300)

    raise TimeoutError(f"Nao encontrei botao/link para: {', '.join(labels)}. Ultimo erro: {last_error}")


def click_first_selector(page: Page, selectors: list[str], timeout_ms: int) -> str:
    deadline = time.monotonic() + timeout_ms / 1000
    last_error = ""
    while time.monotonic() < deadline:
        for selector in selectors:
            try:
                locator = page.locator(selector).first
                if locator.count() == 0:
                    continue
                locator.click(timeout=1200)
                return selector
            except (TimeoutError, Error) as exc:
                last_error = str(exc).splitlines()[0]
        page.wait_for_timeout(300)

    raise TimeoutError(f"Nao encontrei seletor de publicar. Ultimo erro: {last_error}")


def click_publish_component_shadow(page: Page) -> str:
    clicked = page.evaluate(
        """
        () => {
          const hosts = [
            document.querySelector("bds-button-icon[ng-click*='publish']"),
            document.querySelector("bds-button-icon[icon='builder-publish-bot']"),
            document.querySelector("bds-button-icon[icon*='publish']"),
            document.querySelector("bds-tooltip[tooltip-text='Publicar fluxo'] bds-button-icon"),
          ].filter(Boolean);

          const eventInit = {
            bubbles: true,
            cancelable: true,
            composed: true,
            view: window
          };

          for (const host of hosts) {
            const button = host.shadowRoot && host.shadowRoot.querySelector("button");
            if (button) {
              button.dispatchEvent(new MouseEvent("mouseover", eventInit));
              button.dispatchEvent(new MouseEvent("mousedown", eventInit));
              button.dispatchEvent(new MouseEvent("mouseup", eventInit));
              button.dispatchEvent(new MouseEvent("click", eventInit));
              return "shadow button";
            }
            if (typeof host.click === "function") {
              host.dispatchEvent(new MouseEvent("mouseover", eventInit));
              host.dispatchEvent(new MouseEvent("mousedown", eventInit));
              host.dispatchEvent(new MouseEvent("mouseup", eventInit));
              host.dispatchEvent(new MouseEvent("click", eventInit));
              return "host";
            }
          }
          return "";
        }
        """
    )
    if not clicked:
        raise TimeoutError("Nao consegui clicar no componente de publicar via shadow DOM.")
    return f"shadow-dom: builder-publish-bot ({clicked})"


def wait_for_popup_pause(page: Page, seconds: int) -> None:
    if seconds <= 0:
        return
    print(f"Se houver pop-up, feche agora. Continuando em {seconds}s...", flush=True)
    for remaining in range(seconds, 0, -1):
        print(f"  aguardando pop-up: {remaining}s", flush=True)
        page.wait_for_timeout(1000)


def wait_for_inspection_pause(page: Page, seconds: int) -> None:
    if seconds <= 0:
        return
    print(f"Pausa para inspecionar a pagina. Continuando em {seconds}s...", flush=True)
    print("Abra o DevTools, selecione o botao e copie o codigo se precisar.", flush=True)
    for remaining in range(seconds, 0, -1):
        print(f"  aguardando inspecao: {remaining}s", flush=True)
        page.wait_for_timeout(1000)


def run_login_check(context: BrowserContext, cfg: Config) -> None:
    page = context.new_page()
    page.goto(cfg.base_url.format(bot_id="Demo Orgendruav2dev"), wait_until="domcontentloaded")
    print("\nSe o Flow Builder pedir login, faca login nesta janela.")
    print("Quando a tela do builder estiver aberta, volte aqui e pressione ENTER.")
    input()
    page.close()


def publish_one(page: Page, bot_id: str, cfg: Config) -> tuple[str, str]:
    url = cfg.base_url.format(bot_id=bot_id)
    page.goto(url, wait_until="domcontentloaded", timeout=cfg.timeout_ms)
    page.wait_for_timeout(cfg.wait_after_open_ms)
    wait_for_popup_pause(page, cfg.popup_wait_seconds)
    wait_for_inspection_pause(page, cfg.inspect_wait_seconds)

    if cfg.dry_run:
        return "dry_run", "Abriu a URL, mas nao clicou em publicar."

    trigger = ""
    selector_error = ""
    try:
        trigger = f"seletor: {click_first_selector(page, cfg.publish_selectors, 10000)}"
    except TimeoutError as exc:
        selector_error = str(exc).splitlines()[0]

    if not trigger:
        try:
            trigger = click_publish_component_shadow(page)
        except TimeoutError as exc:
            selector_error = f"{selector_error}; {str(exc).splitlines()[0]}"

    if not trigger:
        try:
            trigger = f"texto: {click_first_match(page, cfg.publish_triggers, cfg.timeout_ms)}"
        except TimeoutError:
            xy = cfg.fallback_publish_xy
            if not xy.get("enabled"):
                raise TimeoutError(selector_error)
            page.mouse.click(int(xy["x"]), int(xy["y"]))
            trigger = f"coordenada: {xy['x']},{xy['y']}"

    page.wait_for_timeout(1200)

    try:
        confirm = click_first_match(page, cfg.confirm_triggers, 8000)
        detail = f"gatilho={trigger}; confirmacao={confirm}"
    except TimeoutError:
        detail = f"gatilho={trigger}; sem confirmacao visivel"

    page.wait_for_timeout(cfg.wait_after_publish_ms)
    return "ok", detail


def write_log(rows: list[dict[str, str]]) -> Path:
    LOG_DIR.mkdir(exist_ok=True)
    path = LOG_DIR / f"flow_publish_browser_{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv"
    with path.open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=["bot_id", "status", "detail", "timestamp"])
        writer.writeheader()
        writer.writerows(rows)
    return path


def main() -> int:
    parser = argparse.ArgumentParser(description="Batch publish flows in browser DOM mode.")
    parser.add_argument("--config", default=str(DEFAULT_CONFIG), help="Caminho do JSON de configuracao.")
    parser.add_argument("--login", action="store_true", help="Abre o navegador para salvar/login da sessao.")
    parser.add_argument("--limit", type=int, default=0, help="Processa somente os N primeiros IDs.")
    parser.add_argument("--dry-run", action="store_true", help="Abre builders sem clicar em publicar.")
    args = parser.parse_args()

    cfg = load_config(Path(args.config).resolve())
    if args.dry_run:
        cfg.dry_run = True

    with sync_playwright() as p:
        context = p.chromium.launch_persistent_context(
            user_data_dir=str(PROFILE_DIR),
            channel="chrome",
            headless=cfg.headless,
            slow_mo=cfg.slow_mo_ms,
            viewport={"width": 1440, "height": 900},
            args=["--start-maximized"],
        )

        try:
            if args.login:
                run_login_check(context, cfg)
                return 0

            bot_ids = load_bot_ids(cfg.ids_file)
            if args.limit > 0:
                bot_ids = bot_ids[: args.limit]

            page = context.new_page()
            rows: list[dict[str, str]] = []

            for index, bot_id in enumerate(bot_ids, start=1):
                print(f"[{index}/{len(bot_ids)}] Publicando: {bot_id}", flush=True)
                try:
                    status, detail = publish_one(page, bot_id, cfg)
                except Exception as exc:
                    status = "erro"
                    detail = str(exc).splitlines()[0]

                rows.append(
                    {
                        "bot_id": bot_id,
                        "status": status,
                        "detail": detail,
                        "timestamp": datetime.now().isoformat(timespec="seconds"),
                    }
                )
                print(f"  -> {status}: {detail}", flush=True)

                if status == "erro" and cfg.stop_on_error:
                    break

            log_path = write_log(rows)
            print(f"\nLog salvo em: {log_path}")
            return 1 if any(row["status"] == "erro" for row in rows) else 0
        finally:
            context.close()


if __name__ == "__main__":
    sys.exit(main())

