#!/usr/bin/env python3
"""
Helm Chart Analyzer
Scans chart structure to detect prerequisites and requirements
"""

import os
import yaml
import re
from typing import Dict, List, Optional, Set
from pathlib import Path
from dataclasses import dataclass, field


@dataclass
class Secret:
    """Represents a required secret"""
    name: str
    secret_type: str  # "database", "jwt", "api_key", "tls", "generic"
    fields: List[str] = field(default_factory=list)
    description: str = ""
    
    def to_dict(self) -> Dict:
        return {
            "name": self.name,
            "type": self.secret_type,
            "fields": self.fields,
            "description": self.description
        }


@dataclass
class PVC:
    """Represents a required PersistentVolumeClaim"""
    name: str
    size: str
    storage_class: Optional[str] = None
    access_modes: List[str] = field(default_factory=lambda: ["ReadWriteOnce"])
    description: str = ""
    
    def to_dict(self) -> Dict:
        return {
            "name": self.name,
            "size": self.size,
            "storage_class": self.storage_class,
            "access_modes": self.access_modes,
            "description": self.description
        }


@dataclass
class Dependency:
    """Represents a chart dependency"""
    name: str
    version: str
    repository: Optional[str] = None
    enabled: bool = True
    
    def to_dict(self) -> Dict:
        return {
            "name": self.name,
            "version": self.version,
            "repository": self.repository,
            "enabled": self.enabled
        }


@dataclass
class PrerequisiteReport:
    """Complete report of chart prerequisites"""
    secrets: List[Secret] = field(default_factory=list)
    pvcs: List[PVC] = field(default_factory=list)
    dependencies: List[Dependency] = field(default_factory=list)
    rbac_required: bool = False
    ingress_required: bool = False
    
    def has_requirements(self) -> bool:
        """Check if any prerequisites exist"""
        return len(self.secrets) > 0 or len(self.pvcs) > 0 or len(self.dependencies) > 0
    
    def to_dict(self) -> Dict:
        return {
            "secrets": [s.to_dict() for s in self.secrets],
            "pvcs": [p.to_dict() for p in self.pvcs],
            "dependencies": [d.to_dict() for d in self.dependencies],
            "rbac_required": self.rbac_required,
            "ingress_required": self.ingress_required
        }


class HelmChartAnalyzer:
    """Analyzes Helm chart structure to detect prerequisites"""
    
    def __init__(self, chart_path: str):
        self.chart_path = Path(chart_path)
        self.chart_yaml = self._load_chart_yaml()
        self.values_yaml = self._load_values_yaml()
        self.templates_dir = self.chart_path / "templates"
        
    def _load_chart_yaml(self) -> Dict:
        """Load Chart.yaml metadata"""
        chart_file = self.chart_path / "Chart.yaml"
        if not chart_file.exists():
            return {}
        
        with open(chart_file) as f:
            return yaml.safe_load(f) or {}
    
    def _load_values_yaml(self) -> Dict:
        """Load default values.yaml"""
        values_file = self.chart_path / "values.yaml"
        if not values_file.exists():
            return {}
        
        with open(values_file) as f:
            return yaml.safe_load(f) or {}
    
    def detect_prerequisites(self) -> PrerequisiteReport:
        """
        Scan chart and return all detected prerequisites
        """
        report = PrerequisiteReport()
        
        # Detect secrets from values.yaml patterns
        report.secrets.extend(self._detect_secrets_from_values())
        
        # Detect PVCs from templates
        report.pvcs.extend(self._detect_pvcs_from_templates())
        
        # Detect dependencies from Chart.yaml
        report.dependencies.extend(self._detect_dependencies())
        
        # Detect RBAC requirements
        report.rbac_required = self._detect_rbac()
        
        # Detect ingress requirements
        report.ingress_required = self._detect_ingress()
        
        return report
    
    def _detect_secrets_from_values(self) -> List[Secret]:
        """Detect required secrets by scanning values.yaml for password/key patterns"""
        secrets = []
        
        # Database password patterns
        db_configs = self._find_nested_keys(self.values_yaml, ["postgresql", "mysql", "mongodb", "redis"])
        for db_type, config in db_configs.items():
            if isinstance(config, dict):
                # Check if database is enabled
                if config.get("enabled", False):
                    # Look for password fields
                    if "auth" in config or "password" in str(config):
                        secrets.append(Secret(
                            name=f"{db_type}-password",
                            secret_type="database",
                            fields=["password", "root-password"],
                            description=f"Password for {db_type} database"
                        ))
        
        # JWT/Fernet key patterns
        jwt_patterns = ["fernetKey", "secretKey", "jwtSecret", "encryptionKey"]
        for pattern in jwt_patterns:
            if self._find_in_values(self.values_yaml, pattern):
                secrets.append(Secret(
                    name=f"{pattern.lower()}-secret",
                    secret_type="jwt",
                    fields=["key"],
                    description=f"Encryption key for {pattern}"
                ))
        
        # TLS/certificate patterns
        if self._find_in_values(self.values_yaml, "tls"):
            tls_config = self._find_nested_keys(self.values_yaml, ["tls"])
            if tls_config:
                secrets.append(Secret(
                    name="tls-certificate",
                    secret_type="tls",
                    fields=["tls.crt", "tls.key"],
                    description="TLS certificate for secure connections"
                ))
        
        # API key patterns
        if self._find_in_values(self.values_yaml, "apiKey"):
            secrets.append(Secret(
                name="api-key-secret",
                secret_type="api_key",
                fields=["api-key"],
                description="API key for external services"
            ))
        
        return secrets
    
    def _detect_pvcs_from_templates(self) -> List[PVC]:
        """Scan templates for PVC definitions"""
        pvcs = []
        
        if not self.templates_dir.exists():
            return pvcs
        
        for template_file in self.templates_dir.rglob("*.yaml"):
            try:
                with open(template_file) as f:
                    content = f.read()
                    
                    # Parse YAML documents
                    for doc in yaml.safe_load_all(content):
                        if doc and doc.get("kind") == "PersistentVolumeClaim":
                            metadata = doc.get("metadata", {})
                            spec = doc.get("spec", {})
                            
                            pvc_name = metadata.get("name", "unknown-pvc")
                            size = spec.get("resources", {}).get("requests", {}).get("storage", "10Gi")
                            storage_class = spec.get("storageClassName")
                            access_modes = spec.get("accessModes", ["ReadWriteOnce"])
                            
                            pvcs.append(PVC(
                                name=pvc_name,
                                size=size,
                                storage_class=storage_class,
                                access_modes=access_modes,
                                description=f"Persistent storage for {pvc_name}"
                            ))
            except Exception:
                continue
        
        # Also check values.yaml for persistence configuration
        persistence_configs = self._find_nested_keys(self.values_yaml, ["persistence"])
        for key, config in persistence_configs.items():
            if isinstance(config, dict) and config.get("enabled", False):
                size = config.get("size", "10Gi")
                storage_class = config.get("storageClass")
                
                pvcs.append(PVC(
                    name=f"{key}-storage",
                    size=size,
                    storage_class=storage_class,
                    description=f"Persistent storage from values: {key}"
                ))
        
        return pvcs
    
    def _detect_dependencies(self) -> List[Dependency]:
        """Detect chart dependencies from Chart.yaml"""
        dependencies = []
        
        deps = self.chart_yaml.get("dependencies", [])
        for dep in deps:
            if isinstance(dep, dict):
                name = dep.get("name")
                version = dep.get("version", "latest")
                repository = dep.get("repository")
                condition = dep.get("condition", "")
                
                # Check if dependency is enabled in values
                enabled = True
                if condition:
                    # Parse condition like "postgresql.enabled"
                    enabled = self._evaluate_condition(condition)
                
                if name:
                    dependencies.append(Dependency(
                        name=name,
                        version=version,
                        repository=repository,
                        enabled=enabled
                    ))
        
        return dependencies
    
    def _detect_rbac(self) -> bool:
        """Check if chart requires RBAC resources"""
        if not self.templates_dir.exists():
            return False
        
        rbac_kinds = ["ServiceAccount", "Role", "RoleBinding", "ClusterRole", "ClusterRoleBinding"]
        
        for template_file in self.templates_dir.rglob("*.yaml"):
            try:
                with open(template_file) as f:
                    content = f.read()
                    for doc in yaml.safe_load_all(content):
                        if doc and doc.get("kind") in rbac_kinds:
                            return True
            except Exception:
                continue
        
        return False
    
    def _detect_ingress(self) -> bool:
        """Check if chart has ingress configuration"""
        ingress_config = self._find_nested_keys(self.values_yaml, ["ingress"])
        
        if ingress_config:
            for config in ingress_config.values():
                if isinstance(config, dict) and config.get("enabled", False):
                    return True
        
        return False
    
    def _find_nested_keys(self, data: Dict, keys: List[str]) -> Dict:
        """Find all nested occurrences of specified keys"""
        results = {}
        
        def search(obj, path=""):
            if isinstance(obj, dict):
                for k, v in obj.items():
                    current_path = f"{path}.{k}" if path else k
                    if k in keys:
                        results[k] = v
                    search(v, current_path)
            elif isinstance(obj, list):
                for item in obj:
                    search(item, path)
        
        search(data)
        return results
    
    def _find_in_values(self, data: Dict, key_pattern: str) -> bool:
        """Check if a key pattern exists anywhere in values"""
        def search(obj):
            if isinstance(obj, dict):
                for k, v in obj.items():
                    if key_pattern.lower() in k.lower():
                        return True
                    if search(v):
                        return True
            elif isinstance(obj, list):
                for item in obj:
                    if search(item):
                        return True
            return False
        
        return search(data)
    
    def _evaluate_condition(self, condition: str) -> bool:
        """Evaluate a Helm condition like 'postgresql.enabled'"""
        parts = condition.split(".")
        current = self.values_yaml
        
        for part in parts:
            if isinstance(current, dict):
                current = current.get(part)
            else:
                return False
        
        return bool(current) if current is not None else False
    
    def generate_prerequisite_commands(self, report: PrerequisiteReport) -> List[str]:
        """Generate kubectl commands to create prerequisites"""
        commands = []
        
        # Generate secret creation commands
        for secret in report.secrets:
            if secret.secret_type == "database":
                commands.append(
                    f"kubectl create secret generic {secret.name} "
                    f"--from-literal=password=$(openssl rand -base64 32)"
                )
            elif secret.secret_type == "jwt":
                commands.append(
                    f"kubectl create secret generic {secret.name} "
                    f"--from-literal=key=$(openssl rand -hex 32)"
                )
            elif secret.secret_type == "tls":
                commands.append(
                    f"# Generate TLS certificate first, then:\n"
                    f"kubectl create secret tls {secret.name} "
                    f"--cert=path/to/tls.crt --key=path/to/tls.key"
                )
            elif secret.secret_type == "api_key":
                commands.append(
                    f"kubectl create secret generic {secret.name} "
                    f"--from-literal=api-key=YOUR_API_KEY_HERE"
                )
        
        # PVC creation commands (if not using dynamic provisioning)
        for pvc in report.pvcs:
            storage_class_flag = f"--storage-class={pvc.storage_class}" if pvc.storage_class else ""
            commands.append(
                f"# PVC {pvc.name} will be created by Helm\n"
                f"# Ensure storage class '{pvc.storage_class or 'default'}' exists"
            )
        
        return commands
