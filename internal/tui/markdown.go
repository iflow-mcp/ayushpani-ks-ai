package tui

import (
	"regexp"
	"strings"

	"github.com/charmbracelet/glamour"
	"github.com/charmbracelet/lipgloss"
)

// MarkdownRenderer handles markdown rendering in terminal UIs.
type MarkdownRenderer struct {
	renderer *glamour.TermRenderer
	width    int
}

// CodeBlock represents an extracted code block from markdown.
type CodeBlock struct {
	Content  string
	Language string
	StartPos int
	EndPos   int
}

// NewMarkdownRenderer creates a glamour-based markdown renderer optimized for terminal output.
func NewMarkdownRenderer(width int) (*MarkdownRenderer, error) {
	r, err := glamour.NewTermRenderer(
		glamour.WithAutoStyle(),
		glamour.WithWordWrap(width-8),
		glamour.WithPreservedNewLines(),
	)
	if err != nil {
		return nil, err
	}

	return &MarkdownRenderer{
		renderer: r,
		width:    width,
	}, nil
}

// Render converts markdown to ANSI-styled text for terminal output.
func (mr *MarkdownRenderer) Render(markdown string) (string, error) {
	if markdown == "" {
		return "", nil
	}

	// Pre-process to improve rendering
	markdown = mr.preprocessMarkdown(markdown)

	rendered, err := mr.renderer.Render(markdown)
	if err != nil {
		// Fallback to cleaned markdown if rendering fails
		return mr.fallbackRender(markdown), nil
	}

	// Post-process to clean up rendering artifacts
	rendered = mr.postprocessRendered(rendered)

	return strings.TrimSpace(rendered), nil
}

// preprocessMarkdown cleans up markdown before rendering
func (mr *MarkdownRenderer) preprocessMarkdown(md string) string {
	// Ensure proper spacing around code blocks
	md = regexp.MustCompile(`([^\n])(`+"```"+`)`).ReplaceAllString(md, "$1\n$2")
	md = regexp.MustCompile(`(`+"```"+`\w*\n)`).ReplaceAllString(md, "\n$1")

	// Clean up excessive newlines
	md = regexp.MustCompile(`\n{4,}`).ReplaceAllString(md, "\n\n\n")

	return md
}

// postprocessRendered cleans up rendered output
func (mr *MarkdownRenderer) postprocessRendered(rendered string) string {
	// Remove excessive blank lines
	rendered = regexp.MustCompile(`\n{4,}`).ReplaceAllString(rendered, "\n\n\n")
	return rendered
}

// fallbackRender provides basic markdown rendering when glamour fails
func (mr *MarkdownRenderer) fallbackRender(md string) string {
	result := md

	// Bold
	result = regexp.MustCompile(`\*\*(.+?)\*\*`).ReplaceAllString(result,
		lipgloss.NewStyle().Bold(true).Render("$1"))

	// Italic
	result = regexp.MustCompile(`\*(.+?)\*`).ReplaceAllString(result,
		lipgloss.NewStyle().Italic(true).Render("$1"))

	// Inline code
	result = regexp.MustCompile("`([^`]+)`").ReplaceAllString(result,
		lipgloss.NewStyle().
			Foreground(lipgloss.Color("#FF79C6")).
			Background(lipgloss.Color("#282A36")).
			Render(" $1 "))

	// Headers
	result = regexp.MustCompile(`(?m)^### (.+)$`).ReplaceAllString(result,
		lipgloss.NewStyle().Bold(true).Foreground(lipgloss.Color("#BD93F9")).Render("$1"))
	result = regexp.MustCompile(`(?m)^## (.+)$`).ReplaceAllString(result,
		lipgloss.NewStyle().Bold(true).Foreground(lipgloss.Color("#8BE9FD")).Render("$1"))
	result = regexp.MustCompile(`(?m)^# (.+)$`).ReplaceAllString(result,
		lipgloss.NewStyle().Bold(true).Foreground(lipgloss.Color("#50FA7B")).Render("$1"))

	return result
}

// RenderInBox renders markdown content inside a bordered box with an optional title.
func (mr *MarkdownRenderer) RenderInBox(markdown string, title string) (string, error) {
	rendered, err := mr.Render(markdown)
	if err != nil {
		return markdown, err
	}

	boxStyle := lipgloss.NewStyle().
		Border(lipgloss.RoundedBorder()).
		BorderForeground(lipgloss.Color("#7D56F4")).
		Padding(1, 2).
		Width(mr.width - 4)

	content := rendered
	if title != "" {
		titleStyle := lipgloss.NewStyle().
			Bold(true).
			Foreground(lipgloss.Color("#04B575"))
		content = titleStyle.Render(title) + "\n\n" + rendered
	}

	return boxStyle.Render(content), nil
}

// DetectMarkdown checks if a string likely contains markdown syntax.
func DetectMarkdown(text string) bool {
	patterns := []string{
		"```", "##", "**", "__", "*", "`", "---", "- [ ]", "| ", "[", ">", "1. ",
	}

	matchCount := 0
	for _, pattern := range patterns {
		if strings.Contains(text, pattern) {
			matchCount++
			if matchCount >= 2 {
				return true
			}
		}
	}

	return strings.Contains(text, "```") ||
		(strings.Contains(text, "##") && strings.Contains(text, "\n"))
}

// ExtractCodeBlocks extracts fenced code blocks (```lang ... ```) from markdown text.
func ExtractCodeBlocks(markdown string) []CodeBlock {
	var blocks []CodeBlock

	codeBlockRegex := regexp.MustCompile("(?s)```([a-zA-Z0-9+-]*)\\n(.*?)```")
	matches := codeBlockRegex.FindAllStringSubmatchIndex(markdown, -1)

	for _, match := range matches {
		if len(match) >= 6 {
			language := ""
			if match[2] != -1 && match[3] != -1 {
				language = markdown[match[2]:match[3]]
			}

			code := ""
			if match[4] != -1 && match[5] != -1 {
				code = markdown[match[4]:match[5]]
			}

			blocks = append(blocks, CodeBlock{
				Content:  strings.TrimSpace(code),
				Language: strings.TrimSpace(language),
				StartPos: match[0],
				EndPos:   match[1],
			})
		}
	}

	return blocks
}

// GetCodeBlocksAsText returns all code blocks concatenated with separators
func GetCodeBlocksAsText(markdown string) string {
	blocks := ExtractCodeBlocks(markdown)
	if len(blocks) == 0 {
		return ""
	}

	var sb strings.Builder
	for i, block := range blocks {
		if i > 0 {
			sb.WriteString("\n\n---\n\n")
		}
		if block.Language != "" {
			sb.WriteString("// Language: ")
			sb.WriteString(block.Language)
			sb.WriteString("\n")
		}
		sb.WriteString(block.Content)
	}

	return sb.String()
}

// UpdateWidth recreates the renderer when terminal width changes.
func (mr *MarkdownRenderer) UpdateWidth(width int) error {
	r, err := glamour.NewTermRenderer(
		glamour.WithAutoStyle(),
		glamour.WithWordWrap(width-8),
		glamour.WithPreservedNewLines(),
	)
	if err != nil {
		return err
	}

	mr.renderer = r
	mr.width = width
	return nil
}

// SyntaxHighlight applies basic syntax highlighting to code.
func SyntaxHighlight(code, language string) string {
	keywordStyle := lipgloss.NewStyle().Foreground(lipgloss.Color("#FF79C6"))
	stringStyle := lipgloss.NewStyle().Foreground(lipgloss.Color("#F1FA8C"))
	commentStyle := lipgloss.NewStyle().Foreground(lipgloss.Color("#6272A4")).Italic(true)
	functionStyle := lipgloss.NewStyle().Foreground(lipgloss.Color("#50FA7B"))
	numberStyle := lipgloss.NewStyle().Foreground(lipgloss.Color("#BD93F9"))

	result := code

	switch strings.ToLower(language) {
	case "go", "golang":
		keywords := []string{"func", "var", "const", "package", "import", "return", "if", "else", "for", "range", "type", "struct", "interface"}
		for _, kw := range keywords {
			pattern := regexp.MustCompile(`\b` + kw + `\b`)
			result = pattern.ReplaceAllString(result, keywordStyle.Render(kw))
		}

	case "python", "py":
		keywords := []string{"def", "class", "import", "from", "return", "if", "elif", "else", "for", "while", "try", "except", "with", "as"}
		for _, kw := range keywords {
			pattern := regexp.MustCompile(`\b` + kw + `\b`)
			result = pattern.ReplaceAllString(result, keywordStyle.Render(kw))
		}

	case "javascript", "js", "typescript", "ts":
		keywords := []string{"function", "const", "let", "var", "return", "if", "else", "for", "while", "class", "async", "await"}
		for _, kw := range keywords {
			pattern := regexp.MustCompile(`\b` + kw + `\b`)
			result = pattern.ReplaceAllString(result, keywordStyle.Render(kw))
		}
	}

	// Comments (// or # or /* */)
	result = regexp.MustCompile(`(?m)//.*$`).ReplaceAllStringFunc(result, func(s string) string {
		return commentStyle.Render(s)
	})
	result = regexp.MustCompile(`(?m)#.*$`).ReplaceAllStringFunc(result, func(s string) string {
		return commentStyle.Render(s)
	})
	result = regexp.MustCompile(`(?s)/\*.*?\*/`).ReplaceAllStringFunc(result, func(s string) string {
		return commentStyle.Render(s)
	})

	// Strings
	result = regexp.MustCompile(`"[^"]*"`).ReplaceAllStringFunc(result, func(s string) string {
		return stringStyle.Render(s)
	})
	result = regexp.MustCompile(`'[^']*'`).ReplaceAllStringFunc(result, func(s string) string {
		return stringStyle.Render(s)
	})

	// Numbers
	result = regexp.MustCompile(`\b\d+\b`).ReplaceAllStringFunc(result, func(s string) string {
		return numberStyle.Render(s)
	})

	// Function names (simple heuristic)
	result = regexp.MustCompile(`\b[A-Za-z_]\w*\s*\(`).ReplaceAllStringFunc(result, func(s string) string {
		return functionStyle.Render(strings.TrimSpace(s))
	})

	return result
}
