from fastapi import APIRouter, HTTPException
from fastapi.responses import StreamingResponse
from app.models.chat import ChatRequest, ChatResponse
from app.services.chat_service import ChatService
from pydantic import BaseModel
import json
import asyncio

router = APIRouter(tags=["chat"])

# Global chat service (we'll inject this properly later)
chat_service: ChatService = None


class TUIChatRequest(BaseModel):
    message: str


def generate_kubectl_command(tool_name: str, args: dict) -> str:
    """Generate equivalent kubectl command from tool name and arguments."""
    
    ns = args.get('namespace', 'default')
    all_ns = args.get('all_namespaces', False)
    
    # Map tool names to kubectl commands
    if tool_name == 'list_pods':
        return f"kubectl get pods{' -A' if all_ns else f' -n {ns}'}"
    elif tool_name == 'list_namespaces':
        return "kubectl get namespaces"
    elif tool_name == 'list_deployments':
        return f"kubectl get deployments{' -A' if all_ns else f' -n {ns}'}"
    elif tool_name == 'list_services':
        return f"kubectl get services{' -A' if all_ns else f' -n {ns}'}"
    elif tool_name == 'list_nodes':
        return "kubectl get nodes"
    elif tool_name == 'get_pod_logs':
        cmd = f"kubectl logs {args.get('pod_name', 'POD')} -n {ns}"
        if args.get('tail_lines'):
            cmd += f" --tail={args.get('tail_lines')}"
        if args.get('container'):
            cmd += f" -c {args.get('container')}"
        if args.get('previous'):
            cmd += " --previous"
        return cmd
    elif tool_name == 'get_pod_status':
        return f"kubectl get pod {args.get('pod_name', 'POD')} -n {ns} -o wide"
    elif tool_name == 'describe_pod':
        return f"kubectl describe pod {args.get('pod_name', 'POD')} -n {ns}"
    elif tool_name == 'delete_pod':
        cmd = f"kubectl delete pod {args.get('pod_name', 'POD')} -n {ns}"
        if args.get('force'):
            cmd += " --force --grace-period=0"
        return cmd
    elif tool_name == 'scale_deployment':
        return f"kubectl scale deployment/{args.get('deployment', 'DEPLOYMENT')} -n {ns} --replicas={args.get('replicas', 1)}"
    elif tool_name == 'rollout_restart_deployment':
        return f"kubectl rollout restart deployment/{args.get('deployment', 'DEPLOYMENT')} -n {ns}"
    elif tool_name == 'exec_in_pod':
        cmd = f"kubectl exec -it {args.get('pod_name', 'POD')} -n {ns}"
        if args.get('container'):
            cmd += f" -c {args.get('container')}"
        if args.get('command'):
            cmd += f" -- {' '.join(args.get('command', ['sh']))}"
        return cmd
    elif tool_name == 'get_events':
        return f"kubectl get events -n {ns}"
    elif tool_name == 'create_namespace':
        return f"kubectl create namespace {args.get('name', 'NAMESPACE')}"
    elif tool_name == 'delete_namespace':
        return f"kubectl delete namespace {args.get('name', 'NAMESPACE')}"
    elif tool_name == 'list_configmaps':
        return f"kubectl get configmaps -n {ns}"
    elif tool_name == 'list_secrets':
        return f"kubectl get secrets -n {ns}"
    elif tool_name == 'get_deployment_status':
        return f"kubectl rollout status deployment/{args.get('deployment_name', 'DEPLOYMENT')} -n {ns}"
    elif tool_name == 'cordon_node':
        return f"kubectl cordon {args.get('node_name', 'NODE')}"
    elif tool_name == 'uncordon_node':
        return f"kubectl uncordon {args.get('node_name', 'NODE')}"
    elif tool_name == 'describe_node':
        return f"kubectl describe node {args.get('node_name', 'NODE')}"
    else:
        # Fallback: generic command representation
        return f"kubectl {tool_name.replace('_', '-')}"


# TUI-compatible /chat endpoint with SSE streaming
@router.post("/chat")
async def tui_chat(request: TUIChatRequest):
    """Send a message and get SSE streaming response for TUI"""
    if not chat_service:
        raise HTTPException(status_code=500, detail="Chat service not initialized")
    
    async def generate_sse():
        try:
            # Send acknowledgment
            yield f"data: {json.dumps({'type': 'ack', 'content': ''})}\n\n"
            
            # Use the streaming method for proper tool call handling
            full_response = ""
            tool_results = []
            
            async for event in chat_service.process_message_stream(request.message, None):
                event_type = event.get('type', '')
                event_data = event.get('data', {})
                
                if event_type == 'text':
                    # Accumulate text chunks
                    text_chunk = event_data.get('text', '')
                    full_response += text_chunk
                
                elif event_type == 'thinking':
                    # Send thinking indicator
                    yield f"data: {json.dumps({'type': 'thinking', 'content': 'Analyzing request...'})}\n\n"
                
                elif event_type == 'tool_call_start':
                    # Tool execution started - generate kubectl command
                    tool_name = event_data.get('tool_name', '')
                    tool_args = event_data.get('arguments', {})
                    kubectl_cmd = generate_kubectl_command(tool_name, tool_args)
                    
                    # Send the kubectl command to TUI
                    yield f"data: {json.dumps({'type': 'command', 'content': kubectl_cmd})}\n\n"
                
                elif event_type == 'tool_call_end':
                    # Tool execution completed
                    tool_name = event_data.get('tool_name', '')
                    result = event_data.get('result', '')
                    status = event_data.get('status', '')
                    tool_results.append({
                        'name': tool_name,
                        'result': result,
                        'status': status
                    })
                
                elif event_type == 'error':
                    error_msg = event_data.get('error', 'Unknown error')
                    yield f"data: {json.dumps({'type': 'error', 'content': error_msg})}\n\n"
                    return
            
            # Build final response
            if full_response:
                # Send the AI's text response
                yield f"data: {json.dumps({'type': 'ai_response', 'content': full_response, 'done': False})}\n\n"
            elif tool_results:
                # If no text but we have tool results, format them
                response_parts = []
                for tr in tool_results:
                    response_parts.append(f"**{tr['name']}**:\n{tr['result']}")
                combined = "\n\n".join(response_parts)
                yield f"data: {json.dumps({'type': 'ai_response', 'content': combined, 'done': False})}\n\n"
            else:
                yield f"data: {json.dumps({'type': 'ai_response', 'content': 'No response generated', 'done': False})}\n\n"
            
            # Send done signal
            yield f"data: {json.dumps({'type': 'ai_response', 'content': '', 'done': True})}\n\n"
            
        except Exception as e:
            import traceback
            traceback.print_exc()
            yield f"data: {json.dumps({'type': 'error', 'content': str(e)})}\n\n"
    
    return StreamingResponse(
        generate_sse(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
        }
    )


# Clear history endpoint for TUI
@router.post("/clear-history")
async def clear_history():
    """Clear all conversation history"""
    if chat_service:
        chat_service.conversations = {}
    return {"status": "ok", "message": "History cleared"}