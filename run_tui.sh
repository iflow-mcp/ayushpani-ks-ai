#!/bin/bash
# Wrapper script to run TUI with Python available

export GOOGLE_API_KEY=$(grep GOOGLE_API_KEY .env | cut -d '=' -f2)
export PYTHONPATH=$(pwd)

# Make sure MCP server is running
if ! curl -s http://localhost:8000/health > /dev/null 2>&1; then
    echo "❌ MCP server not running!"
    echo "Start it with: make mcp-server"
    exit 1
fi

echo "✅ MCP server detected"
echo "🚀 Starting TUI..."

./ks-ai
