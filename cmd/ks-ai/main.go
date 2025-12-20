package main

import (
	"fmt"
	"io/ioutil"
	"os"
	"os/exec"
	"regexp"
	"strings"
	"time"

	"github.com/ayush/ks-ai/internal/tui"

	"github.com/charmbracelet/bubbles/help"
	"github.com/charmbracelet/bubbles/key"
	"github.com/charmbracelet/bubbles/spinner"
	"github.com/charmbracelet/bubbles/textarea"
	"github.com/charmbracelet/bubbles/viewport"
	tea "github.com/charmbracelet/bubbletea"
	"github.com/charmbracelet/lipgloss"
	"github.com/mattn/go-runewidth"
	"github.com/muesli/termenv"
	"golang.org/x/term"
)

// ============================================================================
// TYPES & CONSTANTS
// ============================================================================

type focusState int

const (
	focusChatInput focusState = iota
	focusLogView
)

const (
	commandLogFile = "/tmp/ks-ai-commands.log"
	tabSpaces      = 4
	aiServerURL    = "http://localhost:8001"
)

// ============================================================================
// STYLES
// ============================================================================

var (
	// Fixed dark mode colors - prevents terminal background query that causes garbage input
	colorFg        = lipgloss.Color("#c9d1d9")
	colorBg        = lipgloss.Color("#0d1117")
	colorMuted     = lipgloss.Color("#8b949e")
	colorPrimary   = lipgloss.Color("#58a6ff")
	colorSecondary = lipgloss.Color("#3fb950")
	colorAccent    = lipgloss.Color("#ffa657")
	colorYellow    = lipgloss.Color("#e3b341")
	colorError     = lipgloss.Color("#f85149")

	baseStyle = lipgloss.NewStyle().Foreground(colorFg)

	headerStyle = lipgloss.NewStyle().
			Foreground(lipgloss.Color("#ffffff")).
			Background(colorPrimary).
			Bold(true).
			Padding(0, 1)

	statusStyle = lipgloss.NewStyle().
			Foreground(colorMuted).
			Background(lipgloss.Color("#161b22")).
			Padding(0, 1)

	paneBaseStyle = lipgloss.NewStyle().
			Border(lipgloss.NormalBorder()).
			BorderForeground(colorMuted)

	paneActiveStyle = paneBaseStyle.Copy().
			BorderForeground(colorPrimary).
			Border(lipgloss.RoundedBorder())

	titleStyle = lipgloss.NewStyle().
			Bold(true).
			Padding(0, 1).
			Foreground(colorPrimary)

	aiStyle      = lipgloss.NewStyle().Foreground(colorSecondary)
	userStyle    = lipgloss.NewStyle().Foreground(colorAccent)
	subtleStyle  = lipgloss.NewStyle().Foreground(colorMuted)
	commandStyle = lipgloss.NewStyle().Foreground(colorYellow)
	errorStyle   = lipgloss.NewStyle().Foreground(colorError).Bold(true)

	helpKeyStyle  = lipgloss.NewStyle().Foreground(colorAccent)
	helpDescStyle = lipgloss.NewStyle().Foreground(colorMuted)

	// Syntax highlighting styles
	cmdKwStyle   = lipgloss.NewStyle().Foreground(colorSecondary).Bold(true)
	cmdSubStyle  = lipgloss.NewStyle().Foreground(colorYellow)
	cmdFlagStyle = lipgloss.NewStyle().Foreground(colorAccent)
	cmdArgStyle  = lipgloss.NewStyle().Foreground(colorFg)
)

// ============================================================================
// KEY BINDINGS
// ============================================================================

type keyMap struct {
	Up            key.Binding
	Down          key.Binding
	PageUp        key.Binding
	PageDown      key.Binding
	Help          key.Binding
	Quit          key.Binding
	Submit        key.Binding
	FocusNext     key.Binding
	FocusPrev     key.Binding
	Copy          key.Binding
	CopyCode      key.Binding
	ClearHistory  key.Binding
	ResizeLeft    key.Binding
	ResizeRight   key.Binding
}

func (k keyMap) ShortHelp() []key.Binding {
	return []key.Binding{k.Help, k.Quit}
}

func (k keyMap) FullHelp() [][]key.Binding {
	return [][]key.Binding{
		{k.Up, k.Down, k.PageUp, k.PageDown},
		{k.FocusNext, k.FocusPrev, k.ResizeLeft, k.ResizeRight},
		{k.Submit, k.Copy, k.CopyCode},
		{k.ClearHistory, k.Help, k.Quit},
	}
}

var keys = keyMap{
	Up:           key.NewBinding(key.WithKeys("up"), key.WithHelp("↑", "scroll up")),
	Down:         key.NewBinding(key.WithKeys("down"), key.WithHelp("↓", "scroll down")),
	PageUp:       key.NewBinding(key.WithKeys("pgup", "ctrl+u"), key.WithHelp("pgup", "page up")),
	PageDown:     key.NewBinding(key.WithKeys("pgdown", "ctrl+d"), key.WithHelp("pgdn", "page down")),
	Help:         key.NewBinding(key.WithKeys("f1"), key.WithHelp("f1", "toggle help")),
	Quit:         key.NewBinding(key.WithKeys("ctrl+c"), key.WithHelp("ctrl+c", "quit")),
	Submit:       key.NewBinding(key.WithKeys("enter"), key.WithHelp("enter", "submit")),
	FocusNext:    key.NewBinding(key.WithKeys("tab"), key.WithHelp("tab", "focus next")),
	FocusPrev:    key.NewBinding(key.WithKeys("shift+tab"), key.WithHelp("shift+tab", "focus prev")),
	Copy:         key.NewBinding(key.WithKeys("ctrl+y"), key.WithHelp("ctrl+y", "copy chat")),
	CopyCode:     key.NewBinding(key.WithKeys("ctrl+shift+c"), key.WithHelp("ctrl+shift+c", "copy code")),
	ClearHistory: key.NewBinding(key.WithKeys("ctrl+l"), key.WithHelp("ctrl+l", "clear history")),
	ResizeLeft:   key.NewBinding(key.WithKeys("ctrl+left"), key.WithHelp("ctrl+←", "shrink left")),
	ResizeRight:  key.NewBinding(key.WithKeys("ctrl+right"), key.WithHelp("ctrl+→", "expand left")),
}

// ============================================================================
// MODEL
// ============================================================================

type model struct {
	width, height      int
	chatInput          textarea.Model
	chatView           viewport.Model
	logView            viewport.Model
	help               help.Model
	spinner            spinner.Model
	keys               keyMap
	chatLog            []string
	renderedChatLog    string
	mcpClient          *tui.MCPClient
	ready              bool
	connected          bool
	processing         bool
	lastCommandLog     string
	renderedCommandLog string
	statusMessage      string
	focus              focusState
	kubeContext        string
	kubeNamespace      string
	markdownRenderer   *tui.MarkdownRenderer
	lastCodeBlocks     []tui.CodeBlock
	gradientOffset     int
	paneRatio          float64 // 0.0-1.0 ratio for left pane width (default 0.5)
}

// ============================================================================
// MESSAGES
// ============================================================================

type aiResponseMsg struct{ content string }
type errorMsg struct{ err error }
type serverStatusMsg struct {
	connected bool
	err       error
}
type commandUpdateMsg struct{}
type clearStatusMsg struct{}
type pulseMsg time.Time

func tickPulse() tea.Cmd {
	return tea.Tick(time.Millisecond*100, func(t time.Time) tea.Msg {
		return pulseMsg(t)
	})
}

// ============================================================================
// HELPER FUNCTIONS
// ============================================================================

func wrapString(s string, width int) string {
	if width <= 0 || runewidth.StringWidth(s) <= width {
		return s
	}
	return runewidth.Wrap(s, width)
}

// stripOSC removes OSC escape sequences (like ]11;rgb:...) from input
// These appear in VS Code terminal when it responds to color queries
var oscRegex = regexp.MustCompile(`\]11;[^\x07\x1b]*[\x07\x1b\\]?|\x1b\][^\x07]*\x07?|rgb:[0-9a-fA-F/]+`)

func stripOSC(s string) string {
	// Remove OSC sequences
	s = oscRegex.ReplaceAllString(s, "")
	// Also remove any remaining garbage characters
	s = strings.ReplaceAll(s, "]11;", "")
	s = strings.ReplaceAll(s, "rgb:", "")
	// Remove non-printable characters except newlines and tabs
	var clean strings.Builder
	for _, r := range s {
		if r >= 32 || r == '\n' || r == '\t' {
			clean.WriteRune(r)
		}
	}
	return strings.TrimSpace(clean.String())
}

func formatLogOutput(raw string, width int) string {
	lines := strings.Split(raw, "\n")
	var processedLines []string
	for _, line := range lines {
		expanded := strings.ReplaceAll(line, "\t", strings.Repeat(" ", tabSpaces))
		processedLines = append(processedLines, expanded)
	}
	return strings.Join(processedLines, "\n")
}

func renderChatLog(log []string, width int, mdRenderer *tui.MarkdownRenderer) string {
	if width <= 0 {
		width = 80
	}
	var b strings.Builder

	for i, line := range log {
		if i > 0 {
			b.WriteString("\n\n")
		}

		prefixWidth := 0
		styledPrefix := ""
		content := line

		if strings.HasPrefix(line, "[AI]") {
			content = strings.TrimPrefix(line, "[AI] ")

			if mdRenderer != nil && tui.DetectMarkdown(content) {
				rendered, err := mdRenderer.Render(content)
				if err == nil {
					styledPrefix = aiStyle.Render("🤖 AI:") + "\n\n"
					b.WriteString(styledPrefix + rendered)
					continue
				}
			}

			styledPrefix = aiStyle.Render("[AI]") + ": "
			prefixWidth = 5
		} else if strings.HasPrefix(line, "[You]") {
			styledPrefix = userStyle.Render("[You]") + ": "
			content = strings.TrimPrefix(line, "[You] ")
			prefixWidth = 6
		} else if strings.HasPrefix(line, "[ERR]") {
			styledPrefix = errorStyle.Render("[ERR]") + ": "
			content = strings.TrimPrefix(line, "[ERR] ")
			prefixWidth = 6
		} else if strings.HasPrefix(line, "[SYS]") {
			styledPrefix = subtleStyle.Render("[SYS]") + ": "
			content = strings.TrimPrefix(line, "[SYS] ")
			prefixWidth = 6
		}

		wrapWidth := width - prefixWidth
		if wrapWidth < 0 {
			wrapWidth = 0
		}
		wrappedContent := wrapString(content, wrapWidth)
		b.WriteString(styledPrefix + wrappedContent)
	}

	return b.String()
}

func highlightCommand(cmd string) string {
	// Simple heuristic for syntax highlighting
	parts := strings.Fields(cmd)
	var styledParts []string
	for i, part := range parts {
		if i == 0 && (part == "kubectl" || part == "$") {
			styledParts = append(styledParts, cmdKwStyle.Render(part))
		} else if strings.HasPrefix(part, "-") {
			styledParts = append(styledParts, cmdFlagStyle.Render(part))
		} else if part == "get" || part == "describe" || part == "logs" || part == "delete" || part == "scale" || part == "rollout" || part == "exec" || part == "cordon" || part == "uncordon" || part == "create" || part == "apply" {
			styledParts = append(styledParts, cmdSubStyle.Render(part))
		} else {
			styledParts = append(styledParts, cmdArgStyle.Render(part))
		}
	}
	return strings.Join(styledParts, " ")
}

func renderCommandLog(rawLog string, width int) string {
	if width <= 0 {
		width = 80
	}
	// We don't wrap first, we split by lines then highlight then wrap if needed
	// But wrapping with ANSI codes is tricky. For now, let's just highlight.
	// Actually, we should highlight first then wrap, but lipgloss might handle it.
	
	lines := strings.Split(rawLog, "\n")
	var styledLines []string
	for _, line := range lines {
		if strings.Contains(line, "] $ ") || strings.HasPrefix(line, "$ ") {
			// It's a command line
			// Extract timestamp if present
			parts := strings.SplitN(line, "$ ", 2)
			if len(parts) == 2 {
				prefix := parts[0] + "$ "
				cmd := parts[1]
				styledLines = append(styledLines, subtleStyle.Render(prefix)+highlightCommand(cmd))
			} else {
				styledLines = append(styledLines, highlightCommand(line))
			}
		} else if strings.Contains(line, "] # ") {
			// Thinking line
			styledLines = append(styledLines, subtleStyle.Italic(true).Render(line))
		} else if line != "" && !strings.HasPrefix(line, "--- ") {
			styledLines = append(styledLines, subtleStyle.Render(line))
		} else {
			styledLines = append(styledLines, line)
		}
	}
	
	// Join and wrap is hard with ANSI. Let's just join for now.
	// The viewport handles horizontal scrolling if lines are too long, or we can rely on soft wrap.
	// Given the complexity of wrapping ANSI, we'll let the viewport handle it or just truncate.
	// But wait, the original code wrapped.
	// Let's try to wrap the *unstyled* text? No.
	// Let's just return the lines. The viewport in Bubble Tea wraps automatically if we don't set a width?
	// Actually, viewport does NOT wrap automatically. It clips.
	// But `wrapString` was used before.
	// Let's stick to simple highlighting for now. If wrapping is an issue, we can revisit.
	
	return strings.Join(styledLines, "\n")
}

func copyToClipboard(text string) error {
	commands := [][]string{
		{"xclip", "-selection", "clipboard"},
		{"xsel", "--clipboard", "--input"},
		{"wl-copy"},
		{"pbcopy"},
	}

	for _, cmd := range commands {
		command := exec.Command(cmd[0], cmd[1:]...)
		command.Stdin = strings.NewReader(text)
		if err := command.Run(); err == nil {
			return nil
		}
	}

	return fmt.Errorf("clipboard not available (install xclip/xsel/wl-clipboard)")
}

// ============================================================================
// INITIALIZATION
// ============================================================================

func initialModel() model {
	ti := textarea.New()
	ti.Placeholder = "Connecting..."
	ti.CharLimit = 500
	ti.ShowLineNumbers = false
	ti.SetHeight(1)
	ti.FocusedStyle.CursorLine = lipgloss.NewStyle()
	ti.BlurredStyle.CursorLine = lipgloss.NewStyle()
	ti.Prompt = ""
	ti.FocusedStyle.Prompt = baseStyle.Foreground(colorPrimary)
	ti.BlurredStyle.Prompt = baseStyle.Foreground(colorMuted)
	ti.Blur()

	f, err := os.Create(commandLogFile)
	if err == nil {
		_, _ = f.WriteString("--- KS-AI Command Log ---\n")
		_ = f.Close()
	}

	h := help.New()
	h.Styles.ShortKey = helpKeyStyle
	h.Styles.ShortDesc = helpDescStyle
	h.Styles.FullKey = helpKeyStyle
	h.Styles.FullDesc = helpDescStyle
	h.Styles.FullSeparator = subtleStyle

	mdRenderer, _ := tui.NewMarkdownRenderer(80)

	// Initialize spinner with dots style
	s := spinner.New()
	s.Spinner = spinner.Dot
	s.Style = lipgloss.NewStyle().Foreground(colorPrimary)

	return model{
		chatInput:        ti,
		chatLog:          []string{"[SYS] Connecting to AI server..."},
		mcpClient:        tui.NewMCPClient(aiServerURL),
		statusMessage:    "Connecting...",
		keys:             keys,
		help:             h,
		spinner:          s,
		focus:            focusChatInput,
		kubeContext:      "unknown",
		kubeNamespace:    "unknown",
		markdownRenderer: mdRenderer,
		paneRatio:        0.5,
	}
}

func (m model) checkServerConnection() tea.Cmd {
	return func() tea.Msg {
		err := m.mcpClient.Ping()
		return serverStatusMsg{connected: err == nil, err: err}
	}
}

func (m model) Init() tea.Cmd {
	return tea.Batch(textarea.Blink, m.checkServerConnection(), tickPulse())
}

// ============================================================================
// COMMANDS
// ============================================================================

func pollCommandLog() tea.Cmd {
	return tea.Tick(500*time.Millisecond, func(t time.Time) tea.Msg {
		return commandUpdateMsg{}
	})
}

func clearStatusAfterDelay() tea.Cmd {
	return tea.Tick(2*time.Second, func(t time.Time) tea.Msg {
		return clearStatusMsg{}
	})
}

func callAIStream(client *tui.MCPClient, question string) tea.Cmd {
	return func() tea.Msg {
		var finalResponse strings.Builder
		err := client.SendMessage(
			question,
			func(chunk string) {
				finalResponse.WriteString(chunk)
			},
			func(command string) {
				// Write command to log file
				f, err := os.OpenFile(commandLogFile, os.O_APPEND|os.O_CREATE|os.O_WRONLY, 0644)
				if err == nil {
					defer f.Close()
					timestamp := time.Now().Format("15:04:05")
					f.WriteString(fmt.Sprintf("[%s] %s\n", timestamp, command))
				}
			},
		)

		if err != nil {
			return errorMsg{err: err}
		}

		response := strings.TrimSpace(finalResponse.String())
		if response == "" {
			logData, _ := ioutil.ReadFile(commandLogFile)
			if len(logData) > 100 {
				return aiResponseMsg{content: "(Action completed, see command log)"}
			}
			return errorMsg{err: fmt.Errorf("empty response received")}
		}
		return aiResponseMsg{content: response}
	}
}

// ============================================================================
// UPDATE
// ============================================================================

func (m model) Update(msg tea.Msg) (tea.Model, tea.Cmd) {
	var cmd tea.Cmd
	var cmds []tea.Cmd

	switch msg := msg.(type) {
	case serverStatusMsg:
		if !msg.connected {
			errMsg := fmt.Sprintf("Failed to connect to AI server at %s", aiServerURL)
			m.statusMessage = "Connection Failed"
			m.chatLog = append(m.chatLog, "[ERR] "+errMsg)
			m.chatInput.Placeholder = "Connection failed."
			m.connected = false
		} else {
			m.statusMessage = "Connected | Ready"
			m.chatLog = append(m.chatLog, "[SYS] Connected! Ask about Kubernetes.")
			m.chatInput.Placeholder = "Ask about Kubernetes..."
			m.connected = true
			m.chatInput.Focus()
			cmds = append(cmds, pollCommandLog())
		}
		m.renderedChatLog = renderChatLog(m.chatLog, m.chatView.Width, m.markdownRenderer)
		m.chatView.SetContent(m.renderedChatLog)
		m.chatView.GotoBottom()
		if m.connected {
			cmds = append(cmds, textarea.Blink)
		}
		return m, tea.Batch(cmds...)

	case commandUpdateMsg:
		if m.connected {
			data, err := ioutil.ReadFile(commandLogFile)
			logContent := string(data)
			if err == nil && logContent != m.lastCommandLog {
				m.lastCommandLog = logContent
				m.renderedCommandLog = renderCommandLog(logContent, m.logView.Width)
				m.logView.SetContent(m.renderedCommandLog)
				if m.focus == focusLogView || !m.processing {
					m.logView.GotoBottom()
				}
			}
			cmds = append(cmds, pollCommandLog())
		}
		return m, tea.Batch(cmds...)

	case aiResponseMsg:
		m.processing = false
		m.statusMessage = "Ready"
		m.chatLog = append(m.chatLog, "[AI] "+msg.content)
		m.renderedChatLog = renderChatLog(m.chatLog, m.chatView.Width, m.markdownRenderer)
		m.chatView.SetContent(m.renderedChatLog)
		m.chatView.GotoBottom()

		// Extract code blocks for copy
		m.lastCodeBlocks = tui.ExtractCodeBlocks(msg.content)

		m.focus = focusChatInput
		m.chatInput.Focus()
		cmds = append(cmds, textarea.Blink)
		return m, tea.Batch(cmds...)

	case errorMsg:
		m.processing = false
		m.statusMessage = "Error"
		m.chatLog = append(m.chatLog, "[ERR] "+msg.err.Error())
		m.renderedChatLog = renderChatLog(m.chatLog, m.chatView.Width, m.markdownRenderer)
		m.chatView.SetContent(m.renderedChatLog)
		m.chatView.GotoBottom()
		m.focus = focusChatInput
		m.chatInput.Focus()
		cmds = append(cmds, textarea.Blink)
		return m, tea.Batch(cmds...)

	case clearStatusMsg:
		if strings.Contains(m.statusMessage, "Copied") || strings.Contains(m.statusMessage, "Copy") {
			m.statusMessage = "Ready"
		}
		return m, nil

	case spinner.TickMsg:
		if m.processing {
			var spinnerCmd tea.Cmd
			m.spinner, spinnerCmd = m.spinner.Update(msg)
			return m, spinnerCmd
		}
		return m, nil

	case pulseMsg:
		m.gradientOffset++
		// Periodically clear garbage from textarea (VS Code terminal issue)
		if m.gradientOffset%10 == 0 {
			currentVal := m.chatInput.Value()
			if strings.Contains(currentVal, "]11;") || strings.Contains(currentVal, "rgb:") {
				m.chatInput.Reset()
			}
		}
		return m, tickPulse()

	case tea.WindowSizeMsg:
		m.width, m.height = msg.Width, msg.Height
		headerHeight := lipgloss.Height(m.headerView())
		footerHeight := lipgloss.Height(m.footerView())
		availableHeight := m.height - headerHeight - footerHeight
		if availableHeight < 0 {
			availableHeight = 0
		}
		paneHeight := availableHeight

		leftPaneWidth := int(float64(m.width) * m.paneRatio)
		rightPaneWidth := m.width - leftPaneWidth

		leftInnerWidth := leftPaneWidth - 2
		rightInnerWidth := rightPaneWidth - 2
		if leftInnerWidth < 0 {
			leftInnerWidth = 0
		}
		if rightInnerWidth < 0 {
			rightInnerWidth = 0
		}

		chatInputHeight := m.chatInput.Height()
		chatViewHeight := paneHeight - 1 - chatInputHeight - 1
		logViewHeight := paneHeight - 1

		if chatViewHeight < 0 {
			chatViewHeight = 0
		}
		if logViewHeight < 0 {
			logViewHeight = 0
		}

		if !m.ready {
			m.chatView = viewport.New(leftInnerWidth, chatViewHeight)
			m.logView = viewport.New(rightInnerWidth, logViewHeight)
			m.chatView.YPosition = 0
			m.logView.YPosition = 0
			m.ready = true
		} else {
			m.chatView.Width = leftInnerWidth
			m.chatView.Height = chatViewHeight
			m.logView.Width = rightInnerWidth
			m.logView.Height = logViewHeight
		}
		m.chatInput.SetWidth(leftInnerWidth)
		m.help.Width = m.width

		if m.markdownRenderer != nil {
			m.markdownRenderer.UpdateWidth(leftInnerWidth)
		}

		m.renderedChatLog = renderChatLog(m.chatLog, leftInnerWidth, m.markdownRenderer)
		m.renderedCommandLog = renderCommandLog(m.lastCommandLog, rightInnerWidth)
		m.chatView.SetContent(m.renderedChatLog)
		m.logView.SetContent(m.renderedCommandLog)
		m.chatView.GotoBottom()
		m.logView.GotoBottom()

	case tea.MouseMsg:
		switch msg.Type {
		case tea.MouseWheelUp:
			if m.focus == focusLogView {
				m.logView.LineUp(3)
			} else {
				m.chatView.LineUp(3)
			}
		case tea.MouseWheelDown:
			if m.focus == focusLogView {
				m.logView.LineDown(3)
			} else {
				m.chatView.LineDown(3)
			}
		case tea.MouseLeft:
			leftPaneWidth := int(float64(m.width) * m.paneRatio)
			if msg.X < leftPaneWidth {
				if m.focus != focusChatInput {
					m.focus = focusChatInput
					m.chatInput.Focus()
					cmds = append(cmds, textarea.Blink)
				}
			} else {
				if m.focus != focusLogView {
					m.focus = focusLogView
					m.chatInput.Blur()
				}
			}
		}
		m.chatView, cmd = m.chatView.Update(msg)
		cmds = append(cmds, cmd)
		m.logView, cmd = m.logView.Update(msg)
		cmds = append(cmds, cmd)
		return m, tea.Batch(cmds...)

	case tea.KeyMsg:
		if !m.processing {
			switch {
			case key.Matches(msg, m.keys.Quit):
				return m, tea.Quit

			case key.Matches(msg, m.keys.Copy):
				var chatText strings.Builder
				for _, line := range m.chatLog {
					chatText.WriteString(line)
					chatText.WriteString("\n")
				}

				err := copyToClipboard(chatText.String())
				if err == nil {
					m.statusMessage = "✓ Chat copied to clipboard!"
				} else {
					m.statusMessage = "Install xclip: sudo apt install xclip"
				}

				cmds = append(cmds, clearStatusAfterDelay())
				return m, tea.Batch(cmds...)

			case key.Matches(msg, m.keys.CopyCode):
				if len(m.lastCodeBlocks) > 0 {
					code := m.lastCodeBlocks[0].Content
					err := copyToClipboard(code)
					if err == nil {
						lines := strings.Count(code, "\n") + 1
						m.statusMessage = fmt.Sprintf("✓ Copied %d lines!", lines)
					} else {
						m.statusMessage = "Install xclip: sudo apt install xclip"
					}
					cmds = append(cmds, clearStatusAfterDelay())
				} else {
					m.statusMessage = "No code blocks in last response"
					cmds = append(cmds, clearStatusAfterDelay())
				}
				return m, tea.Batch(cmds...)

			case key.Matches(msg, m.keys.ClearHistory):
				if m.mcpClient != nil {
					go m.mcpClient.ClearHistory()
					m.chatLog = []string{"[SYS] Conversation history cleared"}
					m.renderedChatLog = renderChatLog(m.chatLog, m.chatView.Width, m.markdownRenderer)
					m.chatView.SetContent(m.renderedChatLog)
					m.statusMessage = "History cleared"
					cmds = append(cmds, clearStatusAfterDelay())
				}
				return m, tea.Batch(cmds...)

			case key.Matches(msg, m.keys.Help):
				m.help.ShowAll = !m.help.ShowAll
				w, h, err := term.GetSize(int(os.Stdout.Fd()))
				if err == nil {
					cmds = append(cmds, func() tea.Msg { return tea.WindowSizeMsg{Width: w, Height: h} })
				}
				return m, tea.Batch(cmds...)

			case key.Matches(msg, m.keys.ResizeLeft):
				m.paneRatio -= 0.05
				if m.paneRatio < 0.2 {
					m.paneRatio = 0.2
				}
				return m, nil

			case key.Matches(msg, m.keys.ResizeRight):
				m.paneRatio += 0.05
				if m.paneRatio > 0.8 {
					m.paneRatio = 0.8
				}
				return m, nil

			case key.Matches(msg, m.keys.Up):
				if m.focus == focusChatInput {
					m.chatView.LineUp(1)
				} else {
					m.logView.LineUp(1)
				}
				return m, nil

			case key.Matches(msg, m.keys.Down):
				if m.focus == focusChatInput {
					m.chatView.LineDown(1)
				} else {
					m.logView.LineDown(1)
				}
				return m, nil

			case key.Matches(msg, m.keys.PageUp):
				if m.focus == focusChatInput {
					m.chatView.HalfViewUp()
				} else {
					m.logView.HalfViewUp()
				}
				return m, nil

			case key.Matches(msg, m.keys.PageDown):
				if m.focus == focusChatInput {
					m.chatView.HalfViewDown()
				} else {
					m.logView.HalfViewDown()
				}
				return m, nil
			}
		}

		if m.connected && !m.processing {
			if m.focus == focusChatInput {
				switch {
				case key.Matches(msg, m.keys.Submit):
					// Strip OSC escape sequences (garbage from VS Code terminal)
					userMsg := stripOSC(m.chatInput.Value())
					if userMsg != "" {
						m.chatLog = append(m.chatLog, "[You] "+userMsg)
						m.renderedChatLog = renderChatLog(m.chatLog, m.chatView.Width, m.markdownRenderer)
						m.chatView.SetContent(m.renderedChatLog)
						m.chatView.GotoBottom()

						m.chatInput.Reset()
						m.processing = true
						m.statusMessage = "Processing..."
						cmds = append(cmds, m.spinner.Tick, callAIStream(m.mcpClient, userMsg))
						return m, tea.Batch(cmds...)
					}

				case key.Matches(msg, m.keys.FocusNext):
					m.focus = focusLogView
					m.chatInput.Blur()
					return m, nil

				default:
					m.chatInput, cmd = m.chatInput.Update(msg)
					cmds = append(cmds, cmd)
					return m, tea.Batch(cmds...)
				}
			} else if m.focus == focusLogView {
				switch {
				case key.Matches(msg, m.keys.FocusNext):
					m.focus = focusChatInput
					m.chatInput.Focus()
					cmds = append(cmds, textarea.Blink)
					return m, tea.Batch(cmds...)

				case key.Matches(msg, m.keys.FocusPrev):
					m.focus = focusChatInput
					m.chatInput.Focus()
					cmds = append(cmds, textarea.Blink)
					return m, tea.Batch(cmds...)

				case key.Matches(msg, m.keys.Up, m.keys.Down, m.keys.PageUp, m.keys.PageDown):
					m.logView, cmd = m.logView.Update(msg)
					cmds = append(cmds, cmd)
					return m, tea.Batch(cmds...)
				}
			}
		} else if m.processing && key.Matches(msg, m.keys.Quit) {
			return m, tea.Quit
		}
	}

	if m.focus == focusChatInput {
		_, isKey := msg.(tea.KeyMsg)
		if !isKey {
			m.chatInput, cmd = m.chatInput.Update(msg)
			cmds = append(cmds, cmd)
		}
	}
	m.chatView, cmd = m.chatView.Update(msg)
	cmds = append(cmds, cmd)
	m.logView, cmd = m.logView.Update(msg)
	cmds = append(cmds, cmd)

	return m, tea.Batch(cmds...)
}

// ============================================================================
// VIEW
// ============================================================================

func (m model) headerView() string {
	// Simple, reliable header
	title := lipgloss.NewStyle().
		Background(lipgloss.Color("#58a6ff")).
		Foreground(lipgloss.Color("#ffffff")).
		Bold(true).
		Padding(0, 1).
		Render(" KS-AI ")

	context := headerStyle.Render(fmt.Sprintf(" Ctx: %s ", m.kubeContext))
	namespace := headerStyle.Render(fmt.Sprintf(" Ns: %s ", m.kubeNamespace))

	// Fill remaining width
	usedWidth := runewidth.StringWidth(" KS-AI ") + 2 + 
		runewidth.StringWidth(fmt.Sprintf(" Ctx: %s ", m.kubeContext)) + 2 +
		runewidth.StringWidth(fmt.Sprintf(" Ns: %s ", m.kubeNamespace)) + 2
	spacerWidth := m.width - usedWidth
	if spacerWidth < 0 {
		spacerWidth = 0
	}

	return lipgloss.JoinHorizontal(lipgloss.Left,
		title,
		headerStyle.Width(spacerWidth).Render(""),
		context,
		namespace,
	)
}

func (m model) footerView() string {
	var mode string
	if m.processing {
		mode = m.spinner.View() + " Processing..."
	} else if m.focus == focusChatInput {
		mode = "Input"
	} else if m.focus == focusLogView {
		mode = "Log View"
	} else {
		mode = "Ready"
	}

	// Calculate scroll percentage
	scrollPct := 0
	if m.chatView.TotalLineCount() > 0 {
		scrollPct = int(float64(m.chatView.YOffset) / float64(max(1, m.chatView.TotalLineCount()-m.chatView.Height)) * 100)
		if scrollPct > 100 {
			scrollPct = 100
		}
	}
	scrollInfo := fmt.Sprintf(" [%d%%] ", scrollPct)

	statusText := fmt.Sprintf(" %s %s", mode, scrollInfo)
	if !m.connected {
		statusText = " Disconnected "
	}

	// 4-legged walking cat ASCII animation with wagging tail
	// Each frame shows different leg positions and tail movement
	walkingCat := []string{
		`  ╱|、   `,  // frame 1 - legs together
		` (˚ˎ。7  `,
		`  |、˜〵 `,
		`  じしˍ,)ノ`,
	}
	walkingCat2 := []string{
		`  ╱|、   `,  // frame 2 - legs apart
		` (˚ˎ。7  `,
		`  |、˜〵 `,
		` じ  しˍ,)~`,
	}
	walkingCat3 := []string{
		`  ╱|、   `,  // frame 3 - mid stride
		` (˚ˎ。7  `,
		`  |、˜〵 `,
		`  じ しˍ,)~~`,
	}
	
	// Simpler inline cat for footer (since we need single line)
	simpleCat := []string{
		` /\_/\  ╱  `,  // walking frame 1
		`( o.o ) ╱  `,
		` /\_/\   ╲ `,  // walking frame 2
		`( o.o )  ╲ `,
		` /\_/\  ~~ `,  // walking frame 3 with tail
		`( o.o ) ~~ `,
	}
	
	// Cute walking cat with legs for single line footer
	catWalk := []string{
		`  ∧,,,∧~ `,   // tail right
		` (  ̳• · •̳) `,
		`  /    づ♡`,
	}
	
	// Simple single-line walking cat with position
	footerCat := []string{
		`=^._.^=  ∫`,   // standing, tail up
		`=^._.^= ~~`,   // tail wagging
		` ^._.^=~~`,    // walking right
		`  ^._.^=~`,    // walking right
		`   ^._.^=`,    // walking right
		`~~=^._.^ `,    // tail left, walking left
		` ~=^._.^ `,    // walking left
		`  =^._.^ `,    // walking left
	}
	
	catFrame := footerCat[m.gradientOffset%len(footerCat)]
	
	// Calculate walking position
	maxPos := m.width/5
	if maxPos < 3 {
		maxPos = 3
	}
	catPos := (m.gradientOffset/3) % (maxPos * 2)
	if catPos > maxPos {
		catPos = maxPos*2 - catPos
	}
	
	// Unused vars to satisfy compiler
	_ = walkingCat
	_ = walkingCat2
	_ = walkingCat3
	_ = simpleCat
	_ = catWalk
	
	// Build the cat string with position
	catDisplay := strings.Repeat(" ", catPos) + catFrame

	m.help.Width = m.width
	helpViewContent := ""
	var helpHeight int
	if m.help.ShowAll {
		helpViewContent = m.help.View(m.keys)
		helpHeight = lipgloss.Height(helpViewContent)
	}

	helpHint := " F1 Help "
	statusWidth := m.width - runewidth.StringWidth(helpHint) - runewidth.StringWidth(catDisplay) - 4

	fullStatus := fmt.Sprintf("%s | %s", statusText, m.statusMessage)
	if statusWidth < 0 {
		statusWidth = 0
	}
	if runewidth.StringWidth(fullStatus) > statusWidth {
		fullStatus = runewidth.Truncate(fullStatus, statusWidth, "…")
	}

	statusLine := statusStyle.Width(m.width).Render(
		lipgloss.JoinHorizontal(lipgloss.Left,
			fullStatus,
			lipgloss.PlaceHorizontal(m.width-runewidth.StringWidth(fullStatus)-runewidth.StringWidth(helpHint)-runewidth.StringWidth(catDisplay)-2, lipgloss.Left, "", lipgloss.WithWhitespaceChars(" ")),
			lipgloss.NewStyle().Foreground(colorYellow).Render(catDisplay),
			subtleStyle.Render(helpHint),
		),
	)

	if m.help.ShowAll {
		helpContainer := lipgloss.NewStyle().Padding(1, 1).
			Border(lipgloss.NormalBorder(), true).
			BorderForeground(colorMuted).
			Width(m.width).
			Height(helpHeight + 2).
			Render(helpViewContent)
		return lipgloss.JoinVertical(lipgloss.Bottom, helpContainer, statusLine)
	}

	return statusLine
}

func (m model) View() string {
	if !m.ready {
		return baseStyle.Render("\n  Initializing KS-AI...")
	}

	header := m.headerView()
	footer := m.footerView()

	availableHeight := m.height - lipgloss.Height(header) - lipgloss.Height(footer)
	if availableHeight < 0 {
		availableHeight = 0
	}
	paneHeight := availableHeight
	leftPaneWidth := int(float64(m.width) * m.paneRatio)
	rightPaneWidth := m.width - leftPaneWidth

	leftInnerWidth := leftPaneWidth - 2
	rightInnerWidth := rightPaneWidth - 2

	chatTitle := titleStyle.Render("Chat")
	if m.focus == focusChatInput {
		m.chatInput.Prompt = m.chatInput.FocusedStyle.Prompt.Render("> ")
	} else {
		m.chatInput.Prompt = m.chatInput.BlurredStyle.Prompt.Render("┃ ")
	}
	chatInputView := m.chatInput.View()
	chatInputHeight := lipgloss.Height(chatInputView)
	chatViewHeight := paneHeight - 1 - chatInputHeight - 1

	if chatViewHeight < 0 {
		chatViewHeight = 0
	}
	if m.chatView.Width != leftInnerWidth || m.chatView.Height != chatViewHeight {
		m.chatView.Width = leftInnerWidth
		m.chatView.Height = chatViewHeight
		m.renderedChatLog = renderChatLog(m.chatLog, leftInnerWidth, m.markdownRenderer)
		m.chatView.SetContent(m.renderedChatLog)
		m.chatView.GotoBottom()
	}

	chatContent := lipgloss.JoinVertical(lipgloss.Top,
		chatTitle,
		m.chatView.View(),
		chatInputView,
	)

	var chatPaneStyle lipgloss.Style
	if m.focus == focusChatInput {
		chatPaneStyle = paneActiveStyle
	} else {
		chatPaneStyle = paneBaseStyle
	}
	leftPane := chatPaneStyle.Width(leftPaneWidth).Height(paneHeight).Padding(0, 1).
		Render(chatContent)

	logTitle := titleStyle.Render("Command Log")
	logViewHeight := paneHeight - 1
	if logViewHeight < 0 {
		logViewHeight = 0
	}

	if m.logView.Width != rightInnerWidth || m.logView.Height != logViewHeight {
		m.logView.Width = rightInnerWidth
		m.logView.Height = logViewHeight
		m.renderedCommandLog = renderCommandLog(m.lastCommandLog, rightInnerWidth)
		m.logView.SetContent(m.renderedCommandLog)
		m.logView.GotoBottom()
	}

	logContent := lipgloss.JoinVertical(lipgloss.Top,
		logTitle,
		m.logView.View(),
	)

	var logPaneStyle lipgloss.Style
	if m.focus == focusLogView {
		logPaneStyle = paneActiveStyle
	} else {
		logPaneStyle = paneBaseStyle
	}
	rightPane := logPaneStyle.Width(rightPaneWidth).Height(paneHeight).Padding(0, 1).
		Render(logContent)

	panes := lipgloss.JoinHorizontal(lipgloss.Top, leftPane, rightPane)
	return baseStyle.Render(lipgloss.JoinVertical(lipgloss.Left, header, panes, footer))
}

// ============================================================================
// MAIN
// ============================================================================

func init() {
	// CRITICAL: Set environment variable BEFORE any termenv/lipgloss code runs
	// This tells termenv the foreground/background colors without querying the terminal
	// Format: "foreground;background" where 0=black, 15=white
	os.Setenv("COLORFGBG", "15;0") // White on black (dark background)
	
	// Also set these for good measure
	lipgloss.SetColorProfile(termenv.TrueColor)
	lipgloss.SetHasDarkBackground(true)
}

func main() {
	// Removed tea.WithMouseAllMotion() to allow native terminal text selection
	// Users can now select text normally. Scrolling might require terminal support or Shift key.
	p := tea.NewProgram(initialModel(), tea.WithAltScreen(), tea.WithMouseCellMotion())
	if _, err := p.Run(); err != nil {
		fmt.Fprintf(os.Stderr, "Error running KS-AI: %v\n", err)
		os.Exit(1)
	}
}
