package tui

import (
    "bufio"
    "bytes"
    "encoding/json"
    "fmt"
    "io"
    "net/http"
    "strings"
    "time"
)

type MCPClient struct {
    BaseURL string
    Client  *http.Client
}

// SSEMessage represents a parsed Server-Sent Event message
type SSEMessage struct {
    Type        string `json:"type"`
    Content     string `json:"content"`
    Done        bool   `json:"done"`
    ChunkID     int    `json:"chunk_id,omitempty"`
    TotalChunks int    `json:"total_chunks,omitempty"`
}

func NewMCPClient(baseURL string) *MCPClient {
    return &MCPClient{
        BaseURL: baseURL,
        Client: &http.Client{
            Timeout: 10 * time.Minute,
        },
    }
}

func (c *MCPClient) Ping() error {
    resp, err := c.Client.Get(c.BaseURL + "/ping")
    if err != nil {
        return err
    }
    defer resp.Body.Close()
    
    if resp.StatusCode != 200 {
        return fmt.Errorf("server returned status %d", resp.StatusCode)
    }
    return nil
}

// SendMessage sends a message and handles SSE streaming response
// Backward compatible with old 3-parameter signature
func (c *MCPClient) SendMessage(
    message string,
    onChunk func(string),
    onCommand func(string),
) error {
    payload := map[string]string{"message": message}
    jsonData, err := json.Marshal(payload)
    if err != nil {
        return err
    }

    req, err := http.NewRequest("POST", c.BaseURL+"/chat", bytes.NewBuffer(jsonData))
    if err != nil {
        return err
    }

    req.Header.Set("Content-Type", "application/json")
    req.Header.Set("Accept", "text/event-stream")

    resp, err := c.Client.Do(req)
    if err != nil {
        return err
    }
    defer resp.Body.Close()

    if resp.StatusCode != 200 {
        body, _ := io.ReadAll(resp.Body)
        return fmt.Errorf("server error %d: %s", resp.StatusCode, string(body))
    }

    return c.parseSSEStream(resp.Body, onChunk, onCommand, nil, nil)
}

// parseSSEStream parses Server-Sent Events stream
func (c *MCPClient) parseSSEStream(
    reader io.Reader,
    onChunk func(string),
    onCommand func(string),
    onProgress func(current, total int),
    onError func(string),
) error {
    scanner := bufio.NewScanner(reader)
    
    for scanner.Scan() {
        line := scanner.Text()
        
        // SSE format: "data: {...json...}"
        if !strings.HasPrefix(line, "data: ") {
            continue
        }
        
        // Extract JSON after "data: "
        jsonData := strings.TrimPrefix(line, "data: ")
        if jsonData == "" {
            continue
        }
        
        var msg SSEMessage
        if err := json.Unmarshal([]byte(jsonData), &msg); err != nil {
            // If JSON parsing fails, treat as plain text
            onChunk(jsonData)
            continue
        }
        
        switch msg.Type {
        case "ack":
            // Initial acknowledgment - silently ignore
            continue
        
        case "thinking":
            // Show thinking indicator in command log
            if onCommand != nil && msg.Content != "" {
                onCommand("# " + msg.Content)
            }
            
        case "command":
            // Kubectl command - send to command log
            if onCommand != nil && msg.Content != "" {
                onCommand("$ " + msg.Content)
            }
            
        case "ai_response":
            if !msg.Done && msg.Content != "" {
                // Streaming chunk
                onChunk(msg.Content)
                if onProgress != nil && msg.ChunkID > 0 {
                    onProgress(msg.ChunkID, 0)
                }
            }
            // Don't send duplicate content on Done message
            
        case "error":
            if onError != nil {
                onError(msg.Content)
            }
            return fmt.Errorf("server error: %s", msg.Content)
        }
    }
    
    if err := scanner.Err(); err != nil {
        return err
    }
    
    return nil
}

// GetStats fetches server statistics
func (c *MCPClient) GetStats() (map[string]interface{}, error) {
    resp, err := c.Client.Get(c.BaseURL + "/stats")
    if err != nil {
        return nil, err
    }
    defer resp.Body.Close()
    
    var stats map[string]interface{}
    if err := json.NewDecoder(resp.Body).Decode(&stats); err != nil {
        return nil, err
    }
    
    return stats, nil
}

// GetTools fetches available MCP tools
func (c *MCPClient) GetTools() ([]map[string]string, error) {
    resp, err := c.Client.Get(c.BaseURL + "/tools")
    if err != nil {
        return nil, err
    }
    defer resp.Body.Close()
    
    var result struct {
        Tools []map[string]string `json:"tools"`
        Count int                 `json:"count"`
    }
    
    if err := json.NewDecoder(resp.Body).Decode(&result); err != nil {
        return nil, err
    }
    
    return result.Tools, nil
}

// ClearHistory clears the conversation history
func (c *MCPClient) ClearHistory() error {
    req, err := http.NewRequest("POST", c.BaseURL+"/clear-history", nil)
    if err != nil {
        return err
    }
    
    resp, err := c.Client.Do(req)
    if err != nil {
        return err
    }
    defer resp.Body.Close()
    
    if resp.StatusCode != 200 {
        body, _ := io.ReadAll(resp.Body)
        return fmt.Errorf("failed to clear history: %s", string(body))
    }
    
    return nil
}
