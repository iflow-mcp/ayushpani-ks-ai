package main

import (
	"os"
)

// This file's init runs BEFORE main.go's global variable declarations
// because files are processed in alphabetical order, and "_" comes before "m"
func init() {
	// CRITICAL: Set COLORFGBG to prevent termenv from querying the terminal
	// This stops the "]11;rgb:..." garbage from appearing in input
	os.Setenv("COLORFGBG", "15;0")
}
