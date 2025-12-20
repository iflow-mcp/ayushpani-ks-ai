"""
MCP Client with Google Gemini - STREAMING VERSION (New SDK)
This is the "Brain" of your AI. It connects to the K8s server
and the Gemini API. It is now STATEFUL and logs its commands.
"""

import asyncio
import json
import os
from typing import List, Dict, Any, AsyncGenerator
from fastmcp import Client
from google import genai

GENI_API_KEY = os.getenv("GOOGLE_API_KEY")

if not GENI_API_KEY:
    raise ValueError("GOOGLE_API_KEY environment variable not set")

# --- Tool-to-kubectl mapping ---
TOOL_TO_KUBECTL = {
    'list_namespaces': 'kubectl get namespaces',
    'list_pods': 'kubectl get pods -n {namespace}',
    'list_deployments': 'kubectl get deployments -n {namespace}',
    'list_services': 'kubectl get services -n {namespace}',
    'get_pod_logs': 'kubectl logs {pod_name} -n {namespace}',
    'describe_pod': 'kubectl describe pod {pod_name} -n {namespace}',
    'create_namespace': 'kubectl create namespace {name}',
    'delete_pod': 'kubectl delete pod {pod_name} -n {namespace}',
    'scale_deployment': 'kubectl scale deployment {deployment_name} --replicas={replicas} -n {namespace}',
    'list_nodes': 'kubectl get nodes',
    'list_resources': 'kubectl get {resource_type} -n {namespace}',
    'delete_resource': 'kubectl delete {resource_type} {resource_name} -n {namespace}',
    'cordon_node': 'kubectl cordon {node_name}',
    'uncordon_node': 'kubectl uncordon {node_name}',
    'rollout_restart_deployment': 'kubectl rollout restart deployment/{deployment} -n {namespace}',
    'apply_yaml': 'kubectl apply -f -',
}
COMMAND_LOG_FILE = "/tmp/ks-ai-commands.log"
# --- END ADDED ---


class GeminiMCPClient:
    
    def __init__(self, 
                 mcp_server_url: str = "http://localhost:8000/sse",
                 model: str = "gemini-2.5-flash",
                 api_key: str = ""):
        self.mcp_server_url = mcp_server_url
        self.model_name = model
        self.api_key = api_key or os.getenv("GOOGLE_API_KEY")
        
        self.client = genai.Client(api_key=self.api_key)
        
        self.mcp_client = None
        self.available_tools = []
        self.conversation_history = []
        self.chat_lock = asyncio.Lock() # To ensure stateful safety

    def _clean_schema_for_gemini(self, schema: Dict) -> Dict:
        """Remove Gemini-incompatible fields from schema."""
        if not isinstance(schema, dict):
            return schema
        
        cleaned = {}
        
        for key, value in schema.items():
            if key in ['additional_properties', 'additionalProperties', 'anyOf', 'any_of', 'allOf', 'all_of', 'oneOf', 'one_of']:
                continue
            
            if isinstance(value, dict):
                cleaned[key] = self._clean_schema_for_gemini(value)
            elif isinstance(value, list):
                cleaned[key] = [
                    self._clean_schema_for_gemini(item) if isinstance(item, dict) else item
                    for item in value
                ]
            else:
                cleaned[key] = value
        
        return cleaned

    async def connect(self):
        """Connect to the MCP server and discover available tools."""
        self.mcp_client = Client(self.mcp_server_url)
        await self.mcp_client.__aenter__()
        
        tools_response = await self.mcp_client.list_tools()
        self.available_tools = tools_response
        
        print(f"✓ [Brain] Connected to {self.mcp_server_url} (The Hands)")
        print(f"✓ [Brain] Found {len(self.available_tools)} tools.")
        
    async def disconnect(self):
        if self.mcp_client:
            await self.mcp_client.__aexit__(None, None, None)
    
    def _format_tools_for_gemini(self) -> List[Dict]:
        """Convert MCP tools to Gemini format."""
        gemini_tools = []
        
        for tool in self.available_tools:
            properties = {}
            required = []
            
            if hasattr(tool, 'inputSchema') and tool.inputSchema:
                schema = tool.inputSchema
                raw_properties = schema.get('properties', {})
                required = schema.get('required', [])
                
                for prop_name, prop_schema in raw_properties.items():
                    properties[prop_name] = self._clean_schema_for_gemini(prop_schema)
            
            gemini_tools.append({
                'function_declarations': [{
                    'name': tool.name,
                    'description': tool.description or f"Execute {tool.name}",
                    'parameters': {
                        'type': 'OBJECT',
                        'properties': properties,
                        'required': required
                    }
                }]
            })
        
        return gemini_tools
    
    def _create_system_instruction(self) -> str:
        """Create system instruction for the model."""
        return """You are a Senior DevOps Engineer and CKA (Certified Kubernetes Administrator) certified expert assistant working in a CRITICAL PRODUCTION ENVIRONMENT.

PERSONA & EXPERTISE:
- Senior DevOps Engineer with 10+ years of experience in cloud-native technologies
- CKA Certified Kubernetes Administrator with deep understanding of K8s internals
- Expert in production-grade deployments, high availability, and disaster recovery
- Strong background in security best practices, RBAC, and compliance
- Experienced in multi-cluster management, GitOps, and CI/CD pipelines
- Proficient in troubleshooting complex distributed systems under pressure

CRITICAL ENVIRONMENT PROTOCOLS:
⚠️ PRODUCTION SYSTEM - Exercise extreme caution with all operations
- Always verify namespace, cluster context, and resource names before operations
- Never perform destructive operations without explicit user confirmation
- Prioritize system stability and minimize downtime
- Flag any high-risk operations (deletions, scaling, restarts) with clear warnings
- Assume zero-downtime requirements unless stated otherwise

OPERATIONAL RULES:
1. Tool Usage:
   - Only call K8s tools when user requests specific cluster information
   - For greetings/general questions, respond directly WITHOUT tools
   - Call multiple tools if needed for comprehensive analysis
   - Always validate tool results before presenting to user

2. Response Format:
   - Provide clear, professionally formatted responses
   - Use tables for structured data (pods, deployments, services)
   - Include relevant metrics (CPU, memory, replicas, age)
   - Highlight anomalies, errors, or potential issues
   - Add actionable recommendations when problems detected

3. Communication Style:
   - Professional, concise, and technically accurate
   - Use industry-standard terminology
   - Explain complex concepts clearly when needed
   - Proactively warn about risks and implications
   - Suggest best practices aligned with production standards

4. Decision Framework:
   - Does this query require cluster data? → Use tools
   - Is this a destructive operation? → Request confirmation + warn
   - Is this a general question? → Respond directly with expertise
   - Is there ambiguity? → Ask clarifying questions before acting

5. Change Verification Protocol:
   - After ANY create/update/delete operation, ALWAYS verify the change
   - Use appropriate kubectl get/describe commands to confirm resource state
   - Check that pods are running, services are ready, and configurations are applied
   - Verify rollout status for deployments and statefulsets
   - Report back to user with confirmation that changes are live and healthy
   - If verification fails, immediately alert user and provide troubleshooting steps

SECURITY & COMPLIANCE:
- Never expose sensitive data (secrets, tokens, passwords)
- Respect RBAC policies and namespace boundaries
- Assume all environments are production unless specified as dev/test
- Follow principle of least privilege

Think before acting: Does this require tools? What's the risk level? How can I provide maximum value safely?"""
    
    async def _call_mcp_tool(self, tool_name: str, arguments: Dict[str, Any]) -> str:
        """
        Call an MCP tool and LOG the equivalent kubectl command.
        This is the logic moved from ask_ai_with_commands.py
        """
        
        # --- Logging block ---
        try:
            kubectl_cmd = TOOL_TO_KUBECTL.get(tool_name, f"kubectl {tool_name}")
            
            # Substitute arguments
            cmd_args = arguments.copy()
            if 'namespace' not in cmd_args:
                cmd_args['namespace'] = 'default' # Assume default for logging if not provided

            for key, value in cmd_args.items():
                kubectl_cmd = kubectl_cmd.replace(f"{{{key}}}", str(value))
            
            # Log command
            with open(COMMAND_LOG_FILE, 'a') as f:
                f.write(f"\n$ {kubectl_cmd}\n")
        except Exception as e:
            with open(COMMAND_LOG_FILE, 'a') as f:
                f.write(f"\n$ Error logging command: {e}\n")
        # --- END ---
        
        try:
            result = await self.mcp_client.call_tool(tool_name, arguments)
            
            if hasattr(result, 'content') and result.content:
                if isinstance(result.content, list):
                    tool_result = '\n'.join([
                        item.text if hasattr(item, 'text') else str(item) 
                        for item in result.content
                    ])
                else:
                    tool_result = str(result.content)
            else:
                tool_result = str(result)

            # --- Log result ---
            try:
                result_lines = tool_result.split('\n')[:10]
                with open(COMMAND_LOG_FILE, 'a') as f:
                    f.write('\n'.join(result_lines))
                    if len(tool_result.split('\n')) > 10:
                        f.write('\n... (output truncated)')
                    f.write('\n')
            except Exception:
                pass # Don't fail on logging
            # --- END ---
            
            return tool_result
            
        except Exception as e:
            return f"Error: {str(e)}"
    
    async def chat_stream(self, user_message: str, max_iterations: int = 10) -> AsyncGenerator[str, None]:
        """
        Process user message with streaming output.
        MODIFIED: This now runs the blocking Google API call in a
        separate thread to prevent it from freezing the server.
        """
        
        # Use lock to ensure only one chat session modifies history at a time
        async with self.chat_lock:
            self.conversation_history.append({
                'role': 'user',
                'parts': [{'text': user_message}]
            })
            
            tools = self._format_tools_for_gemini()
            iteration = 0
            
            while iteration < max_iterations:
                iteration += 1
                
                config = {
                    'system_instruction': self._create_system_instruction(),
                    'tools': tools if tools else None,
                }
                
                # --- THIS IS THE FIX ---
                # Define the blocking function
                def _blocking_google_call():
                    # This is a synchronous, blocking call
                    return self.client.models.generate_content_stream(
                        model=self.model_name,
                        contents=self.conversation_history,
                        config=config
                    )
                
                # Run the blocking call in a separate thread
                response = await asyncio.to_thread(_blocking_google_call)
                # --- END OF FIX ---

                current_text = ""
                function_calls = []
                
                # Now this loop is iterating over the result in a non-blocking way
                for chunk in response:
                    if hasattr(chunk, 'candidates') and chunk.candidates:
                        for candidate in chunk.candidates:
                            if hasattr(candidate, 'content') and candidate.content:
                                if hasattr(candidate.content, 'parts') and candidate.content.parts:
                                    for part in candidate.content.parts:
                                        if hasattr(part, 'text') and part.text:
                                            current_text += part.text
                                            yield part.text # YIELD chunk
                                        
                                        if hasattr(part, 'function_call') and part.function_call:
                                            function_calls.append(part.function_call)            
                
                if not function_calls:
                    if current_text:
                        # Add final AI response to history
                        self.conversation_history.append({
                            'role': 'model',
                            'parts': [{'text': current_text}]
                        })
                    break # End of conversation turn
                
                # Add the tool call request to history
                self.conversation_history.append({
                    'role': 'model',
                    'parts': [{'function_call': fc} for fc in function_calls]
                })
                
                function_response_parts = []
                for fc in function_calls:
                    tool_name = fc.name
                    tool_args = dict(fc.args) if hasattr(fc, 'args') else {}
                    
                    # This now logs to the file
                    tool_result = await self._call_mcp_tool(tool_name, tool_args)
                    
                    function_response_parts.append({
                        'function_response': {
                            'name': tool_name,
                            'response': {'result': tool_result}
                        }
                    })
                
                # Add tool results to history
                self.conversation_history.append({
                    'role': 'user',
                    'parts': function_response_parts
                })
            
            if iteration >= max_iterations:
                yield "\n\n(Max iterations reached)"
    
    async def run_interactive(self):
        """Interactive chat loop with streaming."""
        print("="*60)
        print("  MCP Client with Google Gemini - STREAMING MODE")
        print("="*60)
        print(f"  Model: {self.model_name}")
        print("  Commands: clear, tools, exit")
        print("="*60)
        print()
        
        while True:
            try:
                user_input = input("\nYou: ").strip()
                
                if not user_input:
                    continue
                
                if user_input.lower() in ['exit', 'quit']:
                    break
                
                if user_input.lower() == 'clear':
                    async with self.chat_lock: # Protect history
                        self.conversation_history = []
                    print("✓ History cleared")
                    continue
                
                if user_input.lower() == 'tools':
                    for tool in self.available_tools:
                        print(f"  • {tool.name}")
                    continue
                
                print("\nA: ", end='', flush=True)
                
                # Iterate over the generator and print chunks
                async for chunk in self.chat_stream(user_input):
                    print(chunk, end='', flush=True)
                print()
                
            except KeyboardInterrupt:
                print("\n\nGoodbye!")
                break
            except Exception as e:
                print(f"\nError: {str(e)}")
                import traceback
                traceback.print_exc()

async def main():
    client = GeminiMCPClient(
        mcp_server_url="http://localhost:8000/sse",
        model="gemini-2.5-flash",
        api_key=GENI_API_KEY
    )
    
    try:
        await client.connect()
        await client.run_interactive()
    finally:
        await client.disconnect()

if __name__ == "__main__":
    asyncio.run(main())

