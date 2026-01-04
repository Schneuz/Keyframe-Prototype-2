/**
 * PipelineBuilder - Hauptkomponente für die Pipeline-Konfiguration
 * 
 * Diese Komponente ermöglicht es, Pipeline-Blöcke per Drag-and-Drop zu erstellen
 * und zu konfigurieren. Sie unterstützt visuelle Verbindungslinien und
 * zeigt erwartete Frame-Anzahlen pro Block an.
 * 
 * Version: 2.1 - Verbesserte Drag-and-Drop-Funktionalität
 * Datum: 2025-10-11 02:26:52
 */

class PipelineBuilder {
    constructor(containerId) {
        this.container = document.getElementById(containerId);
        this.blocks = [];
        this.selectedBlockId = null;
        this.dragState = {
            isDragging: false,
            draggedBlock: null,
            dropTarget: null,
            isProcessing: false
        };
        
        this.eventListenersSetup = false;
        
        // Konfigurationen für feste Blöcke
        this.fixedBlocksConfig = {
            'import-block': this.getDefaultBlockConfig('import'),
            'export-block': this.getDefaultBlockConfig('export')
        };
        
        this.init();
    }
    
    init() {
        this.createHTML();
        this.setupEventListeners();
        // Lade bevorzugt lokale UI-Konfiguration, Server-Laden erfolgt einmalig außerhalb
        this.loadFromLocalStorage?.();
    }
    
    createHTML() {
        this.container.innerHTML = `
            <div class="pipeline-builder">
                <div class="pipeline-header">
                    <h3>⚙️ Pipeline-Konfiguration</h3>
                    <div class="pipeline-actions">
                        <!-- Oben: Pipeline Ready Button -->
                        <div class="pipeline-actions-top">
                            <button class="btn btn-pipeline-ready" id="pipeline-ready-btn" disabled>
                                ❌ Nicht Ready
                            </button>
                        </div>
                        
                        <!-- Mitte: Standard, Speichern, Laden -->
                        <div class="pipeline-actions-middle">
                            <button class="btn btn-secondary" onclick="loadStandardPipeline()">
                                🔄 Standard Pipeline
                            </button>
                            <button class="btn btn-info" onclick="savePipelinePreset()">
                                💾 Speichern
                            </button>
                            <button class="btn btn-warning" onclick="loadPresetFromFile()">
                                📁 Laden
                            </button>
                        </div>
                        
                        <!-- Links: (Button entfällt, Aktion ist im Konfigurations-Popup) -->
                        <div class="pipeline-actions-left"></div>
                        
                        <!-- Unten: UI Konfiguration übernehmen -->
                        <div class="pipeline-actions-bottom">
                            <button class="btn btn-success" onclick="applyUIConfiguration()">
                                ⚙️ UI Konfiguration übernehmen
                            </button>
                        </div>
                    </div>
                </div>
                
                <div class="pipeline-content">
                    <div class="block-palette">
                        <h4>📦 Verfügbare Blöcke</h4>
                        <div class="block-items" id="block-palette">
                            ${this.createBlockPalette()}
                        </div>
                    </div>
                    
                    <div class="pipeline-area">
                        <div class="pipeline-canvas vertical-pipeline" id="pipeline-canvas">
                            <!-- Fester Import-Block (oben) -->
                            <div class="pipeline-block import-block fixed-block" data-type="import" data-block-id="import-block">
                                <div class="block-header">
                                    <div class="block-icon">📥</div>
                                    <div class="block-info">
                                        <div class="block-name">Import</div>
                                        <div class="block-type">IMPORT</div>
                                    </div>
                                    <div class="block-actions">
                                        <button class="btn btn-small btn-ghost" onclick="pipelineBuilder.configureBlock('import-block')" title="Konfigurieren">
                                            ⚙️
                                        </button>
                                    </div>
                                </div>
                                <div class="block-status">
                                    <span class="expected-frames" id="import-status">Upload erforderlich</span>
                                </div>
                            </div>
                            
                            <!-- Drop-Zone für konfigurierbare Blöcke (Mitte) -->
                            <div class="drop-zone vertical-dropzone" id="pipeline-dropzone">
                                <div class="drop-hint">
                                    Ziehen Sie Blöcke hierher, um Ihre Pipeline zu erstellen
                                </div>
                            </div>
                            
                            <!-- Fester Export-Block (unten) -->
                            <div class="pipeline-block export-block fixed-block" data-type="export" data-block-id="export-block">
                                <div class="block-header">
                                    <div class="block-icon">📤</div>
                                    <div class="block-info">
                                        <div class="block-name">Export</div>
                                        <div class="block-type">EXPORT</div>
                                    </div>
                                    <div class="block-actions">
                                        <button class="btn btn-small btn-ghost" onclick="pipelineBuilder.configureBlock('export-block')" title="Konfigurieren">
                                            ⚙️
                                        </button>
                                    </div>
                                </div>
                                <div class="block-status">
                                    <span class="expected-frames">Ergebnisse</span>
                                </div>
                            </div>
                        </div>
                    </div>
                </div>
                
                <div class="pipeline-status">
                    <div class="status-item">
                        <span>Blöcke:</span>
                        <span id="block-count">2</span>
                    </div>
                    <div class="status-item">
                        <span>Status:</span>
                        <span id="pipeline-status">Bereit</span>
                    </div>
                </div>
            </div>
        `;
    }
    
    createBlockPalette() {
        // Lade Block-Typen dynamisch vom Backend
        this.loadAvailableBlockTypes();
        
        // Fallback für den Fall, dass das Backend nicht antwortet
        const fallbackBlockTypes = [
            { type: 'downscale', name: '📐 Auflösung', description: 'Skaliert Frames auf kleinere Auflösung' },
            { type: 'filter', name: '🔍 Triage Filter', description: 'Filtert Frames nach Qualitätskriterien' },
            { type: 'ai', name: '🤖 AI-Analyse', description: 'Intelligente Analyse mit neuronalen Netzen' },
            { type: 'batch_analyzer', name: '⚡ Batch-Analyse', description: 'Analysiert jedes X-te Frame mit AI-Filter' },
            { type: 'analysis_limit', name: '🔢 Analyse-Limit', description: 'Begrenzt die Anzahl verarbeiteter Frames' }
        ];
        
        return fallbackBlockTypes.map(block => `
            <div class="block-item" 
                 draggable="true" 
                 data-type="${block.type}"
                 title="${block.description}">
                <div class="block-icon">${block.name.split(' ')[0]}</div>
                <div class="block-name">${block.name.split(' ').slice(1).join(' ')}</div>
            </div>
        `).join('');
    }
    
    async loadAvailableBlockTypes() {
        try {
            const response = await fetch('/api/blocks/types');
            if (response.ok) {
                const data = await response.json();
                const blockTypes = data.block_types || [];
                
                // Filtere nur die Blöcke, die in der Palette angezeigt werden sollen
                const paletteBlocks = blockTypes.filter(block => 
                    ['downscale', 'filter', 'ai', 'batch_analyzer', 'analysis_limit'].includes(block.type)
                );
                
                // Aktualisiere die Block-Palette
                this.updateBlockPalette(paletteBlocks);
            }
        } catch (error) {
            console.log('Fehler beim Laden der Block-Typen, verwende Fallback:', error);
        }
    }
    
    updateBlockPalette(blockTypes) {
        const paletteContainer = document.getElementById('block-palette');
        if (!paletteContainer) return;
        
        const blockIcons = {
            'downscale': '📐',
            'filter': '🔍', 
            'ai': '🤖',
            'batch_analyzer': '⚡',
            'analysis_limit': '🔢'
        };
        
        const blockNames = {
            'downscale': 'Auflösung',
            'filter': 'Triage Filter',
            'ai': 'AI-Analyse', 
            'batch_analyzer': 'Batch-Analyse',
            'analysis_limit': 'Analyse-Limit'
        };
        
        const html = blockTypes.map(block => `
            <div class="block-item" 
                 draggable="true" 
                 data-type="${block.type}"
                 title="${block.description}">
                <div class="block-icon">${blockIcons[block.type] || '📦'}</div>
                <div class="block-name">${blockNames[block.type] || block.name}</div>
            </div>
        `).join('');
        
        paletteContainer.innerHTML = html;
        
        // Neu erstellte DOM-Elemente benötigen frische Drag-Events
        this.setupPaletteEventListeners();
    }
    
    setupEventListeners() {
        // Verhindere mehrfache Event-Listener-Registrierung
        if (this.eventListenersSetup) return;
        this.eventListenersSetup = true;
        
        // Block-Palette Drag-Events (initial; nach Updates erneut binden)
        this.setupPaletteEventListeners();
        
        // Pipeline-Dropzone Events (nur für visuelle Effekte)
        const dropzone = this.container.querySelector('#pipeline-dropzone');
        
        // Pipeline-Block Events
        this.container.addEventListener('click', (e) => this.handleBlockClick(e));
        this.container.addEventListener('dragstart', (e) => this.handleBlockDragStart(e));
        this.container.addEventListener('dragend', (e) => this.handleBlockDragEnd(e));
        
        // Einheitliche Drop-Behandlung für alle Bereiche
        this.container.addEventListener('dragover', (e) => {
            this.handleBlockDragOver(e);
        });
        this.container.addEventListener('drop', (e) => {
            this.handleBlockDrop(e);
        });
    }

    setupPaletteEventListeners() {
        const blockItems = this.container.querySelectorAll('.block-item');
        blockItems.forEach(item => {
            if (!item._dragEventsBound) {
                item.addEventListener('dragstart', (e) => this.handleDragStart(e));
                item.addEventListener('dragend', (e) => this.handleDragEnd(e));
                item._dragEventsBound = true;
            }
        });
    }
    
    handleDragStart(e) {
        const blockType = e.target.dataset.type;
        // Kennzeichne Palette-Drag eindeutig als New
        e.dataTransfer.setData('text/plain', `new:${blockType}`);
        e.dataTransfer.effectAllowed = 'copy';
        e.target.classList.add('dragging');
        
        this.dragState.isDragging = true;
        this.dragState.draggedBlock = { type: blockType, isNew: true };
    }
    
    handleDragEnd(e) {
        e.target.classList.remove('dragging');
        this.dragState.isDragging = false;
        this.dragState.draggedBlock = null;
    }
    
    
    
    handleBlockDragStart(e) {
        const blockElement = e.target.closest('.pipeline-block');
        if (!blockElement) return;
        
        // Verhindere Drag von festen Blöcken
        if (blockElement.classList.contains('fixed-block')) {
            e.preventDefault();
            return;
        }
        
        const blockId = blockElement.dataset.blockId;
        // Erlaube Drag für alle nicht-festen Blöcke (nicht Import/Export)
        if (!blockId || blockId === 'import-block' || blockId === 'export-block') {
            e.preventDefault();
            return;
        }
        
        // Kennzeichne DnD einer bestehenden Instanz eindeutig als Move
        e.dataTransfer.setData('text/plain', `move:${blockId}`);
        e.dataTransfer.effectAllowed = 'move';
        
        blockElement.classList.add('dragging');
        this.dragState.isDragging = true;
        this.dragState.draggedBlock = { id: blockId, isNew: false };
        
        console.log('Drag start from pipeline block:', blockId);
    }
    
    handleBlockDragEnd(e) {
        // Entferne alle Drag-Klassen
        this.container.querySelectorAll('.pipeline-block').forEach(block => {
            block.classList.remove('dragging');
        });
        
        // Verstecke Drop-Indikator
        this.hideDropIndicator();
        
        // Reset Drag-State
        this.dragState.isDragging = false;
        this.dragState.draggedBlock = null;
        this.dragState.dropTarget = null;
    }
    
    handleBlockDragOver(e) {
        e.preventDefault();
        
        // Prüfe ob wir über einem Block oder in der Dropzone sind
        const blockElement = e.target.closest('.pipeline-block');
        const dropzone = e.target.closest('#pipeline-dropzone');
        
        // Verhindere Drop auf feste Blöcke
        if (blockElement && blockElement.classList.contains('fixed-block')) {
            e.dataTransfer.dropEffect = 'none';
            return;
        }
        
        // Erlaube Drop auf allen nicht-festen Blöcken oder in der Dropzone
        // Feste Blöcke sind durch Klasse 'fixed-block' markiert
        const isConfigurableBlock = !!(blockElement && !blockElement.classList.contains('fixed-block'));
        const isFixedBlock = !!(blockElement && blockElement.classList.contains('fixed-block'));
        
        if (isConfigurableBlock || dropzone) {
            // Bestimme den Drop-Effekt basierend auf dem Drag-Start
            if (this.dragState.draggedBlock && this.dragState.draggedBlock.isNew) {
                e.dataTransfer.dropEffect = 'copy'; // Neuer Block aus Palette
            } else {
                e.dataTransfer.dropEffect = 'move'; // Block-Verschiebung
            }
            
            if (blockElement) {
                this.dragState.dropTarget = blockElement;
                this.showDropIndicator(blockElement, e);
            } else if (dropzone) {
                this.dragState.dropTarget = null;
                this.showDropIndicatorAtEnd(dropzone, e);
            }
        } else {
            e.dataTransfer.dropEffect = 'none';
        }
    }
    
    handleBlockDrop(e) {
        e.preventDefault();
        e.stopPropagation();
        
        // Prüfe ob bereits verarbeitet
        if (this.dragState.isProcessing) {
            return;
        }
        this.dragState.isProcessing = true;
        
        const data = e.dataTransfer.getData('text/plain');
        let targetBlock = e.target.closest('.pipeline-block');
        if (!targetBlock && this.dragState.dropTarget) {
            targetBlock = this.dragState.dropTarget;
        }
        const dropzone = e.target.closest('#pipeline-dropzone');
        
        // Unterscheide Move vs. New anhand eines eindeutigen Präfixes
        const isMoveOperation = typeof data === 'string' && data.startsWith('move:');
        const isNewOperation = typeof data === 'string' && data.startsWith('new:');
        if (isMoveOperation) {
            const movedBlockId = data.slice(5);
            if (movedBlockId) {
                if (targetBlock && !targetBlock.classList.contains('fixed-block') && movedBlockId !== targetBlock.dataset.blockId) {
                    this.moveBlock(movedBlockId, targetBlock.dataset.blockId);
                } else if (dropzone) {
                    this.moveBlock(movedBlockId, null);
                }
            }
        } else if (isNewOperation) {
            // Neuer Block aus der Palette (data enthält den Block-Typ wie 'filter', 'ai', ...)
            const newType = data.slice(4);
            if (targetBlock && !targetBlock.classList.contains('fixed-block')) {
                this.addBlockAtPosition(newType, targetBlock.dataset.blockId, 'before');
            } else if (dropzone) {
                this.addBlockAtPosition(newType, null, 'end');
            }
        }
        
        this.hideDropIndicator();
        this.dragState.dropTarget = null;
        this.dragState.isProcessing = false;
    }
    
    handleBlockClick(e) {
        const blockElement = e.target.closest('.pipeline-block');
        if (!blockElement) return;
        
        // Prüfe sowohl data-block-id als auch data-id für feste Blöcke
        const blockId = blockElement.dataset.blockId || blockElement.dataset.id;
        if (!blockId) {
            console.warn('Block-ID nicht gefunden für Element:', blockElement);
            return;
        }
        
        // Prüfe ob es sich um einen Lösch-Button handelt
        if (e.target.classList.contains('btn-remove') || e.target.textContent === '×') {
            if (window.Logger) {
                window.Logger.info('BLOCK_MANAGEMENT', 'Block-Löschung angefordert', {
                    blockId: blockId,
                    blockType: blockElement.dataset.type
                });
            }
            this.removeBlock(blockId);
            return;
        }
        
        // Prüfe ob Block noch existiert (nur für konfigurierbare Blöcke)
        if (blockId !== 'import-block' && blockId !== 'export-block') {
            const block = this.getBlock(blockId);
            if (!block) {
                if (window.Logger) {
                    window.Logger.error('BLOCK_MANAGEMENT', 'Versuch, gelöschten Block zu öffnen', {
                        blockId: blockId,
                        availableBlocks: this.blocks.map(b => b.id)
                    });
                }
                this.showNotification(`Block ${blockId} wurde bereits gelöscht`, 'error');
                return;
            }
        }
        
        if (window.Logger) {
            const block = this.getBlock(blockId);
            window.Logger.info('BLOCK_MANAGEMENT', 'Block-Konfiguration geöffnet', {
                blockId: blockId,
                blockType: block?.type || blockElement.dataset.type,
                blockName: block?.name || blockId
            });
        }
        
        this.selectBlock(blockId);
        
        // Öffne Konfigurations-Modal
        if (window.blockConfigModal) {
            window.blockConfigModal.open(blockId);
        }
    }
    
    configureBlock(blockId) {
        // Öffne Konfigurations-Modal für feste Blöcke (Import/Export)
        if (window.blockConfigModal) {
            window.blockConfigModal.open(blockId);
        }
    }
    
    addBlockAtPosition(type, targetBlockId, position) {
        // Verhindere das Hinzufügen von Import-, Export- und Source-Blöcken
        if (type === 'import' || type === 'export' || type === 'source') {
            console.warn('Import, Export und Source Blöcke sind fest in der Pipeline und können nicht hinzugefügt werden');
            return;
        }
        
        const block = {
            id: this.generateBlockId(),
            type: type,
            name: this.getDefaultBlockName(type),
            enabled: true,
            position: 0, // Wird später gesetzt
            config: this.getDefaultBlockConfig(type)
        };
        
        if (position === 'end' || !targetBlockId) {
            // Block ans Ende hinzufügen
            block.position = this.blocks.length;
            this.blocks.push(block);
        } else {
            // Block vor einem anderen Block einfügen
            const targetIndex = this.blocks.findIndex(b => b.id === targetBlockId);
            if (targetIndex === -1) {
                // Fallback: Block ans Ende hinzufügen
                block.position = this.blocks.length;
                this.blocks.push(block);
            } else {
                // Block vor dem Ziel-Block einfügen
                this.blocks.splice(targetIndex, 0, block);
                // Aktualisiere Positionen aller Blöcke
                this.blocks.forEach((block, index) => {
                    block.position = index;
                });
            }
        }
        
        // Setze Position-Attribut für korrekte Sortierung
        setTimeout(() => {
            const blockElement = this.container.querySelector(`[data-block-id="${block.id}"]`);
            if (blockElement) {
                blockElement.dataset.position = block.position;
            }
        }, 100);
        
        this.renderPipeline();
        this.updateStatus();
    }
    
    removeBlock(blockId) {
        const blockToRemove = this.blocks.find(block => block.id === blockId);
        
        if (window.Logger) {
            window.Logger.info('BLOCK_REMOVAL', 'Block entfernt', {
                blockId: blockId,
                blockType: blockToRemove?.type,
                blockName: blockToRemove?.name
            });
        }
        
        this.blocks = this.blocks.filter(block => block.id !== blockId);
        
        // Aktualisiere Positionen nach dem Löschen
        this.blocks.forEach((block, index) => {
            block.position = index;
        });
        
        this.renderPipeline();
        this.updateStatus();
        
        // Logge Pipeline-Konfiguration nach Löschung
        if (window.pipelineConfigLogger) {
            const pipelineData = this.getPipelineData();
            window.pipelineConfigLogger.logPipelineConfig(pipelineData, 'block_removed');
        }
    }
    
    moveBlock(blockId, targetBlockId) {
        const blockIndex = this.blocks.findIndex(b => b.id === blockId);
        if (blockIndex === -1) return;
        
        // Verschiebe Block
        const [movedBlock] = this.blocks.splice(blockIndex, 1);
        
        if (targetBlockId) {
            // Verschiebe zu spezifischem Block
            const targetIndex = this.blocks.findIndex(b => b.id === targetBlockId);
            if (targetIndex === -1) {
                // Fallback: Block ans Ende hinzufügen
                this.blocks.push(movedBlock);
            } else {
                // Verschiebe Block vor den Ziel-Block
                this.blocks.splice(targetIndex, 0, movedBlock);
            }
        } else {
            // Verschiebe Block ans Ende
            this.blocks.push(movedBlock);
        }
        
        // Aktualisiere Positionen
        this.blocks.forEach((block, index) => {
            block.position = index;
        });
        
        // Render Pipeline neu
        this.renderPipeline();
        this.updateStatus();
    }
    
    
    
    selectBlock(blockId) {
        // Entferne vorherige Auswahl
        this.container.querySelectorAll('.pipeline-block').forEach(block => {
            block.classList.remove('selected');
        });
        
        // Wähle neuen Block - prüfe sowohl data-block-id als auch data-id
        let blockElement = this.container.querySelector(`[data-block-id="${blockId}"]`);
        if (!blockElement) {
            blockElement = this.container.querySelector(`[data-id="${blockId}"]`);
        }
        
        if (blockElement) {
            blockElement.classList.add('selected');
            this.selectedBlockId = blockId;
        }
    }
    
    showDropIndicator(targetBlock, e) {
        this.hideDropIndicator();
        
        const rect = targetBlock.getBoundingClientRect();
        const canvasRect = this.container.querySelector('#pipeline-canvas').getBoundingClientRect();
        const relativeY = e.clientY - canvasRect.top;
        const blockY = rect.top - canvasRect.top;
        
        const indicator = document.createElement('div');
        indicator.className = 'drop-indicator vertical-indicator';
        
        // Für vertikale Pipeline: Drop-Indikator horizontal zentriert
        const centerX = rect.left + rect.width / 2 - canvasRect.left;
        
        if (relativeY < blockY + rect.height / 2) {
            // Drop oberhalb des Blocks
            indicator.style.left = `${centerX - 25}px`;
            indicator.style.top = `${rect.top - canvasRect.top - 2}px`;
            indicator.style.width = '50px';
            indicator.style.height = '4px';
            indicator.style.position = 'absolute';
            indicator.style.backgroundColor = '#28a745';
            indicator.style.borderRadius = '2px';
            indicator.style.boxShadow = '0 0 8px rgba(40, 167, 69, 0.6)';
        } else {
            // Drop unterhalb des Blocks
            indicator.style.left = `${centerX - 25}px`;
            indicator.style.top = `${rect.bottom - canvasRect.top}px`;
            indicator.style.width = '50px';
            indicator.style.height = '4px';
            indicator.style.position = 'absolute';
            indicator.style.backgroundColor = '#28a745';
            indicator.style.borderRadius = '2px';
            indicator.style.boxShadow = '0 0 8px rgba(40, 167, 69, 0.6)';
        }
        
        this.container.querySelector('#pipeline-canvas').appendChild(indicator);
    }
    
    showDropIndicatorAtEnd(dropzone, e) {
        this.hideDropIndicator();
        
        const dropzoneRect = dropzone.getBoundingClientRect();
        const canvasRect = this.container.querySelector('#pipeline-canvas').getBoundingClientRect();
        const centerX = dropzoneRect.left + dropzoneRect.width / 2 - canvasRect.left;
        
        const indicator = document.createElement('div');
        indicator.className = 'drop-indicator vertical-indicator';
        
        // Drop-Indikator am Ende der Dropzone
        indicator.style.left = `${centerX - 25}px`;
        indicator.style.top = `${dropzoneRect.bottom - canvasRect.top - 2}px`;
        indicator.style.width = '50px';
        indicator.style.height = '4px';
        indicator.style.position = 'absolute';
        indicator.style.backgroundColor = '#007bff';
        indicator.style.borderRadius = '2px';
        indicator.style.boxShadow = '0 0 8px rgba(0, 123, 255, 0.6)';
        
        this.container.querySelector('#pipeline-canvas').appendChild(indicator);
    }
    
    hideDropIndicator() {
        const indicator = this.container.querySelector('.drop-indicator');
        if (indicator) {
            indicator.remove();
        }
    }
    
    renderPipeline() {
        const dropzone = this.container.querySelector('#pipeline-dropzone');
        
        if (this.blocks.length === 0) {
            dropzone.innerHTML = `
                <div class="drop-hint">
                    Ziehen Sie Blöcke hierher, um Ihre Pipeline zu erstellen
                </div>
            `;
        } else {
            // Sortiere Blöcke nach Position für vertikale Anordnung
            const sortedBlocks = [...this.blocks].sort((a, b) => a.position - b.position);
            dropzone.innerHTML = sortedBlocks.map(block => this.createBlockHTML(block)).join('');
        }
        
        // Verbindungslinien zeichnen (inklusive feste Blöcke)
        this.drawConnections();
    }
    
    createBlockHTML(block) {
        const blockIcon = this.getBlockIcon(block.type);
        
        // Spezielle Status-Informationen für verschiedene Block-Typen
        let statusInfo = `📊 Frames`;
        
        if (block.type === 'downscale' && block.config) {
            const width = block.config.target_width || 640;
            const height = block.config.target_height || 360;
            statusInfo = `📐 ${width}×${height}`;
        } else if (block.type === 'analysis_limit' && block.config) {
            const maxFrames = block.config.max_frames || 10000;
            statusInfo = `🔢 Max ${maxFrames} Frames`;
        } else if (block.type === 'filter' && block.config && block.config.filters) {
            const enabledFilters = block.config.filters.filter(f => f.enabled !== false);
            if (enabledFilters.length > 0) {
                const filterNames = enabledFilters.map(f => f.name).join(', ');
                statusInfo = `🎯 ${filterNames}`;
            }
        } else if (block.type === 'ai' && block.config) {
            const modelType = block.config.model_type || 'standard';
            statusInfo = `🤖 ${modelType}`;
        } else if (block.type === 'batch_analyzer' && block.config) {
            const batchSize = block.config.batch_size || 30;
            const aiModel = block.config.ai_filter?.model_name || 'Kein AI-Modell';
            statusInfo = `⚡ Jedes ${batchSize}. Frame (${aiModel})`;
        }
        
        return `
            <div class="pipeline-block enabled" 
                 data-block-id="${block.id}" 
                 data-position="${block.position}"
                 draggable="true">
                <div class="block-header">
                    <div class="block-icon">${blockIcon}</div>
                    <div class="block-info">
                        <div class="block-name">${block.name}</div>
                        <div class="block-type">${block.type}</div>
                    </div>
                    <div class="block-actions">
                        <button class="btn-remove" onclick="pipelineBuilder.removeBlock('${block.id}')" title="Block entfernen">
                            ×
                        </button>
                    </div>
                </div>
                <div class="block-status">
                    <div class="expected-frames">${statusInfo}</div>
                </div>
            </div>
        `;
    }
    
    drawConnections() {
        // Entferne alte Verbindungslinien
        this.container.querySelectorAll('.connection-line').forEach(line => line.remove());
        
        // Alle Blöcke (feste + konfigurierbare)
        const allBlocks = this.container.querySelectorAll('.pipeline-block');
        const configurableBlocks = Array.from(allBlocks).filter(block => !block.classList.contains('fixed-block'));
        
        // Verbinde alle Blöcke in der richtigen Reihenfolge (vertikal)
        const orderedBlocks = [];
        
        // Import-Block (immer zuerst)
        const importBlock = this.container.querySelector('.import-block');
        if (importBlock) orderedBlocks.push(importBlock);
        
        // Konfigurierbare Blöcke (nach Position sortiert)
        configurableBlocks.sort((a, b) => {
            const aPos = parseInt(a.dataset.position || '0');
            const bPos = parseInt(b.dataset.position || '0');
            return aPos - bPos;
        });
        orderedBlocks.push(...configurableBlocks);
        
        // Export-Block (immer zuletzt)
        const exportBlock = this.container.querySelector('.export-block');
        if (exportBlock) orderedBlocks.push(exportBlock);
        
        // Zeichne vertikale Verbindungslinien
        for (let i = 0; i < orderedBlocks.length - 1; i++) {
            const currentBlock = orderedBlocks[i];
            const nextBlock = orderedBlocks[i + 1];
            
            const line = document.createElement('div');
            line.className = 'connection-line vertical-connection';
            
            // Position der vertikalen Linie berechnen
            const currentRect = currentBlock.getBoundingClientRect();
            const nextRect = nextBlock.getBoundingClientRect();
            const canvasRect = this.container.querySelector('#pipeline-canvas').getBoundingClientRect();
            
            // Zentriere die Linie horizontal
            const centerX = currentRect.left + currentRect.width / 2 - canvasRect.left;
            const startY = currentRect.bottom - canvasRect.top;
            const endY = nextRect.top - canvasRect.top;
            
            line.style.left = `${centerX - 1}px`; // 2px breite Linie zentriert
            line.style.top = `${startY}px`;
            line.style.width = '2px';
            line.style.height = `${endY - startY}px`;
            
            this.container.querySelector('#pipeline-canvas').appendChild(line);
        }
    }
    
    
    // Toggle-Funktion entfernt - Blöcke sind immer aktiv wenn sie in der Pipeline sind
    
    updateStatus() {
        const blockCount = this.blocks.length + 2; // +2 für Import und Export
        const enabledBlocks = this.blocks.length + 2; // Alle Blöcke sind aktiv
        
        this.container.querySelector('#block-count').textContent = `${enabledBlocks}/${blockCount}`;
        
        const status = blockCount === 2 ? 'Bereit' : 
                      enabledBlocks === 2 ? 'Deaktiviert' : 'Konfiguriert';
        this.container.querySelector('#pipeline-status').textContent = status;
        
        // Aktualisiere auch den Import-Status
        this.updateImportStatus();
    }
    
    updateImportStatus() {
        const importStatusElement = document.getElementById('import-status');
        if (!importStatusElement) return;
        
        const importConfig = this.fixedBlocksConfig['import-block'];
        if (importConfig && importConfig.source_path) {
            // Extrahiere nur den Dateinamen aus dem Pfad
            const fileName = importConfig.source_path.split('/').pop().split('\\').pop();
            importStatusElement.textContent = `📹 ${fileName}`;
            importStatusElement.style.color = '#28a745'; // Grün für hochgeladenes Video
        } else {
            importStatusElement.textContent = 'Upload erforderlich';
            importStatusElement.style.color = '#6c757d'; // Grau für kein Video
        }
    }
    
    getDefaultBlockName(type) {
        const names = {
            'import': 'Import',
            'downscale': 'Auflösung',
            'filter': 'Triage Filter',
            'ai': 'AI-Analyse',
            'batch_analyzer': 'Batch-Analyse',
            'analysis_limit': 'Analyse-Limit',
            'export': 'Export'
        };
        
        // Fallback für unbekannte Typen - verwende den Typ selbst
        if (!names[type]) {
            console.warn(`Unbekannter Block-Typ: ${type}. Verwende Typ als Name.`);
            return type.charAt(0).toUpperCase() + type.slice(1).replace('_', ' ');
        }
        
        return names[type];
    }
    
    getDefaultBlockConfig(type) {
        const configs = {
             'import': {
                 source_type: 'file',
                 source_path: '',
                 stream_url: ''
             },
            'downscale': {
                target_width: 128,
                target_height: 128
            },
            'filter': {
                filters: [],
                top_k_enabled: false,
                top_k: 100
            },
            'ai': {
                model_type: 'shot_boundary',
                preprocessor_enabled: true,
                batch_size: 8,
                threshold: 0.3,
                top_k_enabled: false,
                top_k: 50
            },
            'batch_analyzer': {
                batch_size: 30,
                overlap_frames: 15,
                ai_threshold: 0.5,
                ai_filter: {
                    model_name: '',
                    parameters: {}
                },
                buffer_size: 1000,
                auto_flush: true,
                debug_mode: false
            },
            'analysis_limit': {
                max_frames: 10000
            },
            'export': {
                mode: 'ui_and_local',
                local_directory: 'exports',
                include_metrics: true,
                include_filter_summary: true,
                image_format: 'jpeg'
            }
        };
        return configs[type] || {};
    }
    
    getBlockIcon(type) {
        const icons = {
            'import': '📥',
            'downscale': '📐',
            'filter': '🔍',
            'ai': '🤖',
            'batch_analyzer': '⚡',
            'analysis_limit': '🔢',
            'export': '📤'
        };
        
        // Fallback für unbekannte Typen
        if (!icons[type]) {
            console.warn(`Unbekannter Block-Typ für Icon: ${type}. Verwende Standard-Icon.`);
            return '📦';
        }
        
        return icons[type];
    }
    
    generateBlockId() {
        return 'block_' + Date.now() + '_' + Math.random().toString(36).substr(2, 9);
    }
    
    createStandardPipeline() {
        this.blocks = [];
        
        // Standard-Pipeline erstellen (ohne Import/Export/Source - diese sind fest)
        const standardBlocks = [
            { type: 'analysis_limit', name: 'Analyse-Limit', config: { max_frames: 10000 } },
            { type: 'downscale', name: 'Auflösung' },
            { type: 'filter', name: 'Triage Filter', config: { top_k_enabled: true, top_k: 100 } },
            { type: 'ai', name: 'AI-Analyse', config: { top_k_enabled: true, top_k: 50 } }
        ];
        
        standardBlocks.forEach((blockData, index) => {
            const block = {
                id: this.generateBlockId(),
                type: blockData.type,
                name: blockData.name,
                enabled: true,
                position: index,
                config: { ...this.getDefaultBlockConfig(blockData.type), ...blockData.config }
            };
            this.blocks.push(block);
        });
        
        this.renderPipeline();
        this.updateStatus();
        
        // Speichere die Standard-Pipeline lokal (kein Server-POST)
        this.saveToLocalStorage();
        
        this.showNotification('Standard-Pipeline erstellt', 'success');
    }
    
    getPipelineData() {
        // Erstelle vollständige Pipeline mit festen Blöcken
        const allBlocks = [
            {
                id: 'import-block',
                type: 'import',
                name: 'Import',
                enabled: true,
                position: -1,
                config: this.fixedBlocksConfig['import-block']
            },
            ...this.blocks,
            {
                id: 'export-block',
                type: 'export',
                name: 'Export',
                enabled: true,
                position: this.blocks.length,
                config: this.fixedBlocksConfig['export-block']
            }
        ];
        
        return {
            blocks: allBlocks,
            metadata: {
                created_at: new Date().toISOString(),
                version: '2.0'
            }
        };
    }

    async savePipeline() {
        try {
            const pipelineData = this.getPipelineData();
            
            const response = await fetch('/api/pipeline/config', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify(pipelineData)
            });
            
            if (response.ok) {
                this.showNotification('Pipeline erfolgreich gespeichert', 'success');
            } else {
                throw new Error('Fehler beim Speichern');
            }
        } catch (error) {
            this.showNotification('Fehler beim Speichern: ' + error.message, 'error');
        }
    }

    saveToLocalStorage() {
        try {
            const data = this.getPipelineData();
            localStorage.setItem('pipeline_config_v2', JSON.stringify(data));
        } catch (e) {
            // bewusst still
        }
    }

    loadFromLocalStorage() {
        try {
            const raw = localStorage.getItem('pipeline_config_v2');
            if (raw) {
                const preset = JSON.parse(raw);
                this.loadPipelineFromData(preset);
            }
        } catch (e) {
            // bewusst still
        }
    }

    loadPipelineFromData(presetData) {
        try {
            // Filtere alte Import/Export/Source-Blöcke heraus
            this.blocks = presetData.blocks.filter(block => 
                block.type !== 'import' && 
                block.type !== 'export' && 
                block.type !== 'source'
            );
            
            // Aktualisiere Positionen
            this.blocks.forEach((block, index) => {
                block.position = index;
            });
            
            this.renderPipeline();
            this.updateStatus();
            this.showNotification('Pipeline aus Preset geladen', 'success');
        } catch (error) {
            this.showNotification('Fehler beim Laden des Presets: ' + error.message, 'error');
        }
    }
    
    async loadPipeline() {
        try {
            const response = await fetch('/api/pipeline/config');
            if (response.ok) {
                const data = await response.json();
                if (data.blocks) {
                    // Filtere alte Import/Export/Source-Blöcke heraus
                    this.blocks = data.blocks.filter(block => 
                        block.type !== 'import' && 
                        block.type !== 'export' && 
                        block.type !== 'source'
                    );
                    this.renderPipeline();
                    this.updateStatus();
                    this.showNotification('Pipeline erfolgreich geladen', 'success');
                }
            } else {
                throw new Error('Fehler beim Laden');
            }
        } catch (error) {
            this.showNotification('Fehler beim Laden: ' + error.message, 'error');
        }
    }
    
    async loadPipelineFromServer() {
        // Verhindere mehrfache Ausführung
        if (this._loadingPipeline) {
            console.log('Pipeline-Konfiguration wird bereits geladen, überspringe...');
            return;
        }
        this._loadingPipeline = true;
        
        try {
            console.log('Lade Pipeline-Konfiguration vom Server...');
            const response = await fetch('/api/pipeline/config');
            if (response.ok) {
                const data = await response.json();
                if (data.blocks && data.blocks.length > 0) {
                    // Lade konfigurierbare Blöcke (ohne Import/Export/Source)
                    this.blocks = data.blocks.filter(block => 
                        block && block.type && 
                        block.type !== 'import' && 
                        block.type !== 'export' && 
                        block.type !== 'source'
                    );
                    
                    // Lade feste Blöcke (Import/Export) aus der Konfiguration
                    const importBlock = data.blocks.find(block => block && block.type === 'import');
                    const exportBlock = data.blocks.find(block => block && block.type === 'export');
                    
                    if (importBlock && importBlock.config) {
                        this.fixedBlocksConfig['import-block'] = { ...this.fixedBlocksConfig['import-block'], ...importBlock.config };
                        console.log('Import-Block Konfiguration geladen:', this.fixedBlocksConfig['import-block']);
                    }
                    
                    if (exportBlock && exportBlock.config) {
                        this.fixedBlocksConfig['export-block'] = { ...this.fixedBlocksConfig['export-block'], ...exportBlock.config };
                        console.log('Export-Block Konfiguration geladen:', this.fixedBlocksConfig['export-block']);
                    }
                    
                    this.renderPipeline();
                    this.updateStatus();
                    console.log('Pipeline-Konfiguration erfolgreich geladen');
                } else {
                    console.log('Keine Blöcke in der Server-Konfiguration gefunden');
                }
            } else {
                console.log('Server-Konfiguration nicht verfügbar, verwende Standard');
            }
        } catch (error) {
            console.log('Fehler beim Laden der Pipeline-Konfiguration:', error);
        } finally {
            this._loadingPipeline = false;
        }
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
    
    getBlocks() {
        return this.blocks;
    }
    
    getBlock(blockId) {
        // Suche zuerst in den konfigurierbaren Blöcken
        let block = this.blocks.find(b => b.id === blockId);
        
        // Falls nicht gefunden, prüfe feste Blöcke
        if (!block) {
            if (blockId === 'import-block') {
                block = {
                    id: 'import-block',
                    type: 'import',
                    name: 'Import',
                    enabled: true,
                    position: -1,
                    config: this.fixedBlocksConfig['import-block']
                };
            } else if (blockId === 'export-block') {
                block = {
                    id: 'export-block',
                    type: 'export',
                    name: 'Export',
                    enabled: true,
                    position: this.blocks.length,
                    config: this.fixedBlocksConfig['export-block']
                };
            }
        }
        
        return block;
    }
    
    updateBlock(blockId, updates) {
        // Prüfe zuerst konfigurierbare Blöcke
        const block = this.blocks.find(b => b.id === blockId);
        if (block) {
            if (window.Logger) {
                window.Logger.info('BLOCK_UPDATE', 'Block aktualisiert', {
                    blockId: blockId,
                    blockType: block.type,
                    updates: updates
                });
            }
            
            Object.assign(block, updates);
            this.renderPipeline();
            this.updateStatus();
            // Nur lokal speichern; kein automatischer Server-POST
            this.saveToLocalStorage();
            
            // Logge Pipeline-Konfiguration nach Update
            if (window.pipelineConfigLogger) {
                const pipelineData = this.getPipelineData();
                window.pipelineConfigLogger.logPipelineConfig(pipelineData, 'block_updated');
            }
            return;
        }
        
        // Prüfe feste Blöcke
        if (blockId === 'import-block' || blockId === 'export-block') {
            if (updates.config) {
                if (window.Logger) {
                    window.Logger.info('BLOCK_UPDATE', 'Fester Block aktualisiert', {
                        blockId: blockId,
                        updates: updates
                    });
                }
                
                Object.assign(this.fixedBlocksConfig[blockId], updates.config);
                // Nur lokal speichern; kein automatischer Server-POST
                this.saveToLocalStorage();
                
                // Logge Pipeline-Konfiguration nach Update
                if (window.pipelineConfigLogger) {
                    const pipelineData = this.getPipelineData();
                    window.pipelineConfigLogger.logPipelineConfig(pipelineData, 'fixed_block_updated');
                }
            }
            // Trigger Event für UI-Update falls nötig
            this.updateStatus();
            
            // Spezielle Behandlung für Import-Block
            if (blockId === 'import-block') {
                this.updateImportStatus();
            }
        }
    }
}

// Globale Instanz
window.pipelineBuilder = null;
