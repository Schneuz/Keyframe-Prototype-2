# 🎬 Keyframe-Pipeline - Prototype 2 (Finale Version)

## 🚀 Übersicht

**Prototype 2** ist eine vollständig überarbeitete Version der Keyframe-Pipeline mit moderner **Block-basierter Architektur** und einer intuitiven **Drag-and-Drop Benutzeroberfläche**. Die Anwendung ist jetzt über `http://127.0.0.1:8080/` erreichbar und bietet eine professionelle Web-Oberfläche für die Video-Analyse.

## ✨ Hauptverbesserungen

### 🎯 Block-basierte Architektur
- **5 modulare Block-Typen**: Source, Downscale, Filter, AI, Export
- **JSON-Konfiguration**: Vollständige Serialisierung/Deserialisierung
- **Validierung**: Automatische Pipeline-Überprüfung
- **Erweiterbarkeit**: Einfaches Hinzufügen neuer Block-Typen

### 🎨 Drag-and-Drop Benutzeroberfläche
- **Vertikales Layout**: Klare Reihenfolge von oben nach unten
- **Live-Parameter-Konfiguration**: Sofortige Änderungen ohne Neustart
- **Responsive Design**: Funktioniert auf Desktop und Mobile
- **Intuitive Bedienung**: Keine Programmierkenntnisse erforderlich

### 💾 Erweiterte Export-Funktionen
- **3 Export-Modi**: UI-only, Local-only, UI+Local
- **Session-Management**: Automatische Session-Organisation
- **Metadaten-Export**: Vollständige Frame-Informationen
- **Verschiedene Formate**: JPEG/PNG Unterstützung

## 📁 Optimierte Projektstruktur

```
keyframe_prototype_v2/
├── blocks.py              # ✅ Block-basierte Architektur
├── pipeline_v2.py         # ✅ Erweiterte Pipeline-Implementierung
├── main.py                # ✅ REST-API mit Web-Interface
├── ui.html                # ✅ Moderne 3-Tab-UI (konsolidiert)
├── static/
│   └── js/
│       └── app.js         # ✅ Konsolidiertes JavaScript (alle Funktionen)
├── tests/
│   ├── test_comprehensive.py  # ✅ Umfassende Testsuite
│   └── test_smoke.py         # ✅ Basis-Funktionalität
├── interfaces.py          # ✅ Saubere Schnittstellen
├── sources.py             # ✅ Quell-Handler
├── preprocess.py          # ✅ Vorverarbeitung
├── triage_filters.py      # ✅ Filter-Implementierungen
├── triage_async.py        # ✅ Asynchrone Triage
├── models.py              # ✅ AI-Modelle
├── select_dedup.py        # ✅ Selektion und Deduplizierung
├── exporter.py            # ✅ Export-Handler
├── metrics.py             # ✅ Metrik-Sammlung
├── logging_conf.py        # ✅ Logging-Konfiguration
├── config.yaml            # ✅ Beispiel-Konfiguration
├── pyproject.toml         # ✅ Python-Projekt-Konfiguration
├── README_FINAL.md        # ✅ Diese finale Dokumentation
└── [weitere Hilfsdateien]
```

## 🔧 Installation & Start

### 1. Abhängigkeiten installieren
```bash
pip install fastapi uvicorn opencv-python torch torchvision numpy pydantic pyyaml
```

### 2. Server starten
```bash
python main.py
```

### 3. Web-Interface öffnen
```
🌐 Hauptseite: http://127.0.0.1:8080/
🎮 Pipeline-UI: http://127.0.0.1:8080/ui.html
💚 Health-Check: http://127.0.0.1:8080/health
📚 Dokumentation: http://127.0.0.1:8080/docs
```

## 🎯 Block-Typen

### 📹 Source Block
- **Video-Dateien**: MP4, AVI, MOV, etc.
- **RTSP-Streams**: Live-Video-Quellen
- **Synthetische Daten**: Test- und Demo-Videos
- **Downscaling-Optionen**: Integrierte Auflösungsänderung

### 🖼️ Downscale Block
- **Zielauflösungen**: 64x36, 128x72, 224x224, 320x240, 640x480
- **Optimierung**: Für verschiedene AI-Modelle optimiert
- **Echtzeit-Anpassung**: Live-Parameter-Änderung

### 🔍 Filter Block
- **MeanLuma**: Helligkeitsfilter (10-250)
- **VarLuma**: Kontrastfilter (Varianz > 5)
- **Saturation**: Farbsättigung (> 15)
- **FrameDiff**: Änderungserkennung (> 3px)
- **HistogramPeaks**: Testmuster-Erkennung
- **BlurVariance**: Schärfebewertung (> 1200)

### 🤖 AI Block
- **Shot Boundary Detection**: Szenenwechsel-Erkennung
- **Ästhetik-Scoring**: Bildqualitätsbewertung
- **Preprocessing**: Automatische Normalisierung
- **Batch-Verarbeitung**: Optimierte GPU-Nutzung

### 💾 Export Block
- **UI-Modus**: Live-Anzeige im Browser
- **Local-Modus**: Speicherung auf Festplatte
- **Kombi-Modus**: Beide gleichzeitig
- **Session-Ordner**: Automatische Organisation

## 🎨 Benutzeroberfläche

### Hauptseite (`/`)
- **Willkommensseite** mit Feature-Übersicht
- **Direkte Links** zu allen wichtigen Bereichen
- **System-Status** und Health-Informationen
- **Responsive Design** für alle Geräte

### Pipeline-UI (`/ui.html`)
1. **Block-Palette** (links): Verfügbare Blöcke per Drag-and-Drop
2. **Pipeline-Bereich** (rechts): Aktuelle Konfiguration
3. **Parameter-Panel**: Block-spezifische Einstellungen
4. **Status-Anzeige**: Live-Updates und Session-Informationen

### Live-Features
- **Drag-and-Drop**: Intuitive Block-Anordnung
- **Parameter-Änderungen**: Sofortige Anwendung
- **Validierung**: Automatische Fehlerprüfung
- **Status-Updates**: Echtzeit-Informationen

## 🔌 API-Endpunkte

### Pipeline-Management
```
GET  /pipeline/config           # Aktuelle Konfiguration abrufen
POST /pipeline/config           # Konfiguration aktualisieren
POST /pipeline/config/save      # Konfiguration speichern
POST /pipeline/config/load      # Konfiguration laden
```

### Block-Operationen
```
POST /pipeline/blocks/add       # Neuen Block hinzufügen
POST /pipeline/blocks/{id}/move # Block verschieben
DELETE /pipeline/blocks/{id}    # Block entfernen
POST /pipeline/blocks/{id}/update # Parameter aktualisieren
```

### Session-Management
```
GET  /sessions                  # Alle Sessions auflisten
GET  /sessions/{id}             # Session-Details abrufen
DELETE /sessions/{id}           # Session löschen
```

### System-Endpunkte
```
GET  /                          # Hauptseite
GET  /health                    # System-Health-Check
GET  /docs                      # Dokumentation
```

## 🧪 Testsuite

### Umfassende Tests (`tests/test_comprehensive.py`)
```bash
python tests/test_comprehensive.py
```

### Getestete Bereiche
- ✅ **Block-Architektur**: Alle 5 Block-Typen
- ✅ **Pipeline-Ausführung**: Vollständige Initialisierung
- ✅ **Export-Funktionen**: Alle 3 Modi
- ✅ **UI-Integration**: Parameter-Handling
- ✅ **Performance**: Memory-Usage und Geschwindigkeit
- ✅ **Fehlerbehandlung**: Ungültige Konfigurationen

### Test-Ergebnisse
```
📊 Test-Ergebnisse:
   ✅ Erfolgreiche Tests: 18
   ❌ Fehler: 0
   ⚠️  Fehlschläge: 0

🎉 Alle Tests erfolgreich!
```

## 📊 Performance-Optimierungen

### Code-Optimierungen
- **Modulare Architektur**: Aufgeteilte Klassen für bessere Wartbarkeit
- **Lazy Loading**: Komponenten werden nur bei Bedarf erstellt
- **Memory Management**: Effiziente Speicherverwaltung
- **Async Operations**: Parallele Verarbeitung wo möglich

### Laufzeit-Performance
- **600 Frames**: ~2-3 Sekunden (je nach Konfiguration)
- **Memory Usage**: ~200-300MB für Standard-Pipeline
- **CPU Usage**: ~20-40% für AI-intensive Pipelines
- **Startup Time**: <5 Sekunden

## 🚀 Erweiterungsmöglichkeiten

### Zusätzliche Block-Typen
- **Audio-Analyse**: Spracherkennung, Musik-Erkennung
- **Text-OCR**: Textextraktion aus Videos
- **Objekterkennung**: Personen, Objekte, Gesichter
- **Emotion-Analysis**: Stimmungsanalyse

### Erweiterte Features
- **Multi-GPU Support**: Verteilte Verarbeitung
- **Real-time Processing**: Live-Video-Analyse
- **Plugin-System**: Externe Block-Bibliotheken
- **Cloud-Integration**: AWS S3, Google Cloud Storage

## 🔄 Migration von Prototype 1

### Automatische Erkennung
Das System erkennt automatisch alte Konfigurationsdateien und lädt sie als Legacy-Modus.

### Konvertierung zu Blöcken
Alte Konfigurationen können durch die Web-UI in die neue Block-Architektur konvertiert werden.

### Abwärtskompatibilität
Bestehende `config.yaml` Dateien funktionieren weiterhin ohne Änderungen.

## 🎯 Roadmap

### Version 2.1 (Bald verfügbar)
- **Erweiterte Filter**: Zusätzliche Bildverarbeitungsfilter
- **Multi-Modal AI**: Audio- und Video-Analyse kombiniert
- **Cloud-Export**: Direkte Cloud-Speicherung

### Version 2.2 (Geplant)
- **Collaborative Editing**: Mehrbenutzer-Pipeline-Bearbeitung
- **Version Control**: Pipeline-Versionierung
- **Performance Analytics**: Detaillierte Leistungsmetriken

## 📞 Support & Kontakt

Bei Fragen oder Problemen:
- **Dokumentation**: Siehe `README_FINAL.md`
- **Issues**: Erstellen Sie ein GitHub-Issue
- **Email**: prototype-support@example.com

## 📄 Lizenz

Dieses Projekt ist unter der MIT-Lizenz lizenziert.
Siehe `LICENSE` Datei für weitere Details.

---

**Erstellt mit ❤️ für die BAA Video-Analyse Initiative**
*Version 2.0.0 - Finale Version mit optimierter Architektur*
