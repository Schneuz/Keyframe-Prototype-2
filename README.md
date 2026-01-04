# Keyframe Pipeline v2.0

Eine modulare Video-Analyse-Pipeline zur automatischen Extraktion und Filterung von Keyframes aus Videomaterial.

## 📋 Übersicht

Die Keyframe Pipeline v2.0 ist ein leistungsfähiges Tool zur intelligenten Analyse von Videodaten. Das System ermöglicht es, durch eine konfigurierbare Kette von Verarbeitungsblöcken qualitativ hochwertige Frames automatisch zu identifizieren und zu exportieren.

### Hauptfunktionen

- **Modulare Block-Architektur**: Flexible Pipeline-Konfiguration mit wiederverwendbaren Komponenten
- **Intelligente Triage-Filter**: Automatisches Aussortieren von unscharfen, dunklen oder minderwertigen Frames
- **KI-basierte Analyse**: Shot Boundary Detection, Objekterkennung (YOLO), Aesthetic Scoring
- **Web-basierte UI**: Intuitive Bedienung über moderne Browser-Oberfläche
- **Session-Management**: Organisierte Verwaltung von Analyse-Sessions
- **Preset-System**: Vordefinierte Konfigurationen für verschiedene Use Cases

## 🎯 Use Cases

- **Sport-Analyse**: Automatische Erkennung von Action-Highlights
- **Content-Moderation**: Extraktion relevanter Frames aus großen Videoarchiven
- **Qualitätssicherung**: Identifikation von technischen Problemen in Videomaterial
- **Highlight-Generierung**: Automatische Zusammenstellung der besten Momente
- **Shot-Boundary-Detection**: Erkennung von Szenenwechseln

## 🏗️ Architektur

### Pipeline-Blöcke

1. **Source**: Videoquelle (Datei oder Synthetic)
2. **Frame Limit**: Begrenzung der zu verarbeitenden Frames
3. **Triage Filters**: Qualitäts-basierte Filterung
   - BlurVariance (Schärfe)
   - MeanLuma (Helligkeit)
   - VarLuma (Kontrast)
   - Saturation (Farbsättigung)
   - FrameDiff (Bewegungserkennung)
   - HistogramPeaks (Muster-Erkennung)
4. **AI Analysis**: KI-basierte Inhaltserkennung
5. **Downscale**: Optionale Größenanpassung
6. **Export**: Speicherung der Ergebnisse

### Technologie-Stack

**Backend:**
- FastAPI (Web Framework)
- PyTorch (Deep Learning)
- OpenCV & PyAV (Videoverarbeitung)
- Pydantic (Validierung)

**Frontend:**
- Vanilla JavaScript (SPA)
- Modern CSS

**Computer Vision:**
- YOLO (Objekterkennung)
- Custom Shot Boundary Detection
- Aesthetic Scoring Models

## 🚀 Installation

### Voraussetzungen

- Python 3.10 oder höher
- (Optional) CUDA-fähige GPU für beschleunigte KI-Inferenz

### Setup

1. Repository klonen:
```bash
git clone https://github.com/Schneuz/Keyframe-Prototype-2.git
cd Keyframe-Prototype-2
```

2. Virtual Environment erstellen:
```bash
python -m venv .venv
# Windows:
.venv\Scripts\activate
# Linux/Mac:
source .venv/bin/activate
```

3. Dependencies installieren:
```bash
pip install -r requirements.txt
```

4. Anwendung starten:
```bash
python main.py
```

5. Browser öffnen:
```
http://localhost:8000
```

## 📖 Verwendung

### Basis-Workflow

1. **Video hochladen**: Wähle eine Videodatei über die UI
2. **Pipeline konfigurieren**: Setze Filter-Parameter oder wähle ein Preset
3. **Analyse starten**: Starte die Verarbeitung
4. **Ergebnisse ansehen**: Betrachte die extrahierten Keyframes
5. **Export**: Lade die Ergebnisse als ZIP herunter

### Presets

Das System bietet vordefinierte Konfigurationen:

- **Default**: Ausgewogene Einstellungen für allgemeine Anwendungen
- **Fast**: Optimiert für Geschwindigkeit
- **High Quality**: Maximale Qualität, langsamer

### Filter-Konfiguration

#### Action-Level Empfehlungen

**High Action (Sport, Kampf):**
- FrameDiff: `> 5.0`
- BlurVariance: `> 500` (oder deaktiviert)
- MeanLuma: `5 - 255` (tolerant)

**Mid Action (Interview, Doku):**
- FrameDiff: `> 2.0`
- BlurVariance: `> 1500`
- MeanLuma: `20 - 230`

**Low Action (Überwachung):**
- FrameDiff: `> 0.5`
- BlurVariance: `> 500`
- VarLuma: `> 10.0`

#### Camera-Quality Empfehlungen

**High Quality (4K, Profi):**
- BlurVariance: `> 2000`
- VarLuma: `> 50.0`
- Saturation: `> 40.0`

**Mid Quality (Smartphone):**
- BlurVariance: `> 1000`
- VarLuma: `> 10.0`
- Saturation: `> 15.0`

**Low Quality (CCTV):**
- BlurVariance: `> 100`
- VarLuma: `> 1.0`
- Saturation: `> 0.0`

## 📊 Filter-Wertebereiche

### BlurVariance (Schärfe)
- `< 100`: Unbrauchbar
- `100 - 500`: Sehr unscharf / Motion Blur
- `500 - 1500`: Akzeptabel
- `> 2000`: Gestochen scharf

### MeanLuma (Helligkeit, 0-255)
- `< 10`: Stockfinster
- `10 - 40`: Dunkle Szene
- `40 - 200`: Normal
- `> 230`: Überbelichtet

### FrameDiff (Bewegung, 0-255)
- `< 0.5`: Standbild
- `0.5 - 2.0`: Leichte Bewegung
- `2.0 - 10.0`: Normale Action
- `> 20.0`: Harter Schnitt

## 🔧 API-Endpunkte

- `GET /` - Web UI
- `GET /health` - Health Check
- `GET /api/registry/filters` - Verfügbare Filter
- `GET /api/registry/models` - Verfügbare KI-Modelle
- `POST /api/pipeline/start` - Pipeline starten
- `POST /api/pipeline/stop` - Pipeline stoppen
- `GET /api/blocks/config` - Aktuelle Konfiguration
- `POST /api/presets/save` - Preset speichern

## 📁 Projektstruktur

```
keyframe_prototype_v2/
├── backend/
│   ├── api/          # FastAPI Router
│   ├── core/         # Pipeline-Logik & Filter
│   ├── models/       # KI-Modelle
│   └── services/     # Export, Metrics, Sessions
├── static/           # Frontend (HTML/JS/CSS)
├── config/           # Presets & Konfigurationen
├── tests/            # Test-Konfigurationen
├── main.py           # Einstiegspunkt
└── requirements.txt  # Python Dependencies
```

## 🧪 Tests

```bash
pytest tests/
```

## 📝 Lizenz

Dieses Projekt ist proprietär.

## 👥 Autor

Manuel Schneuwly

## 🤝 Beitragen

Dieses Projekt befindet sich in aktiver Entwicklung. Feedback und Vorschläge sind willkommen.

## 📧 Kontakt

Für Fragen und Support: [GitHub Issues](https://github.com/Schneuz/Keyframe-Prototype-2/issues)

---

**Version**: 2.0.0  
**Letztes Update**: Januar 2026
