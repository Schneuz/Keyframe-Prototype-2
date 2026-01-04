import io
import os
import csv
import json
from typing import Dict, Any, Deque
from datetime import datetime

from fastapi import FastAPI, Response
from fastapi.responses import HTMLResponse
from PIL import Image
import cv2
import numpy as np
from collections import deque

from interfaces import Frame
from metrics import summary as metrics_summary


app = FastAPI()
_store: Dict[str, Deque[dict]] = {}  # Each channel stores a deque (ring buffer)
_global_frame_counter: int = 0  # Global frame counter for consistent IDs
_metrics = {
    "counts": {
        "raw": 0,
        "triage_keep": 0,
        "triage_drop": 0,
        "selected": 0,
        "accepted": 0,
    }
}

def reset_pipeline():
    """Reset all data for new video upload"""
    global _global_frame_counter
    print(f"RESET: Clearing {len(_store)} channels, frame counter was {_global_frame_counter}")
    _store.clear()
    _global_frame_counter = 0
    print(f"RESET OK: Pipeline zurückgesetzt, frame counter = {_global_frame_counter}")

def _get_thresholds_default() -> Dict[str, float]:
    # einfache Default-Werte – können via API überschrieben werden
    return {"hist_cosine_delta": 0.35}

# Erhöhe/entferne das UI-Frame-Limit, damit lange Runs möglich sind
MAX_FRAMES_PER_CHAN = 5000
THUMB_W = 160

def _ensure_channel(chan: str) -> None:
    if chan not in _store:
        _store[chan] = deque(maxlen=MAX_FRAMES_PER_CHAN)


def _encode_thumb_jpeg(bgr: np.ndarray, jpeg_quality: int) -> bytes:
    h, w = bgr.shape[:2]
    if w > THUMB_W:
        scale = THUMB_W / float(w)
        bgr = cv2.resize(bgr, (THUMB_W, int(round(h * scale))), interpolation=cv2.INTER_AREA)
    ok, buf = cv2.imencode('.jpg', bgr, [int(cv2.IMWRITE_JPEG_QUALITY), int(jpeg_quality)])
    return buf.tobytes() if ok else b""

def _store_frame(chan: str, frame: Frame, meta: Dict[str, Any], *, jpeg_quality: int = 60, store_image: bool = True) -> None:
    """Schnelleres, konfigurierbares Ablegen eines Frames in den globalen Store."""
    global _global_frame_counter
    _ensure_channel(chan)

    if "frame_id" in meta:
        frame_id = meta["frame_id"]
    else:
        _global_frame_counter += 1
        frame_id = _global_frame_counter

    jpeg_bytes = None
    if store_image:
        try:
            jpeg_bytes = _encode_thumb_jpeg(frame.data, jpeg_quality)
        except Exception:
            jpeg_bytes = None

    frame_data = {
        "id": frame_id,
        "jpeg": jpeg_bytes,
        "meta": meta,
        "timestamp": meta.get("ts_ms", 0),
    }

    _store[chan].append(frame_data)
    if chan in _metrics["counts"]:
        _metrics["counts"][chan] += 1


class RESTExporter:
    def __init__(self, host: str = "0.0.0.0", port: int = 8080,
                 tap_channels: list[str] | None = None,
                 jpeg_quality: int = 60,
                 store_drop_images: bool = True):
        self.host = host
        self.port = int(port)
        self.tap_channels = set(tap_channels or ["triage_keep", "triage_drop", "selected", "accepted"])  # drop inkludiert
        self.jpeg_quality = int(jpeg_quality)
        self.store_drop_images = bool(store_drop_images)

    async def tap(self, channel: str, frame: Frame, meta: Dict[str, Any]) -> None:
        # Channel-Filter: überspringe unerwünschte Kanäle
        if channel not in self.tap_channels:
            return
        # Für triage_drop Bilder optional nicht speichern
        store_img = not (channel == "triage_drop" and not self.store_drop_images)
        _store_frame(channel, frame, meta, jpeg_quality=self.jpeg_quality, store_image=store_img)

    async def emit(self, frame: Frame, meta: Dict[str, Any]) -> None:
        _store_frame("accepted", frame, meta, jpeg_quality=self.jpeg_quality, store_image=True)


@app.get("/", response_class=HTMLResponse)
async def root():
    """Einheitliche Hauptseite mit Tabs."""
    try:
        with open("ui.html", "r", encoding="utf-8") as f:
            content = f.read()
        return HTMLResponse(content=content)
    except Exception as e:
        return JSONResponse({"error": f"Could not load ui.html: {str(e)}"}, status_code=500)

@app.get("/ui.html", response_class=HTMLResponse)
async def get_ui():
    """Serviert die neue 3-Tab-UI."""
    try:
        with open("ui.html", "r", encoding="utf-8") as f:
            content = f.read()
        return HTMLResponse(content=content)
    except Exception as e:
        return JSONResponse({"error": f"Could not load ui.html: {str(e)}"}, status_code=500)

@app.get("/legacy", response_class=HTMLResponse)
def dashboard():
    # Channels with English descriptions
    chans = [
        ("triage_keep", "Triage: Keep", "Interesting frames (histogram filter)"),
        ("triage_drop", "Triage: Drop", "Too similar/boring frames"),
        ("selected", "AI Selection", "Real keyframes (TinySBD model)"),
        ("accepted", "Final Output", "After duplicate removal")
    ]
    tiles = "".join(
        f"""
        <div class=\"tile\">
          <h3>{title}</h3>
          <p class=\"desc\">{desc}</p>
          <div class=\"frame-grid\" id=\"grid_{chan}\">
            <!-- Frames will be populated by JavaScript when available -->
          </div>
          <div class=\"agg-table\" id=\"agg_{chan}_stats\"></div>
          <div class=\"agg-table\" id=\"agg_{chan}_drop\"></div>
          <div class=\"meta-info\" id=\"meta_{chan}\">No frames yet</div>
        </div>
        """
        for chan, title, desc in chans
    )
    html = """
<!DOCTYPE html>
<html>
<head>
  <meta charset=\"utf-8\"/>
  <title>Keyframe Dashboard</title>
  <style>
    body { font-family: sans-serif; margin: 12px; }
    .grid { display: grid; grid-template-columns: repeat(1, 1fr); gap: 16px; }
    .tile { border: 1px solid #ddd; border-radius: 8px; padding: 12px; background: #fafafa; margin-bottom: 16px; }
    .tile h3 { margin: 0 0 4px 0; color: #333; }
    .tile .desc { margin: 0 0 12px 0; font-size: 0.85em; color: #666; font-style: italic; }
    
    .frame-grid { 
      display: grid; 
      grid-template-columns: repeat(6, 1fr); 
      gap: 8px; 
      padding: 12px; 
      min-height: 120px;
      border: 1px solid #ddd;
      border-radius: 4px;
      background: #f9f9f9;
      max-height: 400px;
      overflow-y: auto;
      scroll-behavior: auto;
      contain: layout style;
    }
    
    .frame-item { 
      text-align: center; 
      position: relative;
      border: 3px solid transparent;
      border-radius: 6px;
      padding: 4px;
      background: white;
      aspect-ratio: 1;
      display: flex;
      flex-direction: column;
      justify-content: center;
    }
    
    .frame-item.current { border-color: #ff4444; box-shadow: 0 0 8px rgba(255, 68, 68, 0.3); }
    
    .frame-item img { 
      width: 100%; 
      height: auto; 
      max-height: 80%;
      object-fit: cover; 
      border-radius: 2px; 
      background: #eee;
      display: block;
      image-rendering: pixelated; /* kleine Thumbs nicht weichzeichnen */
    }
    
    .frame-item .frame-id { 
      font-size: 0.7em; 
      color: #666; 
      margin-top: 2px;
      font-weight: bold;
    }
    
    .meta-info { 
      background: #111; 
      color: #0f0; 
      padding: 8px; 
      border-radius: 4px; 
      font-family: monospace; 
      font-size: 0.8em; 
      margin-top: 8px;
      max-height: 100px;
      overflow-y: auto;
    }
    
    .uploader { border:2px dashed #888; padding:16px; margin-bottom:16px; border-radius:8px; }
    .uploader.drag { border-color:#0a84ff; background:#eef6ff; }
    .uploader input { display:none; }
    .uploader button { padding:8px 12px; }
    .agg-table { background:#101010; border:1px solid #1f1f1f; border-radius:4px; padding:8px; margin:8px 0; display:inline-block; }
    .agg-table table { border-collapse:collapse; color:#0f0; font-family:monospace; font-size:0.85em; }
    .agg-table th, .agg-table td { padding:4px 8px; border-bottom:1px solid #1f1f1f; text-align:left; white-space:nowrap; }
    .agg-table th { font-weight:bold; }
  </style>
  </head>
  <body>
    <h2>Live Pipeline</h2>
    <div id=\"controls\" class=\"uploader\" style=\"display:flex; gap:8px; align-items:flex-start; flex-wrap:wrap;\">
      <div>
        <button id=\"btnStart\">Start</button>
        <button id=\"btnStop\">Stop</button>
        <button id=\"btnContinue\">Continue</button>
        <button id=\"btnExport\">Export CSV</button>
      </div>
      <div style=\"display:flex; gap:12px; align-items:center;\">
        <label>Hist thr <input id=\"thrHist\" type=\"number\" step=\"0.01\" min=\"0\" max=\"2\" style=\"width:80px;\"/></label>
        <button id=\"btnApplyThr\">Apply</button>
      </div>
      <div id=\"runInfo\" style=\"font-family:monospace;\"></div>
      <div class=\"agg-table\" id=\"perf_table\" style=\"margin-left:auto;\"></div>
      <div style=\"display:flex; flex-direction:column; gap:6px;\">
        <button id=\"btnRefreshPerf\">Refresh Metrics</button>
      </div>
    </div>
    <div id=\"uploader\" class=\"uploader\" style=\"border:2px dashed #888; padding:16px; margin-bottom:16px; border-radius:8px;\">
      <p><b>Video hochladen</b> – per Drag&Drop oder Button (simulierter Live-Stream).</p>
      <button id=\"btnPick\" type=\"button\">Datei auswählen…</button>
      <input id=\"filePick\" type=\"file\" accept=\"video/*\" onchange=\"window.onFilePickChange && window.onFilePickChange(event)\" style=\"display:none\" />
      <div id=\"upStatus\"></div>
    </div>
    <div class=\"grid\">{tiles}</div>
    <script>
      var chans = ["raw","triage_keep","triage_drop","selected","accepted"];
      var filePick = document.getElementById('filePick');
      var btnPick = document.getElementById('btnPick');
      var uploader = document.getElementById('uploader');
      var upStatus = document.getElementById('upStatus');
      var btnStart = document.getElementById('btnStart');
      var btnStop = document.getElementById('btnStop');
      var btnExport = document.getElementById('btnExport');
      var thrHist = document.getElementById('thrHist');
      var btnApplyThr = document.getElementById('btnApplyThr');
      var runInfo = document.getElementById('runInfo');

      function setUpStatus(txt){ upStatus.textContent = txt; }
      window.onFilePickChange = function(e) {
        try {
          var el = document.getElementById('filePick');
          if (el && el.files && el.files.length) {
            console.log('[Upload] file selected:', el.files[0] ? { name: el.files[0].name, size: el.files[0].size } : null);
            uploadFile(el.files[0]);
          } else {
            setUpStatus('Keine Datei ausgewählt');
          }
        } catch(err) { console.error('onFilePickChange error', err); }
      }

      async function uploadFile(file){
        const fd = new FormData();
        fd.append('file', file, file.name);
        setUpStatus('Lade hoch…');
        try {
          console.log('[Upload] start');
          const res = await fetch('/upload', { method: 'POST', body: fd });
          console.log('[Upload] response status:', res.status);
          if (!res.ok){
            let msg = '';
            try { msg = await res.text(); } catch(e) {}
            setUpStatus('Upload fehlgeschlagen: '+res.status+' '+msg);
            return;
          }
          const j = await res.json();
          setUpStatus('OK: '+(j.path || '')+' – Status: '+(j.status||''));
          runInfo.textContent = 'Status: '+(j.status||'');
          console.log('[Upload] ready, path:', j && j.path);
          // Polling NICHT mehr automatisch starten – Start-Button nutzen
        } catch(e) { setUpStatus('Fehler: '+e); }
      }

      async function fetchThresholds(){
        try{
          const r = await fetch('/triage/thresholds');
          const j = await r.json();
          if (j && j.hist_cosine_delta != null) thrHist.value = j.hist_cosine_delta;
        }catch(e){ console.warn('thr fetch fail', e); }
      }

      async function applyThresholds(){
        var body = { hist_cosine_delta: parseFloat(thrHist.value) };
        const r = await fetch('/triage/thresholds', { method:'POST', headers:{'Content-Type':'application/json'}, body: JSON.stringify(body)});
        if (!r.ok){ console.error('thr apply fail'); return; }
        console.log('thresholds updated');
      }

      async function startRun(){
        console.log('[Run] start requested');
        try {
          const r = await fetch('/run/start', { method:'POST' });
          if (!r.ok) {
            const txt = await r.text().catch(()=>(''));
            runInfo.textContent = 'Start failed: ' + r.status + ' ' + txt;
            console.warn('[Run] start failed', r.status, txt);
            return;
          }
          let j = null;
          try { j = await r.json(); } catch(e) {
            const t = await r.text().catch(()=>(''));
            runInfo.textContent = 'Start parse error: ' + t;
            console.warn('[Run] start parse error', t);
            return;
          }
          runInfo.textContent = 'Run: '+(j.run_id||'?');
          console.log('[Run] started', j);
          startPolling();
        } catch(e) {
          runInfo.textContent = 'Start exception: ' + e;
          console.error('[Run] start exception', e);
        }
      }

      async function stopRun(){
        console.log('[Run] stop requested');
        try {
          const r = await fetch('/run/stop', { method:'POST' });
          if (!r.ok) {
            const t = await r.text().catch(()=>(''));
            console.warn('[Run] stop failed', r.status, t);
          }
        } catch(e) {
          console.error('[Run] stop exception', e);
        }
        runInfo.textContent = 'Status: DONE';
        stopPolling();
      }

      async function exportCSV(){
        const r = await fetch('/export', { method:'POST' });
        const j = await r.json();
        console.log('[Export] done', j);
        alert('Export: '+JSON.stringify(j));
      }

      // Debug removed to avoid f-string brace conflicts

      if (btnPick && filePick) {
        btnPick.addEventListener('click', function(e) {
          e.preventDefault();
          e.stopPropagation();
          filePick.click();
        });
        
        filePick.addEventListener('change', function(e) {
          console.log('File selected:', filePick.files);
          if (filePick.files.length) uploadFile(filePick.files[0]);
        });
      } else {
        console.error('Upload elements not found!');
      }

      // Controls
      if (btnStart) btnStart.addEventListener('click', startRun);
      if (btnStop) btnStop.addEventListener('click', stopRun);
      if (btnContinue) btnContinue.addEventListener('click', async function(){
        try {
          const r = await fetch('/run/continue', { method:'POST' });
          if (!r.ok){ console.warn('Continue failed', r.status); return; }
          startPolling();
        } catch(e){ console.error('Continue exception', e); }
      });
      if (btnExport) btnExport.addEventListener('click', exportCSV);
      if (btnApplyThr) btnApplyThr.addEventListener('click', applyThresholds);
      fetchThresholds();

      if (uploader) {
        ['dragenter','dragover'].forEach(function(ev) {
          uploader.addEventListener(ev, function(e) {
            e.preventDefault();
            e.stopPropagation();
            uploader.classList.add('drag');
          });
        });

        ['dragleave','drop'].forEach(function(ev) {
          uploader.addEventListener(ev, function(e) {
            e.preventDefault();
            e.stopPropagation();
            uploader.classList.remove('drag');
          });
        });

        uploader.addEventListener('drop', function(e) {
          var f = (e.dataTransfer && e.dataTransfer.files && e.dataTransfer.files[0]) || null;
          if (f) uploadFile(f);
        });
      }
      
      var blank = 'data:image/svg+xml;utf8,' + encodeURIComponent('<svg xmlns="http://www.w3.org/2000/svg" width="80" height="60"><rect width="100%" height="100%" fill="#f5f5f5" stroke="#ddd" stroke-width="1"/></svg>');

      // Inkrementelles Rendering: alte Frames bleiben erhalten
      var frameState = {};

      async function updateFrameGrid(channel) {
        try {
          const res = await fetch('/frames/' + channel);
          const frames = await res.json();
          const grid = document.getElementById('grid_' + channel);
          const metaEl = document.getElementById('meta_' + channel);

          if (!frames || frames.length === 0) {
            grid.innerHTML = '<div class="no-frames-msg" style="padding: 20px; color: #999; text-align: center; grid-column: 1 / -1;">No frames yet</div>';
            metaEl.textContent = 'No frames';
            frameState[channel] = 0;
            return;
          }

          // Entferne evtl. vorhandene Platzhalter-Nachricht, sobald Frames existieren
          var placeholder = grid.querySelector('.no-frames-msg');
          if (placeholder) {
            placeholder.remove();
          }

          // Falls Reset (z. B. nach neuem Upload): komplett neu aufbauen
          const rendered = frameState[channel] || 0;
          if (frames.length < rendered) {
            grid.innerHTML = '';
            frameState[channel] = 0;
          }

          const start = frameState[channel] || 0;
          const scrollTop = grid.scrollTop;
          const scrollLeft = grid.scrollLeft;

          // Aggregation: pro Filter Werte (mean/median/min/max) und Drop-Breakdown
          function firstNumeric(obj){
            if (!obj) return null;
            for (const k of Object.keys(obj)){
              const v = obj[k];
              if (typeof v === 'number' && Number.isFinite(v)) return v;
            }
            return null;
          }
          function stats(arr){
            if (!arr.length) return null;
            const sorted = [...arr].sort((a,b)=>a-b);
            const n = sorted.length;
            const mean = sorted.reduce((s,v)=>s+v,0)/n;
            const median = (n%2? sorted[(n-1)/2] : (sorted[n/2-1]+sorted[n/2])/2);
            return { n, mean, median, min: sorted[0], max: sorted[n-1] };
          }
          const perFilterValues = {}; // {filter: number[]}
          const dropByFilter = {}; // nur für triage_drop
          for (let i=0;i<frames.length;i++){
            const tf = (frames[i].meta && frames[i].meta.triage_filters) || [];
            for (const flt of tf){
              const fname = flt.filter || 'Unknown';
              const val = firstNumeric(flt.diag);
              if (val != null){
                if (!perFilterValues[fname]) perFilterValues[fname] = [];
                perFilterValues[fname].push(Number(val));
              }
              if (channel === 'triage_drop' && flt && flt.passed === false){
                dropByFilter[fname] = (dropByFilter[fname]||0)+1;
              }
            }
          }
          // Baue Aggregats-Zeile
          // Render Aggregationstabellen
      function renderAggTable(statsMap, targetId){
            const target = document.getElementById(targetId);
            if (!target) return;
            const keys = Object.keys(statsMap);
            if (!keys.length){ target.innerHTML=''; return; }
        let html = '<table><thead><tr><th>Filter</th><th>mean</th><th>median</th><th>min</th><th>max</th><th>n</th></tr></thead><tbody>';
        keys.forEach((k)=>{
              const s = statsMap[k];
              if (!s) return;
          html += '<tr>'+
            '<td>'+k+'</td>'+
            '<td>'+s.mean.toFixed(3)+'</td>'+
            '<td>'+s.median.toFixed(3)+'</td>'+
            '<td><a href="#" data-chan="'+(targetId.includes('triage_drop')?'triage_drop':'triage_keep')+'" data-filter="'+k+'" data-type="min" class="lnk-minmax">'+s.min.toFixed(3)+'</a></td>'+
            '<td><a href="#" data-chan="'+(targetId.includes('triage_drop')?'triage_drop':'triage_keep')+'" data-filter="'+k+'" data-type="max" class="lnk-minmax">'+s.max.toFixed(3)+'</a></td>'+
            '<td>'+s.n+'</td>'+
          '</tr>';
            });
            html += '</tbody></table>';
            target.innerHTML = html;
        // Klick-Handler für Min/Max: lade passende Frame-ID über /triage/minmax
        target.querySelectorAll('.lnk-minmax').forEach(function(a){
          a.addEventListener('click', async function(ev){
            ev.preventDefault();
            try{
              const chan = a.getAttribute('data-chan');
              const filterName = a.getAttribute('data-filter');
              const t = a.getAttribute('data-type');
              const r = await fetch('/triage/minmax/'+chan);
              if (!r.ok) return;
              const j = await r.json();
              const st = (j && j.stats && j.stats[filterName]) || null;
              if (!st) return;
              const id = (t==='min') ? st.min_id : st.max_id;
              if (!id) return;
              // Scrolle zu Frame in der entsprechenden Grid und markiere kurz
              const img = document.querySelector('#grid_'+chan+' img[src="/frame/'+chan+'/'+id+'"]');
              if (img){
                img.scrollIntoView({behavior:'smooth', block:'center'});
                const parent = img.closest('.frame-item');
                if (parent){ parent.classList.add('current'); setTimeout(()=>parent.classList.remove('current'), 1500); }
              }
              // Öffne Originalbild im Overlay (wie Klick auf Thumb) falls PAUSED
              try{
                const rp = await fetch('/run/paused');
                const jp = await rp.json();
                if (jp && jp.paused){
                  const resp = await fetch('/frame_original/' + id);
                  if (resp.ok){
                    const blob = await resp.blob();
                    const url = URL.createObjectURL(blob);
                    const ov = document.createElement('div');
                    ov.style.position='fixed'; ov.style.inset='0'; ov.style.background='rgba(0,0,0,0.85)';
                    ov.style.display='flex'; ov.style.alignItems='center'; ov.style.justifyContent='center'; ov.style.zIndex='9999';
                    const im = document.createElement('img');
                    im.src = url; im.style.maxWidth='95vw'; im.style.maxHeight='95vh'; im.style.boxShadow='0 0 16px rgba(0,0,0,0.6)'; im.style.borderRadius='6px';
                    ov.appendChild(im);
                    ov.addEventListener('click', function(){ document.body.removeChild(ov); URL.revokeObjectURL(url); });
                    document.body.appendChild(ov);
                  }
                }
              }catch(_e){}
            }catch(e){ console.error('min/max click failed', e);}          
          });
        });
          }
          const aggStatsMap = {};
          Object.keys(perFilterValues).forEach((fname)=>{ const s = stats(perFilterValues[fname]); if (s) aggStatsMap[fname] = s; });
          renderAggTable(aggStatsMap, 'agg_'+channel+'_stats');
          if (channel === 'triage_drop'){
            const dropTarget = document.getElementById('agg_'+channel+'_drop');
            if (dropTarget){
              const keys = Object.keys(dropByFilter);
              if (keys.length){
                let html = '<table><thead><tr><th>Filter (drop reason)</th><th>count</th></tr></thead><tbody>';
                keys.sort((a,b)=>dropByFilter[b]-dropByFilter[a]).forEach((k)=>{ html += '<tr><td>'+k+'</td><td>'+dropByFilter[k]+'</td></tr>'; });
                html += '</tbody></table>';
                dropTarget.innerHTML = html;
              } else { dropTarget.innerHTML = ''; }
            }
          } else {
            const dropTarget = document.getElementById('agg_'+channel+'_drop');
            if (dropTarget) dropTarget.innerHTML = '';
          }

          for (let i = start; i < frames.length; i++) {
            const f = frames[i];
            const isLatest = i === frames.length - 1;
            const el = document.createElement('div');
            el.className = 'frame-item ' + (isLatest ? 'current' : '');
            const img = document.createElement('img');
            img.src = '/frame/' + channel + '/' + f.id;
            img.alt = 'Frame ' + f.id;
            img.onerror = function() { this.src = blank; };
            // Bei Pause: Klick lädt Originalbild (falls vorhanden) im einfachen Overlay
            img.style.cursor = 'zoom-in';
            img.addEventListener('click', async function(){
              try{
                const r = await fetch('/run/paused');
                const j = await r.json();
                if (!(j && j.paused)) return;
                const resp = await fetch('/frame_original/' + f.id);
                if (!resp.ok) return;
                const blob = await resp.blob();
                const url = URL.createObjectURL(blob);
                const ov = document.createElement('div');
                ov.style.position='fixed'; ov.style.inset='0'; ov.style.background='rgba(0,0,0,0.85)';
                ov.style.display='flex'; ov.style.alignItems='center'; ov.style.justifyContent='center'; ov.style.zIndex='9999';
                const im = document.createElement('img');
                im.src = url; im.style.maxWidth='95vw'; im.style.maxHeight='95vh'; im.style.boxShadow='0 0 16px rgba(0,0,0,0.6)'; im.style.borderRadius='6px';
                ov.appendChild(im);
                ov.addEventListener('click', function(){ document.body.removeChild(ov); URL.revokeObjectURL(url); });
                document.body.appendChild(ov);
              }catch(e){}
            });
            const idDiv = document.createElement('div');
            idDiv.className = 'frame-id';
            idDiv.textContent = f.id;
            el.appendChild(img);
            el.appendChild(idDiv);
            // Filter-Details-Tabelle
            if (f.meta && f.meta.triage_filters && f.meta.triage_filters.length) {
              var table = document.createElement('table');
              table.style.fontSize = '0.6em';
              table.style.width = '100%';
              table.style.marginTop = '4px';
              table.style.borderCollapse = 'collapse';
              table.style.backgroundColor = '#fafafa';
              // Header
              var thead = document.createElement('thead');
              var hrow = document.createElement('tr');
              ['Filter', 'Wert', 'Schwelle', 'Status'].forEach(function(h){
                var th = document.createElement('th');
                th.textContent = h;
                th.style.padding = '2px';
                th.style.borderBottom = '1px solid #ccc';
                th.style.textAlign = 'left';
                th.style.fontSize = '0.9em';
                th.style.fontWeight = 'bold';
                hrow.appendChild(th);
              });
              thead.appendChild(hrow);
              table.appendChild(thead);
              // Body
              var tbody = document.createElement('tbody');
              f.meta.triage_filters.forEach(function(flt){
                var tr = document.createElement('tr');
                tr.style.backgroundColor = flt.passed ? '#e8f5e9' : '#ffebee';
                // Filter Name
                var td1 = document.createElement('td');
                td1.textContent = flt.filter || '-';
                td1.style.padding = '2px 4px';
                td1.style.borderBottom = '1px solid #eee';
                tr.appendChild(td1);
                // Wert (aus diag extrahieren)
                var td2 = document.createElement('td');
                var val = '-';
                if (flt.diag) {
                  var firstKey = Object.keys(flt.diag).filter(function(k){ return typeof flt.diag[k] === 'number'; })[0];
                  if (firstKey) val = flt.diag[firstKey].toFixed(2);
                }
                td2.textContent = val;
                td2.style.padding = '2px 4px';
                td2.style.borderBottom = '1px solid #eee';
                tr.appendChild(td2);
                // Schwelle (falls vorhanden)
                var td3 = document.createElement('td');
                var thr = '-';
                if (flt.diag) {
                  if (flt.diag.thr !== undefined) {
                    thr = flt.diag.thr.toFixed(2);
                  } else if (flt.diag.min_y !== undefined || flt.diag.max_y !== undefined) {
                    var a = (flt.diag.min_y !== undefined) ? flt.diag.min_y.toFixed(0) : '-';
                    var b = (flt.diag.max_y !== undefined) ? flt.diag.max_y.toFixed(0) : '-';
                    thr = a + '–' + b;
                  } else if (flt.diag.min_var !== undefined) {
                    thr = '≥' + flt.diag.min_var.toFixed(1);
                  } else if (flt.diag.min_sat !== undefined) {
                    thr = '≥' + flt.diag.min_sat.toFixed(1);
                  } else if (flt.diag.max_peaks !== undefined) {
                    thr = '≤' + Number(flt.diag.max_peaks).toFixed(0);
                  }
                }
                td3.textContent = thr;
                td3.style.padding = '2px 4px';
                td3.style.borderBottom = '1px solid #eee';
                tr.appendChild(td3);
                // Status
                var td4 = document.createElement('td');
                td4.textContent = flt.passed ? '✓ Pass' : '✗ Fail';
                td4.style.padding = '2px 4px';
                td4.style.borderBottom = '1px solid #eee';
                td4.style.fontWeight = 'bold';
                td4.style.color = flt.passed ? '#2e7d32' : '#c62828';
                tr.appendChild(td4);
                tbody.appendChild(tr);
              });
              table.appendChild(tbody);
              el.appendChild(table);
            } else {
              // Fallback: alte Darstellung
              var diag = (f.meta && f.meta.triage_diag) ? Object.entries(f.meta.triage_diag).map(function(pair){
                var k = pair[0]; var v = pair[1];
                return k + ': ' + (typeof v==='number'?v.toFixed(3):v);
              }).join(' | ') : '';
              if (diag) {
                var d = document.createElement('div');
                d.style.fontSize = '0.65em';
                d.style.color = '#444';
                d.textContent = diag;
                el.appendChild(d);
              }
            }
            grid.appendChild(el);
          }

          // Markiere letztes Element als current
          const items = grid.querySelectorAll('.frame-item');
          items.forEach(function(item, idx){ item.classList.toggle('current', idx === frames.length - 1); });

          frameState[channel] = frames.length;

          grid.scrollTop = scrollTop;
          grid.scrollLeft = scrollLeft;

          const latest = frames[frames.length - 1];
          // Build concise summary/diagnostics per channel
          var summary = 'Frames: ' + frames.length;
          if (channel === 'selected' || channel === 'accepted') {
            summary = (channel === 'selected' ? 'Selected' : 'Final') + ': ' + frames.length;
          } else {
            summary += ' | Latest #' + latest.id;
          }
          metaEl.textContent = summary;
          if (frames.length !== rendered) {
            console.log('[Frames]', channel, '->', frames.length, 'latest #', latest.id);
          }
        } catch (e) {
          console.error('Error updating ' + channel + ':', e);
        }
      }
      
      var isPolling = false;
      var pollInterval = null;
      
      async function tick() {
        if (isPolling) { return; }
        
        isPolling = true;
        try {
          // Polling komplett überspringen, wenn PAUSED
          try{
            const pr = await fetch('/run/paused');
            const pj = await pr.json();
            if (pj && pj.paused){
              isPolling = false;
              return; // In Pause keine GETs für Frames (Originalbild via Klick erlaubt)
            }
          }catch(e){}
          for (var i=0;i<chans.length;i++) {
            await updateFrameGrid(chans[i]);
          }
          // Perf-Panel ggf. aktualisieren
          const perf = await fetchPerf();
          renderPerf(perf);
        } catch(e) {
          console.error('Tick Fehler:', e);
        } finally {
          isPolling = false;
        }
      }
      
      function startPolling() {
        if (pollInterval) clearInterval(pollInterval);
        pollInterval = setInterval(tick, 3000); // Viel langsamer: 3 Sekunden statt 700ms
        tick(); // Sofort einmal ausführen
      }
      
      function stopPolling() {
        if (pollInterval) {
          clearInterval(pollInterval);
          pollInterval = null;
          console.log('Polling gestoppt');
        }
      }
      
      // Intelligentes Polling: Stoppen wenn Tab nicht sichtbar
      document.addEventListener('visibilitychange', function() {
        if (document.hidden) {
          stopPolling();
        } else {
          startPolling();
        }
      });
      
      // Bei Seiten-Verlassen stoppen
      window.addEventListener('beforeunload', stopPolling);
      
      // WICHTIG: Polling NICHT automatisch starten – erst nach Upload

      // --- Performance Metrics UI ---
      async function fetchPerf(){
        try{
          const r = await fetch('/metrics');
          if (!r.ok) return null;
          return await r.json();
        }catch(e){ return null; }
      }

      function renderPerf(perf){
        const el = document.getElementById('perf_table');
        if (!el) return;
        if (!perf || !perf.perf) { el.innerHTML = '<i>No metrics yet</i>'; return; }
        const p = perf.perf;
        function val(x){ return (x!=null && Number.isFinite(x)) ? x.toFixed(2) : '-'; }
        // Gesamtzeit TRIAGE für relative Anteile
        let triageTotal = 0;
        try{
          const tri = p.triage || {};
          Object.keys(tri).forEach((k)=>{ const m = tri[k]; if (m && m.time_ms && Number.isFinite(m.time_ms.mean)) triageTotal += (m.time_ms.mean||0); });
        }catch(e){}
        function row(name, agg, group){
          const t = agg.time_ms || {};
          const cpu = agg.cpu_pct || {};
          const ram = agg.ram_mb || {};
          const gpu = agg.gpu_pct || {};
          const gpum = agg.gpu_mem_mb || {};
          const isTriage = group === 'triage';
          const timePct = (isTriage && triageTotal>0 && Number.isFinite(t.mean)) ? ((t.mean/triageTotal)*100.0) : null;
          const barWidth = (timePct!=null) ? timePct.toFixed(1)+'%' : '0%';
          const bar = (timePct!=null) ? `<div style="background:#0f0;height:4px;width:${barWidth};margin-top:2px"></div>` : '';
          return `<tr>
            <td>${name}</td>
            <td>${val(t.mean)}</td>
            <td>${val(t.max)}</td>
            <td>${t.n ?? '-'}</td>
            <td>${timePct!=null ? timePct.toFixed(1)+'%' : '-'}</td>
            <td>${val(cpu.mean)}</td>
            <td>${val(ram.mean)}</td>
            <td>${val(gpu.mean)}</td>
            <td>${val(gpum.mean)}</td>
            <td style="width:120px">${bar}</td>
          </tr>`;
        }
        let html = `<table>
          <thead><tr>
            <th>Filter/Model</th><th>ms(mean)</th><th>ms(max)</th><th>n</th>
            <th>Zeit%</th><th>CPU%</th><th>RAM(MB)</th><th>GPU%</th><th>GPUMem(MB)</th><th>Sequenz</th>
          </tr></thead><tbody>`;
        const addGroup = (g)=>{
          const gobj = p[g] || {};
          const keys = Object.keys(gobj);
          if (!keys.length) return;
          html += `<tr><td colspan="10" style="font-weight:bold;background:#1a1a1a;color:#0f0">${g.toUpperCase()}</td></tr>`;
          keys.sort().forEach((name)=>{ html += row(name, gobj[name], g); });
        };
        addGroup('triage');
        addGroup('ai');
        addGroup('pipeline');
        addGroup('io');
        addGroup('startup');
        html += `</tbody></table>`;
        el.innerHTML = html;
      }

      async function refreshPerfIfPaused(){
        try{
          const r = await fetch('/run/paused');
          const j = await r.json();
          if (j && j.paused){
            const perf = await fetchPerf();
            renderPerf(perf);
          }
        }catch(e){}
      }

      const btnRefreshPerf = document.getElementById('btnRefreshPerf');
      if (btnRefreshPerf){
        btnRefreshPerf.addEventListener('click', async function(){
          const perf = await fetchPerf();
          renderPerf(perf);
        });
      }

      // Auto-Refresh: alle 3s nur in PAUSE für Perf-Panel
      setInterval(refreshPerfIfPaused, 3000);
    </script>
  </body>
  </html>
"""
    return html.replace("{tiles}", tiles)


@app.get("/health")
async def health_check():
    """System-Health-Check."""
    return {
        "status": "healthy",
        "version": "2.0.0",
        "features": [
            "block_based_pipeline",
            "drag_drop_ui",
            "multi_export_modes",
            "session_management",
            "ai_integration"
        ]
    }

@app.get("/channels")
def channels():
    return {"channels": list(_store.keys())}


@app.get("/favicon.ico")
def favicon():
    """Liefert ein winziges transparentes Favicon, um 404-Logs zu vermeiden."""
    try:
        buf = io.BytesIO()
        img = Image.new("RGBA", (16, 16), (0, 0, 0, 0))
        img.save(buf, format="ICO")
        return Response(content=buf.getvalue(), media_type="image/x-icon")
    except Exception:
        return Response(status_code=204)


@app.get("/.well-known/appspecific/com.chrome.devtools.json")
def devtools_manifest():
    """Antwortet leer, damit Chrome-DevTools-Anfrage nicht als 404 erscheint."""
    return Response(content=b"{}", media_type="application/json")


@app.get("/triage/thresholds")
def get_thresholds():
    # Thresholds werden in main.py gehalten; falls dort nicht vorhanden, Default liefern
    try:
        from main import app as main_app  # circular-safe read
        th = getattr(main_app.state, "thresholds", None)
        if th is None:
            th = _get_thresholds_default()
        return th
    except Exception:
        return _get_thresholds_default()


@app.post("/triage/thresholds")
def set_thresholds(payload: Dict[str, float]):
    try:
        from main import app as main_app
        th = getattr(main_app.state, "thresholds", None)
        if th is None:
            th = {}
            main_app.state.thresholds = th
        for k, v in payload.items():
            try:
                th[k] = float(v)
            except Exception:
                pass
        return {"ok": True, "thresholds": th}
    except Exception as exc:
        return {"ok": False, "error": str(exc)}


@app.get("/frames/{chan}")
def get_frames(chan: str):
    """Get all frames for a channel with metadata"""
    frames = _store.get(chan, [])
    safe = []
    for f in frames:
        meta = dict(f.get("meta", {}))
        # Bytefelder (z. B. orig_jpeg) nicht JSON-serialisieren
        if isinstance(meta.get("orig_jpeg"), (bytes, bytearray)):
            # Optional: Nur Größe anzeigen
            meta["orig_jpeg_size"] = len(meta["orig_jpeg"])  # reine Info
            del meta["orig_jpeg"]
        safe.append({"id": f.get("id"), "meta": meta, "timestamp": f.get("timestamp")})
    return safe


@app.get("/triage/minmax/{chan}")
def triage_minmax(chan: str):
    """Liefert pro Filter die Frame-IDs mit min/max Messwert (separat für keep und drop).

    chan sollte 'triage_keep' oder 'triage_drop' sein.
    """
    if chan not in ("triage_keep", "triage_drop"):
        return {"ok": False, "error": "invalid channel"}
    frames = _store.get(chan, [])
    stats: Dict[str, Dict[str, Any]] = {}
    for fr in frames:
        meta = fr.get("meta", {})
        flist = meta.get("triage_filters", []) or []
        for flt in flist:
            name = flt.get("filter") or "Unknown"
            diag = flt.get("diag") or {}
            # Erster numerischer Wert als Key-Metrik (wie im UI)
            key_val = None
            for k, v in diag.items():
                if isinstance(v, (int, float)):
                    key_val = float(v)
                    break
            if key_val is None:
                continue
            s = stats.setdefault(name, {"min_val": None, "min_id": None, "max_val": None, "max_id": None})
            if s["min_val"] is None or key_val < s["min_val"]:
                s["min_val"] = key_val
                s["min_id"] = fr.get("id")
            if s["max_val"] is None or key_val > s["max_val"]:
                s["max_val"] = key_val
                s["max_id"] = fr.get("id")
    return {"ok": True, "channel": chan, "stats": stats}


@app.get("/debug/store_status")
def debug_store_status():
    """Debug-Endpoint: Zeigt den aktuellen Status des Stores."""
    return {
        "ok": True,
        "channels": list(_store.keys()),
        "channel_counts": {chan: len(frames) for chan, frames in _store.items()},
        "total_frames": sum(len(frames) for frames in _store.values()),
        "sample_frames": {
            chan: [
                {
                    "id": frame.get("id"),
                    "has_meta": "meta" in frame,
                    "has_triage_filters": "triage_filters" in frame.get("meta", {}),
                    "triage_filters_count": len(frame.get("meta", {}).get("triage_filters", []))
                }
                for frame in list(frames)[:3]  # Erste 3 Frames als Sample
            ]
            for chan, frames in _store.items() if frames
        }
    }


@app.get("/triage/filter_stats/{chan}")
def triage_filter_stats(chan: str):
    """Liefert detaillierte Statistiken pro Filter für einen Channel.
    
    Berechnet Mean, Median, Min, Max aller Frame-Werte pro Filter.
    Zeigt Grenzwerte und Prozentsätze der Frames über/unter Grenze.
    
    Args:
        chan: Channel-Name (z.B. 'triage_keep', 'triage_drop')
    
    Returns:
        Dict mit Filter-Statistiken im Format:
        {
            "filter_name": {
                "values": {"mean": X, "median": X, "min": X, "max": X, "n": X},
                "threshold": {"min": X, "max": X, "type": "range|min|max"},
                "percentage": {"above_threshold": X, "below_threshold": X}
            }
        }
    """
    if chan not in ("triage_keep", "triage_drop"):
        return {"ok": False, "error": "invalid channel"}
    
    frames = _store.get(chan, [])
    if not frames:
        return {"ok": True, "channel": chan, "stats": {}}
    
    # Sammle alle Filter-Werte
    filter_values: Dict[str, List[float]] = {}
    filter_thresholds: Dict[str, Dict[str, Any]] = {}
    
    for fr in frames:
        meta = fr.get("meta", {})
        flist = meta.get("triage_filters", []) or []
        
        for flt in flist:
            name = flt.get("filter") or "Unknown"
            diag = flt.get("diag") or {}
            
            # Ersten numerischen Wert als Key-Metrik extrahieren
            key_val = None
            for k, v in diag.items():
                if isinstance(v, (int, float)):
                    key_val = float(v)
                    break
            
            if key_val is not None:
                if name not in filter_values:
                    filter_values[name] = []
                filter_values[name].append(key_val)
                
                # Threshold-Informationen aus diag extrahieren
                if name not in filter_thresholds:
                    filter_thresholds[name] = {"type": "unknown", "min": None, "max": None}
                
                # Threshold-Typ und Werte bestimmen
                if "min_y" in diag and "max_y" in diag:
                    filter_thresholds[name] = {
                        "type": "range",
                        "min": float(diag["min_y"]),
                        "max": float(diag["max_y"])
                    }
                elif "min_var" in diag:
                    filter_thresholds[name] = {
                        "type": "min",
                        "min": float(diag["min_var"]),
                        "max": None
                    }
                elif "min_sat" in diag:
                    filter_thresholds[name] = {
                        "type": "min",
                        "min": float(diag["min_sat"]),
                        "max": None
                    }
                elif "diff_thr" in diag:
                    filter_thresholds[name] = {
                        "type": "min",
                        "min": float(diag["diff_thr"]),
                        "max": None
                    }
                elif "max_peaks" in diag:
                    filter_thresholds[name] = {
                        "type": "max",
                        "min": None,
                        "max": float(diag["max_peaks"])
                    }
                elif "thr" in diag:
                    filter_thresholds[name] = {
                        "type": "min",
                        "min": float(diag["thr"]),
                        "max": None
                    }
    
    # Berechne Statistiken für jeden Filter
    result_stats = {}
    
    for filter_name, values in filter_values.items():
        if not values:
            continue
            
        # Sortiere Werte für Median-Berechnung
        sorted_values = sorted(values)
        n = len(values)
        
        # Statistische Werte berechnen
        mean_val = sum(values) / n
        median_val = sorted_values[n // 2] if n % 2 == 1 else (sorted_values[n // 2 - 1] + sorted_values[n // 2]) / 2
        min_val = min(values)
        max_val = max(values)
        
        # Threshold-Informationen
        threshold_info = filter_thresholds.get(filter_name, {"type": "unknown", "min": None, "max": None})
        
        # Prozentsätze berechnen
        above_threshold = 0.0
        below_threshold = 0.0
        
        if threshold_info["type"] == "range" and threshold_info["min"] is not None and threshold_info["max"] is not None:
            # Range: Werte zwischen min und max sind "gut"
            within_range = sum(1 for v in values if threshold_info["min"] <= v <= threshold_info["max"])
            above_threshold = ((n - within_range) / n) * 100.0
            below_threshold = 0.0  # Bei Range gibt es kein "unter"
        elif threshold_info["type"] == "min" and threshold_info["min"] is not None:
            # Minimum: Werte >= min sind "gut"
            above_threshold = (sum(1 for v in values if v >= threshold_info["min"]) / n) * 100.0
            below_threshold = (sum(1 for v in values if v < threshold_info["min"]) / n) * 100.0
        elif threshold_info["type"] == "max" and threshold_info["max"] is not None:
            # Maximum: Werte <= max sind "gut"
            above_threshold = (sum(1 for v in values if v <= threshold_info["max"]) / n) * 100.0
            below_threshold = (sum(1 for v in values if v > threshold_info["max"]) / n) * 100.0
        
        result_stats[filter_name] = {
            "values": {
                "mean": round(mean_val, 3),
                "median": round(median_val, 3),
                "min": round(min_val, 3),
                "max": round(max_val, 3),
                "n": n
            },
            "threshold": threshold_info,
            "percentage": {
                "above_threshold": round(above_threshold, 1),
                "below_threshold": round(below_threshold, 1)
            }
        }
    
    return {"ok": True, "channel": chan, "stats": result_stats}


@app.get("/frame/{chan}/{frame_id}")
def get_frame_image(chan: str, frame_id: int):
    """Get specific frame image by ID"""
    frames = _store.get(chan, [])
    frame = next((f for f in frames if f["id"] == frame_id), None)
    if not frame or "jpeg" not in frame:
        return Response(status_code=404)
    return Response(content=frame["jpeg"], media_type="image/jpeg")


@app.get("/run/paused")
def run_paused():
    try:
        from main import app as main_app
        return {"paused": bool(getattr(main_app.state, "run_status", "") == "PAUSED")}
    except Exception:
        return {"paused": False}


@app.get("/frame_original/{frame_id}")
def frame_original(frame_id: int):
    """Originalbild (volle Auflösung) für einen Frame liefern – nur wenn PAUSED."""
    try:
        from main import app as main_app
        if getattr(main_app.state, "run_status", "") != "PAUSED":
            return Response(status_code=423)  # Locked, nur in Pause erlaubt
    except Exception:
        return Response(status_code=500)

    # Suche Frame über alle Kanäle hinweg und bevorzuge Einträge mit orig_jpeg
    found_any = None
    found_with_orig = None
    for frames in _store.values():
        for fr in frames:
            if fr.get("id") == frame_id:
                if found_any is None:
                    found_any = fr
                if fr.get("meta", {}).get("orig_jpeg") is not None:
                    found_with_orig = fr
    fr = found_with_orig or found_any
    if not fr:
        return Response(status_code=404)
    meta = fr.get("meta", {})
    # On-Demand (bevorzugt echtes Original): aus Quelle nachladen, wenn Referenz vorhanden
    ref = meta.get("orig_ref")
    try:
        if ref and isinstance(ref, dict):
            path = ref.get("path")
            idx = int(ref.get("index", 0))
            if path:
                cap = cv2.VideoCapture(path)
                try:
                    # Direkt zum gewünschten Frame springen
                    cap.set(cv2.CAP_PROP_POS_FRAMES, idx)
                    ok, frame = cap.read()
                finally:
                    cap.release()
                if ok and frame is not None:
                    ok2, buf = cv2.imencode('.jpg', frame, [int(cv2.IMWRITE_JPEG_QUALITY), 90])
                    if ok2:
                        return Response(content=buf.tobytes(), media_type="image/jpeg")
    except Exception:
        pass
    # Fallback: gespeichertes kleines JPEG zurückgeben
    orig = meta.get("orig_jpeg")
    if orig:
        return Response(content=orig, media_type="image/jpeg")
    return Response(status_code=404)


# Legacy endpoints for backward compatibility
@app.get("/latest/{chan}/meta")
def latest_meta(chan: str):
    frames = _store.get(chan, [])
    if not frames:
        return {"ok": False, "meta": None}
    latest = frames[-1]
    return {"ok": True, "meta": latest["meta"]}


@app.get("/latest/{chan}/jpeg")
def latest_jpeg(chan: str):
    frames = _store.get(chan, [])
    if not frames:
        return Response(status_code=404)
    latest = frames[-1]
    return Response(content=latest["jpeg"], media_type="image/jpeg")


@app.post("/export")
def export_csv():
    """Exportiert eine CSV-Zusammenfassung aller Frames inkl. Meta.

    Für den Prototyp: schreibt nach ./exports/run_<n>.csv
    """
    os.makedirs("exports", exist_ok=True)
    try:
        from main import app as main_app
        run_id = getattr(main_app.state, "run_id", 0)
        thresholds = getattr(main_app.state, "thresholds", _get_thresholds_default())
    except Exception:
        run_id = 0
        thresholds = _get_thresholds_default()

    dst = os.path.join("exports", f"run_{int(run_id)}.csv")
    with open(dst, "w", newline="", encoding="utf-8") as f:
        # Verwende Semikolon als Trennzeichen für bessere Excel-Kompatibilität (de-DE)
        w = csv.writer(f, delimiter=';')
        # Kopf mit Konfig
        w.writerow(["run_id", run_id])
        w.writerow(["thresholds", json.dumps(thresholds)])
        w.writerow(["channels", ",".join(sorted(_store.keys()))])
        w.writerow([])
        # Spalten: besser lesbarer Timestamp
        w.writerow(["channel","frame_id","timestamp_iso","stage","triage_diag_json"]) 
        for chan, frames in _store.items():
            for fr in frames:
                meta = fr.get("meta", {})
                tri = meta.get("triage_diag")
                ts_ms = fr.get("timestamp")
                try:
                    ts_iso = datetime.fromtimestamp(float(ts_ms)/1000.0).strftime("%Y-%m-%d %H:%M:%S.%f")[:-3]
                except Exception:
                    ts_iso = str(ts_ms)
                w.writerow([
                    chan,
                    fr.get("id"),
                    ts_iso,
                    meta.get("stage"),
                    json.dumps(tri) if tri is not None else "",
                ])
    totals = {k: len(v) for k, v in _store.items()}
    return {"ok": True, "path": dst, "totals": totals, "run_id": int(run_id)}


@app.get("/metrics")
def metrics():
    """Einfache REST-Metriken inkl. Performance-Übersicht."""
    totals = {k: len(v) for k, v in _store.items()}
    perf = metrics_summary()
    resp = {
        "counts": _metrics["counts"],
        "totals": totals,
        "known_channels": list(_store.keys()),
        "frame_counter": _global_frame_counter,
        "perf": perf,
    }
    return resp


@app.post("/export_metrics")
def export_metrics_csv():
    """Exportiert die aggregierten Performance-Metriken als CSV."""
    os.makedirs("exports", exist_ok=True)
    try:
        from main import app as main_app
        run_id = int(getattr(main_app.state, "run_id", 0))
    except Exception:
        run_id = 0
    perf = metrics_summary()
    dst = os.path.join("exports", f"run_{run_id}_metrics.csv")
    import csv as _csv
    with open(dst, "w", newline="", encoding="utf-8") as f:
        w = _csv.writer(f, delimiter=';')
        w.writerow(["group","name","stat","mean","max","n"])
        for g, names in (perf or {}).items():
            for n, agg in (names or {}).items():
                w.writerow([g,n,"time_ms", (agg.get("time_ms",{}).get("mean")), (agg.get("time_ms",{}).get("max")), (agg.get("time_ms",{}).get("n",0))])
                w.writerow([g,n,"cpu_pct", (agg.get("cpu_pct",{}).get("mean")), (agg.get("cpu_pct",{}).get("max")), (agg.get("cpu_pct",{}).get("n",0))])
                w.writerow([g,n,"ram_mb", (agg.get("ram_mb",{}).get("mean")), (agg.get("ram_mb",{}).get("max")), (agg.get("ram_mb",{}).get("n",0))])
                w.writerow([g,n,"gpu_pct", (agg.get("gpu_pct",{}).get("mean")), (agg.get("gpu_pct",{}).get("max")), (agg.get("gpu_pct",{}).get("n",0))])
                w.writerow([g,n,"gpu_mem_mb", (agg.get("gpu_mem_mb",{}).get("mean")), (agg.get("gpu_mem_mb",{}).get("max")), (agg.get("gpu_mem_mb",{}).get("n",0))])
    return {"ok": True, "path": dst}


