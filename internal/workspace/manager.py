#!/usr/bin/env python3
"""
Workspace Manager for KS-AI
Manages local storage of Helm charts with version control
"""

import os
import shutil
import json
import yaml
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional, Tuple


class WorkspaceManager:
    """Manages ~/.ks-ai workspace structure"""
    
    def __init__(self, base_path: str = "~/.ks-ai"):
        self.base_path = Path(os.path.expanduser(base_path))
        self.charts_dir = self.base_path / "charts"
        self.deployments_dir = self.base_path / "deployments"
        self.runbooks_dir = self.base_path / "runbooks"
        self.logs_dir = self.base_path / "logs"
        self.config_dir = self.base_path / "config"
        
        # Initialize workspace
        self._init_workspace()
    
    def _init_workspace(self):
        """Create workspace directories if they don't exist"""
        for directory in [
            self.charts_dir,
            self.deployments_dir,
            self.runbooks_dir,
            self.logs_dir,
            self.config_dir
        ]:
            directory.mkdir(parents=True, exist_ok=True)
    
    def save_chart(self, release_name: str, chart_path: str) -> str:
        """
        Store Helm chart locally with version control structure
        
        Args:
            release_name: Name of the Helm release (e.g., "airflow-prod")
            chart_path: Path to unpacked chart directory
        
        Returns:
            Path to stored chart directory
        """
        # Create release directory structure
        release_dir = self.charts_dir / release_name
        original_dir = release_dir / "original"
        current_dir = release_dir / "current"
        diffs_dir = release_dir / "diffs"
        
        # Create directories
        original_dir.mkdir(parents=True, exist_ok=True)
        current_dir.mkdir(parents=True, exist_ok=True)
        diffs_dir.mkdir(parents=True, exist_ok=True)
        
        # Copy entire chart to original/
        if os.path.exists(chart_path):
            # Remove old original if exists
            if original_dir.exists() and any(original_dir.iterdir()):
                shutil.rmtree(original_dir)
                original_dir.mkdir()
            
            # Copy all chart files
            for item in os.listdir(chart_path):
                src = os.path.join(chart_path, item)
                dst = original_dir / item
                if os.path.isdir(src):
                    shutil.copytree(src, dst, dirs_exist_ok=True)
                else:
                    shutil.copy2(src, dst)
            
            # Initialize current/values.yaml from original
            original_values = original_dir / "values.yaml"
            current_values = current_dir / "values.yaml"
            if original_values.exists():
                shutil.copy2(original_values, current_values)
        
        # Save metadata
        metadata = {
            "release_name": release_name,
            "chart_path": str(original_dir),
            "created_at": datetime.now().isoformat(),
            "last_modified": datetime.now().isoformat()
        }
        
        with open(release_dir / "metadata.json", 'w') as f:
            json.dump(metadata, f, indent=2)
        
        return str(release_dir)
    
    def update_values(
        self,
        release_name: str,
        new_values: Dict,
        merge: bool = True
    ) -> Tuple[str, str]:
        """
        Update values.yaml and create diff
        
        Args:
            release_name: Name of the release
            new_values: Dictionary of new values to apply
            merge: If True, deep merge. If False, replace entirely
        
        Returns:
            Tuple of (updated_values_path, diff_path)
        """
        release_dir = self.charts_dir / release_name
        current_values_path = release_dir / "current" / "values.yaml"
        
        if not current_values_path.exists():
            raise FileNotFoundError(f"Values file not found: {current_values_path}")
        
        # Load current values
        with open(current_values_path) as f:
            old_values = yaml.safe_load(f) or {}
        
        # Merge or replace
        if merge:
            updated_values = self._deep_merge(old_values, new_values)
        else:
            updated_values = new_values
        
        # Create diff before saving
        diff_content = self._create_yaml_diff(old_values, updated_values)
        timestamp = datetime.now().strftime("%Y-%m-%d-%H-%M-%S")
        diff_path = release_dir / "diffs" / f"{timestamp}.diff"
        
        with open(diff_path, 'w') as f:
            f.write(diff_content)
        
        # Save updated values
        with open(current_values_path, 'w') as f:
            yaml.dump(updated_values, f, default_flow_style=False, sort_keys=False)
        
        # Update metadata
        self._update_metadata(release_name)
        
        return str(current_values_path), str(diff_path)
    
    def get_values(self, release_name: str) -> Dict:
        """Load current values for a release"""
        values_path = self.charts_dir / release_name / "current" / "values.yaml"
        
        if not values_path.exists():
            raise FileNotFoundError(f"Values file not found: {values_path}")
        
        with open(values_path) as f:
            return yaml.safe_load(f) or {}
    
    def get_chart_path(self, release_name: str) -> str:
        """Get path to stored chart"""
        chart_path = self.charts_dir / release_name / "original"
        
        if not chart_path.exists():
            raise FileNotFoundError(f"Chart not found: {chart_path}")
        
        return str(chart_path)
    
    def get_current_values_path(self, release_name: str) -> str:
        """Get path to current values.yaml"""
        values_path = self.charts_dir / release_name / "current" / "values.yaml"
        return str(values_path)
    
    def list_stored_charts(self) -> List[Dict]:
        """List all stored charts"""
        charts = []
        
        for release_dir in self.charts_dir.iterdir():
            if release_dir.is_dir():
                metadata_path = release_dir / "metadata.json"
                if metadata_path.exists():
                    with open(metadata_path) as f:
                        metadata = json.load(f)
                        charts.append(metadata)
        
        return charts
    
    def _deep_merge(self, base: Dict, update: Dict) -> Dict:
        """Deep merge two dictionaries"""
        result = base.copy()
        
        for key, value in update.items():
            if key in result and isinstance(result[key], dict) and isinstance(value, dict):
                result[key] = self._deep_merge(result[key], value)
            else:
                result[key] = value
        
        return result
    
    def _create_yaml_diff(self, old: Dict, new: Dict, path: str = "") -> str:
        """Create human-readable diff of YAML changes"""
        diff_lines = []
        
        def compare_dicts(old_d, new_d, current_path):
            all_keys = set(old_d.keys()) | set(new_d.keys())
            
            for key in sorted(all_keys):
                full_path = f"{current_path}.{key}" if current_path else key
                
                if key not in old_d:
                    # New key added
                    diff_lines.append(f"+ {full_path}: {new_d[key]}")
                elif key not in new_d:
                    # Key removed
                    diff_lines.append(f"- {full_path}: {old_d[key]}")
                elif old_d[key] != new_d[key]:
                    # Value changed
                    if isinstance(old_d[key], dict) and isinstance(new_d[key], dict):
                        compare_dicts(old_d[key], new_d[key], full_path)
                    else:
                        diff_lines.append(f"- {full_path}: {old_d[key]}")
                        diff_lines.append(f"+ {full_path}: {new_d[key]}")
        
        compare_dicts(old, new, path)
        
        if not diff_lines:
            return "No changes detected"
        
        header = f"# Diff generated at {datetime.now().isoformat()}\n"
        header += f"# Changes: {len(diff_lines)}\n\n"
        
        return header + '\n'.join(diff_lines)
    
    def _update_metadata(self, release_name: str):
        """Update metadata timestamp"""
        metadata_path = self.charts_dir / release_name / "metadata.json"
        
        if metadata_path.exists():
            with open(metadata_path) as f:
                metadata = json.load(f)
            
            metadata["last_modified"] = datetime.now().isoformat()
            
            with open(metadata_path, 'w') as f:
                json.dump(metadata, f, indent=2)
