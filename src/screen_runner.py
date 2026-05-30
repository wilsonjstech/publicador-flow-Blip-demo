from __future__ import annotations

import argparse
import csv
import json
import sys
import time
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

import pyautogui
import pyperclip


ROOT = Path(__file__).resolve().parent
DEFAULT_CONFIG = ROOT / "config_remote_screen.json"
LOG_DIR = ROOT / "logs"


@dataclass
class Config:
    base_url: str
    ids_file: Path
    start_delay_seconds: int
    wait_after_url_seconds: int
    wait_after_publish_click_seconds: int
    wait_after_confirm_seconds: int
    focus_click: dict[str, object]
    publish_image: dict[str, object]
    publish_click: dict[str, int]
    confirm_click: dict[str, object]
    dry_run: bool


def load_config(path: Path) -> Config:
    data = json.loads(path.read_text(encoding="utf-8"))
    ids_file = Path(data["ids_file"])
    if not ids_file.is_absolute():
        ids_file = path.parent / ids_file

    return Config(
        base_url=data["base_url"],
        ids_file=ids_file,
        start_delay_seconds=int(data.get("start_delay_seconds", 5)),
        wait_after_url_seconds=int(data.get("wait_after_url_seconds", 8)),
        wait_after_publish_click_seconds=int(data.get("wait_after_publish_click_seconds", 3)),
        wait_after_confirm_seconds=int(data.get("wait_after_confirm_seconds", 6)),
        focus_click=dict(data.get("focus_click", {"enabled": False})),
        publish_image=dict(data.get("publish_image", {"enabled": False})),
        publish_click=dict(data["publish_click"]),
        confirm_click=dict(data.get("confirm_click", {"enabled": False})),
        dry_run=bool(data.get("dry_run", False)),
    )


def save_publish_click(config_path: Path, x: int, y: int) -> None:
    data = json.loads(config_path.read_text(encoding="utf-8"))
    data["publish_click"] = {"x": x, "y": y}
    config_path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def load_bot_ids(path: Path) -> list[str]:
    if not path.exists():
        raise FileNotFoundError(f"Arquivo de IDs nao encontrado: {path}")

    bot_ids = []
    for line in path.read_text(encoding="utf-8").splitlines():
        clean = line.strip()
        if clean and not clean.startswith("#"):
            bot_ids.append(clean)

    if not bot_ids:
        raise ValueError(f"Nenhum ID encontrado em {path}")
    return bot_ids


def paste_url(url: str) -> None:
    pyperclip.copy(url)
    pyautogui.hotkey("ctrl", "l")
    time.sleep(0.2)
    pyautogui.hotkey("ctrl", "v")
    time.sleep(0.2)
    pyautogui.press("enter")


def focus_remote_window_if_configured(cfg: Config) -> None:
    focus = cfg.focus_click
    if not focus.get("enabled"):
        return
    pyautogui.click(int(focus["x"]), int(focus["y"]))
    time.sleep(0.4)


def find_image_center(image_cfg: dict[str, object]) -> tuple[int, int] | None:
    image_path = Path(str(image_cfg["path"]))
    if not image_path.is_absolute():
        image_path = ROOT / image_path

    attempts = int(image_cfg.get("search_attempts", 6))
    interval = float(image_cfg.get("search_interval_seconds", 0.5))
    confidence = image_cfg.get("confidence")

    for _ in range(attempts):
        try:
            if confidence is None:
                box = pyautogui.locateOnScreen(str(image_path))
            else:
                box = pyautogui.locateOnScreen(str(image_path), confidence=float(confidence))
        except Exception as exc:
            print(f"Busca por imagem indisponivel, usando coordenada fallback. Detalhe: {exc}", flush=True)
            return None

        if box:
            point = pyautogui.center(box)
            return int(point.x), int(point.y)
        time.sleep(interval)

    return None


def publish_current_builder(cfg: Config) -> str:
    if cfg.dry_run:
        return "dry_run: abriu URL, nao clicou em publicar"

    click_origin = "coordenada"
    image_cfg = cfg.publish_image
    if image_cfg.get("enabled"):
        center = find_image_center(image_cfg)
        if center:
            pyautogui.click(center[0], center[1])
            click_origin = f"imagem em {center[0]},{center[1]}"
        else:
            pyautogui.click(int(cfg.publish_click["x"]), int(cfg.publish_click["y"]))
            click_origin = "coordenada fallback"
    else:
        pyautogui.click(int(cfg.publish_click["x"]), int(cfg.publish_click["y"]))

    time.sleep(cfg.wait_after_publish_click_seconds)

    if cfg.confirm_click.get("enabled"):
        pyautogui.click(int(cfg.confirm_click["x"]), int(cfg.confirm_click["y"]))
        time.sleep(cfg.wait_after_confirm_seconds)
        return f"clique de publicar enviado por {click_origin} e confirmacao"

    return f"clique de publicar enviado por {click_origin}"


def write_log(rows: list[dict[str, str]]) -> Path:
    LOG_DIR.mkdir(exist_ok=True)
    path = LOG_DIR / f"flow_publish_remote_screen_{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv"
    with path.open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=["bot_id", "status", "detail", "timestamp"])
        writer.writeheader()
        writer.writerows(rows)
    return path


def main() -> int:
    parser = argparse.ArgumentParser(description="Batch publish flows in remote screen mode.")
    parser.add_argument("--config", default=str(DEFAULT_CONFIG), help="Caminho do JSON de configuracao.")
    parser.add_argument("--limit", type=int, default=0, help="Processa somente os N primeiros IDs.")
    parser.add_argument("--dry-run", action="store_true", help="Troca URLs, mas nao clica em publicar.")
    parser.add_argument("--calibrate", action="store_true", help="Grava a coordenada atual do mouse como clique de publicar.")
    args = parser.parse_args()

    pyautogui.FAILSAFE = True
    pyautogui.PAUSE = 0.15

    cfg = load_config(Path(args.config).resolve())
    if args.dry_run:
        cfg.dry_run = True

    if args.calibrate:
        print("Coloque o mouse exatamente em cima do botao Publicar fluxo no remote screen.")
        input("Quando estiver em cima do foguete, pressione ENTER aqui no terminal...")
        point = pyautogui.position()
        save_publish_click(Path(args.config).resolve(), int(point.x), int(point.y))
        print(f"Coordenada salva em {args.config}: x={point.x}, y={point.y}")
        return 0

    bot_ids = load_bot_ids(cfg.ids_file)
    if args.limit > 0:
        bot_ids = bot_ids[: args.limit]

    print("IMPORTANTE: deixe a janela do remote screen/Chrome focada agora.", flush=True)
    print("Para abortar, mova o mouse para o canto superior esquerdo da tela.", flush=True)
    for remaining in range(cfg.start_delay_seconds, 0, -1):
        print(f"Comecando em {remaining}...", flush=True)
        time.sleep(1)

    rows: list[dict[str, str]] = []
    for index, bot_id in enumerate(bot_ids, start=1):
        print(f"[{index}/{len(bot_ids)}] {bot_id}", flush=True)
        try:
            focus_remote_window_if_configured(cfg)
            paste_url(cfg.base_url.format(bot_id=bot_id))
            time.sleep(cfg.wait_after_url_seconds)
            detail = publish_current_builder(cfg)
            status = "ok"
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

    log_path = write_log(rows)
    print(f"\nLog salvo em: {log_path}", flush=True)
    return 1 if any(row["status"] == "erro" for row in rows) else 0


if __name__ == "__main__":
    sys.exit(main())

