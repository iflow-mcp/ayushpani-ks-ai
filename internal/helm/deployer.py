#!/usr/bin/env python3
"""
Smart Helm Deployer
Orchestrates intelligent Helm deployments with prerequisites and monitoring
"""

import os
import subprocess
import tempfile
import json
from typing import Dict, List, Optional, Tuple
from dataclasses import dataclass
from pathlib import Path

from .analyzer import HelmChartAnalyzer, PrerequisiteReport
from .monitor import DeploymentMonitor, FailedPod
from internal.workspace.manager import WorkspaceManager


@dataclass
class DeploymentResult:
    """Result of a Helm deployment"""
    success: bool
    release_name: str
    namespace: str
    chart_path: str
    message: str
    failed_pods: List[FailedPod] = None
    prerequisites_created: List[str] = None
    
    def to_dict(self) -> Dict:
        return {
            "success": self.success,
            "release_name": self.release_name,
            "namespace": self.namespace,
            "chart_path": self.chart_path,
            "message": self.message,
            "failed_pods": [p.to_dict() for p in (self.failed_pods or [])],
            "prerequisites_created": self.prerequisites_created or []
        }


class SmartHelmDeployer:
    """Orchestrates intelligent Helm deployments"""
    
    def __init__(self):
        self.workspace = WorkspaceManager()
        self.monitor = DeploymentMonitor()
    
    async def deploy_chart(
        self,
        chart: str,
        release_name: str,
        namespace: str,
        repo_url: Optional[str] = None,
        user_values: Dict = None,
        auto_prerequisites: bool = True
    ) -> DeploymentResult:
        """
        Deploy a Helm chart with full intelligence
        
        Args:
            chart: Chart name (e.g., "bitnami/nginx" or "apache-airflow/airflow")
            release_name: Name for the release (e.g., "my-nginx")
            namespace: Kubernetes namespace
            repo_url: Optional repo URL if not already added
            user_values: Custom values to merge
            auto_prerequisites: Automatically create secrets/PVCs
        
        Returns:
            DeploymentResult with success status and details
        """
        user_values = user_values or {}
        
        try:
            # Step 1: Add repo if needed
            if repo_url:
                self._add_helm_repo(chart.split('/')[0], repo_url)
            
            # Step 2: Pull chart to temp directory
            print(f"📦 Pulling chart {chart}...")
            chart_path = self._pull_chart(chart)
            
            # Step 3: Store in workspace
            print(f"💾 Storing chart locally...")
            self.workspace.save_chart(release_name, chart_path)
            
            # Step 4: Analyze chart for prerequisites
            print(f"🔍 Analyzing chart requirements...")
            analyzer = HelmChartAnalyzer(chart_path)
            prereqs = analyzer.detect_prerequisites()
            
            prerequisites_created = []
            
            # Step 5: Create prerequisites if auto mode
            if auto_prerequisites and prereqs.has_requirements():
                print(f"🔧 Creating prerequisites...")
                prerequisites_created = await self._create_prerequisites(
                    prereqs, release_name, namespace
                )
            
            # Step 6: Merge user values
            if user_values:
                print(f"📝 Applying custom values...")
                self.workspace.update_values(release_name, user_values, merge=True)
            
            # Step 7: Install Helm chart
            print(f"🚀 Installing Helm release {release_name}...")
            values_path = self.workspace.get_current_values_path(release_name)
            self._helm_install(release_name, chart_path, namespace, values_path)
            
            # Step 8: Monitor deployment
            print(f"👀 Monitoring deployment...")
            success, failed_pods = self.monitor.wait_for_ready(
                release_name, namespace, timeout=300
            )
            
            if success:
                message = f"✅ Deployment successful! All pods running."
                return DeploymentResult(
                    success=True,
                    release_name=release_name,
                    namespace=namespace,
                    chart_path=self.workspace.get_chart_path(release_name),
                    message=message,
                    prerequisites_created=prerequisites_created
                )
            else:
                message = f"❌ Deployment failed. {len(failed_pods)} pod(s) failing."
                return DeploymentResult(
                    success=False,
                    release_name=release_name,
                    namespace=namespace,
                    chart_path=self.workspace.get_chart_path(release_name),
                    message=message,
                    failed_pods=failed_pods,
                    prerequisites_created=prerequisites_created
                )
        
        except Exception as e:
            return DeploymentResult(
                success=False,
                release_name=release_name,
                namespace=namespace,
                chart_path="",
                message=f"❌ Deployment error: {str(e)}"
            )
    
    def _add_helm_repo(self, repo_name: str, repo_url: str):
        """Add Helm repository"""
        try:
            # Check if repo already exists
            result = subprocess.run(
                ["helm", "repo", "list", "-o", "json"],
                capture_output=True,
                text=True
            )
            
            if result.returncode == 0:
                repos = json.loads(result.stdout) if result.stdout else []
                if any(r["name"] == repo_name for r in repos):
                    # Repo exists, just update
                    subprocess.run(["helm", "repo", "update"], check=True)
                    return
            
            # Add new repo
            subprocess.run(
                ["helm", "repo", "add", repo_name, repo_url],
                check=True,
                capture_output=True
            )
            subprocess.run(["helm", "repo", "update"], check=True)
        
        except subprocess.CalledProcessError as e:
            print(f"Warning: Could not add repo {repo_name}: {e}")
    
    def _pull_chart(self, chart: str) -> str:
        """Pull Helm chart to temporary directory"""
        temp_dir = tempfile.mkdtemp(prefix="ks-ai-chart-")
        
        try:
            subprocess.run(
                ["helm", "pull", chart, "--untar", "--untardir", temp_dir],
                check=True,
                capture_output=True
            )
            
            # Find the extracted chart directory
            chart_dirs = [d for d in os.listdir(temp_dir) if os.path.isdir(os.path.join(temp_dir, d))]
            if not chart_dirs:
                raise Exception("No chart directory found after pull")
            
            return os.path.join(temp_dir, chart_dirs[0])
        
        except subprocess.CalledProcessError as e:
            raise Exception(f"Failed to pull chart: {e.stderr.decode() if e.stderr else str(e)}")
    
    async def _create_prerequisites(
        self,
        prereqs: PrerequisiteReport,
        release_name: str,
        namespace: str
    ) -> List[str]:
        """Create required secrets and other prerequisites"""
        created = []
        
        # Create namespace if doesn't exist
        try:
            subprocess.run(
                ["kubectl", "create", "namespace", namespace],
                capture_output=True
            )
            created.append(f"namespace/{namespace}")
        except subprocess.CalledProcessError:
            pass  # Namespace likely exists
        
        # Create secrets
        for secret in prereqs.secrets:
            try:
                secret_name = f"{release_name}-{secret.name}"
                
                if secret.secret_type == "database":
                    # Generate secure password
                    cmd = [
                        "kubectl", "create", "secret", "generic", secret_name,
                        "--from-literal=password=$(openssl rand -base64 32)",
                        "-n", namespace
                    ]
                    subprocess.run(" ".join(cmd), shell=True, check=True, capture_output=True)
                    created.append(f"secret/{secret_name}")
                
                elif secret.secret_type == "jwt":
                    # Generate JWT key
                    cmd = [
                        "kubectl", "create", "secret", "generic", secret_name,
                        "--from-literal=key=$(openssl rand -hex 32)",
                        "-n", namespace
                    ]
                    subprocess.run(" ".join(cmd), shell=True, check=True, capture_output=True)
                    created.append(f"secret/{secret_name}")
            
            except subprocess.CalledProcessError:
                print(f"Warning: Could not create secret {secret_name}")
        
        return created
    
    def _helm_install(
        self,
        release_name: str,
        chart_path: str,
        namespace: str,
        values_file: str
    ):
        """Install Helm chart"""
        cmd = [
            "helm", "install", release_name, chart_path,
            "-n", namespace,
            "--create-namespace",
            "-f", values_file
        ]
        
        try:
            result = subprocess.run(
                cmd,
                check=True,
                capture_output=True,
                text=True
            )
            return result.stdout
        
        except subprocess.CalledProcessError as e:
            error_msg = e.stderr if e.stderr else str(e)
            raise Exception(f"Helm install failed: {error_msg}")
    
    def helm_upgrade(
        self,
        release_name: str,
        namespace: str,
        user_values: Dict = None
    ) -> DeploymentResult:
        """Upgrade existing Helm release"""
        try:
            # Update values if provided
            if user_values:
                self.workspace.update_values(release_name, user_values, merge=True)
            
            # Get stored chart and values
            chart_path = self.workspace.get_chart_path(release_name)
            values_path = self.workspace.get_current_values_path(release_name)
            
            # Run helm upgrade
            cmd = [
                "helm", "upgrade", release_name, chart_path,
                "-n", namespace,
                "-f", values_path
            ]
            
            result = subprocess.run(
                cmd,
                check=True,
                capture_output=True,
                text=True
            )
            
            # Monitor upgrade
            success, failed_pods = self.monitor.wait_for_ready(
                release_name, namespace, timeout=300
            )
            
            if success:
                return DeploymentResult(
                    success=True,
                    release_name=release_name,
                    namespace=namespace,
                    chart_path=chart_path,
                    message="✅ Upgrade successful!"
                )
            else:
                return DeploymentResult(
                    success=False,
                    release_name=release_name,
                    namespace=namespace,
                    chart_path=chart_path,
                    message=f"❌ Upgrade completed but {len(failed_pods)} pods failing",
                    failed_pods=failed_pods
                )
        
        except Exception as e:
            return DeploymentResult(
                success=False,
                release_name=release_name,
                namespace=namespace,
                chart_path="",
                message=f"❌ Upgrade error: {str(e)}"
            )
    
    def helm_list(self, namespace: str = None) -> List[Dict]:
        """List installed Helm releases"""
        cmd = ["helm", "list", "-o", "json"]
        if namespace:
            cmd.extend(["-n", namespace])
        else:
            cmd.append("--all-namespaces")
        
        try:
            result = subprocess.run(
                cmd,
                check=True,
                capture_output=True,
                text=True
            )
            return json.loads(result.stdout) if result.stdout else []
        
        except subprocess.CalledProcessError:
            return []
    
    def helm_rollback(
        self,
        release_name: str,
        namespace: str,
        revision: int = 0
    ) -> DeploymentResult:
        """Rollback Helm release to previous revision"""
        try:
            cmd = ["helm", "rollback", release_name]
            if revision > 0:
                cmd.append(str(revision))
            cmd.extend(["-n", namespace])
            
            result = subprocess.run(
                cmd,
                check=True,
                capture_output=True,
                text=True
            )
            
            return DeploymentResult(
                success=True,
                release_name=release_name,
                namespace=namespace,
                chart_path="",
                message=f"✅ Rolled back to revision {revision if revision > 0 else 'previous'}"
            )
        
        except subprocess.CalledProcessError as e:
            return DeploymentResult(
                success=False,
                release_name=release_name,
                namespace=namespace,
                chart_path="",
                message=f"❌ Rollback failed: {e.stderr.decode() if e.stderr else str(e)}"
            )
