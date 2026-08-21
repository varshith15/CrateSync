"""Configuration management for CrateSync."""

import os
import yaml
from pathlib import Path
from typing import Optional, Dict, Any


class Config:
    """Manages application configuration."""
    
    DEFAULT_CONFIG = {
        "download": {
            "directory": "./downloads",
            "preferred_quality": ["320", "wav"],
        },
        "soulseek": {
            "timeout": 60,
            "max_retries": 3,
            "search_delay": 10,
        },
        "naming": {
            "format": "{title} - {artist}",
            "sanitize": True,
        },
    }
    
    def __init__(self, config_path: Optional[str] = None):
        """
        Initialize configuration.
        
        Args:
            config_path: Path to config file. If None, looks for config.yaml in current dir.
        """
        self.config_path = config_path or self._find_config_file()
        self.config = self._load_config()
    
    def _find_config_file(self) -> str:
        """Find config file in current directory or parent directories."""
        current = Path.cwd()
        
        # Check current directory and parents
        for _ in range(5):  # Check up to 5 levels up
            config_file = current / "config.yaml"
            if config_file.exists():
                return str(config_file)
            
            # Try local override
            local_config = current / "config.yaml.local"
            if local_config.exists():
                return str(local_config)
            
            parent = current.parent
            if parent == current:  # Reached root
                break
            current = parent
        
        # Return default path (will be created if needed)
        return str(Path.cwd() / "config.yaml")
    
    def _load_config(self) -> Dict[str, Any]:
        """Load configuration from file or use defaults."""
        if os.path.exists(self.config_path):
            try:
                with open(self.config_path, 'r', encoding='utf-8') as f:
                    loaded_config = yaml.safe_load(f) or {}
                
                # Merge with defaults (defaults for missing keys)
                return self._merge_configs(self.DEFAULT_CONFIG, loaded_config)
            except Exception as e:
                print(f"Warning: Could not load config from {self.config_path}: {e}")
                print("Using default configuration.")
        
        return self.DEFAULT_CONFIG.copy()
    
    def _merge_configs(self, default: Dict, loaded: Dict) -> Dict:
        """Recursively merge loaded config with defaults."""
        result = default.copy()
        
        for key, value in loaded.items():
            if key in result and isinstance(result[key], dict) and isinstance(value, dict):
                result[key] = self._merge_configs(result[key], value)
            else:
                result[key] = value
        
        return result
    
    def save(self) -> None:
        """Save current configuration to file."""
        try:
            # Create directory if it doesn't exist
            config_dir = Path(self.config_path).parent
            config_dir.mkdir(parents=True, exist_ok=True)
            
            with open(self.config_path, 'w', encoding='utf-8') as f:
                yaml.dump(self.config, f, default_flow_style=False, sort_keys=False)
            
            print(f"Configuration saved to {self.config_path}")
        except Exception as e:
            print(f"Error saving configuration: {e}")
    
    def get(self, key_path: str, default: Any = None) -> Any:
        """
        Get configuration value using dot notation.
        
        Args:
            key_path: Dot-separated path (e.g., "download.directory")
            default: Default value if key not found
        
        Returns:
            Configuration value or default
        """
        keys = key_path.split('.')
        value = self.config
        
        for key in keys:
            if isinstance(value, dict) and key in value:
                value = value[key]
            else:
                return default
        
        return value
    
    def set(self, key_path: str, value: Any) -> None:
        """
        Set configuration value using dot notation.
        
        Args:
            key_path: Dot-separated path (e.g., "download.directory")
            value: Value to set
        """
        keys = key_path.split('.')
        config = self.config
        
        # Navigate to the parent dict
        for key in keys[:-1]:
            if key not in config:
                config[key] = {}
            config = config[key]
        
        # Set the value
        config[keys[-1]] = value
    
    @property
    def download_directory(self) -> Path:
        """Get download directory as Path object."""
        dir_path = self.get("download.directory", "./downloads")
        path = Path(dir_path).expanduser().resolve()
        
        # Create directory if it doesn't exist
        path.mkdir(parents=True, exist_ok=True)
        
        return path
    
    @property
    def preferred_quality(self) -> list:
        """Get preferred quality list."""
        return self.get("download.preferred_quality", ["320", "wav"])
    
    @property
    def soulseek_username(self) -> Optional[str]:
        """Get Soulseek username."""
        return self.get("soulseek.username")

    @property
    def soulseek_password(self) -> Optional[str]:
        """Get Soulseek password."""
        return self.get("soulseek.password")

    @property
    def slsk_batchdl_path(self) -> str:
        """Get path to slsk-batchdl binary."""
        return self.get("soulseek.slsk_batchdl_path", "slsk-batchdl")

    @property
    def soulseek_timeout(self) -> int:
        """Get Soulseek timeout in seconds."""
        return self.get("soulseek.timeout", 60)
    
    @property
    def search_timeout(self) -> int:
        """Get per-search timeout in seconds.

        Distinct from soulseek.timeout, which bounds a transfer. A miss costs a
        full search_timeout, so on obscure catalogues this dominates runtime.
        """
        return self.get("soulseek.search_timeout", 20)

    @property
    def concurrent_downloads(self) -> int:
        """Get number of tracks sldl works on at once."""
        return self.get("soulseek.concurrent_downloads", 8)

    @property
    def max_stale_time(self) -> int:
        """Get seconds before a stalled transfer is abandoned."""
        return self.get("soulseek.max_stale_time", 30)

    @property
    def max_retries(self) -> int:
        """Get maximum retry attempts."""
        return self.get("soulseek.max_retries", 3)
    
    @property
    def search_delay(self) -> int:
        """Get delay between searches in seconds."""
        return self.get("soulseek.search_delay", 10)
    
    @property
    def length_tolerance(self) -> int:
        """Get length tolerance in seconds for track matching."""
        return self.get("soulseek.length_tolerance", 15)
    
    @property
    def naming_format(self) -> str:
        """Get file naming format."""
        return self.get("naming.format", "{title} - {artist}")
    
    def __repr__(self) -> str:
        """String representation of config."""
        return f"Config(path={self.config_path})"


# Global config instance
_config_instance: Optional[Config] = None


def get_config(config_path: Optional[str] = None) -> Config:
    """
    Get or create global config instance.
    
    Args:
        config_path: Optional path to config file
    
    Returns:
        Config instance
    """
    global _config_instance
    
    if _config_instance is None or config_path is not None:
        _config_instance = Config(config_path)
    
    return _config_instance

