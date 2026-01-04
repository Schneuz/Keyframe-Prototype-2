import os
import sys
import json
import csv
import shutil
import asyncio
from datetime import datetime

# Projekt-Root für Imports verfügbar machen
SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_ROOT = os.path.abspath(os.path.join(SCRIPT_DIR, '..'))
sys.path.insert(0, PROJECT_ROOT)

# Backend-Funktionen direkt nutzen (in-process)
from backend.api.pipeline import (
    set_pipeline_configuration,
    start_pipeline,
    get_pipeline_status,
    export_session_csv,
    reset_pipeline,
)
from backend.api.dto.pipeline import PipelineConfigRequest

# Pfade relativ zum Script (tests/test_main.py) oder Projekt-Root
CONFIG_DIR = os.path.join(SCRIPT_DIR, 'configs')
EXPORTS_BASE = os.path.join(SCRIPT_DIR, 'exports')


def _next_run_dir() -> str:
    os.makedirs(EXPORTS_BASE, exist_ok=True)
    existing = [d for d in os.listdir(EXPORTS_BASE) if d.startswith('run_') and os.path.isdir(os.path.join(EXPORTS_BASE, d))]
    nums = []
    for d in existing:
        try:
            nums.append(int(d.split('_', 1)[1]))
        except Exception:
            pass
    n = (max(nums) + 1) if nums else 1
    out = os.path.join(EXPORTS_BASE, f'run_{n}')
    os.makedirs(out, exist_ok=True)
    return out


def _list_configs() -> list:
    if not os.path.isdir(CONFIG_DIR):
        return []
    return sorted([os.path.join(CONFIG_DIR, f) for f in os.listdir(CONFIG_DIR) if f.lower().endswith('.json')])


def _read_json(p: str) -> dict:
    with open(p, 'r', encoding='utf-8') as f:
        return json.load(f)


def _override_max_frames(cfg: dict, max_frames: int | None) -> dict:
    if max_frames is None:
        return cfg
    out = json.loads(json.dumps(cfg))  # deep copy
    for b in out.get('blocks', []):
        if b.get('type') == 'analysis_limit':
            b.setdefault('config', {})['max_frames'] = int(max_frames)
    return out


async def _wait_until_finished(timeout: int | None = 600) -> dict:
    # Wartet robust bis running=True, dann wieder False
    start = datetime.now().timestamp()
    running_seen = False
    while True:
        st = await get_pipeline_status()
        running = bool(st.get('running', False))
        if running:
            running_seen = True
        if running_seen and not running:
            return st
        if timeout is not None and datetime.now().timestamp() - start > timeout:
            return st
        await asyncio.sleep(0.1)


def _parse_csv_and_collect(csv_bytes: bytes) -> tuple:
    # Liefert: accepted_count, filter_id, filter_name, accepted_image_paths
    if not csv_bytes:
        return 0, 'unknown_filter', 'unknown', []
    lines = csv_bytes.decode('utf-8', errors='ignore').splitlines()
    rdr = csv.reader(lines, delimiter=';')
    header = next(rdr, [])
    idx = {name: i for i, name in enumerate(header)}
    def get(row, key, default=''):
        i = idx.get(key)
        return row[i] if i is not None and i < len(row) else default

    accepted_count = 0
    accepted_paths = []
    first_filter_id = ''
    first_filter_name = ''

    for row in rdr:
        if not row:
            continue
        if not first_filter_id:
            first_filter_id = get(row, 'filter_id', '')
        if not first_filter_name:
            first_filter_name = get(row, 'filter_name', '')
        try:
            acc = int(float(get(row, 'accepted', '0')))
        except Exception:
            acc = 0
        if acc == 1:
            accepted_count += 1
            p = get(row, 'image_path', '')
            if p:
                accepted_paths.append(p)
    return accepted_count, (first_filter_id or 'unknown_filter'), (first_filter_name or 'unknown'), accepted_paths


def _copy_accepted_frames(accepted_paths: list, target_dir: str) -> int:
    os.makedirs(target_dir, exist_ok=True)
    copied = 0
    for p in accepted_paths:
        src = p if os.path.isabs(p) else os.path.abspath(p)
        if os.path.isfile(src):
            dst = os.path.join(target_dir, os.path.basename(src))
            try:
                shutil.copy2(src, dst)
                copied += 1
            except Exception:
                pass
    return copied


async def run_one(cfg_path: str, out_dir: str, max_frames: int | None, wait_timeout: int | None = None) -> tuple:
    cfg = _read_json(cfg_path)
    cfg = _override_max_frames(cfg, max_frames)

    # Pfade in Import-Blocks relativ zum Projekt-Root auflösen
    for block in cfg.get('blocks', []):
        if block.get('type') == 'import':
            config = block.get('config', {})
            source_path = config.get('source_path', '')
            if source_path and not os.path.isabs(source_path):
                # Relativen Pfad zu absolutem Pfad (relativ zum Projekt-Root) machen
                abs_path = os.path.join(PROJECT_ROOT, source_path)
                if os.path.exists(abs_path):
                    config['source_path'] = abs_path
                else:
                    # Fallback: versuche mit normalisierten Pfaden
                    normalized = os.path.normpath(os.path.join(PROJECT_ROOT, source_path))
                    if os.path.exists(normalized):
                        config['source_path'] = normalized

    await reset_pipeline()
    # Konvertiere Dict in Pydantic-Modell
    request = PipelineConfigRequest(
        blocks=cfg.get('blocks', []),
        metadata=cfg.get('metadata', {})
    )
    await set_pipeline_configuration(request)
    start_resp = await start_pipeline()

    session_id = None
    if isinstance(start_resp, dict):
        session_id = start_resp.get('session_id')
    if session_id is None:
        session_id = getattr(start_resp, 'session_id', None)
    if session_id is None:
        session_id = str(int(datetime.now().timestamp()))

    await _wait_until_finished(timeout=wait_timeout)

    resp = await export_session_csv(session_id)
    csv_bytes = getattr(resp, 'body', None) or getattr(resp, 'content', None) or (resp if isinstance(resp, (bytes, bytearray)) else None)
    if not csv_bytes:
        csv_bytes = b''
    base = os.path.splitext(os.path.basename(cfg_path))[0]
    csv_path = os.path.join(out_dir, f'{base}.csv')
    with open(csv_path, 'wb') as f:
        f.write(csv_bytes)

    accepted_count, filter_id, filter_name, accepted_paths = _parse_csv_and_collect(csv_bytes)
    rel_csv = os.path.relpath(csv_path)
    
    print('\n' + '='*70)
    print(f'[OK ] {os.path.basename(cfg_path)} verarbeitet')
    print(f'      Akzeptiert: {accepted_count} Frames')
    print(f'      CSV: {rel_csv}')
    print('='*70 + '\n')

    return csv_path, filter_id, accepted_count, accepted_paths


async def _handle_export_prompt(accepted_count: int, filter_id: str, accepted_paths: list, out_dir: str) -> None:
    """Zeigt Export-Prompt und führt Export durch."""
    while True:
        print('Export-Optionen:')
        print('  1) akzeptierte Frames exportieren')
        print('  2) weiter ohne Export')
        choice = input('\nAuswahl (1/2): ').strip()
        if choice == '1':
            target_dir = os.path.join(out_dir, filter_id)
            copied = _copy_accepted_frames(accepted_paths, target_dir)
            print(f'\n-> {copied} akzeptierte Frames nach {os.path.relpath(target_dir)} kopiert.\n')
            break
        if choice == '2':
            print()
            break


def _main_menu() -> int:
    """Hauptmenü mit Exit-Option."""
    print('\n' + '='*70)
    print('Tests starten:')
    print('  1) einzelnes JSON auswählen')
    print('  2) alle JSONs im Ordner ausführen')
    print('  3) alle TRIAGE-Configs (ohne Pause, auto-Export, gemäß Config)')
    print('  4) Exit')
    print('='*70)
    while True:
        sel = input('\nAuswahl (1/2/3/4): ').strip()
        if sel in ('1', '2', '3', '4'):
            return int(sel)


async def main() -> None:
    if not os.path.isdir(CONFIG_DIR):
        print(f'Config-Ordner nicht gefunden: {CONFIG_DIR}')
        return
    configs = _list_configs()
    if not configs:
        print(f'Keine JSON-Configs in {CONFIG_DIR}')
        return

    run_dir = _next_run_dir()
    print(f'\nErgebnisse nach: {run_dir}\n')

    # Hauptschleife: Menü wird nach jeder Einzelauswahl wieder angezeigt
    while True:
        sel = _main_menu()
        
        if sel == 4:  # Exit
            print('\nProgramm beendet.')
            break
        
        # Keine Frame-Überschreibung: immer Werte aus der JSON-Config verwenden
        max_frames = None
        
        if sel == 1:  # Einzelnes JSON
            print('\nVerfügbare Configs:')
            for i, p in enumerate(configs, 1):
                print(f'  {i:2d}) {os.path.basename(p)}')
            print()
            while True:
                s = input('Nummer wählen: ').strip()
                try:
                    k = int(s)
                    assert 1 <= k <= len(configs)
                    break
                except Exception:
                    pass
            
            # Einzelnes JSON ausführen
            csv_path, filter_id, accepted_count, accepted_paths = await run_one(configs[k-1], run_dir, max_frames, wait_timeout=None)
            
            # Export-Prompt
            await _handle_export_prompt(accepted_count, filter_id, accepted_paths, run_dir)
            
            # Zurück zum Hauptmenü (Schleife läuft weiter)
            
        elif sel == 2:  # Alle JSONs
            print(f'\nStarte Batch-Verarbeitung von {len(configs)} Configs...\n')
            for idx, p in enumerate(configs, 1):
                print(f'[{idx}/{len(configs)}] Verarbeite {os.path.basename(p)}...')
                csv_path, filter_id, accepted_count, accepted_paths = await run_one(p, run_dir, max_frames, wait_timeout=None)
                
                # Export-Prompt bei jedem JSON
                await _handle_export_prompt(accepted_count, filter_id, accepted_paths, run_dir)
            
            print('\n' + '='*70)
            print(f'Batch-Verarbeitung abgeschlossen!')
            print(f'Ergebnisse in: {run_dir}')
            print('='*70 + '\n')
            # Zurück zum Hauptmenü

        elif sel == 3:  # TRIAGE-Only, auto export, use config as-is (mit Preflight)
            triage_configs = [p for p in configs if os.path.basename(p).startswith('triage__')]
            print(f'\nStarte TRIAGE-Autolauf von {len(triage_configs)} Configs (auto-Export, kein Prompt, Video/Limit aus Config)...\n')
            # Preflight: Quelle und Limit prüfen
            import pprint as _pp
            details = []
            for p in triage_configs:
                _cfg = _read_json(p)
                src = None
                limit = None
                for b in _cfg.get('blocks', []):
                    if b.get('type') == 'import':
                        src = b.get('config', {}).get('source_path')
                    if b.get('type') == 'analysis_limit':
                        limit = b.get('config', {}).get('max_frames')
                abs_src = os.path.join(PROJECT_ROOT, src) if src and not os.path.isabs(src) else src
                exists = os.path.exists(abs_src) if abs_src else False
                details.append((os.path.basename(p), src, exists, limit))
            # Alle Pfade identisch?
            paths = {d[1] for d in details}
            if len(paths) != 1 or None in paths:
                print('FEHLER: TRIAGE-Configs haben unterschiedliche oder fehlende source_path-Einträge:')
                for name, src, exists, limit in details:
                    print(f'  - {name}: source_path={src} (exists={exists}), max_frames={limit}')
                print('Bitte vereinheitliche source_path in allen TRIAGE-Configs. Abbruch.')
                return
            # Existenz prüfen
            if not all(d[2] for d in details):
                print('FEHLER: Mindestens ein konfiguriertes Video existiert nicht:')
                for name, src, exists, limit in details:
                    if not exists:
                        print(f'  - {name}: source_path={src} (exists={exists})')
                print('Bitte korrigiere die Pfade. Abbruch.')
                return
            for idx, p in enumerate(triage_configs, 1):
                # Verwende Config-Video aus JSON, setze max_frames auf 0 (unbegrenzt) für konsistente Läufe
                csv_path, filter_id, accepted_count, accepted_paths = await run_one(p, run_dir, max_frames=0, wait_timeout=None)
                # Auto-Export akzeptierter Bilder
                target_dir = os.path.join(run_dir, filter_id)
                copied = _copy_accepted_frames(accepted_paths, target_dir)
                print(f'[{idx}/{len(triage_configs)}] {os.path.basename(p)} -> akzeptiert: {accepted_count}, Export: {copied} Dateien')
            print('\n' + '='*70)
            print(f'TRIAGE-Autolauf abgeschlossen!')
            print(f'Ergebnisse in: {run_dir}')
            print('='*70 + '\n')


if __name__ == '__main__':
    asyncio.run(main())


