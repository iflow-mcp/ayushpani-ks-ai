# K8s-AI

A production-grade Kubernetes management assistant powered by AI. K8s-AI provides a terminal user interface (TUI) for natural language interaction with your Kubernetes clusters.

## Table of Contents

- [Overview](#overview)
- [Architecture](#architecture)
- [Prerequisites](#prerequisites)
- [Installation](#installation)
- [Configuration](#configuration)
- [Usage](#usage)
- [Development](#development)
- [Troubleshooting](#troubleshooting)
- [License](#license)

## Overview

K8s-AI is an AI-powered Kubernetes assistant that allows you to manage and troubleshoot your clusters using natural language commands. It leverages the Model Context Protocol (MCP) to expose Kubernetes operations as tools that AI models can execute.

### Key Features

- Natural language interface to Kubernetes
- Support for 45+ Kubernetes operations
- Terminal-based user interface with vim-style keybindings
- Real-time command execution and logging
- Conversation history management
- Markdown rendering for AI responses

## Architecture

```
+----------------+     +----------------+     +----------------+     +----------------+
|                |     |                |     |                |     |                |
|   TUI Client   +---->+    Backend     +---->+   MCP Server   +---->+   Kubernetes   |
|   (Go/BubbleTea)     |   (FastAPI)    |     |   (Python)     |     |   Cluster      |
|                |     |                |     |                |     |                |
+----------------+     +----------------+     +----------------+     +----------------+
        |                     |                     |
        |                     v                     |
        |              +----------------+           |
        |              |                |           |
        +------------->+  Google Gemini +<----------+
                       |   (AI Model)   |
                       |                |
                       +----------------+
```

### Components

| Component | Technology | Description |
|-----------|------------|-------------|
| TUI Client | Go, Bubble Tea | Terminal user interface for interaction |
| Backend | Python, FastAPI | API server orchestrating AI and MCP |
| MCP Server | Python, FastMCP | Kubernetes tool provider via MCP |
| AI Model | Google Gemini | Natural language processing and reasoning |

## Prerequisites

- Python 3.10 or higher
- Go 1.21 or higher (for building TUI from source)
- Access to a Kubernetes cluster with valid kubeconfig
- Google Cloud API key with Gemini access

## Installation

### 1. Clone the Repository

```bash
git clone https://github.com/your-org/k8s-mcp.git
cd k8s-mcp
```

### 2. Install Python Dependencies

```bash
uv sync
```

### 3. Configure Environment

Create a `.env` file in the project root:

```bash
GOOGLE_API_KEY=your-google-api-key-here
```

### 4. Verify Kubernetes Access

Ensure your kubeconfig is properly configured:

```bash
kubectl cluster-info
```

## Configuration

### Environment Variables

| Variable | Required | Default | Description |
|----------|----------|---------|-------------|
| `GOOGLE_API_KEY` | Yes | - | Google Cloud API key for Gemini |
| `KUBECONFIG` | No | `~/.kube/config` | Path to kubeconfig file |
| `MCP_SERVER_URL` | No | `http://localhost:8000/sse` | MCP server endpoint |
| `BACKEND_PORT` | No | `8001` | Backend API port |

### Kubernetes Credentials

K8s-AI uses your existing kubeconfig for cluster authentication. Ensure you have appropriate RBAC permissions for the operations you intend to perform.

## Usage

### Starting the Services

Start all required services in order:

**Terminal 1: MCP Server**
```bash
make mcp-server
```

**Terminal 2: Backend API**
```bash
make backend
```

**Terminal 3: TUI Client**
```bash
./ks-ai
```

### TUI Keybindings

| Key | Action |
|-----|--------|
| `Enter` | Submit query |
| `Tab` | Switch between chat and log panes |
| `Shift+Tab` | Switch focus (reverse) |
| `Up/Down` or `j/k` | Scroll content |
| `PgUp/PgDn` or `b/f` | Page up/down |
| `Ctrl+Y` | Copy chat history |
| `Ctrl+Shift+C` | Copy last code block |
| `Ctrl+L` | Clear conversation history |
| `F1` | Toggle help panel |
| `q` or `Ctrl+C` | Quit |

### Example Queries

```
> List all pods in the default namespace
> Show me deployments that are not fully available
> What secrets exist in the kube-system namespace
> Scale the nginx deployment to 3 replicas
> Why is the postgres pod crashing?
> Create a new namespace called staging
```

## Development

### Project Structure

```
k8s-mcp/
|-- app/
|   |-- backend/           # FastAPI backend server
|   |   |-- app/
|   |   |   |-- api/       # API routes
|   |   |   |-- services/  # Business logic
|   |   |   |-- models/    # Pydantic models
|   |   |-- run.py         # Entry point
|   |-- frontend/          # React web interface (optional)
|-- cmd/
|   |-- ks-ai/             # Go TUI source
|-- internal/
|   |-- tui/               # TUI helper packages
|-- k8s_mcp_server.py      # MCP server with K8s tools
|-- Makefile               # Build and run commands
```

### Building the TUI from Source

```bash
cd cmd/ks-ai
go build -o ../../ks-ai .
```

### Running Tests

```bash
# Backend tests
cd app/backend
pytest

# Test API endpoints
curl http://localhost:8001/ping
curl -X POST http://localhost:8001/chat \
  -H "Content-Type: application/json" \
  -d '{"message": "list namespaces"}'
```

### Make Commands

| Command | Description |
|---------|-------------|
| `make mcp-server` | Start the MCP server |
| `make backend` | Start the FastAPI backend |
| `make cli` | Start the Python CLI client |
| `make dev` | Start all services in background |
| `make stop` | Stop all background services |
| `make logs` | Tail service logs |
| `make clean` | Remove build artifacts |

## Troubleshooting

### Connection Errors

**Symptom**: TUI shows "Failed to connect to AI server"

**Solution**: Ensure the backend server is running on port 8001:
```bash
curl http://localhost:8001/ping
# Expected: {"status":"ok"}
```

### Empty Responses

**Symptom**: Queries return empty or no content

**Solution**: Verify the MCP server is running and connected:
```bash
curl http://localhost:8000/health
```

Check backend logs for "Connected to MCP server" message.

### Kubernetes Permission Errors

**Symptom**: Tool calls fail with RBAC errors

**Solution**: Verify your kubeconfig has appropriate permissions:
```bash
kubectl auth can-i list pods
kubectl auth can-i list namespaces
```

### Service Startup Order

Services must be started in the following order:
1. MCP Server (port 8000)
2. Backend API (port 8001)
3. TUI Client

If the backend fails to start, it cannot connect to the MCP server.

## License

This project is licensed under the MIT License. See the LICENSE file for details.

---

For issues and feature requests, please open an issue on GitHub.
