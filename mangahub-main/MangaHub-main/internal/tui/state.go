package tui

import (
	"fmt"
	"strings"
	"sync"
	"time"

	"mangahub/pkg/models"

	"github.com/rivo/tview"
)

type LibraryItem struct {
	MangaID        string `json:"manga_id"`
	Title          string `json:"title"`
	CurrentChapter int    `json:"current_chapter"`
	Status         string `json:"status"`
	Version        int    `json:"version"`
}

type AppState struct {
	App   *tview.Application
	Pages *tview.Pages

	// Server URLs
	BaseURL string
	TCPAddr string
	UDPAddr string
	WSURL   string

	// Auth Info
	Token    string
	UserID   string
	Username string
	// Issued by TCP authentication; deliberately not persisted in the login session file.
	TCPSessionID string

	// Live Data
	MangaCatalog     []*models.Manga
	UserLibrary      []LibraryItem
	NotificationList []string
	ActiveRoom       string

	// Connection status indicators
	TCPConnected  bool
	UDPSubscribed bool
	WSConnected   bool

	// Global UI Widgets
	StatusBar        *tview.TextView
	LibraryTable     *tview.Table
	CatalogTable     *tview.Table
	DetailView       *tview.TextView
	ChatMessagesView *tview.TextView
	NotifView        *tview.TextView

	mu sync.RWMutex
}

func NewAppState(app *tview.Application, pages *tview.Pages, baseURL, tcpAddr, udpAddr, wsURL string) *AppState {
	return &AppState{
		App:              app,
		Pages:            pages,
		BaseURL:          baseURL,
		TCPAddr:          tcpAddr,
		UDPAddr:          udpAddr,
		WSURL:            wsURL,
		ActiveRoom:       "general",
		NotificationList: make([]string, 0),
		MangaCatalog:     make([]*models.Manga, 0),
		UserLibrary:      make([]LibraryItem, 0),
	}
}

func (s *AppState) SetStatus(msg string) {
	if s.StatusBar == nil || s.App == nil {
		return
	}
	s.mu.RLock()
	userDisplay := "Guest"
	if s.Username != "" {
		userDisplay = s.Username
	}

	tcpDot := "[red]●[white]"
	if s.TCPConnected {
		tcpDot = "[green]●[white]"
	}

	udpDot := "[red]●[white]"
	if s.UDPSubscribed {
		udpDot = "[green]●[white]"
	}

	wsDot := "[red]●[white]"
	if s.WSConnected {
		wsDot = "[green]●[white]"
	}
	s.mu.RUnlock()

	text := fmt.Sprintf(
		" User: [yellow]%s[white] | TCP:%s UDP:%s WS:%s | %s",
		userDisplay, tcpDot, udpDot, wsDot, msg,
	)

	// Run in goroutine to prevent deadlocking if called from the main UI thread
	go func() {
		s.App.QueueUpdateDraw(func() {
			s.StatusBar.SetText(text)
		})
	}()
}

func formatNotificationsText(list []string) string {
	var sb strings.Builder
	sb.WriteString("[#5eead4::b]The latest from your reading world[-:-:-]\n")
	sb.WriteString(fmt.Sprintf("[#8fa4bd]%d recent alerts / best-effort delivery[-]\n\n", len(list)))
	if len(list) == 0 {
		sb.WriteString("No new chapters yet.\n\nSign in and press s to subscribe.\nFor a connected demo, press t to publish a chapter.\n\n[#8fa4bd]Alerts arrive here automatically while you browse.[-]")
		return sb.String()
	}
	for _, n := range list {
		escaped := tview.Escape(n)
		trimmed := strings.TrimSpace(n)
		if strings.HasPrefix(trimmed, "⚡") || strings.Contains(n, "] ⚡") {
			fmt.Fprintf(&sb, "[#5eead4]NEW CHAPTER[-]\n%s\n\n", escaped)
		} else {
			fmt.Fprintf(&sb, "[#5eead4]NEW CHAPTER[-]\n[yellow]⚡[-] %s\n\n", escaped)
		}
	}
	return sb.String()
}

func (s *AppState) AddNotification(notif string) {
	s.mu.Lock()
	entry := fmt.Sprintf("[%s] %s", time.Now().Format("15:04:05"), notif)
	s.NotificationList = append([]string{entry}, s.NotificationList...)
	if len(s.NotificationList) > 50 {
		s.NotificationList = s.NotificationList[:50]
	}
	if s.App == nil {
		if s.NotifView != nil {
			s.NotifView.SetText(formatNotificationsText(s.NotificationList))
		}
		s.mu.Unlock()
		return
	}
	s.mu.Unlock()

	go func() {
		s.App.QueueUpdateDraw(func() {
			if s.NotifView != nil {
				s.mu.RLock()
				latest := make([]string, len(s.NotificationList))
				copy(latest, s.NotificationList)
				s.mu.RUnlock()
				s.NotifView.SetText(formatNotificationsText(latest))
			}
		})
		s.SetStatus(fmt.Sprintf("[yellow]🔔 %s[white]", tview.Escape(notif)))
	}()
}
