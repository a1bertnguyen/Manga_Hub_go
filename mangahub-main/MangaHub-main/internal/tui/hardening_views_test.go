package tui

import (
	"fmt"
	"net/http"
	"net/http/httptest"
	"strings"
	"sync"
	"sync/atomic"
	"testing"
	"time"

	"mangahub/pkg/models"

	"github.com/gdamore/tcell/v2"
	"github.com/gorilla/websocket"
	"github.com/rivo/tview"
)

func waitForCondition(t *testing.T, c *UIController, label string, cond func() bool) {
	t.Helper()
	deadline := time.Now().Add(3 * time.Second)
	for time.Now().Before(deadline) {
		ok := false
		uiDo(t, c, func() { ok = cond() })
		if ok {
			return
		}
		time.Sleep(15 * time.Millisecond)
	}
	t.Fatalf("timed out waiting for %s", label)
}

func TestPopulateLibraryTablePreservesTotalsAfterNarrowedCatalog(t *testing.T) {
	mangaAID := "hardening-manga-a"
	mangaBID := "hardening-manga-b"
	t.Cleanup(func() {
		knownMangaTotalsMu.Lock()
		delete(knownMangaTotals, mangaAID)
		delete(knownMangaTotals, mangaBID)
		knownMangaTotalsMu.Unlock()
	})

	table := tview.NewTable()
	items := []LibraryItem{
		{MangaID: mangaAID, Title: "Alpha Quest", CurrentChapter: 50, Status: "reading"},
		{MangaID: mangaBID, Title: "Beta Blade", CurrentChapter: 10, Status: "reading"},
	}

	fullCatalog := []*models.Manga{
		{ID: mangaAID, Title: "Alpha Quest", TotalChapters: 100},
		{ID: mangaBID, Title: "Beta Blade", TotalChapters: 20},
	}
	populateLibraryTable(table, items, fullCatalog)

	if got := table.GetCell(1, 1).Text; !strings.Contains(got, "50 / 100") {
		t.Fatalf("expected initial manga A chapters '50 / 100', got %q", got)
	}
	if got := table.GetCell(1, 2).Text; !strings.Contains(got, "50%") || strings.Contains(got, "--") {
		t.Fatalf("expected initial manga A progress bar with 50%%, got %q", got)
	}

	// Narrow catalog search to only manga B; manga A's total chapters and progress bar must persist.
	narrowedCatalog := []*models.Manga{
		{ID: mangaBID, Title: "Beta Blade", TotalChapters: 20},
	}
	populateLibraryTable(table, items, narrowedCatalog)

	if got := table.GetCell(1, 1).Text; !strings.Contains(got, "50 / 100") {
		t.Fatalf("expected manga A chapters '50 / 100' after narrowed catalog, got %q", got)
	}
	if got := table.GetCell(1, 2).Text; !strings.Contains(got, "50%") || strings.Contains(got, "--") {
		t.Fatalf("expected manga A progress bar with 50%% after narrowed catalog, got %q", got)
	}
	if got := table.GetCell(2, 1).Text; !strings.Contains(got, "10 / 20") {
		t.Fatalf("expected manga B chapters '10 / 20', got %q", got)
	}

	// Empty/nil catalog must also preserve previously cached totals.
	populateLibraryTable(table, items, nil)
	if got := table.GetCell(1, 1).Text; !strings.Contains(got, "50 / 100") {
		t.Fatalf("expected manga A chapters '50 / 100' with nil catalog, got %q", got)
	}
}

func TestQuickStepChapterAtZeroMakesNoHTTPRequest(t *testing.T) {
	var requests atomic.Int32
	c, _ := newTestUI(t, http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		requests.Add(1)
		w.Header().Set("Content-Type", "application/json")
		fmt.Fprint(w, `{}`)
	}))

	uiDo(t, c, func() {
		c.state.setSession("tok", "u1", "alice")
		c.quickStepChapter(LibraryItem{
			MangaID:        "manga-zero",
			Title:          "Zero Chapter Test",
			CurrentChapter: 0,
			Status:         "reading",
		}, -1)
	})

	waitForCondition(t, c, "chapter 0 status message", func() bool {
		return strings.Contains(c.state.StatusBar.GetText(true), "Already at chapter 0")
	})

	time.Sleep(50 * time.Millisecond)
	if got := requests.Load(); got != 0 {
		t.Fatalf("expected 0 HTTP requests when stepping -1 at chapter 0, got %d", got)
	}
}

func TestProfileViewAndNotificationsUseDynamicAddresses(t *testing.T) {
	c, screen := newTestUI(t, nil)
	customTCP := "10.20.30.40:19090"
	customUDP := "10.20.30.40:19091"

	uiDo(t, c, func() {
		c.state.TCPAddr = customTCP
		c.state.UDPAddr = customUDP
		c.state.setSession("tok", "u1", "alice")
		c.state.setConnection("tcp", true)
		c.state.setConnection("udp", true)
		c.state.setConnection("ws", true)
		c.state.mu.Lock()
		c.state.ActiveRoom = "one-piece"
		c.state.mu.Unlock()
		c.SwitchTab("auth")
	})

	waitForCondition(t, c, "profile view rendered with custom addresses", func() bool {
		text := discussionScreenText(screen)
		return strings.Contains(text, customTCP) && strings.Contains(text, customUDP)
	})

	rendered := discussionScreenText(screen)
	if strings.Contains(rendered, ":9090") || strings.Contains(rendered, ":9091") {
		t.Fatalf("profile view still rendered hardcoded default ports:\n%s", rendered)
	}
	if !strings.Contains(rendered, "#one-piece") {
		t.Fatalf("profile view missing active room #one-piece:\n%s", rendered)
	}

	uiDo(t, c, func() {
		c.SwitchTab("notifications")
	})
	waitForCondition(t, c, "notifications status uses dynamic UDP address", func() bool {
		status := c.state.StatusBar.GetText(true)
		return strings.Contains(status, customUDP) && !strings.Contains(status, "port 9091")
	})
}

func TestDiscussionReconnectsSameRoomWhenDisconnectedNoRace(t *testing.T) {
	connectedRooms := make(chan string, 16)
	var (
		connsMu sync.Mutex
		conns   []*websocket.Conn
	)
	server := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		upgrader := websocket.Upgrader{}
		conn, err := upgrader.Upgrade(w, r, nil)
		if err != nil {
			return
		}
		connsMu.Lock()
		conns = append(conns, conn)
		connsMu.Unlock()
		connectedRooms <- r.URL.Query().Get("room")
		defer conn.Close()
		for {
			if _, _, err := conn.ReadMessage(); err != nil {
				return
			}
		}
	}))
	t.Cleanup(func() {
		connsMu.Lock()
		for _, conn := range conns {
			_ = conn.Close()
		}
		connsMu.Unlock()
		server.Close()
	})

	c, _ := newTestUI(t, nil)
	t.Cleanup(c.chat.Close)

	uiDo(t, c, func() {
		c.state.setSession("alice", "alice", "alice")
		c.state.WSURL = "ws" + strings.TrimPrefix(server.URL, "http")
		c.SwitchTab("discussion")
	})

	select {
	case room := <-connectedRooms:
		if room != "general" {
			t.Fatalf("expected initial connection to room general, got %q", room)
		}
	case <-time.After(3 * time.Second):
		t.Fatal("timed out waiting for initial WebSocket connection")
	}
	waitForCondition(t, c, "initial ws connection", func() bool { return c.state.connected("ws") })

	// Simulate disconnect while ActiveRoom remains "general".
	c.chat.Close()
	waitForCondition(t, c, "ws disconnected", func() bool { return !c.state.connected("ws") })

	// Focus rooms list (item 0 is #general) and press Enter to reconnect to the same room.
	uiDo(t, c, func() {
		roomList := c.focus["discussion"][1].(*tview.List)
		roomList.SetCurrentItem(0)
		c.state.App.SetFocus(roomList)
		uiKey(c, tcell.KeyEnter, 0)
	})

	select {
	case room := <-connectedRooms:
		if room != "general" {
			t.Fatalf("expected reconnect to room general, got %q", room)
		}
	case <-time.After(3 * time.Second):
		t.Fatal("pressing Enter on already-active disconnected room did not reconnect")
	}
	waitForCondition(t, c, "reconnected ws", func() bool { return c.state.connected("ws") })

	// Exercise concurrent SwitchTab("discussion"), room selection, and buildProfileView under -race.
	var wg sync.WaitGroup
	wg.Add(1)
	go func() {
		defer wg.Done()
		for i := 0; i < 10; i++ {
			c.state.mu.RLock()
			_ = c.state.ActiveRoom
			c.state.mu.RUnlock()
			time.Sleep(time.Millisecond)
		}
	}()
	for i := 0; i < 4; i++ {
		idx := i % 2
		uiDo(t, c, func() {
			roomList := c.focus["discussion"][1].(*tview.List)
			roomList.SetCurrentItem(idx)
			c.state.App.SetFocus(roomList)
			uiKey(c, tcell.KeyEnter, 0)
			_ = c.buildProfileView()
			c.SwitchTab("discussion")
		})
	}
	wg.Wait()
}
