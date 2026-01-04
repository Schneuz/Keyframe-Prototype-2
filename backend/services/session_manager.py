"""
Session-Manager für automatisches Cleanup alter Sessions.

Dieses Modul verwaltet die Export-Sessions und löscht automatisch
alte Sessions beim Start der Pipeline, um Speicherplatz zu sparen.
"""

import os
import shutil
import time
from pathlib import Path
from typing import List, Dict, Any
from datetime import datetime, timedelta
import logging

logger = logging.getLogger(__name__)


class SessionManager:
    """Verwaltet Export-Sessions mit automatischem Cleanup."""
    
    def __init__(self, exports_dir: str = "exports"):
        self.exports_dir = Path(exports_dir)
        self.exports_dir.mkdir(exist_ok=True)
        self.sessions_dir = self.exports_dir / "sessions"
        self.sessions_dir.mkdir(exist_ok=True)
    
    def get_all_sessions(self) -> List[Dict[str, Any]]:
        """Gibt alle verfügbaren Sessions zurück."""
        sessions = []
        
        for session_dir in self.sessions_dir.iterdir():
            if session_dir.is_dir() and session_dir.name.startswith("session_"):
                session_info = self.get_session_info(session_dir)
                if session_info:
                    sessions.append(session_info)
        
        # Sortiere nach Erstellungsdatum (neueste zuerst)
        sessions.sort(key=lambda x: x['created_at'], reverse=True)
        return sessions
    
    def get_session_info(self, session_dir: Path) -> Dict[str, Any]:
        """Gibt Informationen über eine Session zurück."""
        try:
            # Extrahiere Session-ID aus dem Verzeichnisnamen
            session_id = session_dir.name.replace("session_", "")
            
            # Zähle Dateien
            jpg_files = list(session_dir.glob("*.jpg"))
            json_files = list(session_dir.glob("*.json"))
            
            # Berechne Größe
            total_size = sum(f.stat().st_size for f in session_dir.rglob("*") if f.is_file())
            
            # Erstellungsdatum
            created_at = datetime.fromtimestamp(session_dir.stat().st_ctime)
            
            return {
                "id": session_id,
                "path": str(session_dir),
                "created_at": created_at,
                "frame_count": len(jpg_files),
                "metadata_count": len(json_files),
                "total_size_bytes": total_size,
                "total_size_mb": total_size / (1024 * 1024),
                "is_complete": len(jpg_files) == len(json_files)  # Jedes JPG hat ein JSON
            }
        except Exception as e:
            logger.error(f"Fehler beim Lesen der Session-Info für {session_dir}: {e}")
            return None
    
    def cleanup_old_sessions(self, keep_latest: int = 1, max_age_days: int = 7) -> List[str]:
        """
        Löscht alte Sessions automatisch.
        
        Args:
            keep_latest: Anzahl der neuesten Sessions, die behalten werden
            max_age_days: Maximale Alter in Tagen für Sessions
            
        Returns:
            Liste der gelöschten Session-IDs
        """
        sessions = self.get_all_sessions()
        deleted_sessions = []
        
        if not sessions:
            logger.info("Keine Sessions zum Löschen gefunden")
            return deleted_sessions
        
        # Filtere Sessions nach Alter
        cutoff_date = datetime.now() - timedelta(days=max_age_days)
        old_sessions = [s for s in sessions if s['created_at'] < cutoff_date]
        
        # Behalte nur die neuesten Sessions
        sessions_to_delete = old_sessions[keep_latest:] if len(old_sessions) > keep_latest else []
        
        # Lösche Sessions
        for session in sessions_to_delete:
            try:
                session_path = Path(session['path'])
                if session_path.exists():
                    shutil.rmtree(session_path)
                    deleted_sessions.append(session['id'])
                    logger.info(f"Session {session['id']} gelöscht (Alter: {session['created_at']})")
            except Exception as e:
                logger.error(f"Fehler beim Löschen der Session {session['id']}: {e}")
        
        if deleted_sessions:
            logger.info(f"{len(deleted_sessions)} alte Sessions gelöscht")
        else:
            logger.info("Keine alten Sessions zum Löschen gefunden")
        
        return deleted_sessions
    
    def export_session(self, session_id: str, export_path: str) -> bool:
        """
        Exportiert eine Session in ein ZIP-Archiv.
        
        Args:
            session_id: ID der Session
            export_path: Pfad für das Export-Archiv
            
        Returns:
            True wenn erfolgreich
        """
        try:
            session_dir = self.sessions_dir / f"session_{session_id}"
            if not session_dir.exists():
                logger.error(f"Session {session_id} nicht gefunden")
                return False
            
            # Erstelle ZIP-Archiv
            shutil.make_archive(
                export_path.replace('.zip', ''),  # Entferne .zip Extension
                'zip',
                session_dir
            )
            
            logger.info(f"Session {session_id} nach {export_path} exportiert")
            return True
            
        except Exception as e:
            logger.error(f"Fehler beim Exportieren der Session {session_id}: {e}")
            return False
    
    def get_storage_stats(self) -> Dict[str, Any]:
        """Gibt Speicherstatistiken zurück."""
        sessions = self.get_all_sessions()
        
        total_sessions = len(sessions)
        total_frames = sum(s['frame_count'] for s in sessions)
        total_size_bytes = sum(s['total_size_bytes'] for s in sessions)
        total_size_mb = total_size_bytes / (1024 * 1024)
        
        return {
            "total_sessions": total_sessions,
            "total_frames": total_frames,
            "total_size_bytes": total_size_bytes,
            "total_size_mb": total_size_mb,
            "oldest_session": sessions[-1]['created_at'] if sessions else None,
            "newest_session": sessions[0]['created_at'] if sessions else None
        }
    
    def cleanup_all_sessions(self) -> int:
        """
        Löscht alle Sessions (VORSICHT!).
        
        Returns:
            Anzahl gelöschter Sessions
        """
        sessions = self.get_all_sessions()
        deleted_count = 0
        
        for session in sessions:
            try:
                session_path = Path(session['path'])
                if session_path.exists():
                    shutil.rmtree(session_path)
                    deleted_count += 1
                    logger.info(f"Session {session['id']} gelöscht")
            except Exception as e:
                logger.error(f"Fehler beim Löschen der Session {session['id']}: {e}")
        
        logger.warning(f"ALLE {deleted_count} Sessions gelöscht!")
        return deleted_count


# Globale Instanz
session_manager = SessionManager()


def cleanup_old_sessions_on_startup():
    """Wird beim Start der Anwendung aufgerufen."""
    logger.info("Starte Session-Cleanup...")
    deleted = session_manager.cleanup_old_sessions()
    if deleted:
        logger.info(f"Session-Cleanup abgeschlossen: {len(deleted)} Sessions gelöscht")
    else:
        logger.info("Session-Cleanup abgeschlossen: Keine Sessions zu löschen")


def get_session_stats() -> Dict[str, Any]:
    """Gibt aktuelle Session-Statistiken zurück."""
    return session_manager.get_storage_stats()
