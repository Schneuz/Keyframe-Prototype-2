#!/usr/bin/env python3
"""
Tests für die neuen Filter-Statistik-Features

Dieses Modul testet:
- Filter-Statistik-Berechnung
- Threshold-Erkennung
- Prozentsatz-Berechnung
- Edge-Cases und Fehlerbehandlung
"""

import sys
import unittest
from pathlib import Path

# Füge Projekt-Root zum Python-Pfad hinzu
project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))


class TestFilterStatistics(unittest.TestCase):
    """Testet die neuen Filter-Statistik-Features."""

    def setUp(self):
        """Setup für jeden Test."""
        # Mock-Frame-Daten für Tests
        self.mock_frames = [
            {
                "id": 1,
                "meta": {
                    "triage_filters": [
                        {
                            "filter": "MeanLuma",
                            "diag": {"mean": 0.5, "min_y": 0.1, "max_y": 0.9}
                        },
                        {
                            "filter": "VarLuma", 
                            "diag": {"var": 0.2, "min_var": 0.1}
                        }
                    ]
                }
            },
            {
                "id": 2,
                "meta": {
                    "triage_filters": [
                        {
                            "filter": "MeanLuma",
                            "diag": {"mean": 0.7, "min_y": 0.1, "max_y": 0.9}
                        },
                        {
                            "filter": "VarLuma",
                            "diag": {"var": 0.3, "min_var": 0.1}
                        }
                    ]
                }
            },
            {
                "id": 3,
                "meta": {
                    "triage_filters": [
                        {
                            "filter": "MeanLuma",
                            "diag": {"mean": 0.3, "min_y": 0.1, "max_y": 0.9}
                        },
                        {
                            "filter": "VarLuma",
                            "diag": {"var": 0.1, "min_var": 0.1}
                        }
                    ]
                }
            }
        ]

    def test_filter_statistics_calculation(self):
        """Testet die Berechnung von Filter-Statistiken."""
        from exporter import triage_filter_stats
        
        # Mock der _store Variable
        import exporter
        exporter._store = {"triage_keep": self.mock_frames}
        
        # Teste Statistiken für triage_keep
        result = triage_filter_stats("triage_keep")
        
        self.assertTrue(result["ok"])
        self.assertEqual(result["channel"], "triage_keep")
        self.assertIn("stats", result)
        
        stats = result["stats"]
        self.assertIn("MeanLuma", stats)
        self.assertIn("VarLuma", stats)
        
        # Prüfe MeanLuma Statistiken
        mean_luma = stats["MeanLuma"]
        self.assertEqual(mean_luma["values"]["n"], 3)
        self.assertEqual(mean_luma["values"]["mean"], 0.5)  # (0.5 + 0.7 + 0.3) / 3
        self.assertEqual(mean_luma["values"]["min"], 0.3)
        self.assertEqual(mean_luma["values"]["max"], 0.7)
        self.assertEqual(mean_luma["threshold"]["type"], "range")
        self.assertEqual(mean_luma["threshold"]["min"], 0.1)
        self.assertEqual(mean_luma["threshold"]["max"], 0.9)
        
        # Prüfe VarLuma Statistiken
        var_luma = stats["VarLuma"]
        self.assertEqual(var_luma["values"]["n"], 3)
        self.assertEqual(var_luma["values"]["mean"], 0.2)  # (0.2 + 0.3 + 0.1) / 3
        self.assertEqual(var_luma["values"]["min"], 0.1)
        self.assertEqual(var_luma["values"]["max"], 0.3)
        self.assertEqual(var_luma["threshold"]["type"], "min")
        self.assertEqual(var_luma["threshold"]["min"], 0.1)

    def test_filter_statistics_percentage_calculation(self):
        """Testet die Berechnung von Prozentsätzen."""
        from exporter import triage_filter_stats
        
        # Mock der _store Variable
        import exporter
        exporter._store = {"triage_keep": self.mock_frames}
        
        result = triage_filter_stats("triage_keep")
        stats = result["stats"]
        
        # Prüfe MeanLuma Prozentsätze (Range: 0.1-0.9)
        mean_luma = stats["MeanLuma"]
        # Alle Werte (0.5, 0.7, 0.3) sind innerhalb der Range
        self.assertEqual(mean_luma["percentage"]["above_threshold"], 0.0)
        self.assertEqual(mean_luma["percentage"]["below_threshold"], 0.0)
        
        # Prüfe VarLuma Prozentsätze (Min: 0.1)
        var_luma = stats["VarLuma"]
        # Alle Werte (0.2, 0.3, 0.1) sind >= 0.1
        self.assertEqual(var_luma["percentage"]["above_threshold"], 100.0)
        self.assertEqual(var_luma["percentage"]["below_threshold"], 0.0)

    def test_filter_statistics_edge_cases(self):
        """Testet Edge-Cases für Filter-Statistiken."""
        from exporter import triage_filter_stats
        
        import exporter
        
        # Teste leeren Channel
        exporter._store = {"triage_keep": []}
        result = triage_filter_stats("triage_keep")
        self.assertTrue(result["ok"])
        self.assertEqual(result["stats"], {})
        
        # Teste ungültigen Channel
        result = triage_filter_stats("invalid_channel")
        self.assertFalse(result["ok"])
        self.assertIn("error", result)
        
        # Teste Frames ohne Filter-Daten
        exporter._store = {"triage_keep": [{"id": 1, "meta": {}}]}
        result = triage_filter_stats("triage_keep")
        self.assertTrue(result["ok"])
        self.assertEqual(result["stats"], {})

    def test_filter_statistics_threshold_types(self):
        """Testet verschiedene Threshold-Typen."""
        from exporter import triage_filter_stats
        
        # Teste verschiedene Threshold-Typen
        test_frames = [
            {
                "id": 1,
                "meta": {
                    "triage_filters": [
                        {"filter": "RangeFilter", "diag": {"val": 0.5, "min_y": 0.1, "max_y": 0.9}},
                        {"filter": "MinFilter", "diag": {"val": 0.3, "min_var": 0.2}},
                        {"filter": "MaxFilter", "diag": {"val": 0.4, "max_peaks": 0.5}},
                        {"filter": "ThrFilter", "diag": {"val": 0.6, "thr": 0.4}}
                    ]
                }
            }
        ]
        
        import exporter
        exporter._store = {"triage_keep": test_frames}
        
        result = triage_filter_stats("triage_keep")
        stats = result["stats"]
        
        # Prüfe verschiedene Threshold-Typen
        self.assertEqual(stats["RangeFilter"]["threshold"]["type"], "range")
        self.assertEqual(stats["MinFilter"]["threshold"]["type"], "min")
        self.assertEqual(stats["MaxFilter"]["threshold"]["type"], "max")
        self.assertEqual(stats["ThrFilter"]["threshold"]["type"], "min")

    def test_filter_statistics_median_calculation(self):
        """Testet die Median-Berechnung."""
        from exporter import triage_filter_stats
        
        # Teste mit ungerader Anzahl von Werten
        test_frames = [
            {"id": 1, "meta": {"triage_filters": [{"filter": "TestFilter", "diag": {"val": 1.0}}]}},
            {"id": 2, "meta": {"triage_filters": [{"filter": "TestFilter", "diag": {"val": 2.0}}]}},
            {"id": 3, "meta": {"triage_filters": [{"filter": "TestFilter", "diag": {"val": 3.0}}]}},
            {"id": 4, "meta": {"triage_filters": [{"filter": "TestFilter", "diag": {"val": 4.0}}]}},
            {"id": 5, "meta": {"triage_filters": [{"filter": "TestFilter", "diag": {"val": 5.0}}]}}
        ]
        
        import exporter
        exporter._store = {"triage_keep": test_frames}
        
        result = triage_filter_stats("triage_keep")
        stats = result["stats"]
        
        # Median von [1, 2, 3, 4, 5] sollte 3.0 sein
        self.assertEqual(stats["TestFilter"]["values"]["median"], 3.0)
        
        # Teste mit gerader Anzahl von Werten
        test_frames_even = test_frames[:4]  # [1, 2, 3, 4]
        exporter._store = {"triage_keep": test_frames_even}
        
        result = triage_filter_stats("triage_keep")
        stats = result["stats"]
        
        # Median von [1, 2, 3, 4] sollte 2.5 sein
        self.assertEqual(stats["TestFilter"]["values"]["median"], 2.5)

    def test_filter_statistics_rounding(self):
        """Testet die Rundung der Werte."""
        from exporter import triage_filter_stats
        
        # Teste mit Werten, die gerundet werden müssen
        test_frames = [
            {"id": 1, "meta": {"triage_filters": [{"filter": "TestFilter", "diag": {"val": 0.123456789}}]}},
            {"id": 2, "meta": {"triage_filters": [{"filter": "TestFilter", "diag": {"val": 0.987654321}}]}}
        ]
        
        import exporter
        exporter._store = {"triage_keep": test_frames}
        
        result = triage_filter_stats("triage_keep")
        stats = result["stats"]
        
        # Werte sollten auf 3 Dezimalstellen gerundet sein
        self.assertEqual(stats["TestFilter"]["values"]["mean"], 0.556)  # (0.123456789 + 0.987654321) / 2
        self.assertEqual(stats["TestFilter"]["values"]["min"], 0.123)
        self.assertEqual(stats["TestFilter"]["values"]["max"], 0.988)


def run_filter_statistics_tests():
    """Führt alle Filter-Statistik-Tests aus."""
    print("🚀 Starte Filter-Statistik-Tests...")
    
    # Erstelle Test-Suite
    loader = unittest.TestLoader()
    suite = unittest.TestSuite()
    
    # Füge Test-Klasse hinzu
    tests = loader.loadTestsFromTestCase(TestFilterStatistics)
    suite.addTests(tests)
    
    # Führe Tests aus
    runner = unittest.TextTestRunner(verbosity=2)
    result = runner.run(suite)
    
    # Ergebnisse
    print("\n📊 Filter-Statistik Test-Ergebnisse:")
    print(f"   ✅ Erfolgreiche Tests: {result.testsRun - len(result.failures) - len(result.errors)}")
    print(f"   ❌ Fehlgeschlagene Tests: {len(result.failures)}")
    print(f"   💥 Fehler: {len(result.errors)}")
    print(f"   📈 Gesamt: {result.testsRun}")
    
    return result.wasSuccessful()


if __name__ == "__main__":
    success = run_filter_statistics_tests()
    sys.exit(0 if success else 1)
