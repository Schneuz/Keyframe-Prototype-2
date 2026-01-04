import logging
import json
from datetime import datetime
from typing import Any, Dict, Optional

class PipelineLogger:
    def __init__(self, name: str = 'pipeline'):
        self.logger = logging.getLogger(name)
        self.logger.setLevel(logging.DEBUG)
        
        # Console-Handler falls noch nicht vorhanden
        if not self.logger.handlers:
            handler = logging.StreamHandler()
            formatter = logging.Formatter(
                '[%(asctime)s] [%(levelname)s] [%(name)s] %(message)s'
            )
            handler.setFormatter(formatter)
            self.logger.addHandler(handler)
    
    def log(self, level: str, category: str, message: str, data: Optional[Dict[str, Any]] = None):
        timestamp = datetime.now().isoformat()
        
        log_data = {
            'timestamp': timestamp,
            'level': level,
            'category': category,
            'message': message,
            'data': data
        }
        
        if level == 'ERROR':
            self.logger.error(f"[{category}] {message}", extra={'data': data})
        elif level == 'WARN':
            self.logger.warning(f"[{category}] {message}", extra={'data': data})
        elif level == 'INFO':
            self.logger.info(f"[{category}] {message}", extra={'data': data})
        else:
            self.logger.debug(f"[{category}] {message}", extra={'data': data})
    
    def error(self, category: str, message: str, data: Optional[Dict[str, Any]] = None):
        self.log('ERROR', category, message, data)
    
    def warn(self, category: str, message: str, data: Optional[Dict[str, Any]] = None):
        self.log('WARN', category, message, data)
    
    def info(self, category: str, message: str, data: Optional[Dict[str, Any]] = None):
        self.log('INFO', category, message, data)
    
    def debug(self, category: str, message: str, data: Optional[Dict[str, Any]] = None):
        self.log('DEBUG', category, message, data)

# Globale Logger-Instanz
logger = PipelineLogger()