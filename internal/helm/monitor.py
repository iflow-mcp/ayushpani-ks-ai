#!/usr/bin/env python3
"""
Deployment Monitor
Tracks Helm deployment health without excessive log reading
"""

import time
import re
from typing import List, Tuple, Optional, Dict
from dataclasses import dataclass
from kubernetes import client, config
from kubernetes.client.rest import ApiException


@dataclass
class FailedPod:
    """Information about a failed pod"""
    name: str
    namespace: str
    status: str
    reason: str
    error_snippet: str
    restart_count: int = 0
    
    def to_dict(self) -> Dict:
        return {
            "name": self.name,
            "namespace": self.namespace,
            "status": self.status,
            "reason": self.reason,
            "error_snippet": self.error_snippet,
            "restart_count": self.restart_count
        }


@dataclass
class PodStatus:
    """Detailed pod status"""
    name: str
    phase: str
    ready: bool
    restart_count: int
    conditions: List[str]
    
    def to_dict(self) -> Dict:
        return {
            "name": self.name,
            "phase": self.phase,
            "ready": self.ready,
            "restart_count": self.restart_count,
            "conditions": self.conditions
        }


@dataclass
class DeploymentStatus:
    """Overall deployment status"""
    all_ready: bool
    total_pods: int
    ready_pods: int
    failed_pods: List[FailedPod]
    healthy_pods: List[PodStatus]
    
    def to_dict(self) -> Dict:
        return {
            "all_ready": self.all_ready,
            "total_pods": self.total_pods,
            "ready_pods": self.ready_pods,
            "failed_pods": [p.to_dict() for p in self.failed_pods],
            "healthy_pods": [p.to_dict() for p in self.healthy_pods]
        }


class DeploymentMonitor:
    """Monitors Kubernetes deployment health"""
    
    def __init__(self):
        try:
            config.load_kube_config()
        except Exception:
            config.load_incluster_config()
        
        self.v1 = client.CoreV1Api()
        self.apps_v1 = client.AppsV1Api()
    
    def wait_for_ready(
        self,
        release_name: str,
        namespace: str,
        timeout: int = 300,
        check_interval: int = 5
    ) -> Tuple[bool, List[FailedPod]]:
        """
        Wait for all pods in a Helm release to be ready
        
        Args:
            release_name: Name of Helm release
            namespace: Kubernetes namespace
            timeout: Maximum wait time in seconds
            check_interval: Seconds between checks
        
        Returns:
            Tuple of (success: bool, failed_pods: List[FailedPod])
        """
        start_time = time.time()
        
        while time.time() - start_time < timeout:
            # Get all pods for this release
            pods = self._get_release_pods(release_name, namespace)
            
            if not pods:
                # No pods found yet, wait
                time.sleep(check_interval)
                continue
            
            all_ready = True
            failed = []
            
            for pod in pods:
                pod_status = self._check_pod_status(pod)
                
                if pod_status["phase"] == "Running" and pod_status["ready"]:
                    # Pod is healthy
                    continue
                elif pod_status["phase"] in ["Failed", "CrashLoopBackOff", "ImagePullBackOff", "ErrImagePull"]:
                    # Pod has failed
                    failed.append(self._create_failed_pod_info(pod, namespace))
                    all_ready = False
                elif pod_status["phase"] in ["Pending", "ContainerCreating"]:
                    # Still starting
                    all_ready = False
                else:
                    # Unknown state
                    all_ready = False
            
            # If we have failures, return immediately
            if failed:
                return (False, failed)
            
            # If all ready, success!
            if all_ready and len(pods) > 0:
                return (True, [])
            
            # Wait before next check
            time.sleep(check_interval)
        
        # Timeout reached - check final state
        pods = self._get_release_pods(release_name, namespace)
        failed = [self._create_failed_pod_info(p, namespace) for p in pods 
                  if self._check_pod_status(p)["phase"] in ["Failed", "CrashLoopBackOff", "ImagePullBackOff"]]
        
        return (False, failed)
    
    def get_deployment_status(self, release_name: str, namespace: str) -> DeploymentStatus:
        """
        Get current deployment health status
        
        Returns structured status without full logs
        """
        pods = self._get_release_pods(release_name, namespace)
        
        if not pods:
            return DeploymentStatus(
                all_ready=False,
                total_pods=0,
                ready_pods=0,
                failed_pods=[],
                healthy_pods=[]
            )
        
        failed_pods = []
        healthy_pods = []
        ready_count = 0
        
        for pod in pods:
            pod_status = self._check_pod_status(pod)
            
            if pod_status["phase"] == "Running" and pod_status["ready"]:
                ready_count += 1
                healthy_pods.append(PodStatus(
                    name=pod.metadata.name,
                    phase=pod_status["phase"],
                    ready=pod_status["ready"],
                    restart_count=pod_status["restart_count"],
                    conditions=pod_status["conditions"]
                ))
            elif pod_status["phase"] in ["Failed", "CrashLoopBackOff", "ImagePullBackOff"]:
                failed_pods.append(self._create_failed_pod_info(pod, namespace))
        
        return DeploymentStatus(
            all_ready=(ready_count == len(pods) and len(failed_pods) == 0),
            total_pods=len(pods),
            ready_pods=ready_count,
            failed_pods=failed_pods,
            healthy_pods=healthy_pods
        )
    
    def _get_release_pods(self, release_name: str, namespace: str) -> List:
        """Get all pods belonging to a Helm release"""
        try:
            # Helm labels pods with app.kubernetes.io/instance=<release-name>
            label_selector = f"app.kubernetes.io/instance={release_name}"
            
            pods = self.v1.list_namespaced_pod(
                namespace=namespace,
                label_selector=label_selector
            )
            
            return pods.items
        except ApiException as e:
            print(f"Error fetching pods: {e}")
            return []
    
    def _check_pod_status(self, pod) -> Dict:
        """Extract pod status information"""
        phase = pod.status.phase
        
        # Check container statuses
        ready = False
        restart_count = 0
        conditions = []
        
        if pod.status.container_statuses:
            for container in pod.status.container_statuses:
                ready = container.ready
                restart_count += container.restart_count
                
                # Check for specific states
                if container.state.waiting:
                    phase = container.state.waiting.reason or phase
                    conditions.append(container.state.waiting.reason)
                elif container.state.terminated:
                    phase = container.state.terminated.reason or "Terminated"
                    conditions.append(container.state.terminated.reason)
        
        # Check pod conditions
        if pod.status.conditions:
            for condition in pod.status.conditions:
                if condition.status == "False":
                    conditions.append(f"{condition.type}={condition.reason}")
        
        return {
            "phase": phase,
            "ready": ready,
            "restart_count": restart_count,
            "conditions": conditions
        }
    
    def _create_failed_pod_info(self, pod, namespace: str) -> FailedPod:
        """Create detailed failure information for a pod"""
        pod_status = self._check_pod_status(pod)
        
        # Extract error snippet (last 50 lines only)
        error_snippet = self._get_error_snippet(pod.metadata.name, namespace)
        
        # Determine failure reason
        reason = "Unknown"
        if pod_status["conditions"]:
            reason = pod_status["conditions"][0]
        
        return FailedPod(
            name=pod.metadata.name,
            namespace=namespace,
            status=pod_status["phase"],
            reason=reason,
            error_snippet=error_snippet,
            restart_count=pod_status["restart_count"]
        )
    
    def _get_error_snippet(self, pod_name: str, namespace: str, tail_lines: int = 50) -> str:
        """
        Extract ONLY error lines from pod logs (not full logs)
        
        This is the KEY efficiency - we don't send 10MB of logs to AI
        """
        try:
            # Get last 50 lines of logs
            logs = self.v1.read_namespaced_pod_log(
                name=pod_name,
                namespace=namespace,
                tail_lines=tail_lines
            )
            
            # Extract only error-related lines
            error_keywords = [
                'error', 'exception', 'fatal', 'panic', 'fail',
                'oom', 'killed', 'crash', 'timeout', 'refused'
            ]
            
            error_lines = []
            for line in logs.split('\n'):
                line_lower = line.lower()
                if any(keyword in line_lower for keyword in error_keywords):
                    error_lines.append(line)
            
            # Return last 10 error lines only
            if error_lines:
                return '\n'.join(error_lines[-10:])
            else:
                # No errors found in logs, return last 5 lines
                return '\n'.join(logs.split('\n')[-5:])
        
        except ApiException as e:
            return f"Could not retrieve logs: {e.reason}"
    
    def get_pod_events(self, pod_name: str, namespace: str) -> List[str]:
        """Get recent events for a pod"""
        try:
            events = self.v1.list_namespaced_event(
                namespace=namespace,
                field_selector=f"involvedObject.name={pod_name}"
            )
            
            event_messages = []
            for event in events.items:
                if event.type == "Warning" or "Error" in event.reason:
                    event_messages.append(f"{event.reason}: {event.message}")
            
            return event_messages[-5:]  # Last 5 events only
        
        except ApiException:
            return []
