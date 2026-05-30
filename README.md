# Batch Flow Publisher Automation

A local automation dashboard for batch publishing chatbot flows in a web builder.

This is a portfolio-safe version of an internal productivity tool. It uses fake URLs, fake project IDs, and generic naming while preserving the technical architecture.

## What It Does

- Runs batch operations over a list of chatbot/project IDs.
- Opens each builder URL using a `{bot_id}` placeholder.
- Supports two execution engines:
  - **Browser DOM mode**: uses Playwright and HTML selectors.
  - **Remote screen mode**: uses keyboard/mouse automation for remote desktop style environments.
- Provides a local dashboard with:
  - per-mode ID lists;
  - dry-run mode;
  - configurable waits;
  - real-time execution logs;
  - cancel button;
  - popup/inspection pauses for debugging.

## Why This Project Exists

Some web operations are repetitive but risky to perform manually at scale. This tool turns a repeated publish workflow into a controlled, observable batch process with small safety steps: dry-run, one-item test runs, delays, logs, and cancellation.

## Architecture

```text
Local Dashboard
      |
      | starts selected runner
      v
+--------------------+       +----------------------+
| Browser DOM Runner |       | Remote Screen Runner |
| Playwright         |       | PyAutoGUI            |
+--------------------+       +----------------------+
      |                              |
      v                              v
Web builder DOM              Remote browser window
```

## Install

```powershell
pip install -r requirements.txt
playwright install chromium
```

## Run

```powershell
python src\dashboard.py
```

Open:

```text
http://127.0.0.1:8797
```

## Configuration

Copy the example configs before running:

```powershell
Copy-Item config_browser.example.json src\config_browser.json
Copy-Item config_remote_screen.example.json src\config_remote_screen.json
Copy-Item examples\project_ids_browser.example.txt project_ids_browser.txt
Copy-Item examples\project_ids_remote.example.txt project_ids_remote.txt
```

Then adjust:

- `base_url`
- project IDs
- waits
- selectors or click coordinates

## Safety Notes

- Real credentials, browser profiles, logs, and real project IDs should not be committed.
- Use dry-run before a real batch.
- Remote screen mode needs the target browser/window focused.
- Browser DOM mode is more reliable when the web app is accessible directly.

## Tech Highlights

- Python standard-library HTTP dashboard.
- Playwright persistent browser context.
- Shadow DOM aware clicking.
- PyAutoGUI keyboard/mouse automation.
- CSV execution logs.
- Real-time log streaming from subprocesses.

