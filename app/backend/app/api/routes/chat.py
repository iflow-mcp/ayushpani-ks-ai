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
                
                elif event_type == 'tool_call_start':
                    # Tool execution started
                    tool_name = event_data.get('tool_name', '')
                    yield f"data: {json.dumps({'type': 'tool_start', 'content': f'Executing: {tool_name}'})}\n\n"
                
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