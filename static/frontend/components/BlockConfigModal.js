/**
 * BlockConfigModal - Modal für die Konfiguration von Pipeline-Blöcken
 * 
 * Diese Komponente bietet intuitive Formulare für alle Block-Typen:
 * - Source-Block: File-Upload mit Progress
 * - Triage-Block: Filter-Liste mit Drag-and-Drop
 * - AI-Block: Modell-Auswahl aus Registry
 * - Export-Block: Export-Optionen
 */

class BlockConfigModal {
    constructor() {
        this.modal = null;
        this.currentBlock = null;
        this.filterList = null;
        this.availableModels = {};
        
        this.init();
    }
    
    init() {
        this.createModal();
        this.loadAvailableModels();
    }
    
    createModal() {
        this.modal = document.createElement('div');
        this.modal.className = 'modal-overlay';
        this.modal.style.display = 'none';
        this.modal.innerHTML = `
            <div class="modal-content modal-large">
                <div class="modal-header">
                    <h3 id="modal-title">Block-Konfiguration</h3>
                    <button class="modal-close" onclick="blockConfigModal.close()">×</button>
                </div>
                <div class="modal-body" id="modal-body">
                    <!-- Inhalt wird dynamisch geladen -->
                </div>
                <div class="modal-footer">
                    <button class="btn btn-secondary" onclick="blockConfigModal.close()">Abbrechen</button>
                    <button class="btn btn-primary" onclick="blockConfigModal.save()">Speichern</button>
                </div>
            </div>
        `;
        
        document.body.appendChild(this.modal);
    }
    
    async loadAvailableModels() {
        try {
            const response = await fetch('/api/models/available');
            if (response.ok) {
                const data = await response.json();
                this.availableModels = data;
            }
        } catch (error) {
            console.error('Fehler beim Laden der verfügbaren Modelle:', error);
        }
    }
    
    open(blockId) {
        try {
            if (!window.pipelineBuilder) {
                throw new Error('PipelineBuilder nicht verfügbar');
            }
            
            this.currentBlock = window.pipelineBuilder.getBlock(blockId);
            if (!this.currentBlock) {
                throw new Error(`Block ${blockId} nicht gefunden`);
            }
            
            this.renderModal();
            this.modal.style.display = 'flex';
            
            // Fokus auf erstes Input-Element
            setTimeout(() => {
                const firstInput = this.modal.querySelector('input, select');
                if (firstInput) {
                    firstInput.focus();
                }
            }, 100);
        } catch (error) {
            console.error('Fehler beim Öffnen der Block-Konfiguration:', error);
            if (window.pipelineBuilder && window.pipelineBuilder.showNotification) {
                window.pipelineBuilder.showNotification(`Fehler: ${error.message}`, 'error');
            }
        }
    }
    
    close() {
        this.modal.style.display = 'none';
        this.currentBlock = null;
        if (this.filterList) {
            this.filterList = null;
        }
        // Cleanup globale FilterList-Instanz
        if (window.filterList) {
            window.filterList = null;
        }
    }
    
    save() {
        if (!this.currentBlock) return;
        
        // Sammle alle Formulardaten
        const formData = this.collectFormData();
        
        // Validiere Daten
        const validation = this.validateFormData(formData);
        if (!validation.valid) {
            this.showValidationErrors(validation.errors);
            return;
        }
        
        // Aktualisiere Block
        window.pipelineBuilder.updateBlock(this.currentBlock.id, {
            name: formData.name,
            enabled: formData.enabled,
            config: formData.config
        });
        
        this.close();
        this.showNotification('Block erfolgreich aktualisiert', 'success');
    }
    
    renderModal() {
        const title = document.getElementById('modal-title');
        const body = document.getElementById('modal-body');
        
        title.textContent = `${this.getBlockIcon(this.currentBlock.type)} ${this.currentBlock.name}`;
        
        // Entfernt: Allgemeine Einstellungen (Name-Feld)
        let html = '';
        
        // Block-spezifische Konfiguration
        switch (this.currentBlock.type) {
            case 'import':
                html += this.renderImportConfig();
                break;
            case 'export':
                html += this.renderExportConfig();
                break;
            case 'source':
                html += this.renderSourceConfig();
                break;
            case 'downscale':
                html += this.renderDownscaleConfig();
                break;
            case 'filter':
                html += this.renderFilterConfig();
                break;
            case 'ai':
                html += this.renderAIConfig();
                break;
            case 'batch_analyzer':
                html += this.renderBatchAnalyzerConfig();
                break;
            case 'analysis_limit':
                html += this.renderAnalysisLimitConfig();
                break;
        }
        
        body.innerHTML = html;
        
        // Initialisiere Tabellen-UI für Triage-Block
        if (this.currentBlock.type === 'filter') {
            this.initTriageTable();
        }
        // Initialisiere Tabellen-UI für AI-Block
        if (this.currentBlock.type === 'ai') {
            this.initAITable();
        }
        
        // Initialisiere Event-Listener für Import-Block
        if (this.currentBlock.type === 'import') {
            this.initImportEventListeners();
        }
        
        // Initialisiere Event-Listener für Batch-Analyzer-Block
        if (this.currentBlock.type === 'batch_analyzer') {
            this.initBatchAnalyzerEventListeners();
        }
    }
    
    renderSourceConfig() {
        const config = this.currentBlock.config;
        return `
            <div class="form-section">
                <h4>Quell-Konfiguration</h4>
                <div class="form-row">
                    <div class="form-group">
                        <label>Quell-Typ</label>
                        <select class="form-control" id="source-type">
                            <option value="file" ${config.source_type === 'file' ? 'selected' : ''}>Datei</option>
                            <option value="rtsp" ${config.source_type === 'rtsp' ? 'selected' : ''}>RTSP Stream</option>
                            <option value="synthetic" ${config.source_type === 'synthetic' ? 'selected' : ''}>Synthetisch</option>
                        </select>
                    </div>
                    <div class="form-group">
                        <label>Dateipfad / Stream-URL</label>
                        <input type="text" class="form-control" id="source-path" value="${config.source_path || ''}" 
                               placeholder="Pfad zur Video-Datei oder RTSP-URL">
                    </div>
                </div>
                
                <div class="form-row">
                    <div class="form-group">
                        <label>Downscaling aktivieren</label>
                        <label class="toggle-switch">
                            <input type="checkbox" id="downscale-enabled" ${config.downscale_enabled ? 'checked' : ''}>
                            <span class="slider"></span>
                        </label>
                    </div>
                    <div class="form-group">
                        <label>Downscale-Breite</label>
                        <input type="number" class="form-control" id="downscale-width" value="${config.downscale_width || 64}">
                    </div>
                    <div class="form-group">
                        <label>Downscale-Höhe</label>
                        <input type="number" class="form-control" id="downscale-height" value="${config.downscale_height || 36}">
                    </div>
                </div>
                
                <div class="form-group">
                    <label>Datei-Upload</label>
                    <div class="file-upload-area" id="file-upload-area">
                        <input type="file" id="file-input" accept="video/*" style="display: none;">
                        <button class="btn btn-primary" onclick="document.getElementById('file-input').click()">
                            📁 Datei auswählen
                        </button>
                        <div class="upload-progress" id="upload-progress" style="display: none;">
                            <div class="progress-bar">
                                <div class="progress-fill" id="progress-fill"></div>
                            </div>
                            <span class="progress-text" id="progress-text">Uploading...</span>
                        </div>
                    </div>
                </div>
            </div>
        `;
    }
    
    renderDownscaleConfig() {
        const config = this.currentBlock.config;
        const presets = [
            [64, 36], [128, 72], [224, 224], [320, 240], [640, 480]
        ];
        
        return `
            <div class="form-section">
                <h4>Auflösungs-Konfiguration</h4>
                <div class="form-row">
                    <div class="form-group">
                        <label>Preset-Auflösung</label>
                        <select class="form-control" id="preset-resolution" onchange="blockConfigModal.applyPresetResolution(this.value)">
                            <option value="">Benutzerdefiniert</option>
                            ${presets.map(([w, h]) => `
                                <option value="${w}x${h}" ${config.target_width === w && config.target_height === h ? 'selected' : ''}>
                                    ${w} × ${h}
                                </option>
                            `).join('')}
                        </select>
                    </div>
                </div>
                
                <div class="form-row">
                    <div class="form-group">
                        <label>Ziel-Breite</label>
                        <input type="number" class="form-control" id="target-width" value="${config.target_width || 128}">
                    </div>
                    <div class="form-group">
                        <label>Ziel-Höhe</label>
                        <input type="number" class="form-control" id="target-height" value="${config.target_height || 128}">
                    </div>
                </div>
            </div>
        `;
    }
    
    renderFilterConfig() {
        return `
            <div class="form-section">
                <h4>Filter-Konfiguration</h4>
                <div class="filter-list-container">
                    <h5>Filter-Reihenfolge (Tabellen-Ansicht)</h5>
                    <div class="detailed-filter-table-container">
                        <table class="detailed-filter-table">
                            <thead>
                                <tr>
                                    <th style="width:8%">Position</th>
                                    <th style="width:37%">Name</th>
                                    <th style="width:35%">Schwellenwert</th>
                                    <th style="width:20%">Einstellungen</th>
                                </tr>
                            </thead>
                            <tbody id="triage-table-body"></tbody>
                        </table>
                    </div>
                    <div style="margin-top:10px; display:flex; gap:8px;">
                        <button class="btn btn-primary" id="triage-add-row">Zeile hinzufügen</button>
                        <button class="btn btn-secondary" id="triage-reset-rows">Zurücksetzen</button>
                    </div>
                </div>
            </div>
        `;
    }
    
    renderAIConfig() {
        const config = this.currentBlock.config;
        const modelOptions = Object.keys(this.availableModels).map(name => {
            const modelInfo = this.availableModels[name];
            return `<option value="${name}" ${config.model_type === name ? 'selected' : ''}>${name} - ${modelInfo.description}</option>`;
        }).join('');
        
        return `
            <div class="form-section">
                <h4>AI-Modell-Konfiguration</h4>
                
                <!-- Preprocessing Optionen -->
                <div class="form-row">
                    <div class="form-group">
                        <label>Preprocessor aktivieren</label>
                        <label class="toggle-switch">
                            <input type="checkbox" id="preprocessor-enabled" ${config.preprocessor_enabled ? 'checked' : ''}>
                            <span class="slider"></span>
                        </label>
                        <div class="field-help" style="display:none">
                            <strong>Wann verwenden:</strong> Aktiviert Vorverarbeitung der Frames vor der AI-Analyse.
                            <ul>
                                <li><strong>✅ Aktiviert:</strong> Frames werden optimiert (Helligkeit, Kontrast, Rauschreduzierung)</li>
                                <li><strong>❌ Deaktiviert:</strong> Frames werden direkt an die AI weitergegeben</li>
                                <li><strong>Empfehlung:</strong> Aktiviert für bessere AI-Ergebnisse bei schlechter Videoqualität</li>
                            </ul>
                        </div>
                        <button type="button" class="btn btn-small btn-secondary info-toggle" onclick="this.previousElementSibling.style.display = (this.previousElementSibling.style.display==='none'?'block':'none')">ℹ️ Info</button>
                    </div>
                    <div class="form-group">
                        <label>Input normalisieren</label>
                        <label class="toggle-switch">
                            <input type="checkbox" id="normalize-input" ${config.normalize_input ? 'checked' : ''}>
                            <span class="slider"></span>
                        </label>
                        <div class="field-help" style="display:none">
                            <strong>Wann verwenden:</strong> Normalisiert die Pixelwerte der Frames für die AI.
                            <ul>
                                <li><strong>✅ Aktiviert:</strong> Pixelwerte werden auf 0-1 Bereich normalisiert</li>
                                <li><strong>❌ Deaktiviert:</strong> Originale Pixelwerte (0-255) werden verwendet</li>
                                <li><strong>Empfehlung:</strong> Aktiviert für konsistentere AI-Ergebnisse</li>
                            </ul>
                        </div>
                        <button type="button" class="btn btn-small btn-secondary info-toggle" onclick="this.previousElementSibling.style.display = (this.previousElementSibling.style.display==='none'?'block':'none')">ℹ️ Info</button>
                    </div>
                </div>
                
                <!-- AI Filter Tabelle -->
                <div class="ai-filter-table-section">
                    <h5>AI-Filter-Konfiguration (Tabellen-Ansicht)</h5>
                    <div class="detailed-filter-table-container">
                        <table class="detailed-filter-table">
                            <thead>
                                <tr>
                                    <th style="width:8%">Position</th>
                                    <th style="width:37%">Filter-Name</th>
                                    <th style="width:35%">Schwellenwert</th>
                                    <th style="width:20%">Einstellungen</th>
                                </tr>
                            </thead>
                            <tbody id="ai-filter-table-body">
                                <tr data-index="0">
                                    <td>1.</td>
                                    <td>
                                        <select class="form-control ai-filter-name">
                                            <option value="">— AI-Filter wählen —</option>
                                            ${modelOptions}
                                        </select>
                                    </td>
                                    <td>
                                        <div class="threshold-input-group">
                                            <input type="number" class="form-control ai-filter-threshold" 
                                                   placeholder="Schwellenwert" 
                                                   value="${config.threshold || 0.3}" 
                                                   step="0.01" 
                                                   min="0" 
                                                   max="1"
                                                   data-row="0">
                                        </div>
                                    </td>
                                    <td>
                                        <button class="btn btn-sm btn-outline-secondary threshold-settings-btn" 
                                                onclick="blockConfigModal.openAIFilterSettings(0, (this.closest('tr').querySelector('.ai-filter-name')||{}).value)"
                                                title="Info & Einstellungen">
                                            ⚙️
                                        </button>
                                    </td>
                                </tr>
                            </tbody>
                        </table>
                    </div>
                    <div style="margin-top:10px; display:flex; gap:8px;">
                        <button class="btn btn-primary" id="ai-add-row">Zeile hinzufügen</button>
                        <button class="btn btn-secondary" id="ai-reset-rows">Zurücksetzen</button>
                    </div>
                </div>
                
            </div>
        `;
    }
    
    renderAnalysisLimitConfig() {
        const config = this.currentBlock.config;
        return `
            <div class="form-section">
                <h4>Analyse-Limit-Konfiguration</h4>
                <div class="form-row">
                    <div class="form-group">
                        <label>Maximale Frames</label>
                        <input type="number" class="form-control" id="max-frames" value="${config.max_frames || 10000}">
                        <small class="form-text">0 = unbegrenzt</small>
                    </div>
                </div>
            </div>
        `;
    }

    renderBatchAnalyzerConfig() {
        const config = this.currentBlock.config || {};
        const modelOptions = Object.keys(this.availableModels).map(name => {
            const modelInfo = this.availableModels[name];
            return `<option value="${name}" ${config.ai_filter?.model_name === name || config.model_type === name ? 'selected' : ''}>${name} - ${modelInfo.description}</option>`;
        }).join('');
        
        return `
            <div class="form-section">
                <h4>Batch-Analyse Konfiguration</h4>
                
                <div class="form-row">
                    <div class="form-group">
                        <label>Batch-Größe (jedes X-te Frame)</label>
                        <input type="number" class="form-control" id="batch-size" 
                               value="${config.batch_size || 30}" 
                               min="1" max="1000" required>
                        <small class="form-text">Jedes X-te Frame wird analysiert</small>
                    </div>
                    
                    <div class="form-group">
                        <label>Überlappung (Frames)</label>
                        <input type="number" class="form-control" id="overlap-frames" 
                               value="${config.overlap_frames || 15}" 
                               min="0" max="100" required>
                        <small class="form-text">Frames vor/nach dem analysierten Frame</small>
                    </div>
                </div>
                
                <!-- Preprocessing Optionen (gleich wie AI Block) -->
                <div class="form-row">
                    <div class="form-group">
                        <label>Preprocessor aktivieren</label>
                        <label class="toggle-switch">
                            <input type="checkbox" id="ba-preprocessor-enabled" ${config.preprocessor_enabled ? 'checked' : ''}>
                            <span class="slider"></span>
                        </label>
                        <div class="field-help" style="display:none">
                            Aktiviert Vorverarbeitung der Frames vor der AI-Analyse.
                        </div>
                        <button type="button" class="btn btn-small btn-secondary info-toggle" onclick="this.previousElementSibling.style.display = (this.previousElementSibling.style.display==='none'?'block':'none')">ℹ️ Info</button>
                    </div>
                    <div class="form-group">
                        <label>Input normalisieren</label>
                        <label class="toggle-switch">
                            <input type="checkbox" id="ba-normalize-input" ${config.normalize_input ? 'checked' : ''}>
                            <span class="slider"></span>
                        </label>
                        <div class="field-help" style="display:none">
                            Normalisiert die Pixelwerte (0-1) für konsistentere Ergebnisse.
                        </div>
                        <button type="button" class="btn btn-small btn-secondary info-toggle" onclick="this.previousElementSibling.style.display = (this.previousElementSibling.style.display==='none'?'block':'none')">ℹ️ Info</button>
                    </div>
                </div>
                
                <!-- AI Filter Tabelle (gleich wie AI Block) -->
                <div class="ai-filter-table-section">
                    <h5>AI-Filter-Konfiguration (Tabellen-Ansicht)</h5>
                    <div class="detailed-filter-table-container">
                        <table class="detailed-filter-table">
                            <thead>
                                <tr>
                                    <th style="width:8%">Position</th>
                                    <th style="width:37%">Filter-Name</th>
                                    <th style="width:35%">Schwellenwert</th>
                                    <th style="width:20%">Einstellungen</th>
                                </tr>
                            </thead>
                            <tbody id="ba-ai-filter-table-body">
                                <tr data-index="0">
                                    <td>1.</td>
                                    <td>
                                        <select class="form-control ba-ai-filter-name" id="ai-model">
                                            <option value="">— AI-Filter wählen —</option>
                                            ${modelOptions}
                                        </select>
                                    </td>
                                    <td>
                                        <div class="threshold-input-group">
                                            <input type="number" class="form-control ba-ai-filter-threshold" 
                                                   placeholder="Schwellenwert" 
                                                   value="${config.ai_threshold ?? config.threshold ?? 0.5}" 
                                                   step="0.01" 
                                                   min="0" 
                                                   max="1"
                                                   data-row="0">
                                        </div>
                                    </td>
                                    <td>
                                        <button class="btn btn-sm btn-outline-secondary threshold-settings-btn" 
                                                onclick="blockConfigModal.openAIFilterSettings(0, document.querySelector('.ba-ai-filter-name')?.value || '')"
                                                title="Info & Einstellungen">
                                            ⚙️
                                        </button>
                                    </td>
                                </tr>
                            </tbody>
                        </table>
                    </div>
                </div>
            </div>
            
            <div class="form-section">
                <h4>Erweiterte Optionen</h4>
                
                <div class="form-row">
                    <div class="form-group">
                        <label>Buffer-Größe</label>
                        <input type="number" class="form-control" id="buffer-size" 
                               value="${config.buffer_size || 1000}" 
                               min="100" max="10000">
                        <small class="form-text">Maximale Frames im Buffer</small>
                    </div>
                </div>
                
                <div class="form-group">
                    <label>
                        <input type="checkbox" id="auto-flush" 
                               ${config.auto_flush !== false ? 'checked' : ''}>
                        Automatisches Leeren bei Video-Ende
                    </label>
                </div>
                
                <div class="form-group">
                    <label>
                        <input type="checkbox" id="debug-mode" 
                               ${config.debug_mode ? 'checked' : ''}>
                        Debug-Modus
                    </label>
                    <small class="form-text">Zeigt detaillierte Logs an</small>
                </div>
            </div>
        `;
    }
    
    renderExportConfig() {
        const config = this.currentBlock.config;
        return `
            <div class="form-section">
                <h4>Export-Konfiguration</h4>
                <div class="form-row">
                    <div class="form-group">
                        <label>Export-Modus</label>
                        <select class="form-control" id="export-mode">
                            <option value="ui_only" ${config.mode === 'ui_only' ? 'selected' : ''}>Nur UI</option>
                            <option value="local_only" ${config.mode === 'local_only' ? 'selected' : ''}>Nur lokal</option>
                            <option value="ui_and_local" ${config.mode === 'ui_and_local' ? 'selected' : ''}>UI und lokal</option>
                        </select>
                    </div>
                    <div class="form-group">
                        <label>Lokales Verzeichnis</label>
                        <input type="text" class="form-control" id="local-directory" value="${config.local_directory || 'exports'}">
                    </div>
                </div>
                
                <div class="form-row">
                    <div class="form-group">
                        <label>Metriken einschließen</label>
                        <label class="toggle-switch">
                            <input type="checkbox" id="include-metrics" ${config.include_metrics ? 'checked' : ''}>
                            <span class="slider"></span>
                        </label>
                    </div>
                    <div class="form-group">
                        <label>Filter-Summary einschließen</label>
                        <label class="toggle-switch">
                            <input type="checkbox" id="include-filter-summary" ${config.include_filter_summary ? 'checked' : ''}>
                            <span class="slider"></span>
                        </label>
                    </div>
                    <div class="form-group">
                        <label>Bildformat</label>
                        <select class="form-control" id="image-format">
                            <option value="jpeg" ${config.image_format === 'jpeg' ? 'selected' : ''}>JPEG</option>
                            <option value="png" ${config.image_format === 'png' ? 'selected' : ''}>PNG</option>
                        </select>
                    </div>
                </div>
            </div>
        `;
    }
    
    initFilterList() {
        const container = document.getElementById('filter-list-container');
        if (!container) return;
        
        // Erstelle FilterList-Instanz
        this.filterList = new FilterList('filter-list-container');
        // Stelle sicher, dass availableFilters geladen sind, bevor wir setzen
        Promise.resolve(this.filterList.ready && this.filterList.ready()).then(() => {
            this.filterList.setFilters(this.currentBlock.config.filters || []);
        });
        
        // Mache FilterList global verfügbar
        window.filterList = this.filterList;
        
        // Callback für Änderungen
        this.filterList.onChange = (filters) => {
            this.currentBlock.config.filters = filters;
        };
    }
    
    initTriageTable() {
        const tbody = this.modal.querySelector('#triage-table-body');
        if (!tbody) return;
        const existing = Array.isArray(this.currentBlock?.config?.filters) ? this.currentBlock.config.filters : [];
        this.triageTableRows = existing.map(f => ({ id: f.id, name: f.name, enabled: f.enabled !== false, parameters: f.parameters || {} }));

        const renderRow = (idx, row) => {
            const name = row?.name || '';
            const param = (row?.parameters && Object.keys(row.parameters)[0]) ? `${Object.keys(row.parameters)[0]}: ${row.parameters[Object.keys(row.parameters)[0]]}` : '';
            const threshold = (row?.parameters && row.parameters.threshold) ? row.parameters.threshold : '';
            
            // Empfohlene Schwellenwerte für jeden Filter
            const filterRecommendations = {
                'BlurVariance': { recommended: '0.1', description: 'Erkennt unscharfe Frames' },
                'VarLuma': { recommended: '0.05', description: 'Erkennt Helligkeitsvariationen' },
                'MeanLuma': { recommended: '0.3', description: 'Erkennt durchschnittliche Helligkeit' },
                'Saturation': { recommended: '0.2', description: 'Erkennt Farbsättigung' },
                'Pattern': { recommended: '0.15', description: 'Erkennt Muster und Texturen' },
                'Motion': { recommended: '0.08', description: 'Erkennt Bewegungen zwischen Frames' }
            };
            
            const recommendation = filterRecommendations[name] || { recommended: '0.1', description: 'Allgemeiner Filter' };
            
            return `
                <tr data-index="${idx}">
                    <td>${idx + 1}.</td>
                    <td>
                        <select class="form-control triage-name" onchange="blockConfigModal.updateFilterRecommendation(${idx}, this.value)">
                            <option value="">— Filter wählen —</option>
                            <option value="BlurVariance" ${name==='BlurVariance'?'selected':''}>BlurVariance</option>
                            <option value="VarLuma" ${name==='VarLuma'?'selected':''}>VarLuma</option>
                            <option value="MeanLuma" ${name==='MeanLuma'?'selected':''}>MeanLuma</option>
                            <option value="Saturation" ${name==='Saturation'?'selected':''}>Saturation</option>
                            <option value="Pattern" ${name==='Pattern'?'selected':''}>Pattern</option>
                            <option value="Motion" ${name==='Motion'?'selected':''}>Motion</option>
                        </select>
                    </td>
                    <td>
                        <div class="threshold-input-group">
                            <input type="number" class="form-control triage-threshold" 
                                   placeholder="Schwellenwert" 
                                   value="${threshold}" 
                                   step="0.01" 
                                   min="0" 
                                   max="1"
                                   data-row="${idx}">
                        </div>
                    </td>
                    <td>
                        <button class="btn btn-sm btn-outline-secondary threshold-settings-btn" 
                                onclick="blockConfigModal.openThresholdSettings(${idx}, (this.closest('tr').querySelector('.triage-name')||{}).value)"
                                title="Info & Einstellungen">
                            ⚙️
                        </button>
                    </td>
                </tr>`;
        };

        const syncFromDOM = () => {
            this.triageTableRows = Array.from(tbody.querySelectorAll('tr')).map(tr => {
                const idx = parseInt(tr.getAttribute('data-index'), 10) || 0;
                const name = tr.querySelector('.triage-name')?.value || '';
                const threshold = tr.querySelector('.triage-threshold')?.value || '';
                const parameters = {};
                
                // Sammle Schwellenwert
                if (threshold && !isNaN(Number(threshold))) {
                    parameters.threshold = Number(threshold);
                }
                
                return { id: this.triageTableRows[idx]?.id || `filter_${idx}`, name, enabled: true, parameters };
            });
        };

        // Initial render
        tbody.innerHTML = (this.triageTableRows.length ? this.triageTableRows : new Array(6).fill(null)).map((r, i) => renderRow(i, r || {})).join('');

        // Events
        tbody.addEventListener('change', (e) => {
            if (e.target.classList.contains('triage-name') || e.target.classList.contains('triage-threshold')) {
                syncFromDOM();
            }
        });
        
        tbody.addEventListener('input', (e) => {
            if (e.target.classList.contains('triage-threshold')) {
                syncFromDOM();
            }
        });

        // Buttons
        const addBtn = this.modal.querySelector('#triage-add-row');
        const resetBtn = this.modal.querySelector('#triage-reset-rows');
        if (addBtn) {
            addBtn.onclick = () => {
                const idx = tbody.querySelectorAll('tr').length;
                const tmp = document.createElement('tbody');
                tmp.innerHTML = renderRow(idx, {});
                tbody.appendChild(tmp.firstElementChild);
                syncFromDOM();
            };
        }
        if (resetBtn) {
            resetBtn.onclick = () => {
                this.triageTableRows = [];
                tbody.innerHTML = new Array(6).fill(null).map((_, i) => renderRow(i, {})).join('');
                syncFromDOM();
            };
        }
        syncFromDOM();
    }

    initAITable() {
        const tbody = this.modal.querySelector('#ai-filter-table-body');
        if (!tbody) return;
        const existing = Array.isArray(this.currentBlock?.config?.ai_filters)
            ? this.currentBlock.config.ai_filters
            : [
                {
                    name: this.currentBlock?.config?.model_type || '',
                    threshold: this.currentBlock?.config?.threshold ?? 0.3,
                    batch_size: this.currentBlock?.config?.batch_size ?? 8
                }
            ];

        this.aiTableRows = existing.map((f, i) => ({
            id: `ai_${i}`,
            name: f.name || f.model || f,
            threshold: f.threshold ?? 0.3
        }));

        const renderRow = (idx, row) => {
            const name = row?.name || '';
            const threshold = row?.threshold ?? 0.3;
            const modelOptions = Object.keys(this.availableModels || {}).map(modelName => {
                const info = this.availableModels[modelName];
                return `<option value="${modelName}" ${name===modelName?'selected':''}>${modelName} - ${info.description || ''}</option>`;
            }).join('');
            return `
                <tr data-index="${idx}">
                    <td>${idx + 1}.</td>
                    <td>
                        <select class=\"form-control ai-filter-name\">
                            <option value=\"\">— AI-Filter wählen —</option>
                            ${modelOptions}
                        </select>
                    </td>
                    <td>
                        <div class="threshold-input-group">
                            <input type="number" class="form-control ai-filter-threshold" 
                                   value="${threshold}" step="0.01" min="0" max="1"
                                   title="Schwellenwert: Ab wann der AI-Filter das Frame akzeptiert">
                        </div>
                    </td>
                    <td>
                        <button class="btn btn-sm btn-outline-secondary threshold-settings-btn" 
                                onclick="blockConfigModal.openAIFilterSettings(${idx}, (this.closest('tr').querySelector('.ai-filter-name')||{}).value)"
                                title="Info & Einstellungen">⚙️</button>
                    </td>
                </tr>`;
        };

        const syncFromDOM = () => {
            this.aiTableRows = Array.from(tbody.querySelectorAll('tr')).map((tr, i) => {
                const name = tr.querySelector('.ai-filter-name')?.value || '';
                const threshold = parseFloat(tr.querySelector('.ai-filter-threshold')?.value || '0.3');
                return { id: this.aiTableRows?.[i]?.id || `ai_${i}`, name, threshold };
            });
        };

        // initial render
        tbody.innerHTML = (this.aiTableRows.length ? this.aiTableRows : [null]).map((r, i) => renderRow(i, r || {})).join('');

        // events
        tbody.addEventListener('change', (e) => {
            if (e.target.classList.contains('ai-filter-name') || e.target.classList.contains('ai-filter-threshold')) {
                syncFromDOM();
            }
        });
        tbody.addEventListener('input', (e) => {
            if (e.target.classList.contains('ai-filter-threshold')) {
                syncFromDOM();
            }
        });

        // buttons
        const addBtn = this.modal.querySelector('#ai-add-row');
        const resetBtn = this.modal.querySelector('#ai-reset-rows');
        if (addBtn) {
            addBtn.onclick = () => {
                const idx = tbody.querySelectorAll('tr').length;
                const temp = document.createElement('tbody');
                temp.innerHTML = renderRow(idx, {});
                tbody.appendChild(temp.firstElementChild);
                syncFromDOM();
            };
        }
        if (resetBtn) {
            resetBtn.onclick = () => {
                this.aiTableRows = [];
                tbody.innerHTML = renderRow(0, {});
                syncFromDOM();
            };
        }

        syncFromDOM();
    }
    
    collectFormData() {
        const formData = {
            name: this.currentBlock.name,
            enabled: true, // Blöcke sind immer aktiv wenn sie in der Pipeline sind
            config: { ...this.currentBlock.config }
        };
        
        // Block-spezifische Daten sammeln
        switch (this.currentBlock.type) {
            case 'import':
                formData.config.source_type = document.getElementById('source-type').value;
                if (formData.config.source_type === 'stream') {
                    formData.config.stream_url = document.getElementById('stream-url').value;
                }
                break;
            case 'export':
                formData.config.mode = document.getElementById('export-mode').value;
                formData.config.local_directory = document.getElementById('local-directory').value;
                formData.config.include_metrics = document.getElementById('include-metrics').checked;
                formData.config.include_filter_summary = document.getElementById('include-filter-summary').checked;
                formData.config.image_format = document.getElementById('image-format').value;
                break;
                
            case 'source':
                formData.config.source_type = document.getElementById('source-type').value;
                formData.config.source_path = document.getElementById('source-path').value;
                formData.config.downscale_enabled = document.getElementById('downscale-enabled').checked;
                formData.config.downscale_width = parseInt(document.getElementById('downscale-width').value);
                formData.config.downscale_height = parseInt(document.getElementById('downscale-height').value);
                break;
                
            case 'downscale':
                formData.config.target_width = parseInt(document.getElementById('target-width').value);
                formData.config.target_height = parseInt(document.getElementById('target-height').value);
                break;
                
            case 'filter':
                // Sammle Triage-Filter aus der Tabelle
                if (this.triageTableRows) {
                    formData.config.filters = this.triageTableRows.filter(row => row.name && row.name.trim() !== '');
                }
                break;
                
            case 'ai':
                // Werte aus AI-Tabelle lesen (mehrere Filter möglich)
                const rows = Array.from(this.modal.querySelectorAll('#ai-filter-table-body tr'));
                const aiFilters = rows.map((tr) => ({
                    name: tr.querySelector('.ai-filter-name')?.value || '',
                    threshold: parseFloat(tr.querySelector('.ai-filter-threshold')?.value || '0.3')
                })).filter(r => r.name);

                formData.config.ai_filters = aiFilters;
                // Rückwärtskompatible Hauptwerte von erster Zeile
                if (aiFilters[0]) {
                    formData.config.model_type = aiFilters[0].name;
                    formData.config.threshold = aiFilters[0].threshold;
                }
                formData.config.preprocessor_enabled = document.getElementById('preprocessor-enabled').checked;
                formData.config.normalize_input = document.getElementById('normalize-input').checked;
                break;
                
            case 'batch_analyzer':
                formData.config.batch_size = parseInt(document.getElementById('batch-size').value) || 30;
                formData.config.overlap_frames = parseInt(document.getElementById('overlap-frames').value) || 15;
                // Neue UI: Werte aus Tabelle/Toggles lesen
                formData.config.preprocessor_enabled = document.getElementById('ba-preprocessor-enabled')?.checked || false;
                formData.config.normalize_input = document.getElementById('ba-normalize-input')?.checked || false;
                formData.config.ai_threshold = parseFloat(document.querySelector('.ba-ai-filter-threshold')?.value) || 0.5;
                formData.config.buffer_size = parseInt(document.getElementById('buffer-size').value) || 1000;
                formData.config.auto_flush = document.getElementById('auto-flush').checked;
                formData.config.debug_mode = document.getElementById('debug-mode').checked;
                
                // AI-Filter-Konfiguration
                const aiModel = document.getElementById('ai-model')?.value;
                if (aiModel) {
                    formData.config.ai_filter = {
                        model_name: aiModel,
                        parameters: {}
                    };
                    
                    // Sammle AI-Modell-Parameter
                    const modelInfo = this.availableModels[aiModel];
                    if (modelInfo && modelInfo.parameters) {
                        for (const paramName of Object.keys(modelInfo.parameters)) {
                            const paramElement = document.getElementById(`ai-param-${paramName}`);
                            if (paramElement) {
                                const paramInfo = modelInfo.parameters[paramName];
                                let value = paramElement.value;
                                
                                // Typ-Konvertierung
                                if (paramInfo.type === 'float') {
                                    value = parseFloat(value);
                                } else if (paramInfo.type === 'int') {
                                    value = parseInt(value);
                                } else if (paramInfo.type === 'bool') {
                                    value = paramElement.checked;
                                }
                                
                                formData.config.ai_filter.parameters[paramName] = value;
                            }
                        }
                    }
                }
                break;
                
            case 'analysis_limit':
                formData.config.max_frames = parseInt(document.getElementById('max-frames').value);
                break;
                
            case 'export':
                formData.config.mode = document.getElementById('export-mode').value;
                formData.config.local_directory = document.getElementById('local-directory').value;
                formData.config.include_metrics = document.getElementById('include-metrics').checked;
                formData.config.include_filter_summary = document.getElementById('include-filter-summary').checked;
                formData.config.image_format = document.getElementById('image-format').value;
                break;
        }
        
        return formData;
    }
    
    validateFormData(formData) {
        const errors = [];
        
        // Allgemeine Validierung
        if (!formData.name.trim()) {
            errors.push('Name ist erforderlich');
        }
        
        // Block-spezifische Validierung
        switch (this.currentBlock.type) {
            case 'source':
                if (formData.config.source_type === 'file' && !formData.config.source_path.trim()) {
                    errors.push('Dateipfad ist erforderlich');
                }
                if (formData.config.source_type === 'rtsp' && !formData.config.source_path.trim()) {
                    errors.push('RTSP-URL ist erforderlich');
                }
                break;
                
            case 'downscale':
                if (formData.config.target_width <= 0 || formData.config.target_height <= 0) {
                    errors.push('Auflösung muss größer als 0 sein');
                }
                if (formData.config.target_width < 64) {
                    errors.push('Mindestauflösung: 64 Pixel Breite');
                }
                if (formData.config.target_height < 64) {
                    errors.push('Mindestauflösung: 64 Pixel Höhe');
                }
                if (formData.config.target_width > 4096) {
                    errors.push('Maximale Auflösung: 4096 Pixel Breite');
                }
                if (formData.config.target_height > 4096) {
                    errors.push('Maximale Auflösung: 4096 Pixel Höhe');
                }
                break;
                
            case 'filter':
                if (formData.config.top_k_enabled && formData.config.top_k <= 0) {
                    errors.push('Top-K muss größer als 0 sein');
                }
                if (formData.config.top_k_enabled && formData.config.top_k > 10000) {
                    errors.push('Top-K sollte nicht größer als 10000 sein');
                }
                break;
                
            case 'ai':
                if (formData.config.threshold < 0 || formData.config.threshold > 1) {
                    errors.push('Threshold muss zwischen 0 und 1 liegen');
                }
                if (formData.config.top_k_enabled && formData.config.top_k <= 0) {
                    errors.push('Top-K muss größer als 0 sein');
                }
                break;
                
            case 'batch_analyzer':
                if (formData.config.batch_size < 1 || formData.config.batch_size > 1000) {
                    errors.push('Batch-Größe muss zwischen 1 und 1000 liegen');
                }
                if (formData.config.overlap_frames < 0 || formData.config.overlap_frames >= formData.config.batch_size) {
                    errors.push('Überlappung muss zwischen 0 und Batch-Größe-1 liegen');
                }
                if (formData.config.ai_threshold < 0 || formData.config.ai_threshold > 1) {
                    errors.push('AI-Schwellenwert muss zwischen 0 und 1 liegen');
                }
                if (!formData.config.ai_filter || !formData.config.ai_filter.model_name) {
                    errors.push('AI-Modell ist erforderlich');
                }
                if (formData.config.buffer_size < 100 || formData.config.buffer_size > 10000) {
                    errors.push('Buffer-Größe muss zwischen 100 und 10000 liegen');
                }
                break;
                
            case 'analysis_limit':
                if (formData.config.max_frames < 0) {
                    errors.push('Max. Frames darf nicht negativ sein');
                }
                if (formData.config.max_frames > 100000) {
                    errors.push('Max. Frames sollte nicht größer als 100000 sein');
                }
                break;
        }
        
        return {
            valid: errors.length === 0,
            errors: errors
        };
    }
    
    showValidationErrors(errors) {
        const errorHtml = errors.map(error => `<li>${error}</li>`).join('');
        const errorDiv = document.createElement('div');
        errorDiv.className = 'alert alert-error';
        errorDiv.innerHTML = `
            <h4>Validierungsfehler:</h4>
            <ul>${errorHtml}</ul>
        `;
        
        const modalBody = document.getElementById('modal-body');
        modalBody.insertBefore(errorDiv, modalBody.firstChild);
        
        // Entferne Fehler nach 5 Sekunden
        setTimeout(() => {
            errorDiv.remove();
        }, 5000);
    }
    
    applyPresetResolution(preset) {
        if (!preset) return;
        
        const [width, height] = preset.split('x').map(Number);
        document.getElementById('target-width').value = width;
        document.getElementById('target-height').value = height;
    }
    
    getBlockIcon(type) {
        const icons = {
            'source': '📹',
            'downscale': '📐',
            'filter': '🔍',
            'ai': '🤖',
            'analysis_limit': '🔢',
            'export': '💾'
        };
        return icons[type] || '📦';
    }
    
    renderImportConfig() {
        const config = this.currentBlock.config;
        return `
            <div class="form-section">
                <h4>Import-Einstellungen</h4>
                <div class="form-row">
                    <div class="form-group">
                        <label>Quelltyp</label>
                        <select class="form-control" id="source-type">
                            <option value="file" ${config.source_type === 'file' ? 'selected' : ''}>Datei</option>
                            <option value="stream" ${config.source_type === 'stream' ? 'selected' : ''}>Stream</option>
                        </select>
                    </div>
                </div>
                
                <!-- Stream-URL Feld (nur bei Stream sichtbar) -->
                <div class="form-row" id="stream-url-row" style="${config.source_type === 'stream' ? '' : 'display: none;'}">
                    <div class="form-group">
                        <label>Stream-URL</label>
                        <input type="url" class="form-control" id="stream-url" 
                               value="${config.stream_url || ''}" 
                               placeholder="rtsp://example.com/stream oder http://example.com/stream.m3u8">
                    </div>
                </div>
            </div>
            
            <!-- Datei-Upload (nur bei Datei sichtbar) -->
            <div class="form-section" id="file-upload-section" style="${config.source_type === 'file' ? '' : 'display: none;'}">
                <h4>Datei-Upload</h4>
                <div class="file-upload-area" id="file-upload-area" style="${config.source_path ? 'display: none;' : ''}">
                    <div class="upload-icon">📁</div>
                    <div class="upload-text">
                        <p>Ziehen Sie eine Video-Datei hierher oder klicken Sie zum Auswählen</p>
                        <button type="button" class="btn btn-primary" id="select-file-btn">
                            📁 Datei auswählen
                        </button>
                    </div>
                    <input type="file" id="file-input" accept="video/*" style="display: none;">
                </div>
                <div class="uploaded-file" id="uploaded-file" style="${config.source_path ? 'display: flex;' : 'display: none;'}">
                    <div class="file-info">
                        <span class="file-name" id="file-name">${config.source_path || ''}</span>
                        <span class="file-size" id="file-size">Gespeicherte Datei</span>
                    </div>
                    <button type="button" class="btn btn-small btn-danger" id="remove-file-btn">×</button>
                </div>
            </div>
        `;
    }
    
    initImportEventListeners() {
        // Quelltyp-Änderung Event-Listener
        const sourceTypeSelect = document.getElementById('source-type');
        const streamUrlRow = document.getElementById('stream-url-row');
        const fileUploadSection = document.getElementById('file-upload-section');
        
        if (sourceTypeSelect) {
            sourceTypeSelect.addEventListener('change', (e) => {
                const sourceType = e.target.value;
                
                if (sourceType === 'stream') {
                    // Zeige Stream-URL Feld, verstecke Datei-Upload
                    if (streamUrlRow) streamUrlRow.style.display = '';
                    if (fileUploadSection) fileUploadSection.style.display = 'none';
                } else {
                    // Zeige Datei-Upload, verstecke Stream-URL Feld
                    if (streamUrlRow) streamUrlRow.style.display = 'none';
                    if (fileUploadSection) fileUploadSection.style.display = '';
                }
            });
        }
        
        // Datei-Upload Event-Listener
        const fileInput = document.getElementById('file-input');
        const selectFileBtn = document.getElementById('select-file-btn');
        const fileUploadArea = document.getElementById('file-upload-area');
        const uploadedFile = document.getElementById('uploaded-file');
        const fileName = document.getElementById('file-name');
        const fileSize = document.getElementById('file-size');
        const removeFileBtn = document.getElementById('remove-file-btn');
        
        if (selectFileBtn && fileInput) {
            selectFileBtn.addEventListener('click', () => {
                fileInput.click();
            });
        }
        
        if (fileInput) {
            fileInput.addEventListener('change', (e) => {
                const file = e.target.files[0];
                if (file) {
                    this.handleFileUpload(file, fileName, fileSize, fileUploadArea, uploadedFile);
                }
            });
        }
        
        if (fileUploadArea) {
            fileUploadArea.addEventListener('dragover', (e) => {
                e.preventDefault();
                fileUploadArea.classList.add('drag-over');
            });
            
            fileUploadArea.addEventListener('dragleave', (e) => {
                e.preventDefault();
                fileUploadArea.classList.remove('drag-over');
            });
            
            fileUploadArea.addEventListener('drop', (e) => {
                e.preventDefault();
                fileUploadArea.classList.remove('drag-over');
                const file = e.dataTransfer.files[0];
                if (file && file.type.startsWith('video/')) {
                    this.handleFileUpload(file, fileName, fileSize, fileUploadArea, uploadedFile);
                }
            });
        }
        
        if (removeFileBtn) {
            removeFileBtn.addEventListener('click', () => {
                this.removeUploadedFile(fileInput, fileUploadArea, uploadedFile);
            });
        }
    }
    
    async handleFileUpload(file, fileNameElement, fileSizeElement, uploadArea, uploadedFileElement) {
        // Validiere Dateityp
        if (!file.type.startsWith('video/')) {
            this.showNotification('Bitte wählen Sie eine Video-Datei aus', 'error');
            return;
        }
        
        // Zeige Upload-Progress
        fileNameElement.textContent = `Uploading ${file.name}...`;
        fileSizeElement.textContent = this.formatFileSize(file.size);
        
        try {
            // Erstelle FormData für den Upload
            const formData = new FormData();
            formData.append('file', file);
            
            // Lade Video hoch
            const response = await fetch('/api/pipeline/upload', {
                method: 'POST',
                body: formData
            });
            
            const result = await response.json();
            
            if (result.ok) {
                // Upload erfolgreich
                fileNameElement.textContent = file.name;
                fileSizeElement.textContent = this.formatFileSize(file.size);
                
                // Speichere Dateipfad in der Block-Konfiguration
                if (this.currentBlock && this.currentBlock.config) {
                    this.currentBlock.config.source_path = result.file_path;
                    console.log('Video hochgeladen und Pfad gespeichert:', result.file_path);
                }
                
                this.showNotification(`Video erfolgreich hochgeladen: ${file.name}`, 'success');
                
                // Zeige Upload-Bereich und verstecke Upload-Area
                uploadArea.style.display = 'none';
                uploadedFileElement.style.display = 'flex';
            } else {
                throw new Error(result.message || 'Upload fehlgeschlagen');
            }
        } catch (error) {
            console.error('Upload-Fehler:', error);
            this.showNotification(`Upload fehlgeschlagen: ${error.message}`, 'error');
            
            // Reset UI
            fileNameElement.textContent = '';
            fileSizeElement.textContent = '';
            uploadArea.style.display = 'flex';
            uploadedFileElement.style.display = 'none';
        }
    }
    
    removeUploadedFile(fileInput, uploadArea, uploadedFileElement) {
        fileInput.value = '';
        uploadArea.style.display = 'flex';
        uploadedFileElement.style.display = 'none';
        
        // Entferne Dateinamen aus der Block-Konfiguration
        if (this.currentBlock && this.currentBlock.config) {
            this.currentBlock.config.source_path = '';
            console.log('Video-Pfad entfernt');
        }
        
        this.showNotification('Datei entfernt', 'info');
    }
    
    initBatchAnalyzerEventListeners() {
        // AI-Schwellenwert Range-Input
        const thresholdSlider = document.getElementById('ai-threshold');
        const thresholdValue = document.getElementById('threshold-value');
        
        if (thresholdSlider && thresholdValue) {
            thresholdSlider.addEventListener('input', (e) => {
                thresholdValue.textContent = e.target.value;
            });
        }
        
        // AI-Modell-Auswahl
        const aiModelSelect = document.getElementById('ai-model');
        if (aiModelSelect) {
            aiModelSelect.addEventListener('change', (e) => {
                this.updateAIModelParameters(e.target.value);
            });
        }
    }
    
    updateAIModelParameters(modelName) {
        const paramsContainer = document.getElementById('ai-model-params');
        if (!paramsContainer || !modelName) {
            return;
        }
        
        const modelInfo = this.availableModels[modelName];
        if (!modelInfo || !modelInfo.parameters) {
            paramsContainer.innerHTML = '';
            return;
        }
        
        let paramsHtml = '<h5>Modell-Parameter</h5>';
        for (const [paramName, paramInfo] of Object.entries(modelInfo.parameters)) {
            const currentValue = this.currentBlock.config?.ai_filter?.parameters?.[paramName] || paramInfo.default;
            
            switch (paramInfo.type) {
                case 'float':
                    paramsHtml += `
                        <div class="form-group">
                            <label>${paramName}</label>
                            <input type="number" class="form-control" id="ai-param-${paramName}" 
                                   value="${currentValue}" step="0.01" 
                                   min="${paramInfo.min_value || ''}" max="${paramInfo.max_value || ''}">
                            <small class="form-text">${paramInfo.description || ''}</small>
                        </div>
                    `;
                    break;
                case 'int':
                    paramsHtml += `
                        <div class="form-group">
                            <label>${paramName}</label>
                            <input type="number" class="form-control" id="ai-param-${paramName}" 
                                   value="${currentValue}" 
                                   min="${paramInfo.min_value || ''}" max="${paramInfo.max_value || ''}">
                            <small class="form-text">${paramInfo.description || ''}</small>
                        </div>
                    `;
                    break;
                case 'bool':
                    paramsHtml += `
                        <div class="form-group">
                            <label>
                                <input type="checkbox" id="ai-param-${paramName}" ${currentValue ? 'checked' : ''}>
                                ${paramName}
                            </label>
                            <small class="form-text">${paramInfo.description || ''}</small>
                        </div>
                    `;
                    break;
                default:
                    paramsHtml += `
                        <div class="form-group">
                            <label>${paramName}</label>
                            <input type="text" class="form-control" id="ai-param-${paramName}" 
                                   value="${currentValue}">
                            <small class="form-text">${paramInfo.description || ''}</small>
                        </div>
                    `;
            }
        }
        
        paramsContainer.innerHTML = paramsHtml;
    }
    
    formatFileSize(bytes) {
        if (bytes === 0) return '0 Bytes';
        const k = 1024;
        const sizes = ['Bytes', 'KB', 'MB', 'GB'];
        const i = Math.floor(Math.log(bytes) / Math.log(k));
        return parseFloat((bytes / Math.pow(k, i)).toFixed(2)) + ' ' + sizes[i];
    }
    
    showNotification(message, type = 'info') {
        // Einfache Notification-Implementierung
        const notification = document.createElement('div');
        notification.className = `notification notification-${type}`;
        notification.textContent = message;
        
        document.body.appendChild(notification);
        
        setTimeout(() => {
            notification.remove();
        }, 3000);
    }
    
    updateFilterRecommendation(rowIndex, filterName) {
        const recommendationElement = document.getElementById(`recommendation-${rowIndex}`);
        if (!recommendationElement) return;
        
        const filterRecommendations = {
            'BlurVariance': { recommended: '0.1', description: 'Erkennt unscharfe Frames' },
            'VarLuma': { recommended: '0.05', description: 'Erkennt Helligkeitsvariationen' },
            'MeanLuma': { recommended: '0.3', description: 'Erkennt durchschnittliche Helligkeit' },
            'Saturation': { recommended: '0.2', description: 'Erkennt Farbsättigung' },
            'Pattern': { recommended: '0.15', description: 'Erkennt Muster und Texturen' },
            'Motion': { recommended: '0.08', description: 'Erkennt Bewegungen zwischen Frames' }
        };
        
        const recommendation = filterRecommendations[filterName] || { recommended: '0.1', description: 'Allgemeiner Filter' };
        
        if (filterName) {
            recommendationElement.textContent = `Empfohlen: ${recommendation.recommended} - ${recommendation.description}`;
            recommendationElement.style.display = 'block';
        } else {
            recommendationElement.textContent = '';
            recommendationElement.style.display = 'none';
        }
    }
    
    openThresholdSettings(rowIndex, filterName) {
        if (!filterName) {
            this.showNotification('Bitte wählen Sie zuerst einen Filter aus', 'warning');
            return;
        }
        
        const filterRecommendations = {
            'BlurVariance': { 
                recommended: '0.1', 
                description: 'Erkennt unscharfe Frames',
                details: 'Misst die Varianz der Laplacian-Transformation. Niedrige Werte = scharfe Frames, hohe Werte = unscharfe Frames.',
                range: '0.01 - 0.5',
                examples: '0.05 (sehr scharf), 0.1 (normal), 0.3 (unscharf)'
            },
            'VarLuma': { 
                recommended: '0.05', 
                description: 'Erkennt Helligkeitsvariationen',
                details: 'Misst die Varianz der Luminanz-Werte. Niedrige Werte = gleichmäßige Helligkeit, hohe Werte = starke Helligkeitsunterschiede.',
                range: '0.01 - 0.2',
                examples: '0.02 (sehr gleichmäßig), 0.05 (normal), 0.1 (viel Variation)'
            },
            'MeanLuma': { 
                recommended: '0.3', 
                description: 'Erkennt durchschnittliche Helligkeit',
                details: 'Misst den durchschnittlichen Luminanz-Wert. Niedrige Werte = dunkle Frames, hohe Werte = helle Frames.',
                range: '0.1 - 0.8',
                examples: '0.2 (dunkel), 0.5 (normal), 0.7 (hell)'
            },
            'Saturation': { 
                recommended: '0.2', 
                description: 'Erkennt Farbsättigung',
                details: 'Misst die Intensität der Farben. Niedrige Werte = grau/entsättigt, hohe Werte = sehr farbig.',
                range: '0.05 - 0.5',
                examples: '0.1 (wenig Farbe), 0.2 (normal), 0.4 (sehr farbig)'
            },
            'Pattern': { 
                recommended: '0.15', 
                description: 'Erkennt Muster und Texturen',
                details: 'Misst die Komplexität der Texturen. Niedrige Werte = einfache Strukturen, hohe Werte = komplexe Muster.',
                range: '0.05 - 0.3',
                examples: '0.08 (einfach), 0.15 (normal), 0.25 (komplex)'
            },
            'Motion': { 
                recommended: '0.08', 
                description: 'Erkennt Bewegungen zwischen Frames',
                details: 'Misst die optische Fluss-Bewegung. Niedrige Werte = statisch, hohe Werte = viel Bewegung.',
                range: '0.01 - 0.2',
                examples: '0.02 (statisch), 0.08 (normal), 0.15 (viel Bewegung)'
            }
        };
        
        const info = filterRecommendations[filterName] || { 
            recommended: '0.1', 
            description: 'Allgemeiner Filter',
            details: 'Allgemeine Filter-Information',
            range: '0.01 - 1.0',
            examples: 'Verschiedene Werte ausprobieren'
        };
        
        // Aktuellen Schwellenwert aus der AI-Tabelle lesen
        const aiRowEl = document.querySelector(`#ai-filter-table-body tr[data-index="${rowIndex}"]`);
        const currentThreshold = aiRowEl?.querySelector('.ai-filter-threshold')?.value || info.recommended;
        
        const modalHtml = `
            <div id="threshold-settings-modal" class="modal-overlay" style="display: flex;">
                <div class="modal-content" style="max-width: 500px;">
                    <div class="modal-header">
                        <h3>⚙️ ${filterName} - Filter-Einstellungen</h3>
                        <button class="modal-close" onclick="blockConfigModal.closeThresholdSettings()">&times;</button>
                    </div>
                    <div class="modal-body">
                        <div class="filter-info-section">
                            <h4>Filter-Beschreibung</h4>
                            <p><strong>${info.description}</strong></p>
                            <p>${info.details}</p>
                        </div>
                        
                        <div class="threshold-section">
                            <h4>Schwellenwert-Konfiguration</h4>
                            <div class="form-group">
                                <label>Empfohlener Wert: <strong>${info.recommended}</strong></label>
                                <div class="threshold-input-group">
                                    <input type="number" 
                                           id="threshold-input" 
                                           class="form-control" 
                                           value="${currentThreshold}" 
                                           step="0.01" 
                                           min="0" 
                                           max="1">
                                    <button class="btn btn-primary" onclick="blockConfigModal.applyRecommendedThreshold(${rowIndex})">
                                        Empfohlen anwenden
                                    </button>
                                </div>
                            </div>
                            
                            <div class="threshold-info">
                                <p><strong>Bereich:</strong> ${info.range}</p>
                                <p><strong>Beispiele:</strong> ${info.examples}</p>
                            </div>
                        </div>
                    </div>
                    <div class="modal-footer">
                        <button class="btn btn-secondary" onclick="blockConfigModal.closeThresholdSettings()">Abbrechen</button>
                        <button class="btn btn-primary" onclick="blockConfigModal.saveThresholdSettings(${rowIndex})">Speichern</button>
                    </div>
                </div>
            </div>
        `;
        
        document.body.insertAdjacentHTML('beforeend', modalHtml);
    }
    
    closeThresholdSettings() {
        const modal = document.getElementById('threshold-settings-modal');
        if (modal) {
            modal.remove();
        }
    }
    
    applyRecommendedThreshold(rowIndex) {
        const filterName = document.querySelector(`select[onchange*="${rowIndex}"]`)?.value;
        const filterRecommendations = {
            'BlurVariance': '0.1',
            'VarLuma': '0.05',
            'MeanLuma': '0.3',
            'Saturation': '0.2',
            'Pattern': '0.15',
            'Motion': '0.08'
        };
        
        const recommended = filterRecommendations[filterName] || '0.1';
        document.getElementById('threshold-input').value = recommended;
    }
    
    saveThresholdSettings(rowIndex) {
        const newThreshold = document.getElementById('threshold-input').value;
        const thresholdInput = document.querySelector(`input[data-row="${rowIndex}"]`);
        
        if (thresholdInput) {
            thresholdInput.value = newThreshold;
            // Trigger change event to update the data
            thresholdInput.dispatchEvent(new Event('input', { bubbles: true }));
        }
        
        this.closeThresholdSettings();
        this.showNotification('Schwellenwert aktualisiert', 'success');
    }
    
    getAIRecommendation(modelType) {
        const recommendations = {
            'shot_boundary': 'Empfohlen: 0.5 - Erkennt Schnitte und Übergänge',
            'aesthetic': 'Empfohlen: 0.3 - Bewertet visuelle Qualität'
        };
        return recommendations[modelType] || '';
    }
    
    updateAIFilterRecommendation(rowIndex, filterName) {
        const recommendationElement = document.getElementById(`ai-recommendation-${rowIndex}`);
        if (!recommendationElement) return;
        
        const recommendations = {
            'shot_boundary': 'Empfohlen: 0.5 - Erkennt Schnitte und Übergänge',
            'aesthetic': 'Empfohlen: 0.3 - Bewertet visuelle Qualität'
        };
        
        const recommendation = recommendations[filterName] || '';
        
        if (filterName) {
            recommendationElement.textContent = recommendation;
            recommendationElement.style.display = 'block';
        } else {
            recommendationElement.textContent = '';
            recommendationElement.style.display = 'none';
        }
    }
    
    openAIFilterSettings(rowIndex, filterName) {
        if (!filterName) {
            this.showNotification('Bitte wählen Sie zuerst einen AI-Filter aus', 'warning');
            return;
        }
        
        // Hole Modell-Informationen aus der geladenen Registry
        const modelInfo = this.availableModels[filterName];
        if (!modelInfo) {
            this.showNotification(`Modell '${filterName}' nicht in Registry gefunden`, 'error');
            return;
        }
        
        // Extrahiere Parameter-Informationen
        const parameters = modelInfo.parameters || {};
        const thresholdParam = parameters.threshold || {
            default: 0.5,
            min_value: 0.0,
            max_value: 1.0,
            description: 'Schwellwert'
        };
        
        const info = {
            recommended: String(thresholdParam.default || 0.5),
            description: modelInfo.description || 'AI-Modell zur Frame-Analyse',
            details: thresholdParam.description || 'Konfiguriert die Sensitivität des Modells',
            range: `${thresholdParam.min_value || 0.0} - ${thresholdParam.max_value || 1.0}`,
            category: modelInfo.category || 'general',
            allParameters: parameters
        };
        
        const currentThreshold = document.querySelector(`input[data-row="${rowIndex}"]`)?.value || info.recommended;
        
        // Generiere alle Parameter-Felder dynamisch
        const parameterFields = Object.entries(info.allParameters).map(([paramName, paramInfo]) => {
            let value = paramInfo.default;
            if (paramName === 'threshold' && currentThreshold !== undefined) {
                value = currentThreshold;
            }
            const inputType = paramInfo.type === 'int' ? 'number' : 
                             paramInfo.type === 'float' ? 'number' : 
                             paramInfo.type === 'bool' ? 'checkbox' : 'text';
            const step = paramInfo.type === 'float' ? '0.01' : paramInfo.type === 'int' ? '1' : '';
            const min = paramInfo.min_value !== undefined ? `min="${paramInfo.min_value}"` : '';
            const max = paramInfo.max_value !== undefined ? `max="${paramInfo.max_value}"` : '';
            
            return `
                <div class="form-group">
                    <label>${paramName}: <span style="color: #888;">${paramInfo.description || ''}</span></label>
                    ${inputType === 'checkbox' ? 
                        `<label class="toggle-switch">
                            <input type="checkbox" id="param-${paramName}" ${value ? 'checked' : ''}>
                            <span class="slider"></span>
                        </label>` :
                        `<input type="${inputType}" 
                               id="param-${paramName}" 
                               class="form-control" 
                               value="${value}" 
                               step="${step}" 
                               ${min} 
                               ${max}
                               placeholder="${paramInfo.description || paramName}">`
                    }
                    ${paramInfo.min_value !== undefined && paramInfo.max_value !== undefined ? 
                        `<small style="color: #666;">Bereich: ${paramInfo.min_value} - ${paramInfo.max_value}</small>` : ''
                    }
                </div>
            `;
        }).join('');
        
        const modalHtml = `
            <div id="ai-filter-settings-modal" class="modal-overlay" style="display: flex;">
                <div class="modal-content" style="max-width: 600px; max-height: 80vh; overflow-y: auto;">
                    <div class="modal-header">
                        <h3>🤖 ${filterName} - Einstellungen</h3>
                        <button class="modal-close" onclick="blockConfigModal.closeAIFilterSettings()">&times;</button>
                    </div>
                    <div class="modal-body">
                        <div class="filter-info-section">
                            <h4>AI-Filter-Beschreibung</h4>
                            <p><strong>${info.description}</strong></p>
                            <p style="color: #666; font-size: 0.9em;">Kategorie: ${info.category}</p>
                        </div>
                        
                        <div class="threshold-section">
                            <h4>Parameter-Konfiguration</h4>
                            ${parameterFields}
                        </div>
                        
                        <div class="recommendation-section" style="margin-top: 15px; padding: 10px; background: #f0f8ff; border-radius: 5px;">
                            <p style="margin: 0;"><strong>💡 Tipp:</strong> Die Standardwerte sind für die meisten Fälle optimal. 
                            Passen Sie die Parameter nur an, wenn Sie mit den Ergebnissen nicht zufrieden sind.</p>
                        </div>
                    </div>
                    <div class="modal-footer">
                        <button class="btn btn-secondary" onclick="blockConfigModal.closeAIFilterSettings()">Abbrechen</button>
                        <button class="btn btn-primary" onclick="blockConfigModal.saveAIFilterSettings(${rowIndex})">Speichern</button>
                    </div>
                </div>
            </div>
        `;
        
        document.body.insertAdjacentHTML('beforeend', modalHtml);
    }
    
    closeAIFilterSettings() {
        const modal = document.getElementById('ai-filter-settings-modal');
        if (modal) {
            modal.remove();
        }
    }
    
    applyRecommendedAIThreshold(filterName) {
        // Hole empfohlenen Wert aus der Registry
        const modelInfo = this.availableModels[filterName];
        if (modelInfo && modelInfo.parameters && modelInfo.parameters.threshold) {
            const recommended = modelInfo.parameters.threshold.default || 0.5;
            const thresholdInput = document.getElementById('param-threshold');
            if (thresholdInput) {
                thresholdInput.value = recommended;
            }
        }
    }
    
    saveAIFilterSettings(rowIndex) {
        // Sammle alle Parameter-Werte aus dem Modal
        const modal = document.getElementById('ai-filter-settings-modal');
        if (!modal) return;
        
        const paramInputs = modal.querySelectorAll('[id^="param-"]');
        const savedParams = {};
        
        paramInputs.forEach(input => {
            const paramName = input.id.replace('param-', '');
            if (input.type === 'checkbox') {
                savedParams[paramName] = input.checked;
            } else {
                savedParams[paramName] = input.type === 'number' ? parseFloat(input.value) : input.value;
            }
        });
        
        // Speichere threshold im Haupt-Formular (Abwärtskompatibilität)
        if (savedParams.threshold !== undefined) {
            const thresholdField = document.querySelector(`#ai-filter-table-body tr[data-index="${rowIndex}"] .ai-filter-threshold`);
            if (thresholdField) {
                thresholdField.value = savedParams.threshold;
                // Trigger change event to update the data
                thresholdField.dispatchEvent(new Event('input', { bubbles: true }));
            }
        }
        
        // Speichere alle Parameter für spätere Verwendung
        console.log('Gespeicherte AI-Filter-Parameter:', savedParams);
        
        this.closeAIFilterSettings();
        this.showNotification('AI-Filter-Einstellungen aktualisiert', 'success');
    }
}

// Globale Instanz
window.blockConfigModal = new BlockConfigModal();
