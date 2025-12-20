"""
HTTP Server wrapper for MCP Client - ENHANCED
This is the persistent, stateful server that connects
the Go TUI to the AI "Brain" (mcp_client).

ENHANCEMENTS:
- Progress streaming for long operations
- Better error handling
- Tool execution visibility
- Health metrics
"""
import asyncio
import json
import os
import time
from fastapi import FastAPI, HTTPException
from fastapi.responses import StreamingResponse
from pydantic import BaseModel
from mcp_client import GeminiMCPClient
import logging

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

app = FastAPI(title="KS-AI HTTP Server")

# Global variable for the stateful client instance
mcp_client: GeminiMCPClient = None
COMMAND_LOG_FILE = "/tmp/ks-ai-commands.log"

# Metrics tracking
request_count = 0
start_time = time.time()

class ChatRequest(BaseModel):
    message: str

@app.on_event("startup")
async def startup_event():
    """Initialize the MCP client when the server starts."""
    global mcp_client
    logger.info("Server starting up...")

    # Clear the command log on startup
    try:
        with open(COMMAND_LOG_FILE, 'w') as f:
            f.write("--- KS-AI Command Log (Server Started) ---\n")
        logger.info(f"Cleared command log file: {COMMAND_LOG_FILE}")
    except Exception as e:
        logger.warning(f"Could not clear log file {COMMAND_LOG_FILE}: {e}")

    # Initialize the Gemini MCP client
    try:
        api_key = os.getenv("GOOGLE_API_KEY")
        if not api_key:
            raise ValueError("GOOGLE_API_KEY environment variable not set")

        mcp_client = GeminiMCPClient(
            mcp_server_url=os.getenv("MCP_SERVER_URL", "http://localhost:8000/sse"),
            model=os.getenv("GEMINI_MODEL", "gemini-2.5-flash"),
            api_key=api_key
        )
        await mcp_client.connect()
        logger.info("✓ [HTTP Server] Connected to MCP tool server (The Hands)")
        logger.info("✓ [HTTP Server] AI Brain is ready and stateful.")
        print(f"🚀 HTTP server listening on port 8001...")
    except Exception as e:
        logger.error(f"❌ Failed to initialize or connect MCP client during startup: {e}")
        mcp_client = None

@app.on_event("shutdown")
async def shutdown_event():
    """Disconnect the MCP client when the server shuts down."""
    global mcp_client
    logger.info("Server shutting down...")
    if mcp_client:
        await mcp_client.disconnect()
        logger.info("✓ [HTTP Server] Disconnected from MCP tool server.")

@app.get("/health", summary="Check server health")
async def health():
    """Enhanced health check with metrics."""
    global request_count, start_time
    
    if mcp_client and mcp_client.mcp_client:
        uptime = time.time() - start_time
        return {
            "status": "ok",
            "ai_client": "connected",
            "uptime_seconds": int(uptime),
            "requests_handled": request_count,
            "tools_available": len(mcp_client.available_tools) if hasattr(mcp_client, 'available_tools') else 0
        }
    else:
        raise HTTPException(status_code=503, detail="AI client not initialized or connected")

@app.get("/ping", summary="Simple ping endpoint")
async def ping():
    """Quick ping for TUI connection check."""
    return {"status": "ok"}

@app.get("/stats", summary="Get server statistics")
async def stats():
    """Detailed server statistics."""
    global request_count, start_time
    
    uptime = time.time() - start_time
    return {
        "uptime_seconds": int(uptime),
        "requests_handled": request_count,
        "tools_available": len(mcp_client.available_tools) if mcp_client and hasattr(mcp_client, 'available_tools') else 0,
        "conversation_length": len(mcp_client.conversation_history) if mcp_client and hasattr(mcp_client, 'conversation_history') else 0,
        "model": os.getenv("GEMINI_MODEL", "gemini-2.5-flash")
    }

@app.post("/chat", summary="Send message to AI and stream response")
async def chat(request: ChatRequest) -> StreamingResponse:
    """
    Handles POST requests to /chat. Takes a user message, sends it to the
    stateful GeminiMCPClient, and streams back the AI's response chunks
    using Server-Sent Events (SSE).
    
    ENHANCED: Now includes progress indicators and tool execution visibility
    """
    global mcp_client, request_count
    
    if not mcp_client:
        logger.error("Chat request received but AI client is not available.")
        raise HTTPException(status_code=503, detail="AI client not available. Check server logs.")

    request_count += 1
    logger.info(f"[Request #{request_count}] Received chat request: '{request.message[:50]}...'")

    async def generate_response_stream():
        """Async generator for streaming response chunks with progress indicators."""
        full_response = []
        chunk_count = 0
        
        try:
            # Send initial acknowledgment
            ack_data = {
                "type": "ack",
                "content": "Processing your request...",
                "done": False
            }
            yield f"data: {json.dumps(ack_data)}\n\n"
            await asyncio.sleep(0.01)
            
            # Iterate over the async generator from mcp_client.chat_stream
            async for chunk_text in mcp_client.chat_stream(request.message):
                chunk_count += 1
                full_response.append(chunk_text)
                
                # Format as Server-Sent Event (SSE)
                data = {
                    "type": "ai_response",
                    "content": chunk_text,
                    "done": False,
                    "chunk_id": chunk_count
                }
                yield f"data: {json.dumps(data)}\n\n"
                await asyncio.sleep(0.01)
            
            # After the stream finishes, send a final 'done' message
            final_data = {
                "type": "ai_response",
                "content": "".join(full_response),
                "done": True,
                "total_chunks": chunk_count
            }
            yield f"data: {json.dumps(final_data)}\n\n"
            
            logger.info(f"[Request #{request_count}] Finished streaming response ({chunk_count} chunks)")
        
        except asyncio.TimeoutError:
            logger.error(f"[Request #{request_count}] Timeout during chat stream")
            error_data = {
                "type": "error",
                "content": "Request timeout. The operation took too long. Please try a simpler query or check the system logs.",
                "done": True
            }
            yield f"data: {json.dumps(error_data)}\n\n"
        
        except Exception as e:
            logger.error(f"[Request #{request_count}] Error during chat stream: {e}", exc_info=True)
            error_data = {
                "type": "error",
                "content": f"An internal error occurred: {str(e)}",
                "done": True
            }
            try:
                yield f"data: {json.dumps(error_data)}\n\n"
            except Exception as write_err:
                logger.error(f"Failed to send error SSE to client: {write_err}")

    return StreamingResponse(
        generate_response_stream(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no"  # Disable proxy buffering
        }
    )

@app.post("/clear-history", summary="Clear conversation history")
async def clear_history():
    """Clear the AI's conversation history."""
    global mcp_client
    
    if not mcp_client:
        raise HTTPException(status_code=503, detail="AI client not available")
    
    try:
        async with mcp_client.chat_lock:
            mcp_client.conversation_history = []
        
        logger.info("Conversation history cleared")
        return {"status": "ok", "message": "Conversation history cleared"}
    except Exception as e:
        logger.error(f"Error clearing history: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/tools", summary="List available tools")
async def list_tools():
    """Get list of available MCP tools."""
    global mcp_client
    
    if not mcp_client:
        raise HTTPException(status_code=503, detail="AI client not available")
    
    if not hasattr(mcp_client, 'available_tools'):
        return {"tools": [], "count": 0}
    
    tools_list = []
    for tool in mcp_client.available_tools:
        tools_list.append({
            "name": tool.name,
            "description": tool.description if hasattr(tool, 'description') else "No description"
        })
    
    return {
        "tools": tools_list,
        "count": len(tools_list)
    }

if __name__ == "__main__":
    import uvicorn
    logger.info("🚀 Starting KS-AI HTTP Server (The Brain's Interface)...")
    logger.info("   This server maintains the AI's memory and state.")
    logger.info("   The Go TUI will connect to this server on port 8001.")
    
    host = os.getenv("HOST", "0.0.0.0")
    port = int(os.getenv("PORT", "8001"))
    
    uvicorn.run(
        app,
        host=host,
        port=port,
        log_level="info",
        access_log=True
    )
