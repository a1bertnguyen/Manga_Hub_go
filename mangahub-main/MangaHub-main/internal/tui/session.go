package tui

import (
	"encoding/json"
	"os"
	"strings"
)

// Session represents saved authentication credentials for persistent TUI logins
type Session struct {
	Token    string `json:"token"`
	UserID   string `json:"user_id"`
	Username string `json:"username"`
}

const sessionFileName = ".tui_session.json"

func sessionFilePath() (string, bool) {
	raw := strings.TrimSpace(os.Getenv("TUI_SESSION_FILE"))
	if raw == "" {
		return sessionFileName, true
	}
	if strings.EqualFold(raw, "none") || strings.EqualFold(raw, "off") {
		return "", false
	}
	return raw, true
}

// SaveSession writes credentials to a local session file
func SaveSession(token, userID, username string) error {
	path, enabled := sessionFilePath()
	if !enabled {
		return nil
	}
	s := Session{
		Token:    token,
		UserID:   userID,
		Username: username,
	}
	data, err := json.MarshalIndent(s, "", "  ")
	if err != nil {
		return err
	}
	return os.WriteFile(path, data, 0600)
}

// LoadSession reads credentials from the local session file if present
func LoadSession() (*Session, error) {
	path, enabled := sessionFilePath()
	if !enabled {
		return nil, os.ErrNotExist
	}
	data, err := os.ReadFile(path)
	if err != nil {
		return nil, err
	}
	var s Session
	if err := json.Unmarshal(data, &s); err != nil {
		return nil, err
	}
	if s.Token == "" || s.Username == "" {
		return nil, os.ErrNotExist
	}
	return &s, nil
}

// ClearSession removes the local session file on logout
func ClearSession() error {
	path, enabled := sessionFilePath()
	if !enabled {
		return nil
	}
	if _, err := os.Stat(path); os.IsNotExist(err) {
		return nil
	}
	return os.Remove(path)
}

