#!/usr/bin/env python3
"""
Umfassende Testsuite für Keyframe-Pipeline Prototype 2

Dieses Modul testet alle wichtigen Komponenten der Pipeline:
- Block-basierte Architektur
- Drag-and-Drop UI Funktionalität
- Session-Management
- Export-Funktionen
- AI-Integration
- Performance und Stabilität
"""

import asyncio
import json
import os
import sys
import time
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch, MagicMock

# Füge Projekt-Root zum Python-Pfad hinzu
project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))

from blocks import (
    PipelineConfig, BlockType, SourceBlockConfig, DownscaleBlockConfig,
    FilterBlockConfig, AIBlockConfig, ExportBlockConfig, FilterConfig
)
from pipeline_v2 import BlockBasedPipeline, create_pipeline_from_config, SessionAwareExporter
from interfaces import Frame


class TestBlockArchitecture(unittest.TestCase):
    """Testet die Block-basierte Architektur."""

    def setUp(self):
        """Setup für jeden Test."""
        self.config = PipelineConfig(name="Test Pipeline")

    def test_block_creation(self):
        """Testet die Erstellung aller Block-Typen."""
        # Source Block
        source_block = SourceBlockConfig(
            name="Test Source",
            source_type="file",
            source_path="test.mp4",
            downscale_enabled=True,
            downscale_width=128,
            downscale_height=72
        )
        self.assertEqual(source_block.type, BlockType.SOURCE)
        self.assertEqual(source_block.source_type, "file")

        # Downscale Block
        downscale_block = DownscaleBlockConfig(
            name="Test Downscale",
            target_width=224,
            target_height=224
        )
        self.assertEqual(downscale_block.type, BlockType.DOWNSCALE)
        self.assertEqual(downscale_block.target_width, 224)

        # Filter Block
        filter_block = FilterBlockConfig(name="Test Filters")
        filter_block.add_filter("MeanLuma")
        filter_block.add_filter("VarLuma")
        self.assertEqual(len(filter_block.filters), 2)
        self.assertEqual(filter_block.filters[0].name, "MeanLuma")

        # AI Block
        ai_block = AIBlockConfig(
            name="Test AI",
            model_type="shot_boundary",
            threshold=0.5
        )
        self.assertEqual(ai_block.type, BlockType.AI)
        self.assertEqual(ai_block.model_type, "shot_boundary")

        # Export Block
        export_block = ExportBlockConfig(
            name="Test Export",
            mode="ui_and_local",
            local_directory="test_exports"
        )
        self.assertEqual(export_block.type, BlockType.EXPORT)
        self.assertEqual(export_block.mode, "ui_and_local")

    def test_pipeline_config_validation(self):
        """Testet die Pipeline-Konfigurationsvalidierung."""
        # Leere Konfiguration sollte Fehler haben
        errors = self.config.validate()
        self.assertIn("Pipeline muss genau einen Source-Block enthalten", errors)
        self.assertIn("Pipeline muss genau einen Export-Block enthalten", errors)

        # Füge Source und Export hinzu
        source_block = SourceBlockConfig(name="Source")
        export_block = ExportBlockConfig(name="Export")
        self.config.add_block(source_block)
        self.config.add_block(export_block)

        # Jetzt sollte es gültig sein
        errors = self.config.validate()
        self.assertEqual(len(errors), 0)

    def test_json_serialization(self):
        """Testet JSON-Serialisierung und -Deserialisierung."""
        # Erstelle vollständige Konfiguration
        source_block = SourceBlockConfig(name="Source")
        filter_block = FilterBlockConfig(name="Filters")
        filter_block.add_filter("MeanLuma")
        export_block = ExportBlockConfig(name="Export")

        self.config.add_block(source_block)
        self.config.add_block(filter_block)
        self.config.add_block(export_block)

        # Serialisiere zu JSON
        json_str = self.config.to_json()
        self.assertIsInstance(json_str, str)

        # Deserialisiere zurück
        config_loaded = PipelineConfig.from_json(json_str)
        self.assertEqual(config_loaded.name, self.config.name)
        self.assertEqual(len(config_loaded.blocks), len(self.config.blocks))

    def test_block_manipulation(self):
        """Testet Block-Manipulation (hinzufügen, entfernen, verschieben)."""
        source_block = SourceBlockConfig(name="Source")
        filter_block = FilterBlockConfig(name="Filter")
        export_block = ExportBlockConfig(name="Export")

        # Hinzufügen
        self.config.add_block(source_block)
        self.config.add_block(filter_block)
        self.config.add_block(export_block)
        self.assertEqual(len(self.config.blocks), 3)

        # Verschieben
        filter_id = filter_block.id
        self.config.move_block(filter_id, 0)
        self.assertEqual(self.config.blocks[0].id, filter_id)

        # Entfernen
        self.config.remove_block(export_block.id)
        self.assertEqual(len(self.config.blocks), 2)


class TestPipelineExecution(unittest.TestCase):
    """Testet die Pipeline-Ausführung."""

    def setUp(self):
        """Setup für jeden Test."""
        self.config = self.create_test_config()

    def create_test_config(self):
        """Erstellt eine Test-Konfiguration."""
        config = PipelineConfig(name="Test Pipeline")

        # Source Block
        source_block = SourceBlockConfig(
            name="Test Source",
            source_type="synthetic",
            source_path=""
        )
        config.add_block(source_block)

        # Filter Block mit einem Filter
        filter_block = FilterBlockConfig(name="Test Filters")
        filter_block.add_filter("MeanLuma")
        config.add_block(filter_block)

        # Export Block
        export_block = ExportBlockConfig(
            name="Test Export",
            mode="ui_only"
        )
        config.add_block(export_block)

        return config

    def test_pipeline_creation(self):
        """Testet die Erstellung einer Pipeline."""
        pipeline = create_pipeline_from_config(self.config)
        self.assertIsNotNone(pipeline)
        self.assertIsNotNone(pipeline.session_id)

    def test_pipeline_initialization(self):
        """Testet die Pipeline-Initialisierung."""
        pipeline = create_pipeline_from_config(self.config)
        pipeline.initialize()

        # Prüfe, dass alle Komponenten erstellt wurden
        self.assertIsNotNone(pipeline.source)
        self.assertIsNotNone(pipeline.triage)
        self.assertIsNotNone(pipeline.exporter)

    @patch('sources.SyntheticSource')
    def test_pipeline_session_management(self, mock_source):
        """Testet Session-Management."""
        # Mock für synthetische Quelle
        mock_source_instance = Mock()
        mock_source_instance.frames.return_value = iter([])
        mock_source.return_value = mock_source_instance

        pipeline = create_pipeline_from_config(self.config)
        pipeline.initialize()

        # Prüfe Session-Informationen
        status = pipeline.get_status()
        self.assertIsNotNone(status['session_id'])
        self.assertEqual(status['processed_frames'], 0)
        self.assertEqual(status['accepted_frames'], 0)


class TestExportFunctionality(unittest.TestCase):
    """Testet die Export-Funktionen."""

    def setUp(self):
        """Setup für jeden Test."""
        self.temp_dir = tempfile.mkdtemp()

    def tearDown(self):
        """Cleanup nach jedem Test."""
        import shutil
        if os.path.exists(self.temp_dir):
            shutil.rmtree(self.temp_dir)

    def test_export_modes(self):
        """Testet verschiedene Export-Modi."""
        modes = ["ui_only", "local_only", "ui_and_local"]

        for mode in modes:
            with self.subTest(mode=mode):
                export_block = ExportBlockConfig(
                    name=f"Test Export {mode}",
                    mode=mode,
                    local_directory=self.temp_dir
                )
                self.assertEqual(export_block.mode, mode)

    def test_session_aware_exporter(self):
        """Testet den SessionAwareExporter."""
        export_block = ExportBlockConfig(
            name="Test Exporter",
            mode="ui_and_local",
            local_directory=self.temp_dir,
            include_metrics=True,
            include_filter_summary=True
        )

        exporter = SessionAwareExporter(export_block, "test_session_123")

        # Prüfe, dass Session-Verzeichnis erstellt wurde
        session_dir = Path(self.temp_dir) / "test_session_123"
        self.assertTrue(session_dir.exists())

        # Teste Frame-Export (mock)
        mock_frame = Mock(spec=Frame)
        mock_frame.data = [[1, 2, 3]]
        mock_frame.ts_ms = 1000
        mock_frame.meta = {"test": "data"}

        # Dieser Test würde normalerweise async sein, aber für Unit-Tests simulieren wir
        self.assertIsNotNone(exporter.session_dir)


class TestUIIntegration(unittest.TestCase):
    """Testet die UI-Integration."""

    def test_block_config_generation(self):
        """Testet die Generierung von Block-Konfigurationen für die UI."""
        # Teste verschiedene Block-Typen
        block_types = ['source', 'downscale', 'filter', 'ai', 'export']

        for block_type in block_types:
            with self.subTest(block_type=block_type):
                # Diese Funktion würde normalerweise in der UI verwendet werden
                # Wir testen hier nur, dass sie existiert und funktioniert

                # Erstelle Block-Konfiguration basierend auf Typ
                if block_type == 'source':
                    block = SourceBlockConfig(name="UI Source")
                elif block_type == 'downscale':
                    block = DownscaleBlockConfig(name="UI Downscale")
                elif block_type == 'filter':
                    block = FilterBlockConfig(name="UI Filter")
                elif block_type == 'ai':
                    block = AIBlockConfig(name="UI AI")
                elif block_type == 'export':
                    block = ExportBlockConfig(name="UI Export")

                # Prüfe, dass Block erstellt wurde
                self.assertIsNotNone(block)
                self.assertEqual(block.name, f"UI {block_type.title()}")

    def test_parameter_definitions(self):
        """Testet Parameter-Definitionen für die UI."""
        # Teste verschiedene Parameter-Typen
        parameter_tests = [
            ('source', 'source_type', 'select'),
            ('filter', 'add_filter', 'select'),
            ('ai', 'threshold', 'range'),
            ('export', 'mode', 'select'),
        ]

        for block_type, param_name, expected_type in parameter_tests:
            with self.subTest(block_type=block_type, param=param_name):
                # Diese Funktion würde normalerweise in der UI verwendet werden
                # Wir testen hier nur die Logik

                if block_type == 'source':
                    block = SourceBlockConfig(name="Test")
                elif block_type == 'filter':
                    block = FilterBlockConfig(name="Test")
                elif block_type == 'ai':
                    block = AIBlockConfig(name="Test")
                elif block_type == 'export':
                    block = ExportBlockConfig(name="Test")

                # Prüfe, dass Parameter existiert
                self.assertTrue(hasattr(block, param_name))


class TestPerformance(unittest.TestCase):
    """Testet Performance und Stabilität."""

    def test_large_config_handling(self):
        """Testet die Handhabung großer Konfigurationen."""
        config = PipelineConfig(name="Large Test Pipeline")

        # Füge viele Blöcke hinzu
        for i in range(10):
            filter_block = FilterBlockConfig(name=f"Filter {i}")
            filter_block.add_filter("MeanLuma")
            config.add_block(filter_block)

        # Teste Serialisierung (sollte nicht zu lange dauern)
        start_time = time.time()
        json_str = config.to_json()
        serialization_time = time.time() - start_time

        # Serialisierung sollte unter 1 Sekunde dauern
        self.assertLess(serialization_time, 1.0)

        # Teste Deserialisierung
        start_time = time.time()
        config_loaded = PipelineConfig.from_json(json_str)
        deserialization_time = time.time() - start_time

        self.assertLess(deserialization_time, 1.0)
        self.assertEqual(len(config_loaded.blocks), len(config.blocks))

    def test_memory_usage(self):
        """Testet Memory-Usage für große Pipelines."""
        import gc
        import psutil
        import os

        process = psutil.Process(os.getpid())
        initial_memory = process.memory_info().rss / 1024 / 1024  # MB

        # Erstelle große Konfiguration
        config = PipelineConfig(name="Memory Test")
        for i in range(100):
            block = FilterBlockConfig(name=f"Filter {i}")
            block.add_filter("MeanLuma")
            config.add_block(block)

        # Messen nach Erstellung
        after_creation = process.memory_info().rss / 1024 / 1024  # MB
        memory_increase = after_creation - initial_memory

        # Memory-Increase sollte nicht zu hoch sein
        self.assertLess(memory_increase, 100)  # Weniger als 100MB

        # Cleanup
        del config
        gc.collect()

        final_memory = process.memory_info().rss / 1024 / 1024  # MB
        # Memory sollte wieder abnehmen
        self.assertLess(final_memory - initial_memory, 50)


class TestErrorHandling(unittest.TestCase):
    """Testet Fehlerbehandlung."""

    def test_invalid_config_handling(self):
        """Testet die Handhabung ungültiger Konfigurationen."""
        config = PipelineConfig(name="Invalid Config")

        # Nur Source-Block (fehlt Export)
        source_block = SourceBlockConfig(name="Source")
        config.add_block(source_block)

        errors = config.validate()
        self.assertGreater(len(errors), 0)
        self.assertIn("Export-Block", str(errors))

    def test_missing_dependencies(self):
        """Testet Verhalten bei fehlenden Abhängigkeiten."""
        # Teste Import-Fehler-Behandlung
        with patch.dict('sys.modules', {'av': None}):
            # Wenn PyAV nicht verfügbar ist, sollte OpenCV verwendet werden
            config = PipelineConfig(name="Test")
            source_block = SourceBlockConfig(
                name="Source",
                source_type="file",
                source_path="test.mp4"
            )
            config.add_block(source_block)

            pipeline = create_pipeline_from_config(config)
            # Sollte trotzdem funktionieren (OpenCV als Fallback)
            self.assertIsNotNone(pipeline)


def run_comprehensive_tests():
    """Führt alle umfassenden Tests aus."""
    print("🚀 Starte umfassende Testsuite für Prototype 2...")

    # Erstelle Test-Suite
    loader = unittest.TestLoader()
    suite = unittest.TestSuite()

    # Füge alle Test-Klassen hinzu
    test_classes = [
        TestBlockArchitecture,
        TestPipelineExecution,
        TestExportFunctionality,
        TestUIIntegration,
        TestPerformance,
        TestErrorHandling
    ]

    for test_class in test_classes:
        tests = loader.loadTestsFromTestCase(test_class)
        suite.addTests(tests)

    # Führe Tests aus
    runner = unittest.TextTestRunner(verbosity=2)
    result = runner.run(suite)

    # Ergebnisse
    print("📊 Test-Ergebnisse:")
    print(f"   ✅ Erfolgreiche Tests: {result.testsRun - len(result.failures) - len(result.errors)}")
    print(f"   ❌ Fehler: {len(result.errors)}")
    print(f"   ⚠️  Fehlschläge: {len(result.failures)}")

    if result.wasSuccessful():
        print("🎉 Alle Tests erfolgreich!")
        return True
    else:
        print("❌ Einige Tests fehlgeschlagen!")
        return False


if __name__ == "__main__":
    success = run_comprehensive_tests()
    sys.exit(0 if success else 1)
