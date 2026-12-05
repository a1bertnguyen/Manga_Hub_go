package tui

import (
	"bufio"
	"encoding/json"
	"fmt"
	"net"
	"sync"
	"time"
)

type TCPWorker struct {
	state   *AppState
	stop    chan struct{}
	running bool
	conn    net.Conn
	mu      sync.Mutex
}

func NewTCPWorker(state *AppState) *TCPWorker {
	return &TCPWorker{
		state: state,
	}
}

func (w *TCPWorker) Start() {
	w.mu.Lock()
	if w.running {
		w.mu.Unlock()
		return
	}
	w.running = true
	w.stop = make(chan struct{})
	stopChan := w.stop
	w.mu.Unlock()

	go func() {
		for {
			select {
			case <-stopChan:
				return
			default:
				if w.state.userID() == "" {
					select {
					case <-stopChan:
						return
					case <-time.After(1 * time.Second):
						continue
					}
				}

				if !w.connectAndListen(stopChan) {
					w.mu.Lock()
					if w.stop == stopChan {
						w.running = false
					}
					w.mu.Unlock()
					return
				}

				select {
				case <-stopChan:
					return
				case <-time.After(3 * time.Second): // backoff before reconnect
				}
			}
		}
	}()
}

func (w *TCPWorker) Stop() {
	w.mu.Lock()
	if !w.running {
		w.mu.Unlock()
		return
	}
	w.running = false
	close(w.stop)
	if w.conn != nil {
		_ = w.conn.Close()
		w.conn = nil
	}
	w.state.setConnection("tcp", false)
	w.mu.Unlock()
}

func (w *TCPWorker) connectAndListen(stopChan chan struct{}) bool {
	conn, err := net.DialTimeout("tcp", w.state.TCPAddr, 3*time.Second)
	if err != nil {
		w.state.setConnection("tcp", false)
		w.state.SetStatus("[red]TCP sync disconnected (retrying...)[white]")
		return true
	}

	w.mu.Lock()
	select {
	case <-stopChan:
		w.mu.Unlock()
		_ = conn.Close()
		return false
	default:
		w.conn = conn
	}
	w.mu.Unlock()

	defer func() {
		_ = conn.Close()
		w.mu.Lock()
		if w.conn == conn {
			w.conn = nil
			w.state.setConnection("tcp", false)
		}
		w.mu.Unlock()
	}()

	// 1. Send first-message authentication
	authPayload := map[string]string{
		"type":    "auth",
		"token":   w.state.token(),
		"user_id": w.state.userID(),
	}
	authBytes, _ := json.Marshal(authPayload)
	_, err = conn.Write(append(authBytes, '\n'))
	if err != nil {
		w.state.setConnection("tcp", false)
		return true
	}

	authFailed := false
	scanner := bufio.NewScanner(conn)
	for scanner.Scan() {
		line := scanner.Bytes()
		if len(line) == 0 {
			continue
		}

		var event struct {
			Type       string `json:"type"`
			Message    string `json:"message"`
			UserID     string `json:"user_id"`
			SessionID  string `json:"session_id"`
			MangaID    string `json:"manga_id"`
			MangaTitle string `json:"manga_title"`
			Chapter    int    `json:"chapter"`
			Status     string `json:"status"`
			Version    int    `json:"version"`
		}

		if err := json.Unmarshal(line, &event); err != nil {
			continue
		}
		if event.Type == "authenticated" && event.UserID == w.state.userID() {
			if event.SessionID == "" {
				break
			}
			w.mu.Lock()
			select {
			case <-stopChan:
				w.mu.Unlock()
				return false
			default:
			}
			w.state.mu.Lock()
			w.state.TCPSessionID = event.SessionID
			w.state.TCPConnected = true
			w.state.mu.Unlock()
			w.mu.Unlock()
			w.state.SetStatus("[green]TCP session authenticated[white]")
			continue
		}
		if event.Type == "error" {
			if event.Message == "authentication_failed" {
				authFailed = true
			}
			break
		}

		if event.Type == "progress_updated" && event.UserID == w.state.userID() {
			title := event.MangaTitle
			if title == "" {
				title = event.MangaID
			}

			// Update in-memory user library
			w.state.mu.Lock()
			found := false
			updated := false
			for idx := range w.state.UserLibrary {
				if w.state.UserLibrary[idx].MangaID == event.MangaID {
					if event.Version <= w.state.UserLibrary[idx].Version {
						found = true
						break
					}
					w.state.UserLibrary[idx].CurrentChapter = event.Chapter
					w.state.UserLibrary[idx].Version = event.Version
					if event.Status != "" {
						w.state.UserLibrary[idx].Status = event.Status
					}
					found = true
					updated = true
					break
				}
			}
			if !found {
				w.state.UserLibrary = append(w.state.UserLibrary, LibraryItem{
					MangaID:        event.MangaID,
					Title:          title,
					CurrentChapter: event.Chapter,
					Status:         event.Status,
					Version:        event.Version,
				})
				updated = true
			}
			w.state.mu.Unlock()

			if !updated {
				continue
			}

			// Dispatch UI redraw
			if w.state.App != nil && w.state.LibraryTable != nil {
				w.state.App.QueueUpdateDraw(func() {
					if w.state.LibraryTable != nil {
						w.state.mu.RLock()
						items := make([]LibraryItem, len(w.state.UserLibrary))
						copy(items, w.state.UserLibrary)
						catalog := w.state.MangaCatalog
						w.state.mu.RUnlock()
						populateLibraryTable(w.state.LibraryTable, items, catalog)
					}
				})
			}
			w.state.SetStatus(fmt.Sprintf(
				"[green]⚡ [TCP Sync][white] %s -> Chapter %d (v%d)",
				title, event.Chapter, event.Version,
			))
		}
	}

	if authFailed {
		w.mu.Lock()
		if w.conn == conn {
			w.conn = nil
		}
		w.mu.Unlock()
		w.state.setConnection("tcp", false)
		w.state.SetStatus("[red]TCP authentication failed (session expired). Sign in again via F10.[white]")
		return false
	}

	select {
	case <-stopChan:
		return false
	default:
		w.state.setConnection("tcp", false)
		w.state.SetStatus("[red]TCP sync connection lost[white]")
		return true
	}
}
