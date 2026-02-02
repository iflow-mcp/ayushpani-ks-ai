"""
Enhanced K8s MCP Server with Multiple Tools
This is the "Hands" of your AI. It exposes all Kubernetes tools.
NO CHANGES WERE NEEDED TO THIS FILE, BUT PROVIDING FOR COMPLETENESS.
"""

import json
import datetime
from kubernetes import client, config
from mcp.server.fastmcp import FastMCP
from kubernetes.stream import stream
from typing import List, Optional, Dict, Any
from kubernetes.client.exceptions import ApiException


# Load Kubernetes configuration
try:
    config.load_kube_config()

except Exception:
    pass
# Initialize MCP server
mcp = FastMCP("k8s-agent")


@mcp.tool()
def list_pods(namespace: str = "default", output_format: str = "table", show_labels: bool = False, all_namespaces: bool = False) -> str:
    """
    List all pods in the specified namespace.

    Args:
        namespace (str): The namespace to list pods from. Default is "default".
        output_format (str): Output format: "table", "json", "yaml", "wide". Default is "table".
        show_labels (bool): Show pod labels. Default is False.
        all_namespaces (bool): List pods from all namespaces. Default is False.

    Returns:
        str: A formatted string listing the pods.
    """
    v1 = client.CoreV1Api()

    if all_namespaces:
        pods = v1.list_pod_for_all_namespaces()
    else:
        pods = v1.list_namespaced_pod(namespace)

    if output_format == "json":
        pod_list = [pod.to_dict() for pod in pods.items]
        return json.dumps(pod_list, indent=2)
    elif output_format == "yaml":
        import yaml
        pod_list = [pod.to_dict() for pod in pods.items]
        return yaml.dump(pod_list, default_flow_style=False)
    elif output_format == "wide":
        pod_info = "NAMESPACE\tNAME\tREADY\tSTATUS\tRESTARTS\tAGE\tIP\tNODE\n"
        for pod in pods.items:
            ns = pod.metadata.namespace
            name = pod.metadata.name
            ready = len([c for c in (pod.status.container_statuses or []) if c.ready])
            total = len(pod.spec.containers)
            status = pod.status.phase
            restarts = sum([c.restart_count for c in (pod.status.container_statuses or [])])
            age_dt = pod.metadata.creation_timestamp
            # Ensure age_dt is offset-aware before subtraction
            if age_dt.tzinfo is None or age_dt.tzinfo.utcoffset(age_dt) is None:
                 age_dt = age_dt.replace(tzinfo=datetime.timezone.utc)
            now_utc = datetime.datetime.now(datetime.timezone.utc)
            age_seconds = (now_utc - age_dt).total_seconds()
            age_minutes = int(age_seconds // 60)

            ip = pod.status.pod_ip or "N/A"
            node = pod.spec.node_name or "N/A"
            pod_info += f"{ns}\t{name}\t{ready}/{total}\t{status}\t{restarts}\t{age_minutes}m\t{ip}\t{node}\n"
        return pod_info
    else:  # table format (default)
        pod_info = "NAMESPACE\tNAME\tREADY\tSTATUS\tRESTARTS\tAGE\n"
        if show_labels:
            pod_info = "NAMESPACE\tNAME\tREADY\tSTATUS\tRESTARTS\tAGE\tLABELS\n"
        for pod in pods.items:
            ns = pod.metadata.namespace
            name = pod.metadata.name
            ready = len([c for c in (pod.status.container_statuses or []) if c.ready])
            total = len(pod.spec.containers)
            status = pod.status.phase
            restarts = sum([c.restart_count for c in (pod.status.container_statuses or [])])
            age_dt = pod.metadata.creation_timestamp
            # Ensure age_dt is offset-aware before subtraction
            if age_dt.tzinfo is None or age_dt.tzinfo.utcoffset(age_dt) is None:
                 age_dt = age_dt.replace(tzinfo=datetime.timezone.utc)
            now_utc = datetime.datetime.now(datetime.timezone.utc)
            age_seconds = (now_utc - age_dt).total_seconds()
            age_minutes = int(age_seconds // 60)
            labels = ",".join([f"{k}={v}" for k, v in (pod.metadata.labels or {}).items()]) if show_labels else ""
            if show_labels:
                pod_info += f"{ns}\t{name}\t{ready}/{total}\t{status}\t{restarts}\t{age_minutes}m\t{labels}\n"
            else:
                pod_info += f"{ns}\t{name}\t{ready}/{total}\t{status}\t{restarts}\t{age_minutes}m\n"
        return pod_info


@mcp.tool()
def get_pod_logs(pod_name: str, namespace: str = "default", tail_lines: int = 50, follow: bool = False, previous: bool = False, container: Optional[str] = None) -> str:
    """
    Get logs from a specific pod.

    Args:
        pod_name (str): Name of the pod
        namespace (str): The namespace of the pod. Default is "default".
        tail_lines (int): Number of log lines to retrieve. Default is 50.
        follow (bool): Follow log output. Default is False.
        previous (bool): Get logs from previous container instance. Default is False.
        container (str): Container name. Default is None (first container).

    Returns:
        str: Pod logs
    """
    v1 = client.CoreV1Api()

    try:
        logs = v1.read_namespaced_pod_log(
            name=pod_name,
            namespace=namespace,
            tail_lines=tail_lines if tail_lines > 0 else None, # Pass None if tail_lines is 0 or less
            previous=previous,
            container=container,
            follow=follow,
            _request_timeout=60 # Add a timeout for potentially long log streams
        )
        return logs
    except ApiException as e:
        return f"Error retrieving pod logs for {namespace}/{pod_name}: {e.status} {e.reason}"
    except Exception as e:
        return f"Error retrieving pod logs for {namespace}/{pod_name}: {e}"


@mcp.tool()
def list_deployments(namespace: str = "default", output_format: str = "table", show_labels: bool = False, all_namespaces: bool = False) -> str:
    """
    List all deployments in the specified namespace.

    Args:
        namespace (str): The namespace to list deployments from. Default is "default".
        output_format (str): Output format: "table", "json", "yaml", "wide". Default is "table".
        show_labels (bool): Show deployment labels. Default is False.
        all_namespaces (bool): List deployments from all namespaces. Default is False.

    Returns:
        str: A formatted string listing the deployments.
    """
    apps_v1 = client.AppsV1Api()

    if all_namespaces:
        deployments = apps_v1.list_deployment_for_all_namespaces()
    else:
        deployments = apps_v1.list_namespaced_deployment(namespace)

    if output_format == "json":
        deploy_list = [d.to_dict() for d in deployments.items]
        return json.dumps(deploy_list, indent=2)
    elif output_format == "yaml":
        import yaml
        deploy_list = [d.to_dict() for d in deployments.items]
        return yaml.dump(deploy_list, default_flow_style=False)
    elif output_format == "wide":
        deploy_info = "NAMESPACE\tNAME\tREADY\tUP-TO-DATE\tAVAILABLE\tAGE\tIMAGES\n"
        for deploy in deployments.items:
            ns = deploy.metadata.namespace
            name = deploy.metadata.name
            desired = deploy.spec.replicas or 0
            ready = deploy.status.ready_replicas or 0
            updated = deploy.status.updated_replicas or 0
            age_dt = deploy.metadata.creation_timestamp
             # Ensure age_dt is offset-aware before subtraction
            if age_dt.tzinfo is None or age_dt.tzinfo.utcoffset(age_dt) is None:
                 age_dt = age_dt.replace(tzinfo=datetime.timezone.utc)
            now_utc = datetime.datetime.now(datetime.timezone.utc)
            age_seconds = (now_utc - age_dt).total_seconds()
            age_minutes = int(age_seconds // 60)
            images = ",".join([c.image for c in deploy.spec.template.spec.containers])
            deploy_info += f"{ns}\t{name}\t{ready}/{desired}\t{updated}\t{ready}\t{age_minutes}m\t{images}\n"
        return deploy_info
    else:  # table format (default)
        deploy_info = "NAME\tREADY\tUP-TO-DATE\tAVAILABLE\tAGE\n"
        if show_labels:
            deploy_info = "NAME\tREADY\tUP-TO-DATE\tAVAILABLE\tAGE\tLABELS\n"
        for deploy in deployments.items:
            name = deploy.metadata.name
            desired = deploy.spec.replicas or 0
            ready = deploy.status.ready_replicas or 0
            updated = deploy.status.updated_replicas or 0
            age_dt = deploy.metadata.creation_timestamp
             # Ensure age_dt is offset-aware before subtraction
            if age_dt.tzinfo is None or age_dt.tzinfo.utcoffset(age_dt) is None:
                 age_dt = age_dt.replace(tzinfo=datetime.timezone.utc)
            now_utc = datetime.datetime.now(datetime.timezone.utc)
            age_seconds = (now_utc - age_dt).total_seconds()
            age_minutes = int(age_seconds // 60)
            labels = ",".join([f"{k}={v}" for k, v in (deploy.metadata.labels or {}).items()]) if show_labels else ""
            if show_labels:
                deploy_info += f"{name}\t{ready}/{desired}\t{updated}\t{ready}\t{age_minutes}m\t{labels}\n"
            else:
                deploy_info += f"{name}\t{ready}/{desired}\t{updated}\t{ready}\t{age_minutes}m\n"
        return deploy_info


@mcp.tool()
def list_services(namespace: str = "default", output_format: str = "table", all_namespaces: bool = False) -> str:
    """
    List all services in the specified namespace.

    Args:
        namespace (str): The namespace to list services from. Default is "default".
        output_format (str): Output format: "table", "json", "yaml", "wide". Default is "table".
        all_namespaces (bool): List services from all namespaces. Default is False.

    Returns:
        str: A formatted string listing the services.
    """
    v1 = client.CoreV1Api()

    if all_namespaces:
        services = v1.list_service_for_all_namespaces()
    else:
        services = v1.list_namespaced_service(namespace)

    if output_format == "json":
        svc_list = [s.to_dict() for s in services.items]
        return json.dumps(svc_list, indent=2)
    elif output_format == "yaml":
        import yaml
        svc_list = [s.to_dict() for s in services.items]
        return yaml.dump(svc_list, default_flow_style=False)
    else:  # table format (default)
        svc_info = "NAME\tTYPE\tCLUSTER-IP\tEXTERNAL-IP\tPORT(S)\tAGE\n"
        for svc in services.items:
            name = svc.metadata.name
            svc_type = svc.spec.type
            cluster_ip = svc.spec.cluster_ip or "N/A"
            external_ip = svc.status.load_balancer.ingress[0].ip if (svc.status.load_balancer and svc.status.load_balancer.ingress) else "N/A"
            ports = ",".join([f"{p.port}/{p.protocol}" for p in (svc.spec.ports or [])])
            age_dt = svc.metadata.creation_timestamp
             # Ensure age_dt is offset-aware before subtraction
            if age_dt.tzinfo is None or age_dt.tzinfo.utcoffset(age_dt) is None:
                 age_dt = age_dt.replace(tzinfo=datetime.timezone.utc)
            now_utc = datetime.datetime.now(datetime.timezone.utc)
            age_seconds = (now_utc - age_dt).total_seconds()
            age_minutes = int(age_seconds // 60)
            svc_info += f"{name}\t{svc_type}\t{cluster_ip}\t{external_ip}\t{ports}\t{age_minutes}m\n"
        return svc_info


@mcp.tool()
def list_namespaces(output_format: str = "table") -> str:
    """
    List all namespaces.

    Args:
        output_format (str): Output format: "table", "json", "yaml". Default is "table".

    Returns:
        str: A formatted string listing the namespaces.
    """
    v1 = client.CoreV1Api()
    namespaces = v1.list_namespace()

    if output_format == "json":
        ns_list = [ns.to_dict() for ns in namespaces.items]
        return json.dumps(ns_list, indent=2)
    elif output_format == "yaml":
        import yaml
        ns_list = [ns.to_dict() for ns in namespaces.items]
        return yaml.dump(ns_list, default_flow_style=False)
    else:  # table format
        ns_info = "NAME\tSTATUS\tAGE\n"
        for ns in namespaces.items:
            name = ns.metadata.name
            status = ns.status.phase
            age_dt = ns.metadata.creation_timestamp
             # Ensure age_dt is offset-aware before subtraction
            if age_dt.tzinfo is None or age_dt.tzinfo.utcoffset(age_dt) is None:
                 age_dt = age_dt.replace(tzinfo=datetime.timezone.utc)
            now_utc = datetime.datetime.now(datetime.timezone.utc)
            age_seconds = (now_utc - age_dt).total_seconds()
            age_minutes = int(age_seconds // 60)
            ns_info += f"{name}\t{status}\t{age_minutes}m\n"
        return ns_info


@mcp.tool()
def get_pod_status(pod_name: str, namespace: str = "default", output_format: str = "table") -> str:
    """
    Get detailed status of a pod.

    Args:
        pod_name (str): Name of the pod
        namespace (str): The namespace of the pod. Default is "default".
        output_format (str): Output format: "table", "json", "yaml". Default is "table".

    Returns:
        str: Pod status information
    """
    v1 = client.CoreV1Api()

    def _get(obj, *attrs, default=None):
        """
        Safe getter that supports both object attributes and dict keys,
        returns default if any intermediate value is None or missing.
        """
        val = obj
        for a in attrs:
            if val is None:
                return default
            if isinstance(val, dict):
                val = val.get(a)
            else:
                val = getattr(val, a, None)
        return default if val is None else val

    try:
        pod = v1.read_namespaced_pod(name=pod_name, namespace=namespace)

        if output_format == "json":
            # pod may be a V1Pod-like object
            try:
                return json.dumps(pod.to_dict(), indent=2)
            except Exception:
                # fallback: try to serialize as-is
                return json.dumps(pod, default=str, indent=2)
        elif output_format == "yaml":
            import yaml
            try:
                return yaml.dump(pod.to_dict(), default_flow_style=False)
            except Exception:
                return yaml.dump(pod, default_flow_style=False)
        else:  # table format (safe attribute access)
            name = _get(pod, "metadata", "name", default="N/A")
            ns = _get(pod, "metadata", "namespace", default="N/A")
            status = _get(pod, "status", "phase", default="N/A")
            ip = _get(pod, "status", "pod_ip", default="N/A")
            node = _get(pod, "spec", "node_name", default="N/A")
            containers = _get(pod, "spec", "containers", default=[]) or []
            init_containers = _get(pod, "spec", "initContainers", default=[]) or []
            conditions = _get(pod, "status", "conditions", default=[]) or []
            container_statuses = _get(pod, "status", "containerStatuses", default=[]) or []
            init_container_statuses = _get(pod, "status", "initContainerStatuses", default=[]) or []
            start_time = _get(pod, "status", "startTime", default="N/A")
            qos_class = _get(pod, "status", "qosClass", default="N/A")

            info = f"Name:             {name}\n"
            info += f"Namespace:        {ns}\n"
            info += f"Status:           {status}\n"
            info += f"IP:               {ip}\n"
            info += f"Node:             {node}\n"
            info += f"Start Time:       {start_time}\n"
            info += f"QoS Class:        {qos_class}\n"

            if init_containers:
                 info += f"Init Containers:\n"
                 for c_status in init_container_statuses:
                     state_str = "Unknown"
                     state = _get(c_status, "state")
                     if _get(state, "waiting"): state_str = f"Waiting: {_get(state, 'waiting', 'reason', default='N/A')}"
                     if _get(state, "running"): state_str = f"Running: Started at {_get(state, 'running', 'startedAt', default='N/A')}"
                     if _get(state, "terminated"): state_str = f"Terminated: Reason {_get(state, 'terminated', 'reason', default='N/A')} ExitCode {_get(state, 'terminated', 'exitCode', default='N/A')}"
                     info += f"  {_get(c_status, 'name', default='N/A')}:\n"
                     info += f"    State:          {state_str}\n"
                     info += f"    Ready:          {_get(c_status, 'ready', default='N/A')}\n"
                     info += f"    Restart Count:  {_get(c_status, 'restartCount', default='N/A')}\n"
                     info += f"    Image:          {_get(c_status, 'image', default='N/A')}\n"

            info += f"Containers:\n"
            for c_status in container_statuses:
                state_str = "Unknown"
                state = _get(c_status, "state")
                if _get(state, "waiting"): state_str = f"Waiting: {_get(state, 'waiting', 'reason', default='N/A')}"
                if _get(state, "running"): state_str = f"Running: Started at {_get(state, 'running', 'startedAt', default='N/A')}"
                if _get(state, "terminated"): state_str = f"Terminated: Reason {_get(state, 'terminated', 'reason', default='N/A')} ExitCode {_get(state, 'terminated', 'exitCode', default='N/A')}"

                info += f"  {_get(c_status, 'name', default='N/A')}:\n"
                info += f"    State:          {state_str}\n"
                info += f"    Ready:          {_get(c_status, 'ready', default='N/A')}\n"
                info += f"    Restart Count:  {_get(c_status, 'restartCount', default='N/A')}\n"
                info += f"    Image:          {_get(c_status, 'image', default='N/A')}\n"
                last_state = _get(c_status, "lastState")
                if last_state and _get(last_state, "terminated"):
                     info += f"    Last State:     Terminated: Reason {_get(last_state, 'terminated', 'reason', default='N/A')} ExitCode {_get(last_state, 'terminated', 'exitCode', default='N/A')}\n"

            info += f"Conditions:\n"
            for cond in conditions:
                info += f"  Type              {_get(cond, 'type', default='N/A')}\n"
                info += f"  Status            {_get(cond, 'status', default='N/A')}\n"
                info += f"  Last Probe Time   {_get(cond, 'lastProbeTime', default='N/A')}\n"
                info += f"  Last Transtion Time {_get(cond, 'lastTransitionTime', default='N/A')}\n"
                info += f"  Reason            {_get(cond, 'reason', default='N/A')}\n"
                info += f"  Message           {_get(cond, 'message', default='N/A')}\n"

            # Add recent events for the pod
            events_str = get_events(namespace=ns, involved_object_kind="Pod", involved_object_name=name, limit=10, output_format="table")
            info += f"\nEvents:\n{events_str}"

            return info
    except ApiException as e:
        return f"Error getting pod status: {e.status} {e.reason}"
    except Exception as e:
        return f"Error getting pod status: {e}"


@mcp.tool()
def describe_pod(pod_name: str, namespace: str = "default") -> str:
    """
    Return detailed pod description, similar to 'kubectl describe pod'.

    Args:
        pod_name (str): Name of the pod
        namespace (str): The namespace of the pod. Default is "default".

    Returns:
        str: Detailed pod information as a formatted string.
    """
    # Use get_pod_status with table format as it now provides detailed info
    try:
        return get_pod_status(pod_name=pod_name, namespace=namespace, output_format="table")
    except Exception as e:
        return f"Error describing pod: {e}"


@mcp.tool()
def delete_pod(pod_name: str, namespace: str = "default", grace_period_seconds: int = 30, force: bool = False) -> str:
    """
    Delete a pod.

    Args:
        pod_name (str): Name of the pod
        namespace (str): The namespace of the pod. Default is "default".
        grace_period_seconds (int): Grace period for pod termination. Use 0 for immediate deletion if force is True. Default is 30.
        force (bool): Force delete the pod (implies grace_period_seconds=0). Default is False.

    Returns:
        str: Deletion status
    """
    v1 = client.CoreV1Api()
    delete_options = client.V1DeleteOptions()
    if force:
        grace_period_seconds = 0 # Force implies immediate deletion
        delete_options.grace_period_seconds = 0
        delete_options.propagation_policy = "Foreground" # Ensure cleanup

    try:
        v1.delete_namespaced_pod(
            name=pod_name,
            namespace=namespace,
            body=delete_options, # Pass delete options
            grace_period_seconds=grace_period_seconds if not force else 0 # Explicitly set grace period
        )
        status = "deleted" if not force else "force deleted"
        return f"Pod {namespace}/{pod_name} {status}."
    except ApiException as e:
        if e.status == 404:
            return f"Pod {namespace}/{pod_name} not found."
        return f"API error deleting pod: {e.status} {e.reason}"
    except Exception as e:
        return f"Error deleting pod: {e}"


@mcp.tool()
def patch_pod(pod_name: str, namespace: str = "default", patch_data: Dict[str, Any] = None) -> str:
    """
    Patch a pod with custom data using strategic merge patch or JSON patch.

    Args:
        pod_name (str): Name of the pod
        namespace (str): The namespace of the pod. Default is "default".
        patch_data (dict): Patch data to apply (JSON format for strategic merge or JSON patch list)

    Returns:
        str: Patch status
    """
    v1 = client.CoreV1Api()
    try:
        if patch_data is None:
            return "Error: No patch data provided."

        # Determine patch type (simple heuristic)
        content_type = 'application/strategic-merge-patch+json'
        if isinstance(patch_data, list) and all(isinstance(p, dict) and 'op' in p for p in patch_data):
            content_type = 'application/json-patch+json'

        v1.patch_namespaced_pod(
            name=pod_name,
            namespace=namespace,
            body=patch_data,
            _content_type=content_type
        )
        return f"Pod {namespace}/{pod_name} patched successfully."
    except ApiException as e:
         if e.status == 404:
            return f"Pod {namespace}/{pod_name} not found."
         return f"API error patching pod: {e.status} {e.reason}"
    except Exception as e:
        return f"Error patching pod: {e}"


@mcp.tool()
def patch_deployment(deployment_name: str, namespace: str = "default", patch_data: Dict[str, Any] = None) -> str:
    """
    Patch a deployment with custom data using strategic merge patch or JSON patch.

    Args:
        deployment_name (str): Name of the deployment
        namespace (str): The namespace of the deployment. Default is "default".
        patch_data (dict): Patch data to apply (JSON format for strategic merge or JSON patch list)

    Returns:
        str: Patch status
    """
    apps_v1 = client.AppsV1Api()
    try:
        if patch_data is None:
             return "Error: No patch data provided."

        # Determine patch type (simple heuristic)
        content_type = 'application/strategic-merge-patch+json'
        if isinstance(patch_data, list) and all(isinstance(p, dict) and 'op' in p for p in patch_data):
            content_type = 'application/json-patch+json'

        apps_v1.patch_namespaced_deployment(
            name=deployment_name,
            namespace=namespace,
            body=patch_data,
             _content_type=content_type
             )
        return f"Deployment {namespace}/{deployment_name} patched successfully."
    except ApiException as e:
         if e.status == 404:
            return f"Deployment {namespace}/{deployment_name} not found."
         return f"API error patching deployment: {e.status} {e.reason}"
    except Exception as e:
        return f"Error patching deployment: {e}"


@mcp.tool()
def exec_in_pod(pod_name: str, namespace: str = "default", command: Optional[List[str]] = None, container: Optional[str] = None) -> str:
    """
    Execute a command inside a pod's container.

    Args:
        pod_name (str): Name of the pod
        namespace (str): The namespace of the pod. Default is "default".
        command (list): Command to execute as a list (e.g., ["ls", "-l", "/app"]). Default is ["sh", "-c", "echo 'Default command: Provide a command list like [\"ls\", \"-l\"]'"]
        container (str): Container name. If None, uses the first container.

    Returns:
        str: Command output (stdout and stderr combined)
    """
    if command is None:
        command = ["sh", "-c", "echo 'Default command: Provide a command list like [\"ls\", \"-l\"]'"]
    v1 = client.CoreV1Api()
    try:
        # Check if pod exists first for better error message
        v1.read_namespaced_pod(name=pod_name, namespace=namespace)

        out = stream(
            v1.connect_get_namespaced_pod_exec,
            pod_name,
            namespace,
            command=command,
            container=container,
            stderr=True, # Include stderr in the output
            stdin=False,
            stdout=True,
            tty=False,
            _request_timeout=60 # Add a timeout for potentially long commands
        )
        return out if out else "(No command output)"
    except ApiException as e:
        if e.status == 404:
             return f"Error executing command: Pod {namespace}/{pod_name} not found."
        # Try to provide more info if it's a 400 Bad Request (e.g., container not found)
        if e.status == 400 and e.body:
            try:
                error_details = json.loads(e.body)
                if "message" in error_details:
                    return f"Error executing command in pod {namespace}/{pod_name}: {error_details['message']}"
            except json.JSONDecodeError:
                pass # Fall through to generic error
        return f"API error executing command in pod {namespace}/{pod_name}: {e.status} {e.reason}"
    except Exception as e:
        return f"Error executing command in pod {namespace}/{pod_name}: {e}"


@mcp.tool()
def scale_deployment(deployment: str, namespace: str = "default", replicas: int = 1) -> str:
    """
    Scale a deployment to the desired number of replicas.

    Args:
        deployment (str): Name of the deployment
        namespace (str): The namespace of the deployment. Default is "default".
        replicas (int): Desired number of replicas. Must be non-negative. Default is 1.

    Returns:
        str: Scale status
    """
    if replicas < 0:
        return "Error: Number of replicas cannot be negative."

    apps_v1 = client.AppsV1Api()
    try:
        # Fetch the current scale object first to ensure the deployment exists
        scale = apps_v1.read_namespaced_deployment_scale(name=deployment, namespace=namespace)

        # Patch the scale subresource
        body = {"spec": {"replicas": replicas}}
        apps_v1.patch_namespaced_deployment_scale(
            name=deployment,
            namespace=namespace,
            body=body
            )
        return f"Scaled deployment {namespace}/{deployment} to {replicas} replicas."
    except ApiException as e:
        if e.status == 404:
            return f"Deployment {namespace}/{deployment} not found."
        return f"API error scaling deployment: {e.status} {e.reason}"
    except Exception as e:
        return f"Error scaling deployment: {e}"


@mcp.tool()
def rollout_restart_deployment(deployment: str, namespace: str = "default") -> str:
    """
    Trigger a rolling restart for a deployment by updating an annotation.

    Args:
        deployment (str): Name of the deployment
        namespace (str): The namespace of the deployment. Default is "default".

    Returns:
        str: Rollout restart status
    """
    apps_v1 = client.AppsV1Api()
    try:
        # Check if deployment exists first
        apps_v1.read_namespaced_deployment(name=deployment, namespace=namespace)

        # Patch the deployment template annotation to trigger the restart
        ts = datetime.datetime.utcnow().isoformat() + "Z"
        body = {
            "spec": {
                "template": {
                    "metadata": {
                        "annotations": {
                            "kubectl.kubernetes.io/restartedAt": ts
                        }
                    }
                }
            }
        }
        apps_v1.patch_namespaced_deployment(name=deployment, namespace=namespace, body=body)
        return f"Triggered rollout restart for deployment {namespace}/{deployment}."
    except ApiException as e:
        if e.status == 404:
            return f"Deployment {namespace}/{deployment} not found."
        return f"API error triggering rollout restart: {e.status} {e.reason}"
    except Exception as e:
        return f"Error triggering rollout restart: {e}"


@mcp.tool()
def list_nodes(output_format: str = "table", show_labels: bool = False) -> str:
    """
    List cluster nodes with basic info.

    Args:
        output_format (str): Output format: "table", "json", "yaml", "wide". Default is "table".
        show_labels (bool): Show node labels. Default is False.

    Returns:
        str: Node information
    """
    v1 = client.CoreV1Api()
    try:
        nodes = v1.list_node()

        if output_format == "json":
            node_list = [n.to_dict() for n in nodes.items]
            return json.dumps(node_list, indent=2)
        elif output_format == "yaml":
            import yaml
            node_list = [n.to_dict() for n in nodes.items]
            return yaml.dump(node_list, default_flow_style=False)
        elif output_format == "wide":
            out = "NAME\tSTATUS\tROLES\tINTERNAL-IP\tEXTERNAL-IP\tOS-IMAGE\tKERNEL-VERSION\tAGE\n"
            for n in nodes.items:
                name = n.metadata.name
                # Find the Ready condition status
                status = "Unknown"
                if n.status and n.status.conditions:
                    for condition in n.status.conditions:
                        if condition.type == "Ready":
                            status = condition.status # True, False, or Unknown
                            break
                labels = n.metadata.labels or {}
                roles = ",".join([k.split("/")[-1] for k in labels.keys() if k.startswith("node-role.kubernetes.io/")]) or "<none>"
                internal_ip = "<none>"
                external_ip = "<none>"
                for addr in (n.status.addresses or []):
                    if addr.type == "InternalIP":
                        internal_ip = addr.address
                    elif addr.type == "ExternalIP":
                        external_ip = addr.address
                node_info = n.status.node_info if n.status else None
                os_image = node_info.os_image if node_info else "<none>"
                kernel = node_info.kernel_version if node_info else "<none>"
                age_dt = n.metadata.creation_timestamp
                 # Ensure age_dt is offset-aware before subtraction
                if age_dt.tzinfo is None or age_dt.tzinfo.utcoffset(age_dt) is None:
                    age_dt = age_dt.replace(tzinfo=datetime.timezone.utc)
                now_utc = datetime.datetime.now(datetime.timezone.utc)
                age_days = (now_utc - age_dt).days
                out += f"{name}\t{status}\t{roles}\t{internal_ip}\t{external_ip}\t{os_image}\t{kernel}\t{age_days}d\n"
            return out
        else:  # table format
            out = "NAME\tSTATUS\tROLES\tAGE\n"
            if show_labels:
                out = "NAME\tSTATUS\tROLES\tAGE\tLABELS\n"
            for n in nodes.items:
                name = n.metadata.name
                # Find the Ready condition status
                status = "Unknown"
                if n.status and n.status.conditions:
                    for condition in n.status.conditions:
                        if condition.type == "Ready":
                            status = condition.status # True, False, or Unknown
                            break
                labels = n.metadata.labels or {}
                roles = ",".join([k.split("/")[-1] for k in labels.keys() if k.startswith("node-role.kubernetes.io/")]) or "<none>"
                age_dt = n.metadata.creation_timestamp
                 # Ensure age_dt is offset-aware before subtraction
                if age_dt.tzinfo is None or age_dt.tzinfo.utcoffset(age_dt) is None:
                    age_dt = age_dt.replace(tzinfo=datetime.timezone.utc)
                now_utc = datetime.datetime.now(datetime.timezone.utc)
                age_days = (now_utc - age_dt).days
                labels_str = ",".join([f"{k}={v}" for k, v in labels.items()]) if show_labels else ""
                if show_labels:
                    out += f"{name}\t{status}\t{roles}\t{age_days}d\t{labels_str}\n"
                else:
                    out += f"{name}\t{status}\t{roles}\t{age_days}d\n"
            return out
    except Exception as e:
        return f"Error listing nodes: {e}"


@mcp.tool()
def cordon_node(node_name: str) -> str:
    """
    Mark a node as unschedulable (cordon it).

    Args:
        node_name (str): Name of the node to cordon.

    Returns:
        str: Cordon status confirmation or error message.
    """
    v1 = client.CoreV1Api()
    try:
        # Check if node exists
        v1.read_node(name=node_name)

        body = {"spec": {"unschedulable": True}}
        v1.patch_node(node_name, body=body)
        return f"Node {node_name} cordoned."
    except ApiException as e:
        if e.status == 404:
             return f"Node {node_name} not found."
        return f"API error cordoning node {node_name}: {e.status} {e.reason}"
    except Exception as e:
        return f"Error cordoning node {node_name}: {e}"


@mcp.tool()
def uncordon_node(node_name: str) -> str:
    """
    Mark a node as schedulable (uncordon it).

    Args:
        node_name (str): Name of the node to uncordon.

    Returns:
        str: Uncordon status confirmation or error message.
    """
    v1 = client.CoreV1Api()
    try:
        # Check if node exists
        v1.read_node(name=node_name)

        # Check if already schedulable
        node = v1.read_node(name=node_name)
        if not node.spec.unschedulable:
            return f"Node {node_name} is already schedulable."

        body = {"spec": {"unschedulable": False}} # Explicitly set to False
        v1.patch_node(node_name, body=body)
        return f"Node {node_name} uncordoned."
    except ApiException as e:
        if e.status == 404:
             return f"Node {node_name} not found."
        return f"API error uncordoning node {node_name}: {e.status} {e.reason}"
    except Exception as e:
        return f"Error uncordoning node {node_name}: {e}"


@mcp.tool()
def get_events(namespace: str = "default", involved_object_kind: Optional[str] = None, involved_object_name: Optional[str] = None, limit: int = 100, output_format: str = "table") -> str:
    """
    List recent events in a namespace, optionally filtered by the involved object.

    Args:
        namespace (str): The namespace. Default is "default".
        involved_object_kind (str): Filter by object kind (e.g., Pod, Deployment). Default is None.
        involved_object_name (str): Filter by object name. Default is None.
        limit (int): Maximum number of events to return. Default is 100.
        output_format (str): Output format: "table", "json", "yaml". Default is "table".

    Returns:
        str: Event information or error message.
    """
    v1 = client.CoreV1Api()
    try:
        selectors = []
        if involved_object_kind:
            selectors.append(f"involvedObject.kind={involved_object_kind}")
        if involved_object_name:
            selectors.append(f"involvedObject.name={involved_object_name}")
        field_selector = ",".join(selectors) if selectors else None

        events = v1.list_namespaced_event(
            namespace=namespace,
            field_selector=field_selector,
            limit=limit,
            _request_timeout=30
            )

        # Sort events by last timestamp, most recent first
        sorted_events = sorted(
            events.items,
            key=lambda e: e.last_timestamp or e.event_time or e.metadata.creation_timestamp,
            reverse=True
        )

        if output_format == "json":
            event_list = [e.to_dict() for e in sorted_events]
            return json.dumps(event_list, indent=2)
        elif output_format == "yaml":
            import yaml
            event_list = [e.to_dict() for e in sorted_events]
            return yaml.dump(event_list, default_flow_style=False)
        else:  # table format
            if not sorted_events:
                return f"No events found in namespace '{namespace}'" + (f" for {involved_object_kind}/{involved_object_name}." if involved_object_kind and involved_object_name else ".")

            out = "LAST SEEN\tTYPE\tREASON\tOBJECT\tMESSAGE\n"
            for e in sorted_events:
                # Format timestamp nicely
                last_seen_dt = e.last_timestamp or e.event_time or e.metadata.creation_timestamp
                # Ensure age_dt is offset-aware before subtraction
                if last_seen_dt.tzinfo is None or last_seen_dt.tzinfo.utcoffset(last_seen_dt) is None:
                    last_seen_dt = last_seen_dt.replace(tzinfo=datetime.timezone.utc)
                now_utc = datetime.datetime.now(datetime.timezone.utc)
                age_seconds = (now_utc - last_seen_dt).total_seconds()

                if age_seconds < 60:
                    age_str = f"{int(age_seconds)}s"
                elif age_seconds < 3600:
                    age_str = f"{int(age_seconds // 60)}m"
                elif age_seconds < 86400:
                     age_str = f"{int(age_seconds // 3600)}h"
                else:
                     age_str = f"{int(age_seconds // 86400)}d"

                obj = f"{e.involved_object.kind}/{e.involved_object.name}" if e.involved_object else "<none>"
                message = e.message or "<none>"
                # Truncate long messages
                if len(message) > 100:
                    message = message[:97] + "..."
                out += f"{age_str}\t{e.type}\t{e.reason}\t{obj}\t{message}\n"
            return out
    except ApiException as e:
        return f"API error listing events in namespace '{namespace}': {e.status} {e.reason}"
    except Exception as e:
        return f"Error listing events in namespace '{namespace}': {e}"


@mcp.tool()
def create_namespace(name: str) -> str:
    """
    Create a new namespace if it doesn't already exist.

    Args:
        name (str): Name of the namespace (must be valid Kubernetes name).

    Returns:
        str: Creation status or error message.
    """
    # Basic validation for namespace name
    import re
    if not re.match(r"^[a-z0-9]([-a-z0-9]*[a-z0-9])?$", name):
        return f"Error: Invalid namespace name '{name}'. Must match regex: ^[a-z0-9]([-a-z0-9]*[a-z0-9])?$"

    v1 = client.CoreV1Api()
    try:
        body = client.V1Namespace(metadata=client.V1ObjectMeta(name=name))
        v1.create_namespace(body=body)
        return f"Namespace '{name}' created."
    except ApiException as e:
        if e.status == 409: # Conflict - already exists
            return f"Namespace '{name}' already exists."
        return f"API error creating namespace '{name}': {e.status} {e.reason}"
    except Exception as e:
        return f"Error creating namespace '{name}': {e}"


@mcp.tool()
def apply_yaml(yaml_content: str, namespace: Optional[str] = None) -> str:
    """
    Apply Kubernetes resources from YAML content using server-side apply.
    Creates resource if missing, updates if exists based on the YAML content.
    Namespace in YAML takes precedence; if not specified, uses the provided namespace or 'default'.

    Args:
        yaml_content (str): YAML content as a string. Must contain valid Kubernetes resources.
        namespace (str, optional): Default namespace if not specified in the YAML. Defaults to None, which implies 'default' unless overridden in YAML.

    Returns:
        str: Summary of application status for each resource.
    """
    try:
        import yaml
        from kubernetes.utils import create_from_yaml_single

        results = []
        # Use create_from_yaml_single which handles server-side apply
        # We need a dummy Kubernetes client object for this utility function,
        # but it uses the globally loaded config.
        k8s_client = client.ApiClient()

        # Load all documents from the YAML string
        try:
            resources = list(yaml.safe_load_all(yaml_content))
            if not resources or all(r is None for r in resources):
                 return "Error: YAML content is empty or invalid."
        except yaml.YAMLError as e:
            return f"Error parsing YAML: {e}"

        for resource in resources:
            if resource is None:
                continue

            kind = resource.get("kind", "Unknown")
            name = resource.get("metadata", {}).get("name", "<unknown>")
            resource_namespace = resource.get("metadata", {}).get("namespace")

            # Determine the target namespace
            target_namespace = resource_namespace or namespace or "default"
            if "metadata" not in resource: resource["metadata"] = {}
            # We don't force the namespace in the object here, create_from_yaml handles it

            log_name = f"{kind} '{name}'" + (f" in namespace '{target_namespace}'" if target_namespace else "")

            try:
                # Use server-side apply
                # Note: create_from_yaml handles both namespaced and cluster-scoped resources
                create_from_yaml_single(
                    k8s_client=k8s_client,
                    yaml_obj=resource,
                    namespace=target_namespace, # Pass the resolved namespace
                    server_side_apply=True,
                    field_manager="ks-ai-mcp-agent" # Identify our agent
                )
                results.append(f"✓ {log_name} applied.")
            except ApiException as e:
                 # Provide more specific feedback
                 error_body = e.body
                 try: # Try parsing the error body for a message
                     error_details = json.loads(error_body)
                     message = error_details.get('message', e.reason)
                 except:
                     message = e.reason
                 results.append(f"✗ Error applying {log_name}: {e.status} {message}")
            except Exception as e:
                # Catch other errors like utils validation errors
                results.append(f"✗ Error applying {log_name}: {str(e)}")

        return "\n".join(results) if results else "No valid resources found in YAML to apply."

    except ImportError:
         return "Error: 'kubernetes.utils' is required for apply_yaml. Please ensure the kubernetes client library is fully installed."
    except Exception as e:
        return f"Unexpected error during apply_yaml: {e}"


# --- YAML Generation Tools ---
# (These seem okay, minimal changes needed unless adding features)

@mcp.tool()
def generate_deployment_yaml(name: str, namespace: str = "default", image: str = "nginx:latest", replicas: int = 1, port: int = 80, labels: Optional[Dict[str, str]] = None) -> str:
    """
    Generate YAML for a basic Kubernetes Deployment.

    Args:
        name (str): Name of the deployment and the app label.
        namespace (str): Namespace. Default is "default".
        image (str): Container image. Default is "nginx:latest".
        replicas (int): Number of replicas. Must be non-negative. Default is 1.
        port (int): Container port to define. Default is 80.
        labels (dict, optional): Additional labels for the deployment and pod template. Defaults to {'app': name}.

    Returns:
        str: Deployment YAML as a string or error message.
    """
    if replicas < 0:
        return "Error: Number of replicas cannot be negative."
    if not image:
         return "Error: Container image cannot be empty."

    final_labels = {"app": name}
    if labels:
        final_labels.update(labels)

    deployment = {
        "apiVersion": "apps/v1",
        "kind": "Deployment",
        "metadata": {
            "name": name,
            "namespace": namespace,
            "labels": final_labels # Apply labels to deployment itself
        },
        "spec": {
            "replicas": replicas,
            "selector": {
                "matchLabels": {"app": name} # Selector MUST match pod template labels
            },
            "template": {
                "metadata": {
                    "labels": {"app": name} # Pod template labels
                },
                "spec": {
                    "containers": [
                        {
                            "name": name, # Container name often matches deployment
                            "image": image,
                            "ports": [{"containerPort": port}] if port > 0 else []
                        }
                    ]
                }
            }
        }
    }
    # Use yaml.dump for proper YAML formatting
    import yaml
    return yaml.dump(deployment, default_flow_style=False, sort_keys=False)


@mcp.tool()
def generate_service_yaml(name: str, namespace: str = "default", app_label: Optional[str] = None, port: int = 80, target_port: Optional[int] = None, service_type: str = "ClusterIP") -> str:
    """
    Generate YAML for a basic Kubernetes Service.

    Args:
        name (str): Name of the service.
        namespace (str): Namespace. Default is "default".
        app_label (str, optional): The value of the 'app' label to select pods. If None, defaults to the service name.
        port (int): The port the service will expose. Default is 80.
        target_port (int, optional): The container port to target. If None, defaults to the service port.
        service_type (str): Service type (ClusterIP, NodePort, LoadBalancer). Default is "ClusterIP".

    Returns:
        str: Service YAML as a string or error message.
    """
    if not app_label:
        app_label = name # Default selector label to service name
    if target_port is None:
        target_port = port # Default targetPort to port
    if not service_type in ["ClusterIP", "NodePort", "LoadBalancer"]:
        return f"Error: Invalid service_type '{service_type}'. Must be ClusterIP, NodePort, or LoadBalancer."

    service = {
        "apiVersion": "v1",
        "kind": "Service",
        "metadata": {
            "name": name,
            "namespace": namespace
        },
        "spec": {
            "type": service_type,
            "selector": {"app": app_label},
            "ports": [
                {
                    "port": port,
                    "targetPort": target_port,
                    "protocol": "TCP",
                    "name": f"http-{port}" # Optional: give the port a name
                }
            ]
        }
    }
    # Use yaml.dump for proper YAML formatting
    import yaml
    return yaml.dump(service, default_flow_style=False, sort_keys=False)


@mcp.tool()
def generate_configmap_yaml(name: str, namespace: str = "default", data: Optional[Dict[str, str]] = None) -> str:
    """
    Generate YAML for a Kubernetes ConfigMap.

    Args:
        name (str): Name of the ConfigMap.
        namespace (str): Namespace. Default is "default".
        data (dict, optional): Key-value pairs for the ConfigMap data. Defaults to a sample entry.

    Returns:
        str: ConfigMap YAML as a string.
    """
    if data is None:
        data = {"config.properties": "key1=value1\nkey2=value2"}

    configmap = {
        "apiVersion": "v1",
        "kind": "ConfigMap",
        "metadata": {
            "name": name,
            "namespace": namespace
        },
        "data": data
    }
    # Use yaml.dump for proper YAML formatting
    import yaml
    # Use | for multi-line strings in YAML dump
    yaml.add_representer(str, lambda dumper, data: dumper.represent_scalar('tag:yaml.org,2002:str', data, style='|' if '\n' in data else None))
    return yaml.dump(configmap, default_flow_style=False, sort_keys=False)


@mcp.tool()
def generate_secret_yaml(name: str, namespace: str = "default", secret_type: str = "Opaque", string_data: Optional[Dict[str, str]] = None) -> str:
    """
    Generate YAML for a Kubernetes Secret using stringData (will be automatically base64 encoded by Kubernetes).

    Args:
        name (str): Name of the Secret.
        namespace (str): Namespace. Default is "default".
        secret_type (str): Secret type (Opaque, kubernetes.io/basic-auth, etc.). Default is "Opaque".
        string_data (dict, optional): Key-value pairs for the Secret data as plain strings. Defaults to sample credentials.

    Returns:
        str: Secret YAML as a string.
    """
    if string_data is None:
        string_data = {"username": "admin", "password": "changeme"}

    secret = {
        "apiVersion": "v1",
        "kind": "Secret",
        "metadata": {
            "name": name,
            "namespace": namespace
        },
        "type": secret_type,
        "stringData": string_data # Use stringData for automatic encoding
    }
    # Use yaml.dump for proper YAML formatting
    import yaml
    return yaml.dump(secret, default_flow_style=False, sort_keys=False)


@mcp.tool()
def generate_ingress_yaml(name: str, namespace: str = "default", host: str = "example.com", service_name: Optional[str] = None, service_port: int = 80, path: str = "/", path_type: str = "Prefix") -> str:
    """
    Generate YAML for a basic Kubernetes Ingress.

    Args:
        name (str): Name of the Ingress.
        namespace (str): Namespace. Default is "default".
        host (str): Hostname for the ingress rule. Default is "example.com".
        service_name (str, optional): Backend service name. If None, defaults to the ingress name.
        service_port (int): Backend service port. Default is 80.
        path (str): Path for the rule. Default is "/".
        path_type (str): Path type (Prefix, Exact, ImplementationSpecific). Default is "Prefix".

    Returns:
        str: Ingress YAML as a string or error message.
    """
    if not service_name:
        service_name = name # Default service name to ingress name
    if not path_type in ["Prefix", "Exact", "ImplementationSpecific"]:
         return f"Error: Invalid path_type '{path_type}'. Must be Prefix, Exact, or ImplementationSpecific."

    ingress = {
        "apiVersion": "networking.k8s.io/v1",
        "kind": "Ingress",
        "metadata": {
            "name": name,
            "namespace": namespace
            # Common annotations could be added here, e.g.
            # "annotations": {
            #     "nginx.ingress.kubernetes.io/rewrite-target": "/"
            # }
        },
        "spec": {
            "rules": [
                {
                    "host": host,
                    "http": {
                        "paths": [
                            {
                                "path": path,
                                "pathType": path_type,
                                "backend": {
                                    "service": {
                                        "name": service_name,
                                        "port": {"number": service_port}
                                    }
                                }
                            }
                        ]
                    }
                }
            ]
            # TLS configuration could be added here, e.g.
            # "tls": [
            #     {
            #         "hosts": [host],
            #         "secretName": f"{name}-tls-secret"
            #     }
            # ]
        }
    }
    # Use yaml.dump for proper YAML formatting
    import yaml
    return yaml.dump(ingress, default_flow_style=False, sort_keys=False)


@mcp.tool()
def generate_pvc_yaml(name: str, namespace: str = "default", size: str = "1Gi", storage_class: Optional[str] = None, access_mode: str = "ReadWriteOnce") -> str:
    """
    Generate YAML for a Kubernetes PersistentVolumeClaim.

    Args:
        name (str): Name of the PVC.
        namespace (str): Namespace. Default is "default".
        size (str): Storage size request (e.g., "1Gi", "100Mi"). Default is "1Gi".
        storage_class (str, optional): Storage class name. If None, uses the default storage class.
        access_mode (str): Access mode (ReadWriteOnce, ReadOnlyMany, ReadWriteMany). Default is "ReadWriteOnce".

    Returns:
        str: PVC YAML as a string or error message.
    """
    valid_access_modes = ["ReadWriteOnce", "ReadOnlyMany", "ReadWriteMany"]
    if access_mode not in valid_access_modes:
        return f"Error: Invalid access_mode '{access_mode}'. Must be one of {valid_access_modes}."
    # Basic validation for size format (doesn't cover all cases but catches common errors)
    import re
    if not re.match(r"^\d+(Ei|Pi|Ti|Gi|Mi|Ki)?$", size):
         return f"Error: Invalid size format '{size}'. Use formats like '1Gi', '100Mi'."

    spec = {
            "accessModes": [access_mode],
            "resources": {
                "requests": {
                    "storage": size
                }
            }
        }
    if storage_class:
        spec["storageClassName"] = storage_class

    pvc = {
        "apiVersion": "v1",
        "kind": "PersistentVolumeClaim",
        "metadata": {
            "name": name,
            "namespace": namespace
        },
        "spec": spec
    }
    # Use yaml.dump for proper YAML formatting
    import yaml
    return yaml.dump(pvc, default_flow_style=False, sort_keys=False)


@mcp.tool()
def generate_hpa_yaml(name: str, namespace: str = "default", scale_target_kind: str = "Deployment", scale_target_name: Optional[str] = None, min_replicas: int = 1, max_replicas: int = 10, cpu_percent: Optional[int] = 80, memory_percent: Optional[int] = None) -> str:
    """
    Generate YAML for a Kubernetes HorizontalPodAutoscaler.

    Args:
        name (str): Name of the HPA resource.
        namespace (str): Namespace. Default is "default".
        scale_target_kind (str): Kind of the target resource (Deployment, StatefulSet). Default is "Deployment".
        scale_target_name (str, optional): Name of the target resource. If None, defaults to the HPA name.
        min_replicas (int): Minimum number of replicas. Default is 1.
        max_replicas (int): Maximum number of replicas. Default is 10.
        cpu_percent (int, optional): Target CPU utilization percentage. Default is 80. Set to None to disable CPU scaling.
        memory_percent (int, optional): Target Memory utilization percentage. Default is None. Set to a value like 80 to enable memory scaling.

    Returns:
        str: HPA YAML as a string or error message.
    """
    if not scale_target_name:
        scale_target_name = name # Default target name to HPA name
    if scale_target_kind not in ["Deployment", "StatefulSet"]:
        return f"Error: Invalid scale_target_kind '{scale_target_kind}'. Must be Deployment or StatefulSet."
    if min_replicas < 1:
        return "Error: min_replicas must be 1 or greater."
    if max_replicas < min_replicas:
        return "Error: max_replicas must be greater than or equal to min_replicas."
    if cpu_percent is None and memory_percent is None:
        return "Error: At least one metric (cpu_percent or memory_percent) must be specified."
    if cpu_percent is not None and (cpu_percent <= 0 or cpu_percent > 100):
         return "Error: cpu_percent must be between 1 and 100."
    if memory_percent is not None and (memory_percent <= 0 or memory_percent > 100):
         return "Error: memory_percent must be between 1 and 100."


    metrics = []
    if cpu_percent is not None:
        metrics.append({
            "type": "Resource",
            "resource": {
                "name": "cpu",
                "target": {
                    "type": "Utilization",
                    "averageUtilization": cpu_percent
                }
            }
        })
    if memory_percent is not None:
         metrics.append({
            "type": "Resource",
            "resource": {
                "name": "memory",
                "target": {
                    "type": "Utilization",
                    "averageUtilization": memory_percent
                }
            }
        })

    hpa = {
        "apiVersion": "autoscaling/v2", # Use v2 for resource metrics
        "kind": "HorizontalPodAutoscaler",
        "metadata": {
            "name": name,
            "namespace": namespace
        },
        "spec": {
            "scaleTargetRef": {
                "apiVersion": "apps/v1", # Assuming target is apps/v1
                "kind": scale_target_kind,
                "name": scale_target_name
            },
            "minReplicas": min_replicas,
            "maxReplicas": max_replicas,
            "metrics": metrics
        }
    }
    # Use yaml.dump for proper YAML formatting
    import yaml
    return yaml.dump(hpa, default_flow_style=False, sort_keys=False)


@mcp.tool()
def generate_job_yaml(name: str, namespace: str = "default", image: str = "busybox:latest", command: Optional[List[str]] = None, args: Optional[List[str]] = None, restart_policy: str = "Never") -> str:
    """
    Generate YAML for a Kubernetes Job.

    Args:
        name (str): Name of the Job.
        namespace (str): Namespace. Default is "default".
        image (str): Container image. Default is "busybox:latest".
        command (list, optional): Entrypoint command for the container. Defaults to None (uses image entrypoint). Example: ["/bin/sh", "-c"]
        args (list, optional): Arguments to the command. Defaults to ["echo hello from job"]. Example: ["echo processing item $ITEM"]
        restart_policy (str): Pod restart policy (Never, OnFailure). Default is "Never".

    Returns:
        str: Job YAML as a string or error message.
    """
    if not image:
         return "Error: Container image cannot be empty."
    if restart_policy not in ["Never", "OnFailure"]:
         return f"Error: Invalid restart_policy '{restart_policy}'. Must be Never or OnFailure."
    if command is None and args is None:
         args = ["echo", "hello from job"] # Provide default args if no command/args

    container_spec = {"name": name, "image": image}
    if command:
        container_spec["command"] = command
    if args:
        container_spec["args"] = args

    job = {
        "apiVersion": "batch/v1",
        "kind": "Job",
        "metadata": {
            "name": name,
            "namespace": namespace
        },
        "spec": {
            "template": {
                "spec": {
                    "containers": [container_spec],
                    "restartPolicy": restart_policy
                }
            }
            # Optional fields like backoffLimit, ttlSecondsAfterFinished could be added
            # "backoffLimit": 4,
            # "ttlSecondsAfterFinished": 100
        }
    }
    # Use yaml.dump for proper YAML formatting
    import yaml
    return yaml.dump(job, default_flow_style=False, sort_keys=False)


@mcp.tool()
def generate_cronjob_yaml(name: str, namespace: str = "default", schedule: str = "0 0 * * *", image: str = "busybox:latest", command: Optional[List[str]] = None, args: Optional[List[str]] = None, restart_policy: str = "OnFailure") -> str:
    """
    Generate YAML for a Kubernetes CronJob.

    Args:
        name (str): Name of the CronJob.
        namespace (str): Namespace. Default is "default".
        schedule (str): Cron schedule expression (e.g., "*/5 * * * *"). Default is "0 0 * * *" (daily at midnight).
        image (str): Container image for the job. Default is "busybox:latest".
        command (list, optional): Entrypoint command for the container. Defaults to None.
        args (list, optional): Arguments to the command. Defaults to ["echo hello from cronjob"].
        restart_policy (str): Pod restart policy for the job (Never, OnFailure). Default is "OnFailure".

    Returns:
        str: CronJob YAML as a string or error message.
    """
    if not image:
         return "Error: Container image cannot be empty."
    if restart_policy not in ["Never", "OnFailure"]:
         return f"Error: Invalid restart_policy '{restart_policy}'. Must be Never or OnFailure."
    if command is None and args is None:
         args = ["echo", "hello from cronjob"] # Provide default args if no command/args

    # Basic schedule validation (not exhaustive)
    if len(schedule.split()) != 5:
        return f"Error: Invalid cron schedule format '{schedule}'. Should have 5 parts (minute hour day-of-month month day-of-week)."


    container_spec = {"name": name, "image": image}
    if command:
        container_spec["command"] = command
    if args:
        container_spec["args"] = args

    cronjob = {
        "apiVersion": "batch/v1", # CronJob is in batch/v1
        "kind": "CronJob",
        "metadata": {
            "name": name,
            "namespace": namespace
        },
        "spec": {
            "schedule": schedule,
            "jobTemplate": { # Defines the job that will be created
                "spec": {
                    "template": { # Defines the pod template for the job
                        "spec": {
                            "containers": [container_spec],
                            "restartPolicy": restart_policy
                        }
                    }
                }
            }
            # Optional fields like successfulJobsHistoryLimit, failedJobsHistoryLimit could be added
            # "successfulJobsHistoryLimit": 3,
            # "failedJobsHistoryLimit": 1
        }
    }
    # Use yaml.dump for proper YAML formatting
    import yaml
    return yaml.dump(cronjob, default_flow_style=False, sort_keys=False)


@mcp.tool()
def generate_statefulset_yaml(name: str, namespace: str = "default", service_name_headless: Optional[str] = None, image: str = "nginx:latest", replicas: int = 1, port: int = 80, labels: Optional[Dict[str, str]] = None) -> str:
    """
    Generate YAML for a basic Kubernetes StatefulSet. Requires a headless service for network identity.

    Args:
        name (str): Name of the StatefulSet and the app label.
        namespace (str): Namespace. Default is "default".
        service_name_headless (str, optional): Name of the required headless service governing this StatefulSet. If None, defaults to f"{name}-headless".
        image (str): Container image. Default is "nginx:latest".
        replicas (int): Number of replicas. Must be non-negative. Default is 1.
        port (int): Container port to define. Default is 80.
        labels (dict, optional): Additional labels. Defaults to {'app': name}.

    Returns:
        str: StatefulSet YAML as a string or error message.
    """
    if replicas < 0:
        return "Error: Number of replicas cannot be negative."
    if not image:
         return "Error: Container image cannot be empty."
    if not service_name_headless:
         service_name_headless = f"{name}-headless" # Default headless service name

    final_labels = {"app": name}
    if labels:
        final_labels.update(labels)

    statefulset = {
        "apiVersion": "apps/v1",
        "kind": "StatefulSet",
        "metadata": {
            "name": name,
            "namespace": namespace
        },
        "spec": {
            "serviceName": service_name_headless, # Link to headless service
            "replicas": replicas,
            "selector": {
                "matchLabels": {"app": name} # Must match pod template labels
            },
            "template": {
                "metadata": {
                    "labels": {"app": name} # Pod template labels
                },
                "spec": {
                    "containers": [
                        {
                            "name": name,
                            "image": image,
                            "ports": [{"containerPort": port, "name": "web"}] if port > 0 else []
                            # Volume mounts would typically be defined here for stateful data
                            # "volumeMounts": [
                            #     { "name": "www", "mountPath": "/usr/share/nginx/html"}
                            # ]
                        }
                    ]
                }
            }
            # Volume claim templates would typically be defined here
            # "volumeClaimTemplates": [
            #     {
            #         "metadata": { "name": "www"},
            #         "spec": {
            #             "accessModes": [ "ReadWriteOnce" ],
            #             "storageClassName": "my-storage-class",
            #             "resources": { "requests": { "storage": "1Gi"}}
            #          }
            #      }
            # ]
        }
    }
    # Use yaml.dump for proper YAML formatting
    import yaml
    return yaml.dump(statefulset, default_flow_style=False, sort_keys=False)


@mcp.tool()
def list_resources(resource_type: str, namespace: Optional[str] = None, output_format: str = "table", all_namespaces: bool = False, label_selector: Optional[str] = None, field_selector: Optional[str] = None) -> str:
    """
    Generic tool to list many common Kubernetes resource types.

    Args:
        resource_type (str): Short or full name of the resource type (pod, deploy, svc, cm, secret, ing, job, cj, pvc, hpa, sts, ds, sc, role, rb, cr, crb, sa, node, ns, etc.)
        namespace (str, optional): Namespace to list from. If None and not all_namespaces, defaults to "default". If the resource is cluster-scoped, this is ignored.
        output_format (str): Output format: "table", "json", "yaml", "wide". Default is "table".
        all_namespaces (bool): List from all namespaces (if resource is namespaced). Default is False. Overrides 'namespace' argument if True.
        label_selector (str, optional): Label selector filter (e.g., "app=nginx", "env!=production"). Default is None.
        field_selector (str, optional): Field selector filter (e.g., "status.phase=Running", "metadata.name=my-pod"). Default is None.

    Returns:
        str: List of resources or error message.
    """
    resource_type = resource_type.lower().strip()
    target_namespace = namespace if namespace else "default" # Use default if None provided explicitly
    if all_namespaces:
        target_namespace = None # Signal to list functions to get all

    # Mapping of short names and plurals to canonical type used in API calls
    resource_map = {
        # CoreV1
        "pod": "pod", "pods": "pod", "po": "pod",
        "service": "service", "services": "service", "svc": "service",
        "configmap": "config_map", "configmaps": "config_map", "cm": "config_map",
        "secret": "secret", "secrets": "secret",
        "persistentvolumeclaim": "persistent_volume_claim", "persistentvolumeclaims": "persistent_volume_claim", "pvc": "persistent_volume_claim",
        "persistentvolume": "persistent_volume", "persistentvolumes": "persistent_volume", "pv": "persistent_volume",
        "namespace": "namespace", "namespaces": "namespace", "ns": "namespace",
        "node": "node", "nodes": "node", "no": "node",
        "serviceaccount": "service_account", "serviceaccounts": "service_account", "sa": "service_account",
        "event": "event", "events": "event", "ev": "event",
        # AppsV1
        "deployment": "deployment", "deployments": "deployment", "deploy": "deployment",
        "statefulset": "stateful_set", "statefulsets": "stateful_set", "sts": "stateful_set",
        "daemonset": "daemon_set", "daemonsets": "daemon_set", "ds": "daemon_set",
        "replicaset": "replica_set", "replicasets": "replica_set", "rs": "replica_set",
        # BatchV1
        "job": "job", "jobs": "job",
        "cronjob": "cron_job", "cronjobs": "cron_job", "cj": "cron_job",
        # NetworkingV1
        "ingress": "ingress", "ingresses": "ingress", "ing": "ingress",
        "networkpolicy": "network_policy", "networkpolicies": "network_policy", "netpol": "network_policy",
        # RbacAuthorizationV1
        "role": "role", "roles": "role",
        "rolebinding": "role_binding", "rolebindings": "role_binding", "rb": "role_binding",
        "clusterrole": "cluster_role", "clusterroles": "cluster_role", "cr": "cluster_role",
        "clusterrolebinding": "cluster_role_binding", "clusterrolebindings": "cluster_role_binding", "crb": "cluster_role_binding",
        # AutoscalingV2
        "horizontalpodautoscaler": "horizontal_pod_autoscaler", "hpa": "horizontal_pod_autoscaler",
        # StorageV1
        "storageclass": "storage_class", "storageclasses": "storage_class", "sc": "storage_class",
        "volumeattachment": "volume_attachment", "volumeattachments": "volume_attachment", "va": "volume_attachment",
    }

    canonical_type = resource_map.get(resource_type)
    if not canonical_type:
        supported_types = ", ".join(sorted(resource_map.keys()))
        return f"❌ Unknown or unsupported resource type: '{resource_type}'. Supported types: {supported_types}"

    try:
        v1 = client.CoreV1Api()
        apps_v1 = client.AppsV1Api()
        batch_v1 = client.BatchV1Api()
        networking_v1 = client.NetworkingV1Api()
        rbac_v1 = client.RbacAuthorizationV1Api()
        autoscaling_v2 = client.AutoscalingV2Api()
        storage_v1 = client.StorageV1Api()

        list_func = None
        is_namespaced = True

        # Determine the correct list function and if it's namespaced
        # CoreV1
        if canonical_type == "pod": list_func = v1.list_namespaced_pod if target_namespace else v1.list_pod_for_all_namespaces
        elif canonical_type == "service": list_func = v1.list_namespaced_service if target_namespace else v1.list_service_for_all_namespaces
        elif canonical_type == "config_map": list_func = v1.list_namespaced_config_map if target_namespace else v1.list_config_map_for_all_namespaces
        elif canonical_type == "secret": list_func = v1.list_namespaced_secret if target_namespace else v1.list_secret_for_all_namespaces
        elif canonical_type == "persistent_volume_claim": list_func = v1.list_namespaced_persistent_volume_claim if target_namespace else v1.list_persistent_volume_claim_for_all_namespaces
        elif canonical_type == "persistent_volume": list_func, is_namespaced = v1.list_persistent_volume, False
        elif canonical_type == "namespace": list_func, is_namespaced = v1.list_namespace, False
        elif canonical_type == "node": list_func, is_namespaced = v1.list_node, False
        elif canonical_type == "service_account": list_func = v1.list_namespaced_service_account if target_namespace else v1.list_service_account_for_all_namespaces
        elif canonical_type == "event": list_func = v1.list_namespaced_event if target_namespace else v1.list_event_for_all_namespaces
        # AppsV1
        elif canonical_type == "deployment": list_func = apps_v1.list_namespaced_deployment if target_namespace else apps_v1.list_deployment_for_all_namespaces
        elif canonical_type == "stateful_set": list_func = apps_v1.list_namespaced_stateful_set if target_namespace else apps_v1.list_stateful_set_for_all_namespaces
        elif canonical_type == "daemon_set": list_func = apps_v1.list_namespaced_daemon_set if target_namespace else apps_v1.list_daemon_set_for_all_namespaces
        elif canonical_type == "replica_set": list_func = apps_v1.list_namespaced_replica_set if target_namespace else apps_v1.list_replica_set_for_all_namespaces
        # BatchV1
        elif canonical_type == "job": list_func = batch_v1.list_namespaced_job if target_namespace else batch_v1.list_job_for_all_namespaces
        elif canonical_type == "cron_job": list_func = batch_v1.list_namespaced_cron_job if target_namespace else batch_v1.list_cron_job_for_all_namespaces
        # NetworkingV1
        elif canonical_type == "ingress": list_func = networking_v1.list_namespaced_ingress if target_namespace else networking_v1.list_ingress_for_all_namespaces
        elif canonical_type == "network_policy": list_func = networking_v1.list_namespaced_network_policy if target_namespace else networking_v1.list_network_policy_for_all_namespaces
        # RbacAuthorizationV1
        elif canonical_type == "role": list_func = rbac_v1.list_namespaced_role if target_namespace else rbac_v1.list_role_for_all_namespaces
        elif canonical_type == "role_binding": list_func = rbac_v1.list_namespaced_role_binding if target_namespace else rbac_v1.list_role_binding_for_all_namespaces
        elif canonical_type == "cluster_role": list_func, is_namespaced = rbac_v1.list_cluster_role, False
        elif canonical_type == "cluster_role_binding": list_func, is_namespaced = rbac_v1.list_cluster_role_binding, False
        # AutoscalingV2
        elif canonical_type == "horizontal_pod_autoscaler": list_func = autoscaling_v2.list_namespaced_horizontal_pod_autoscaler if target_namespace else autoscaling_v2.list_horizontal_pod_autoscaler_for_all_namespaces
        # StorageV1
        elif canonical_type == "storage_class": list_func, is_namespaced = storage_v1.list_storage_class, False
        elif canonical_type == "volume_attachment": list_func, is_namespaced = storage_v1.list_volume_attachment, False

        if not list_func:
            # This should not happen if map is correct
            return f"❌ Internal error: No list function found for '{canonical_type}'."

        # Prepare arguments for the list function
        kwargs = {
            "label_selector": label_selector,
            "field_selector": field_selector,
            "_request_timeout": 30
        }
        if is_namespaced and target_namespace:
            kwargs["namespace"] = target_namespace

        # Filter out None values from kwargs
        kwargs = {k: v for k, v in kwargs.items() if v is not None}

        resources = list_func(**kwargs)

        if resources is None or not hasattr(resources, 'items'):
             # Handle cases where the API might return None or an unexpected type
             return f"No resources found or unexpected API response for type: '{resource_type}'"

        # Format output
        if output_format == "json":
            resource_list = [r.to_dict() for r in resources.items]
            return json.dumps(resource_list, indent=2)
        elif output_format == "yaml":
            import yaml
            resource_list = [r.to_dict() for r in resources.items]
            return yaml.dump(resource_list, default_flow_style=False)
        else:  # table and wide format handled dynamically
            items = resources.items
            if not items:
                ns_msg = f"in namespace '{target_namespace}'" if target_namespace else "in all namespaces"
                return f"No resources found for type '{resource_type}' {ns_msg}."

            # Define headers based on resource type for 'table' and 'wide'
            # (This is a simplified version, kubectl has more complex logic)
            headers = ["NAME"]
            if is_namespaced and not target_namespace: headers.insert(0, "NAMESPACE") # Add namespace if listing all

            # Add common columns based on type
            if canonical_type in ["pod"]: headers.extend(["READY", "STATUS", "RESTARTS", "AGE"])
            elif canonical_type in ["deployment", "stateful_set", "daemon_set", "replica_set"]: headers.extend(["READY", "UP-TO-DATE", "AVAILABLE", "AGE"])
            elif canonical_type in ["job"]: headers.extend(["COMPLETIONS", "DURATION", "AGE"])
            elif canonical_type in ["cron_job"]: headers.extend(["SCHEDULE", "SUSPEND", "ACTIVE", "LAST SCHEDULE", "AGE"])
            elif canonical_type in ["service"]: headers.extend(["TYPE", "CLUSTER-IP", "EXTERNAL-IP", "PORT(S)", "AGE"])
            elif canonical_type in ["ingress"]: headers.extend(["CLASS", "HOSTS", "ADDRESS", "PORTS", "AGE"])
            elif canonical_type in ["node"]: headers.extend(["STATUS", "ROLES", "AGE", "VERSION"])
            elif canonical_type in ["namespace"]: headers.extend(["STATUS", "AGE"])
            elif canonical_type in ["persistent_volume_claim"]: headers.extend(["STATUS", "VOLUME", "CAPACITY", "ACCESS MODES", "STORAGECLASS", "AGE"])
            elif canonical_type in ["persistent_volume"]: headers.extend(["CAPACITY", "ACCESS MODES", "RECLAIM POLICY", "STATUS", "CLAIM", "STORAGECLASS", "REASON", "AGE"])
            elif canonical_type in ["storage_class"]: headers.extend(["PROVISIONER", "RECLAIMPOLICY", "VOLUMEBINDINGMODE", "ALLOWVOLUMEEXPANSION", "AGE"])
            else: headers.append("AGE") # Default

            if output_format == "wide" and canonical_type == "pod": headers.extend(["IP", "NODE"])
            # Add more 'wide' columns for other types if needed

            output = "\t".join(headers) + "\n"

            for r in items:
                cols = []
                name = r.metadata.name
                ns = getattr(r.metadata, "namespace", None)

                if is_namespaced and not target_namespace: cols.append(ns or "<none>")
                cols.append(name)

                # --- Add resource-specific columns ---
                # This part needs careful implementation for each type to match kubectl closely
                # Example for Pod (simplified):
                if canonical_type == "pod":
                    ready_count = len([c for c in (r.status.container_statuses or []) if c.ready])
                    total_count = len(r.spec.containers)
                    ready = f"{ready_count}/{total_count}"
                    status = r.status.phase
                    restarts = sum([c.restart_count for c in (r.status.container_statuses or [])])
                    cols.extend([ready, status, str(restarts)])
                # Add similar logic for other types based on headers defined above...
                # --- End resource-specific columns ---


                # AGE column (common)
                age_dt = r.metadata.creation_timestamp
                age_str = "<unknown>"
                if age_dt:
                    if age_dt.tzinfo is None or age_dt.tzinfo.utcoffset(age_dt) is None:
                        age_dt = age_dt.replace(tzinfo=datetime.timezone.utc)
                    now_utc = datetime.datetime.now(datetime.timezone.utc)
                    age_seconds = (now_utc - age_dt).total_seconds()
                    if age_seconds < 60: age_str = f"{int(age_seconds)}s"
                    elif age_seconds < 3600: age_str = f"{int(age_seconds // 60)}m"
                    elif age_seconds < 86400: age_str = f"{int(age_seconds // 3600)}h"
                    else: age_str = f"{int(age_seconds // 86400)}d"
                cols.append(age_str)

                # WIDE columns (example for pod)
                if output_format == "wide" and canonical_type == "pod":
                    ip = r.status.pod_ip or "<none>"
                    node = r.spec.node_name or "<none>"
                    cols.extend([ip, node])

                # Fill remaining columns if headers are longer (due to simplified logic)
                while len(cols) < len(headers):
                     cols.append("<n/a>")

                output += "\t".join(cols) + "\n"
            return output

    except ApiException as e:
        ns_msg = f"in namespace '{target_namespace}'" if target_namespace else "across all namespaces"
        return f"❌ API error listing {resource_type} {ns_msg}: {e.status} {e.reason}"
    except Exception as e:
        return f"❌ Unexpected error listing resources: {str(e)}"


@mcp.tool()
def patch_storageclass(storageclass_name: str, patch_data: Dict[str, Any] = None) -> str:
    """
    Patch a StorageClass resource using strategic merge patch or JSON patch.

    Args:
        storageclass_name (str): Name of the StorageClass.
        patch_data (dict): Patch data to apply (JSON format for strategic merge or JSON patch list).

    Returns:
        str: Patch status confirmation or error message.
    """
    storage_v1 = client.StorageV1Api()
    try:
        if patch_data is None:
            return "Error: No patch data provided."

        # Determine patch type
        content_type = 'application/strategic-merge-patch+json'
        if isinstance(patch_data, list) and all(isinstance(p, dict) and 'op' in p for p in patch_data):
            content_type = 'application/json-patch+json'

        storage_v1.patch_storage_class(
            name=storageclass_name,
            body=patch_data,
            _content_type=content_type
            )
        return f"✓ StorageClass '{storageclass_name}' patched successfully."
    except ApiException as e:
        if e.status == 404:
             return f"StorageClass '{storageclass_name}' not found."
        return f"✗ API error patching StorageClass '{storageclass_name}': {e.status} {e.reason}"
    except Exception as e:
        return f"✗ Error patching StorageClass '{storageclass_name}': {e}"


@mcp.tool()
def delete_resource(resource_type: str, resource_name: str, namespace: Optional[str] = None, force: bool = False, grace_period: int = -1) -> str:
    """
    Generic tool to delete many common Kubernetes resource types.

    Args:
        resource_type (str): Short or full name of the resource type (pod, deploy, svc, sc, etc.)
        resource_name (str): Name of the resource to delete.
        namespace (str, optional): Namespace of the resource. If None, defaults to "default" for namespaced resources. Ignored for cluster-scoped resources.
        force (bool): Force delete immediately (grace_period=0). Default is False.
        grace_period (int): Grace period in seconds. -1 means use server default. 0 means delete immediately. Default is -1.

    Returns:
        str: Deletion status confirmation or error message.
    """
    resource_type = resource_type.lower().strip()
    target_namespace = namespace if namespace else "default" # Use default if None provided explicitly

    # Mapping from list_resources - reuse it
    resource_map = {
        "pod": "pod", "pods": "pod", "po": "pod",
        "service": "service", "services": "service", "svc": "service",
        "configmap": "config_map", "configmaps": "config_map", "cm": "config_map",
        "secret": "secret", "secrets": "secret",
        "persistentvolumeclaim": "persistent_volume_claim", "pvc": "persistent_volume_claim",
        "persistentvolume": "persistent_volume", "pv": "persistent_volume",
        "namespace": "namespace", "ns": "namespace",
        "serviceaccount": "service_account", "sa": "service_account",
        "deployment": "deployment", "deploy": "deployment",
        "statefulset": "stateful_set", "sts": "stateful_set",
        "daemonset": "daemon_set", "ds": "daemon_set",
        "replicaset": "replica_set", "rs": "replica_set",
        "job": "job", "jobs": "job",
        "cronjob": "cron_job", "cj": "cron_job",
        "ingress": "ingress", "ing": "ingress",
        "networkpolicy": "network_policy", "netpol": "network_policy",
        "role": "role",
        "rolebinding": "role_binding", "rb": "role_binding",
        "clusterrole": "cluster_role", "cr": "cluster_role",
        "clusterrolebinding": "cluster_role_binding", "crb": "cluster_role_binding",
        "horizontalpodautoscaler": "horizontal_pod_autoscaler", "hpa": "horizontal_pod_autoscaler",
        "storageclass": "storage_class", "sc": "storage_class",
        "volumeattachment": "volume_attachment", "va": "volume_attachment",
        # Node deletion is generally discouraged/complex, omitted for safety
    }

    canonical_type = resource_map.get(resource_type)
    if not canonical_type:
        supported_types = ", ".join(sorted(resource_map.keys()))
        return f"❌ Unknown or unsupported resource type for deletion: '{resource_type}'. Supported: {supported_types}"

    try:
        v1 = client.CoreV1Api()
        apps_v1 = client.AppsV1Api()
        batch_v1 = client.BatchV1Api()
        networking_v1 = client.NetworkingV1Api()
        rbac_v1 = client.RbacAuthorizationV1Api()
        autoscaling_v2 = client.AutoscalingV2Api()
        storage_v1 = client.StorageV1Api()

        delete_func = None
        is_namespaced = True
        kwargs = {"name": resource_name}

        # Determine the correct delete function and arguments
        # CoreV1
        if canonical_type == "pod": delete_func = v1.delete_namespaced_pod; kwargs["namespace"] = target_namespace
        elif canonical_type == "service": delete_func = v1.delete_namespaced_service; kwargs["namespace"] = target_namespace
        elif canonical_type == "config_map": delete_func = v1.delete_namespaced_config_map; kwargs["namespace"] = target_namespace
        elif canonical_type == "secret": delete_func = v1.delete_namespaced_secret; kwargs["namespace"] = target_namespace
        elif canonical_type == "persistent_volume_claim": delete_func = v1.delete_namespaced_persistent_volume_claim; kwargs["namespace"] = target_namespace
        elif canonical_type == "persistent_volume": delete_func, is_namespaced = v1.delete_persistent_volume, False
        elif canonical_type == "namespace": delete_func, is_namespaced = v1.delete_namespace, False
        elif canonical_type == "service_account": delete_func = v1.delete_namespaced_service_account; kwargs["namespace"] = target_namespace
        # AppsV1
        elif canonical_type == "deployment": delete_func = apps_v1.delete_namespaced_deployment; kwargs["namespace"] = target_namespace
        elif canonical_type == "stateful_set": delete_func = apps_v1.delete_namespaced_stateful_set; kwargs["namespace"] = target_namespace
        elif canonical_type == "daemon_set": delete_func = apps_v1.delete_namespaced_daemon_set; kwargs["namespace"] = target_namespace
        elif canonical_type == "replica_set": delete_func = apps_v1.delete_namespaced_replica_set; kwargs["namespace"] = target_namespace
        # BatchV1
        elif canonical_type == "job": delete_func = batch_v1.delete_namespaced_job; kwargs["namespace"] = target_namespace
        elif canonical_type == "cron_job": delete_func = batch_v1.delete_namespaced_cron_job; kwargs["namespace"] = target_namespace
        # NetworkingV1
        elif canonical_type == "ingress": delete_func = networking_v1.delete_namespaced_ingress; kwargs["namespace"] = target_namespace
        elif canonical_type == "network_policy": delete_func = networking_v1.delete_namespaced_network_policy; kwargs["namespace"] = target_namespace
        # RbacAuthorizationV1
        elif canonical_type == "role": delete_func = rbac_v1.delete_namespaced_role; kwargs["namespace"] = target_namespace
        elif canonical_type == "role_binding": delete_func = rbac_v1.delete_namespaced_role_binding; kwargs["namespace"] = target_namespace
        elif canonical_type == "cluster_role": delete_func, is_namespaced = rbac_v1.delete_cluster_role, False
        elif canonical_type == "cluster_role_binding": delete_func, is_namespaced = rbac_v1.delete_cluster_role_binding, False
        # AutoscalingV2
        elif canonical_type == "horizontal_pod_autoscaler": delete_func = autoscaling_v2.delete_namespaced_horizontal_pod_autoscaler; kwargs["namespace"] = target_namespace
        # StorageV1
        elif canonical_type == "storage_class": delete_func, is_namespaced = storage_v1.delete_storage_class, False
        elif canonical_type == "volume_attachment": delete_func, is_namespaced = storage_v1.delete_volume_attachment, False

        if not delete_func:
            return f"❌ Internal error: No delete function found for '{canonical_type}'."

        # Add common delete options
        delete_options = client.V1DeleteOptions()
        # Propagation policy: Foreground waits for dependents, Background deletes immediately
        delete_options.propagation_policy = "Foreground" # Default to safer foreground deletion
        if grace_period >= 0:
            delete_options.grace_period_seconds = grace_period
        if force:
            delete_options.grace_period_seconds = 0 # Force implies immediate

        kwargs["body"] = delete_options
        kwargs["_request_timeout"] = 60 # Timeout for delete operation

        # Call the delete function
        delete_func(**kwargs)

        status = "force deleted" if force else "deleted"
        ns_prefix = f"in namespace '{target_namespace}' " if is_namespaced else ""
        return f"✓ {resource_type} '{resource_name}' {ns_prefix}{status}."

    except ApiException as e:
        if e.status == 404:
            ns_prefix = f"in namespace '{target_namespace}' " if is_namespaced else ""
            return f"⚠ {resource_type} '{resource_name}' {ns_prefix}not found."
        return f"✗ API error deleting {resource_type} '{resource_name}': {e.status} {e.reason}"
    except Exception as e:
        return f"✗ Unexpected error deleting resource: {e}"

# ============================================================================
# NEW HELM TOOLS - Add these to the END of your k8s_mcp_server.py
# ============================================================================

# Add these imports at the TOP of your file
import sys
import os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

#from internal.helm.deployer import SmartHelmDeployer, DeploymentResult
#from internal.helm.analyzer import HelmChartAnalyzer
#from internal.helm.monitor import DeploymentMonitor
#from internal.workspace.manager import WorkspaceManager

##
### Initialize Helm components (add after your existing k8s client init)
#helm_deployer = SmartHelmDeployer()
#workspace_manager = WorkspaceManager()
#deployment_monitor = DeploymentMonitor()


# ============================================================================
# HELM MANAGEMENT TOOLS
# ============================================================================

@mcp.tool()
async def helm_smart_install(
    chart: str,
    release_name: str,
    namespace: str = "default",
    repo_url: str = "",
    custom_values: dict = {}
) -> str:
    """
    Intelligent Helm installation with automatic prerequisite detection.
    
    This tool:
    1. Pulls the chart
    2. Analyzes for prerequisites (secrets, PVCs, dependencies)
    3. Automatically creates required resources
    4. Installs with custom values
    5. Monitors deployment health
    6. Returns detailed status
    
    Args:
        chart: Chart identifier (e.g., "bitnami/nginx", "apache-airflow/airflow")
        release_name: Name for the Helm release (e.g., "my-nginx")
        namespace: Kubernetes namespace (default: "default")
        repo_url: Optional Helm repository URL if not already added
        custom_values: Dictionary of custom values to override
    
    Returns:
        JSON string with deployment result including:
        - Success status
        - Prerequisites created
        - Pod status
        - Error details if failed
    
    Example:
        helm_smart_install(
            chart="bitnami/postgresql",
            release_name="my-db",
            namespace="production",
            custom_values={"auth": {"password": "secretpass"}}
        )
    """
    try:
        result = await helm_deployer.deploy_chart(
            chart=chart,
            release_name=release_name,
            namespace=namespace,
            repo_url=repo_url if repo_url else None,
            user_values=custom_values,
            auto_prerequisites=True
        )
        
        return json.dumps(result.to_dict(), indent=2)
    
    except Exception as e:
        return json.dumps({
            "success": False,
            "error": str(e),
            "message": f"Failed to deploy {chart}: {str(e)}"
        })


@mcp.tool()
async def helm_upgrade(
    release_name: str,
    namespace: str,
    custom_values: dict = {}
) -> str:
    """
    Upgrade an existing Helm release with new values.
    
    Args:
        release_name: Name of the installed release
        namespace: Kubernetes namespace
        custom_values: New values to apply (will be merged with existing)
    
    Returns:
        JSON string with upgrade result
    
    Example:
        helm_upgrade(
            release_name="my-nginx",
            namespace="default",
            custom_values={"replicaCount": 5}
        )
    """
    try:
        result = helm_deployer.helm_upgrade(
            release_name=release_name,
            namespace=namespace,
            user_values=custom_values if custom_values else None
        )
        
        return json.dumps(result.to_dict(), indent=2)
    
    except Exception as e:
        return json.dumps({
            "success": False,
            "error": str(e)
        })


@mcp.tool()
async def helm_list(namespace: str = "") -> str:
    """
    List all installed Helm releases.
    
    Args:
        namespace: Specific namespace (empty string = all namespaces)
    
    Returns:
        JSON array of releases with name, namespace, status, chart, version
    
    Example:
        helm_list()  # All namespaces
        helm_list(namespace="production")  # Specific namespace
    """
    try:
        releases = helm_deployer.helm_list(
            namespace=namespace if namespace else None
        )
        
        return json.dumps(releases, indent=2)
    
    except Exception as e:
        return json.dumps({
            "error": str(e),
            "releases": []
        })


@mcp.tool()
async def helm_get_values(release_name: str) -> str:
    """
    Get current values for an installed Helm release.
    
    Args:
        release_name: Name of the release
    
    Returns:
        JSON string of current values.yaml content
    
    Example:
        helm_get_values(release_name="my-nginx")
    """
    try:
        values = workspace_manager.get_values(release_name)
        return json.dumps(values, indent=2)
    
    except FileNotFoundError:
        return json.dumps({
            "error": f"Release {release_name} not found in local workspace",
            "hint": "Chart must be installed via helm_smart_install first"
        })
    except Exception as e:
        return json.dumps({"error": str(e)})


@mcp.tool()
async def helm_rollback(
    release_name: str,
    namespace: str,
    revision: int = 0
) -> str:
    """
    Rollback a Helm release to a previous revision.
    
    Args:
        release_name: Name of the release
        namespace: Kubernetes namespace
        revision: Specific revision number (0 = previous revision)
    
    Returns:
        JSON string with rollback result
    
    Example:
        helm_rollback(release_name="my-nginx", namespace="default")
    """
    try:
        result = helm_deployer.helm_rollback(
            release_name=release_name,
            namespace=namespace,
            revision=revision
        )
        
        return json.dumps(result.to_dict(), indent=2)
    
    except Exception as e:
        return json.dumps({
            "success": False,
            "error": str(e)
        })


@mcp.tool()
async def analyze_chart_requirements(chart: str) -> str:
    """
    Analyze a Helm chart WITHOUT installing it.
    Returns prerequisites that would be needed.
    
    Args:
        chart: Chart identifier (e.g., "bitnami/postgresql")
    
    Returns:
        JSON with detected:
        - Secrets needed
        - PVCs required
        - Dependencies
        - RBAC requirements
    
    Example:
        analyze_chart_requirements(chart="apache-airflow/airflow")
    """
    try:
        # Pull chart to temp location
        import tempfile
        import subprocess
        
        temp_dir = tempfile.mkdtemp(prefix="ks-ai-analysis-")
        subprocess.run(
            ["helm", "pull", chart, "--untar", "--untardir", temp_dir],
            check=True,
            capture_output=True
        )
        
        # Find extracted chart
        chart_dirs = [d for d in os.listdir(temp_dir) if os.path.isdir(os.path.join(temp_dir, d))]
        chart_path = os.path.join(temp_dir, chart_dirs[0])
        
        # Analyze
        analyzer = HelmChartAnalyzer(chart_path)
        prereqs = analyzer.detect_prerequisites()
        
        return json.dumps(prereqs.to_dict(), indent=2)
    
    except Exception as e:
        return json.dumps({
            "error": str(e),
            "message": "Could not analyze chart"
        })
# ============================================================================
# HELM REPOSITORY MANAGEMENT
# ============================================================================

@mcp.tool()
async def helm_repo_add(
    repo_name: str,
    repo_url: str
) -> str:
    """
    Add a Helm chart repository.
    
    Common repositories:
    - bitnami: https://charts.bitnami.com/bitnami
    - stable: https://charts.helm.sh/stable
    - jetstack: https://charts.jetstack.io
    
    Args:
        repo_name: Name for the repository (e.g., "bitnami")
        repo_url: URL of the repository
    
    Example:
        helm_repo_add("bitnami", "https://charts.bitnami.com/bitnami")
    """
    try:
        # Add repository
        result = subprocess.run(
            ["helm", "repo", "add", repo_name, repo_url],
            capture_output=True,
            text=True,
            timeout=30
        )
        
        # Check if already exists
        if "already exists" in result.stderr.lower():
            output = f"Repository '{repo_name}' already exists.\n"
        elif result.returncode != 0:
            return f"❌ Error adding repository:\n{result.stderr}"
        else:
            output = f"✓ Added repository '{repo_name}' ({repo_url})\n"
        
        # Update repos
        update_result = subprocess.run(
            ["helm", "repo", "update"],
            capture_output=True,
            text=True,
            timeout=60
        )
        
        if update_result.returncode == 0:
            output += "✓ Repository list updated successfully"
        else:
            output += f"\n⚠️  Warning: Repo update had issues:\n{update_result.stderr}"
        
        return output
    
    except subprocess.TimeoutExpired:
        return "❌ Timeout: helm repo add took too long"
    except FileNotFoundError:
        return "❌ Error: 'helm' command not found. Is Helm installed?"
    except Exception as e:
        return f"❌ Error: {str(e)}"


@mcp.tool()
async def helm_repo_list() -> str:
    """
    List all configured Helm repositories.
    
    Example:
        helm_repo_list()
    """
    try:
        result = subprocess.run(
            ["helm", "repo", "list"],
            capture_output=True,
            text=True,
            timeout=10
        )
        
        if result.returncode != 0:
            if "no repositories" in result.stderr.lower():
                return "No Helm repositories configured.\n\nTo add a repository, use helm_repo_add."
            return f"❌ Error listing repositories:\n{result.stderr}"
        
        if not result.stdout.strip():
            return "No Helm repositories configured."
        
        return f"Configured Helm Repositories:\n\n{result.stdout}"
    
    except FileNotFoundError:
        return "❌ Error: 'helm' command not found. Is Helm installed?"
    except Exception as e:
        return f"❌ Error: {str(e)}"


@mcp.tool()
async def helm_repo_update() -> str:
    """
    Update all Helm repositories to fetch latest chart information.
    
    Example:
        helm_repo_update()
    """
    try:
        result = subprocess.run(
            ["helm", "repo", "update"],
            capture_output=True,
            text=True,
            timeout=60
        )
        
        if result.returncode == 0:
            return f"✓ All Helm repositories updated successfully\n\n{result.stdout}"
        else:
            return f"❌ Error updating repositories:\n{result.stderr}"
    
    except subprocess.TimeoutExpired:
        return "❌ Timeout: helm repo update took too long"
    except FileNotFoundError:
        return "❌ Error: 'helm' command not found"
    except Exception as e:
        return f"❌ Error: {str(e)}"


@mcp.tool()
async def helm_search_repo(
    keyword: str
) -> str:
    """
    Search for Helm charts across all repositories.
    
    Args:
        keyword: Chart name or keyword to search
    
    Example:
        helm_search_repo("nginx")
        helm_search_repo("postgresql")
    """
    try:
        result = subprocess.run(
            ["helm", "search", "repo", keyword],
            capture_output=True,
            text=True,
            timeout=30
        )
        
        if result.returncode == 0:
            if result.stdout.strip():
                return f"Search results for '{keyword}':\n\n{result.stdout}"
            else:
                return f"No charts found matching '{keyword}'"
        else:
            return f"❌ Error searching charts:\n{result.stderr}"
    
    except subprocess.TimeoutExpired:
        return "❌ Timeout: helm search took too long"
    except Exception as e:
        return f"❌ Error: {str(e)}"


# ============================================================================
# INTELLIGENT DEBUGGING TOOLS
# ============================================================================

@mcp.tool()
async def diagnose_pod_failure(
    pod_name: str,
    namespace: str
) -> str:
    """
    Diagnose why a pod is failing.
    Extracts ONLY error snippets (not full logs) for AI analysis.
    
    Args:
        pod_name: Name of the failing pod
        namespace: Kubernetes namespace
    
    Returns:
        JSON with:
        - Pod status
        - Error snippet (last 50 lines, error keywords only)
        - Recent events
        - Restart count
    
    Example:
        diagnose_pod_failure(pod_name="nginx-abc123", namespace="default")
    """
    try:
        # Get pod object
        pods = deployment_monitor._get_release_pods("", namespace)
        target_pod = None
        
        for pod in pods:
            if pod.metadata.name == pod_name:
                target_pod = pod
                break
        
        if not target_pod:
            return json.dumps({
                "error": f"Pod {pod_name} not found in namespace {namespace}"
            })
        
        # Create failure info
        failed_pod = deployment_monitor._create_failed_pod_info(target_pod, namespace)
        
        # Get events
        events = deployment_monitor.get_pod_events(pod_name, namespace)
        
        diagnosis = {
            "pod_name": pod_name,
            "namespace": namespace,
            "status": failed_pod.status,
            "reason": failed_pod.reason,
            "restart_count": failed_pod.restart_count,
            "error_snippet": failed_pod.error_snippet,
            "recent_events": events
        }
        
        return json.dumps(diagnosis, indent=2)
    
    except Exception as e:
        return json.dumps({
            "error": str(e),
            "pod_name": pod_name
        })


@mcp.tool()
async def get_deployment_status(
    release_name: str,
    namespace: str
) -> str:
    """
    Get real-time deployment health status.
    Returns pod states WITHOUT full logs (efficient).
    
    Args:
        release_name: Helm release name
        namespace: Kubernetes namespace
    
    Returns:
        JSON with:
        - Overall health (all_ready: bool)
        - Total/ready pod counts
        - Failed pods with error snippets
        - Healthy pods status
    
    Example:
        get_deployment_status(release_name="my-app", namespace="production")
    """
    try:
        status = deployment_monitor.get_deployment_status(release_name, namespace)
        return json.dumps(status.to_dict(), indent=2)
    
    except Exception as e:
        return json.dumps({
            "error": str(e),
            "release_name": release_name
        })


# ============================================================================
# CONFIGURATION GUIDANCE TOOL
# ============================================================================

@mcp.tool()
async def guide_values_modification(
    release_name: str,
    user_request: str
) -> str:
    """
    Provide interactive guidance for modifying Helm values.
    Use this when user asks "how do I configure X" or "I want to use my own database".
    
    Args:
        release_name: Name of the installed release
        user_request: What the user wants to configure (e.g., "use my own PostgreSQL")
    
    Returns:
        JSON with:
        - Current values
        - File path to modify
        - Recommendations based on request
    
    Example:
        guide_values_modification(
            release_name="airflow-prod",
            user_request="connect to my external PostgreSQL database"
        )
    """
    try:
        # Get current values
        values = workspace_manager.get_values(release_name)
        values_path = workspace_manager.get_current_values_path(release_name)
        
        return json.dumps({
            "release_name": release_name,
            "values_file_path": values_path,
            "current_values": values,
            "user_request": user_request,
            "hint": "AI should analyze values and provide step-by-step markdown guide"
        }, indent=2)
    
    except Exception as e:
        return json.dumps({
            "error": str(e),
            "release_name": release_name
        })



def main():
    """Initialize and run the MCP server with streamable HTTP transport."""
    print("🚀 Starting K8s MCP Server (The Hands)...")
    print("   This server exposes Kubernetes tools to the AI.")
    print("\n📋 Generic Tools:")
    print("  - list_resources: List any common resource type (pod, deploy, svc, sc, etc.)")
    print("  - delete_resource: Delete any common resource type")
    print("  - apply_yaml: Apply YAML content to cluster (uses server-side apply)")
    print("\n🔧 Resource-Specific Tools:")
    print("  - describe_pod, get_pod_status, get_pod_logs, exec_in_pod")
    print("  - scale_deployment, rollout_restart_deployment")
    print("  - cordon_node, uncordon_node, get_events")
    print("  - patch_pod, patch_deployment, patch_storageclass")
    print("  - create_namespace")
    print("\n🔨 YAML Generation Tools:")
    print("  - generate_deployment_yaml, generate_service_yaml, generate_configmap_yaml")
    print("  - generate_secret_yaml, generate_ingress_yaml, generate_pvc_yaml")
    print("  - generate_hpa_yaml, generate_job_yaml, generate_cronjob_yaml, generate_statefulset_yaml")
    # Removed less common types for brevity
    # print("\n📊 Supported resource types for list/delete:")
    # print("  pod, deploy, svc, cm, secret, ing, job, cj, pvc, hpa, sts, ds")
    # print("  role, rb, cr, crb, node, ns, sa, sc, va, event, netpol")
    print("\n🔗 Server will be available at http://localhost:8000")
    print("🔗 SSE endpoint: http://localhost:8000/sse")

    import sys
    if len(sys.argv) > 1 and "--transport" in sys.argv and "stdio" in sys.argv:
        mcp.run(transport="stdio")
    else:
        mcp.run(transport="sse")


if __name__ == "__main__":
    main()

