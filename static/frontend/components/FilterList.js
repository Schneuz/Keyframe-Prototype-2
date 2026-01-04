/**
 * FilterList - Komponente für die Verwaltung von Filtern in Triage-Blöcken
 * 
 * Diese Komponente ermöglicht es, Filter per Drag-and-Drop zu sortieren,
 * Parameter zu konfigurieren und Filter zu aktivieren/deaktivieren.
 */

class FilterList {
    constructor(containerId) {
        this.container = document.getElementById(containerId);
        this.filters = [];
        this.availableFilters = {};
        // "ready"-Promise, wird erfüllt nachdem availableFilters geladen sind
        this._resolveReady = null;
        this._readyPromise = new Promise((resolve) => { this._resolveReady = resolve; });
        this.dragState = {
            isDragging: false,
            draggedFilter: null,
            dropTarget: null
        };
        
        this.init();
    }
    
    init() {
        this.createHTML();
        this.setupEventListeners();
        this.loadAvailableFilters();
    }
    
    createHTML() {
        this.container.innerHTML = `
            <div class="filter-list">
                <div class="filter-list-header">
                    <h4>🔍 Filter-Konfiguration</h4>
                    <div class="filter-actions">
                        <select id="filter-select" class="form-control">
                            <option value="">Filter hinzufügen...</option>
                        </select>
                        <button class="btn btn-primary btn-small" id="add-filter-btn">
                            ➕ Hinzufügen
                        </button>
                    </div>
                </div>
                
                <div class="filter-list-content">
                    <div class="filter-items" id="filter-items">
                        <div class="empty-state">
                            Keine Filter konfiguriert. Fügen Sie Filter hinzu, um die Triage zu konfigurieren.
                        </div>
                    </div>
                </div>
                
                <div class="filter-list-footer">
                    <div class="filter-stats">
                        <span>Filter: <span id="filter-count">0</span></span>
                        <span>Aktiv: <span id="active-filter-count">0</span></span>
                    </div>
                </div>
            </div>
        `;
    }
    
    setupEventListeners() {
        // Filter-Select Event
        const filterSelect = this.container.querySelector('#filter-select');
        filterSelect.addEventListener('change', (e) => {
            if (e.target.value) {
                this.addFilter(e.target.value);
                e.target.value = '';
            }
        });
        
        // Add Filter Button Event
        const addFilterBtn = this.container.querySelector('#add-filter-btn');
        if (addFilterBtn) {
            addFilterBtn.addEventListener('click', (e) => {
                e.preventDefault();
                this.addSelectedFilter();
            });
        }
        
        // Drag-and-Drop Events für Filter-Items
        this.container.addEventListener('dragstart', (e) => this.handleDragStart(e));
        this.container.addEventListener('dragover', (e) => this.handleDragOver(e));
        this.container.addEventListener('dragleave', (e) => this.handleDragLeave(e));
        this.container.addEventListener('drop', (e) => this.handleDrop(e));
        this.container.addEventListener('dragend', (e) => this.handleDragEnd(e));
        
        // Click Events für Filter-Konfiguration
        this.container.addEventListener('click', (e) => this.handleClick(e));
    }
    
    async loadAvailableFilters() {
        try {
            const response = await fetch('/api/filters/available');
            if (response.ok) {
                const data = await response.json();
                this.availableFilters = data;
                this.updateFilterSelect();
                // Signalisiere Bereitschaft
                if (this._resolveReady) this._resolveReady();
            } else {
                console.error('Fehler beim Laden der Filter:', response.status);
                // Fallback: minimaler Filtersatz, damit UI weiter nutzbar ist
                this.availableFilters = {
                    BlurVariance: {
                        description: 'Schärfe-/Unschärfe-Varianz',
                        category: 'quality',
                        parameters: {
                            threshold: { type: 'float', default: 0.1, min_value: 0, max_value: 5, description: 'Schwellwert' }
                        }
                    },
                    VarLuma: {
                        description: 'Helligkeitsvarianz',
                        category: 'luminance',
                        parameters: {
                            threshold_min: { type: 'float', default: 0.2, min_value: 0, max_value: 1, description: 'Minimum' },
                            threshold_max: { type: 'float', default: 0.8, min_value: 0, max_value: 1, description: 'Maximum' }
                        }
                    }
                };
                this.updateFilterSelect();
                if (this._resolveReady) this._resolveReady();
            }
        } catch (error) {
            console.error('Fehler beim Laden der verfügbaren Filter:', error);
            // Gleicher Fallback wie oben
            this.availableFilters = this.availableFilters && Object.keys(this.availableFilters).length > 0 ? this.availableFilters : {
                BlurVariance: {
                    description: 'Schärfe-/Unschärfe-Varianz',
                    category: 'quality',
                    parameters: { threshold: { type: 'float', default: 0.1 } }
                },
                VarLuma: {
                    description: 'Helligkeitsvarianz',
                    category: 'luminance',
                    parameters: {
                        threshold_min: { type: 'float', default: 0.2 },
                        threshold_max: { type: 'float', default: 0.8 }
                    }
                }
            };
            this.updateFilterSelect();
            if (this._resolveReady) this._resolveReady();
        }
    }
    
    updateFilterSelect() {
        const select = this.container.querySelector('#filter-select');
        if (!select) {
            console.error('Filter-Select nicht gefunden in updateFilterSelect');
            return;
        }
        
        select.innerHTML = '<option value="">Filter hinzufügen...</option>';
        
        // Gruppiere Filter nach Kategorien
        const categories = {};
        Object.entries(this.availableFilters).forEach(([name, filterInfo]) => {
            const category = filterInfo.category || 'general';
            if (!categories[category]) {
                categories[category] = [];
            }
            categories[category].push({ name, info: filterInfo });
        });
        
        // Erstelle Optionen gruppiert nach Kategorien
        Object.entries(categories).forEach(([category, filters]) => {
            const optgroup = document.createElement('optgroup');
            optgroup.label = this.getCategoryDisplayName(category);
            
            filters.forEach(({ name, info }) => {
                const option = document.createElement('option');
                option.value = name;
                option.textContent = `${name} - ${info.description}`;
                optgroup.appendChild(option);
            });
            
            select.appendChild(optgroup);
        });
    }
    
    getCategoryDisplayName(category) {
        const names = {
            'luminance': 'Helligkeit',
            'color': 'Farbe',
            'quality': 'Qualität',
            'motion': 'Bewegung',
            'pattern': 'Muster',
            'general': 'Allgemein'
        };
        return names[category] || category;
    }
    
    addSelectedFilter() {
        const select = this.container.querySelector('#filter-select');
        if (!select) {
            console.error('Filter-Select nicht gefunden');
            return;
        }
        
        const selectedValue = select.value;
        
        if (!selectedValue) {
            this.showNotification('Bitte wählen Sie einen Filter aus', 'warning');
            return;
        }
        
        this.addFilter(selectedValue);
        select.value = ''; // Reset selection
    }
    
    addFilter(filterName) {
        if (!this.availableFilters || !this.availableFilters[filterName]) {
            console.error('Filter nicht gefunden:', filterName);
            return;
        }
        
        const filterInfo = this.availableFilters[filterName];
        
        // Prüfe ob Filter bereits vorhanden
        if (this.filters.some(f => f.name === filterName)) {
            this.showNotification('Filter bereits vorhanden', 'warning');
            return;
        }
        
        // Erstelle Filter-Instanz mit Standard-Parametern
        const parameters = {};
        if (filterInfo.parameters) {
            Object.entries(filterInfo.parameters).forEach(([paramName, paramInfo]) => {
                parameters[paramName] = paramInfo.default;
            });
        }
        
        const filter = {
            id: this.generateFilterId(),
            name: filterName,
            enabled: true,
            parameters: parameters || {},
            order: this.filters.length
        };
        
        this.filters.push(filter);
        this.renderFilters();
        this.updateStats();
        this.onFiltersChanged();
    }
    
    removeFilter(filterId) {
        this.filters = this.filters.filter(f => f.id !== filterId);
        
        // Aktualisiere Reihenfolge
        this.filters.forEach((filter, index) => {
            filter.order = index;
        });
        
        this.renderFilters();
        this.updateStats();
        this.onFiltersChanged();
    }
    
    toggleFilter(filterId, enabled) {
        const filter = this.filters.find(f => f.id === filterId);
        if (filter) {
            filter.enabled = enabled;
            this.renderFilters();
            this.updateStats();
            this.onFiltersChanged();
        }
    }
    
    updateFilterParameters(filterId, parameters) {
        const filter = this.filters.find(f => f.id === filterId);
        if (filter) {
            filter.parameters = { ...filter.parameters, ...parameters };
            this.onFiltersChanged();
        }
    }
    
    reorderFilters(newOrder) {
        // newOrder ist eine Liste von Filter-IDs in der neuen Reihenfolge
        const reorderedFilters = [];
        
        newOrder.forEach((filterId, index) => {
            const filter = this.filters.find(f => f.id === filterId);
            if (filter) {
                filter.order = index;
                reorderedFilters.push(filter);
            }
        });
        
        this.filters = reorderedFilters;
        this.renderFilters();
        this.onFiltersChanged();
    }
    
    handleDragStart(e) {
        const filterItem = e.target.closest('.filter-item');
        if (!filterItem) return;
        
        const filterId = filterItem.dataset.filterId;
        e.dataTransfer.setData('text/plain', filterId);
        e.dataTransfer.effectAllowed = 'move';
        
        filterItem.classList.add('dragging');
        this.dragState.isDragging = true;
        this.dragState.draggedFilter = filterId;
    }
    
    handleDragOver(e) {
        const filterItem = e.target.closest('.filter-item');
        if (!filterItem) return;
        
        e.preventDefault();
        e.dataTransfer.dropEffect = 'move';
        
        // Zeige Drop-Indikator
        this.showDropIndicator(filterItem, e);
    }
    
    handleDragLeave(e) {
        const filterItem = e.target.closest('.filter-item');
        if (!filterItem) return;
        
        // Nur entfernen wenn wirklich verlassen
        if (!filterItem.contains(e.relatedTarget)) {
            filterItem.classList.remove('drag-over');
        }
    }
    
    handleDrop(e) {
        e.preventDefault();
        
        const filterId = e.dataTransfer.getData('text/plain');
        const targetItem = e.target.closest('.filter-item');
        
        if (targetItem && filterId !== targetItem.dataset.filterId) {
            this.moveFilter(filterId, targetItem.dataset.filterId);
        }
        
        this.hideDropIndicator();
    }
    
    handleDragEnd(e) {
        const filterItem = e.target.closest('.filter-item');
        if (filterItem) {
            filterItem.classList.remove('dragging');
        }
        
        this.dragState.isDragging = false;
        this.dragState.draggedFilter = null;
        this.hideDropIndicator();
    }
    
    handleClick(e) {
        const filterItem = e.target.closest('.filter-item');
        if (!filterItem) return;
        
        const filterId = filterItem.dataset.filterId;
        
        // Toggle-Button
        if (e.target.classList.contains('toggle-switch') || e.target.closest('.toggle-switch')) {
            const checkbox = filterItem.querySelector('.toggle-switch input');
            if (checkbox) {
                this.toggleFilter(filterId, checkbox.checked);
            }
            return;
        }
        
        // Remove-Button
        if (e.target.classList.contains('btn-remove')) {
            if (confirm('Filter wirklich entfernen?')) {
                this.removeFilter(filterId);
            }
            return;
        }
        
        // Parameter-Button
        if (e.target.classList.contains('btn-params')) {
            this.openParameterModal(filterId);
            return;
        }
        
        // Filter-Item Click - öffne Parameter-Modal
        this.openParameterModal(filterId);
    }
    
    moveFilter(filterId, targetFilterId) {
        const filterIndex = this.filters.findIndex(f => f.id === filterId);
        const targetIndex = this.filters.findIndex(f => f.id === targetFilterId);
        
        if (filterIndex === -1 || targetIndex === -1) return;
        
        // Verschiebe Filter
        const [movedFilter] = this.filters.splice(filterIndex, 1);
        this.filters.splice(targetIndex, 0, movedFilter);
        
        // Aktualisiere Reihenfolge
        this.filters.forEach((filter, index) => {
            filter.order = index;
        });
        
        this.renderFilters();
        this.onFiltersChanged();
    }
    
    showDropIndicator(targetItem, e) {
        this.hideDropIndicator();
        
        const rect = targetItem.getBoundingClientRect();
        const containerRect = this.container.querySelector('#filter-items').getBoundingClientRect();
        const relativeY = e.clientY - containerRect.top;
        const itemY = rect.top - containerRect.top;
        
        const indicator = document.createElement('div');
        indicator.className = 'drop-indicator';
        
        if (relativeY < itemY + rect.height / 2) {
            // Drop vor diesem Item
            targetItem.parentNode.insertBefore(indicator, targetItem);
        } else {
            // Drop nach diesem Item
            targetItem.parentNode.insertBefore(indicator, targetItem.nextSibling);
        }
    }
    
    hideDropIndicator() {
        const indicator = this.container.querySelector('.drop-indicator');
        if (indicator) {
            indicator.remove();
        }
    }
    
    renderFilters() {
        const container = this.container.querySelector('#filter-items');
        
        if (this.filters.length === 0) {
            container.innerHTML = `
                <div class="empty-state">
                    Keine Filter konfiguriert. Fügen Sie Filter hinzu, um die Triage zu konfigurieren.
                </div>
            `;
            return;
        }
        
        // Sortiere nach Reihenfolge
        const sortedFilters = [...this.filters].sort((a, b) => a.order - b.order);
        
        container.innerHTML = sortedFilters.map(filter => this.createFilterHTML(filter)).join('');
    }
    
    createFilterHTML(filter) {
        const filterInfo = this.availableFilters ? this.availableFilters[filter.name] : undefined;
        const category = filterInfo ? filterInfo.category : 'general';
        const description = filterInfo ? filterInfo.description : '';
        
        return `
            <div class="filter-item ${filter.enabled ? 'enabled' : 'disabled'}" 
                 data-filter-id="${filter.id}" 
                 draggable="true">
                <div class="filter-header">
                    <div class="filter-info">
                        <div class="filter-name">${filter.name}</div>
                        <div class="filter-description">${description}</div>
                        <div class="filter-category">${this.getCategoryDisplayName(category)}</div>
                    </div>
                    <div class="filter-actions">
                        <label class="toggle-switch">
                            <input type="checkbox" ${filter.enabled ? 'checked' : ''}>
                            <span class="slider"></span>
                        </label>
                        <button class="btn-params" title="Parameter konfigurieren">
                            ⚙️
                        </button>
                        <button class="btn-remove" title="Filter entfernen">
                            ×
                        </button>
                    </div>
                </div>
                <div class="filter-parameters">
                    ${this.createParameterPreview(filter)}
                </div>
            </div>
        `;
    }
    
    createParameterPreview(filter) {
        const filterInfo = this.availableFilters ? this.availableFilters[filter.name] : undefined;
        if (!filterInfo) return '<div class="parameter-preview">Keine Parameter</div>';
        
        const safeParams = filter && filter.parameters ? filter.parameters : {};
        const parameters = Object.entries(safeParams)
            .filter(([name, value]) => {
                const paramInfo = filterInfo.parameters[name];
                return paramInfo && value !== paramInfo.default;
            })
            .slice(0, 3); // Zeige nur die ersten 3 geänderten Parameter
        
        if (parameters.length === 0) {
            return '<div class="parameter-preview">Standard-Parameter</div>';
        }
        
        return `
            <div class="parameter-preview">
                ${parameters.map(([name, value]) => `
                    <span class="parameter-tag">
                        ${name}: ${this.formatParameterValue(value)}
                    </span>
                `).join('')}
                ${parameters.length < Object.keys(filter.parameters).length ? 
                    `<span class="parameter-more">+${Object.keys(filter.parameters).length - parameters.length} weitere</span>` : ''}
            </div>
        `;
    }
    
    formatParameterValue(value) {
        if (typeof value === 'number') {
            return value.toFixed(2);
        }
        if (typeof value === 'boolean') {
            return value ? 'Ja' : 'Nein';
        }
        if (Array.isArray(value)) {
            return `[${value.join(', ')}]`;
        }
        return String(value);
    }
    
    openParameterModal(filterId) {
        const filter = this.filters.find(f => f.id === filterId);
        if (!filter) return;
        
        const filterInfo = this.availableFilters[filter.name];
        if (!filterInfo) return;
        
        // Erstelle Modal für Parameter-Konfiguration
        const modal = document.createElement('div');
        modal.className = 'modal-overlay';
        modal.innerHTML = `
            <div class="modal-content">
                <div class="modal-header">
                    <h3>Parameter für ${filter.name}</h3>
                    <button class="modal-close" onclick="this.closest('.modal-overlay').remove()">×</button>
                </div>
                <div class="modal-body">
                    <div class="parameter-form">
                        ${this.createParameterForm(filter, filterInfo)}
                    </div>
                </div>
                <div class="modal-footer">
                    <button class="btn btn-secondary" onclick="this.closest('.modal-overlay').remove()">Abbrechen</button>
                    <button class="btn btn-primary" onclick="filterList.saveParameters('${filterId}', this.closest('.modal-overlay'))">Speichern</button>
                </div>
            </div>
        `;
        
        document.body.appendChild(modal);
        
        // Fokus auf erstes Input-Element
        const firstInput = modal.querySelector('input, select');
        if (firstInput) {
            firstInput.focus();
        }
    }
    
    createParameterForm(filter, filterInfo) {
        if (!filterInfo || !filterInfo.parameters) {
            return '<div class="empty-state">Keine konfigurierbaren Parameter</div>';
        }
        return Object.entries(filterInfo.parameters).map(([paramName, paramInfo]) => {
            const value = filter.parameters[paramName];
            
            let inputHTML = '';
            
            if (paramInfo.type === 'float' || paramInfo.type === 'int') {
                const step = paramInfo.type === 'float' ? '0.01' : '1';
                inputHTML = `
                    <input type="number" 
                           class="form-control" 
                           value="${value}" 
                           step="${step}"
                           min="${paramInfo.min_value || ''}"
                           max="${paramInfo.max_value || ''}"
                           data-param="${paramName}">
                `;
            } else if (paramInfo.type === 'bool') {
                inputHTML = `
                    <label class="toggle-switch">
                        <input type="checkbox" ${value ? 'checked' : ''} data-param="${paramName}">
                        <span class="slider"></span>
                    </label>
                `;
            } else if (paramInfo.type === 'list') {
                if (paramInfo.options) {
                    inputHTML = `
                        <select class="form-control" data-param="${paramName}">
                            ${paramInfo.options.map(option => `
                                <option value="${option}" ${value === option ? 'selected' : ''}>${option}</option>
                            `).join('')}
                        </select>
                    `;
                } else {
                    inputHTML = `
                        <input type="text" 
                               class="form-control" 
                               value="${JSON.stringify(value)}" 
                               data-param="${paramName}"
                               placeholder="JSON-Array, z.B. [64, 36]">
                    `;
                }
            } else {
                inputHTML = `
                    <input type="text" 
                           class="form-control" 
                           value="${value}" 
                           data-param="${paramName}">
                `;
            }
            
            return `
                <div class="form-group">
                    <label>${paramName}</label>
                    ${inputHTML}
                    <small class="form-text">${paramInfo.description}</small>
                </div>
            `;
        }).join('');
    }
    
    saveParameters(filterId, modal) {
        const filter = this.filters.find(f => f.id === filterId);
        if (!filter) return;
        
        const form = modal.querySelector('.parameter-form');
        const inputs = form.querySelectorAll('[data-param]');
        
        const newParameters = {};
        inputs.forEach(input => {
            const paramName = input.dataset.param;
            let value = input.value;
            
            // Typ-Konvertierung
            if (input.type === 'number') {
                value = input.step === '0.01' ? parseFloat(value) : parseInt(value);
            } else if (input.type === 'checkbox') {
                value = input.checked;
            } else if (input.type === 'text' && input.placeholder.includes('JSON')) {
                try {
                    value = JSON.parse(value);
                } catch (e) {
                    console.error('Ungültiges JSON:', value);
                    return;
                }
            }
            
            newParameters[paramName] = value;
        });
        
        this.updateFilterParameters(filterId, newParameters);
        modal.remove();
        this.renderFilters();
    }
    
    updateStats() {
        const totalFilters = this.filters.length;
        const activeFilters = this.filters.filter(f => f.enabled).length;
        
        this.container.querySelector('#filter-count').textContent = totalFilters;
        this.container.querySelector('#active-filter-count').textContent = activeFilters;
    }
    
    generateFilterId() {
        return 'filter_' + Date.now() + '_' + Math.random().toString(36).substr(2, 9);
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
    
    // Callback für Änderungen
    onFiltersChanged() {
        // Wird von der übergeordneten Komponente überschrieben
        if (this.onChange) {
            this.onChange(this.filters);
        }
    }
    
    // Public API
    ready() {
        return this._readyPromise;
    }
    getFilters() {
        return this.filters;
    }
    
    setFilters(filters) {
        // Stelle sicher, dass jeder Filter ein Parameters-Objekt hat
        this.filters = (filters || []).map(f => ({
            ...f,
            parameters: f.parameters || (this.availableFilters && this.availableFilters[f.name] && this.availableFilters[f.name].parameters
                ? Object.fromEntries(Object.entries(this.availableFilters[f.name].parameters).map(([n, p]) => [n, p.default]))
                : {})
        }));
        this.renderFilters();
        this.updateStats();
    }
    
    clearFilters() {
        this.filters = [];
        this.renderFilters();
        this.updateStats();
        this.onFiltersChanged();
    }
}

// Globale Instanz
window.filterList = null;
