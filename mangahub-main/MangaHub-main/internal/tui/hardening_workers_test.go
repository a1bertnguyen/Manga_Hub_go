package tui

import (
	"bufio"
	"encoding/json"
	"errors"
	"net"
	"net/http"
	"net/http/httptest"
	"os"
	"path/filepath"
	"strings"
	"sync/atomic"
	"testing"
	"time"

	"github.com/gorilla/websocket"
	"github.com/rivo/tview"
)

func TestSession_EnvOverrideCustomPathAndNone(t *testing.T) {
	t.Run("custom path", func(t *testing.T) {
		tmpDir := t.TempDir()
		customPath := filepath.Join(tmpDir, "alice_session.json")
		t.Setenv("TUI_SESSION_FILE", customPath)

		if _, err := LoadSession(); !errors.Is(err, os.ErrNotExist) {
			t.Fatalf("expected ErrNotExist before save, got %v", err)
		}

		if err := SaveSession("tok-alice", "usr-alice", "alice"); err != nil {
			t.Fatalf("SaveSession failed: %v", err)
		}
		if _, err := os.Stat(customPath); err != nil {
			t.Fatalf("expected session file at %s: %v", customPath, err)
		}

		sess, err := LoadSession()
		if err != nil {
			t.Fatalf("LoadSession failed: %v", err)
		}
		if sess.Token != "tok-alice" || sess.UserID != "usr-alice" || sess.Username != "alice" {
			t.Fatalf("unexpected session: %+v", sess)
		}

		if err := ClearSession(); err != nil {
			t.Fatalf("ClearSession failed: %v", err)
		}
		if _, err := os.Stat(customPath); !errors.Is(err, os.ErrNotExist) {
			t.Fatalf("expected custom session file to be removed, got %v", err)
		}
	})

	for _, disabled := range []string{"none", "NONE", "off", "Off"} {
		t.Run("disabled_"+disabled, func(t *testing.T) {
			t.Chdir(t.TempDir())
			t.Setenv("TUI_SESSION_FILE", disabled)

			if err := SaveSession("tok-bob", "usr-bob", "bob"); err != nil {
				t.Fatalf("SaveSession in %q mode should be a no-op, got %v", disabled, err)
			}
			if _, err := os.Stat(sessionFileName); !errors.Is(err, os.ErrNotExist) {
				t.Fatalf("SaveSession in %q mode must not write default session file", disabled)
			}
			sess, err := LoadSession()
			if sess != nil || !errors.Is(err, os.ErrNotExist) {
				t.Fatalf("LoadSession in %q mode got (%+v, %v), want (nil, os.ErrNotExist)", disabled, sess, err)
			}
			if err := ClearSession(); err != nil {
				t.Fatalf("ClearSession in %q mode should return nil, got %v", disabled, err)
			}
		})
	}
}

func TestTCPWorker_HandshakeSyncAndStaleVersion(t *testing.T) {
	ln, err := net.Listen("tcp", "127.0.0.1:0")
	if err != nil {
		t.Fatal(err)
	}
	defer ln.Close()

	serverErr := make(chan error, 1)
	releaseServer := make(chan struct{})
	defer close(releaseServer)

	go func() {
		conn, err := ln.Accept()
		if err != nil {
			serverErr <- err
			return
		}
		defer conn.Close()

		reader := bufio.NewReader(conn)
		line, err := reader.ReadBytes('\n')
		if err != nil {
			serverErr <- err
			return
		}
		var auth map[string]string
		if err := json.Unmarshal(line, &auth); err != nil {
			serverErr <- err
			return
		}
		if auth["type"] != "auth" || auth["token"] != "jwt-valid" || auth["user_id"] != "u-1" {
			serverErr <- errors.New("unexpected auth payload: " + string(line))
			return
		}

		frames := []string{
			`{"type":"authenticated","user_id":"u-1","session_id":"sess-tcp-42"}`,
			`{"type":"progress_updated","user_id":"u-1","manga_id":"m-1","manga_title":"One Piece","chapter":12,"status":"reading","version":5}`,
			`{"type":"progress_updated","user_id":"u-1","manga_id":"m-1","manga_title":"One Piece","chapter":3,"status":"plan_to_read","version":4}`,
			`{"type":"progress_updated","user_id":"u-1","manga_id":"m-1","manga_title":"One Piece","chapter":9,"status":"plan_to_read","version":5}`,
			`{"type":"progress_updated","user_id":"u-1","manga_id":"m-2","manga_title":"Frieren","chapter":20,"status":"reading","version":1}`,
		}
		for _, f := range frames {
			if _, err := conn.Write([]byte(f + "\n")); err != nil {
				serverErr <- err
				return
			}
		}
		serverErr <- nil
		<-releaseServer
	}()

	state := NewAppState(nil, nil, "", ln.Addr().String(), "", "")
	state.setSession("jwt-valid", "u-1", "alice")
	state.UserLibrary = []LibraryItem{
		{MangaID: "m-1", Title: "One Piece", CurrentChapter: 1, Status: "reading", Version: 2},
	}

	worker := NewTCPWorker(state)
	worker.Start()
	defer worker.Stop()

	if err := <-serverErr; err != nil {
		t.Fatalf("mock TCP server error: %v", err)
	}

	deadline := time.Now().Add(2 * time.Second)
	for time.Now().Before(deadline) {
		state.mu.RLock()
		ready := state.TCPConnected && state.TCPSessionID == "sess-tcp-42" && len(state.UserLibrary) == 2
		state.mu.RUnlock()
		if ready {
			break
		}
		time.Sleep(10 * time.Millisecond)
	}

	if !state.connected("tcp") || state.tcpSessionID() != "sess-tcp-42" {
		t.Fatalf("expected authenticated TCP session sess-tcp-42, got connected=%v session=%q", state.connected("tcp"), state.tcpSessionID())
	}

	state.mu.RLock()
	defer state.mu.RUnlock()
	if len(state.UserLibrary) != 2 {
		t.Fatalf("expected 2 library items, got %d", len(state.UserLibrary))
	}
	if state.UserLibrary[0].CurrentChapter != 12 || state.UserLibrary[0].Version != 5 || state.UserLibrary[0].Status != "reading" {
		t.Fatalf("stale version overwrote item or update missed: %+v", state.UserLibrary[0])
	}
	if state.UserLibrary[1].MangaID != "m-2" || state.UserLibrary[1].CurrentChapter != 20 || state.UserLibrary[1].Version != 1 {
		t.Fatalf("new manga progress item not appended: %+v", state.UserLibrary[1])
	}
}

func TestTCPWorker_AuthenticationFailedStopsRetryLoop(t *testing.T) {
	ln, err := net.Listen("tcp", "127.0.0.1:0")
	if err != nil {
		t.Fatal(err)
	}
	defer ln.Close()

	var attempts atomic.Int32
	go func() {
		for {
			conn, err := ln.Accept()
			if err != nil {
				return
			}
			attempts.Add(1)
			go func(c net.Conn) {
				defer c.Close()
				reader := bufio.NewReader(c)
				_, _ = reader.ReadBytes('\n')
				_, _ = c.Write([]byte(`{"type":"error","message":"authentication_failed"}` + "\n"))
			}(conn)
		}
	}()

	state := NewAppState(nil, nil, "", ln.Addr().String(), "", "")
	state.setSession("expired-jwt", "u-1", "alice")
	state.mu.Lock()
	state.TCPSessionID = "stale-sess"
	state.TCPConnected = true
	state.mu.Unlock()

	worker := NewTCPWorker(state)
	worker.Start()
	defer worker.Stop()

	deadline := time.Now().Add(2 * time.Second)
	for time.Now().Before(deadline) {
		worker.mu.Lock()
		running := worker.running
		worker.mu.Unlock()
		if !running && attempts.Load() >= 1 {
			break
		}
		time.Sleep(10 * time.Millisecond)
	}

	worker.mu.Lock()
	stillRunning := worker.running
	worker.mu.Unlock()
	if stillRunning {
		t.Fatal("expected TCPWorker retry loop to stop after authentication_failed")
	}
	if state.connected("tcp") || state.tcpSessionID() != "" {
		t.Fatalf("expected disconnected state with cleared session ID, got connected=%v session=%q", state.connected("tcp"), state.tcpSessionID())
	}
	if got := attempts.Load(); got != 1 {
		t.Fatalf("expected exactly 1 connection attempt after authentication_failed, got %d", got)
	}
}

func TestChatClient_CloseDoesNotBlockDuringSlowDial(t *testing.T) {
	ln, err := net.Listen("tcp", "127.0.0.1:0")
	if err != nil {
		t.Fatal(err)
	}
	defer ln.Close()

	accepted := make(chan struct{})
	release := make(chan struct{})
	defer close(release)

	go func() {
		conn, err := ln.Accept()
		if err != nil {
			return
		}
		defer conn.Close()
		close(accepted)
		<-release
	}()

	state := NewAppState(nil, nil, "", "", "", "ws://"+ln.Addr().String()+"/ws")
	state.setSession("tok", "u-1", "alice")
	client := NewChatClient(state)

	connectDone := make(chan error, 1)
	go func() {
		connectDone <- client.Connect("general")
	}()

	select {
	case <-accepted:
	case <-time.After(2 * time.Second):
		t.Fatal("dial did not reach stalled listener")
	}

	start := time.Now()
	client.Close()
	elapsed := time.Since(start)
	if elapsed > 200*time.Millisecond {
		t.Fatalf("ChatClient.Close() blocked during slow dial: took %v", elapsed)
	}

	select {
	case err := <-connectDone:
		if err == nil {
			t.Fatal("expected aborted Connect to return an error")
		}
	case <-time.After(2 * time.Second):
		t.Fatal("Connect did not exit after Close cancelled dial")
	}

	if state.connected("ws") {
		t.Fatal("ws connection flag should remain false after Close")
	}
}

func TestChatClient_StaleDialDoesNotReplaceClosedState(t *testing.T) {
	upgradeStarted := make(chan struct{})
	allowUpgrade := make(chan struct{})
	server := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		close(upgradeStarted)
		<-allowUpgrade
		upgrader := websocket.Upgrader{}
		conn, err := upgrader.Upgrade(w, r, nil)
		if err != nil {
			return
		}
		defer conn.Close()
		_, _, _ = conn.ReadMessage()
	}))
	defer server.Close()

	state := NewAppState(nil, nil, "", "", "", "ws"+strings.TrimPrefix(server.URL, "http"))
	state.setSession("tok", "u-1", "alice")
	client := NewChatClient(state)

	done := make(chan error, 1)
	go func() { done <- client.Connect("general") }()

	select {
	case <-upgradeStarted:
	case <-time.After(2 * time.Second):
		t.Fatal("upgrade request did not arrive")
	}

	client.Close()
	close(allowUpgrade)

	select {
	case err := <-done:
		if err == nil {
			t.Fatal("expected stale Connect after Close to return error")
		}
	case <-time.After(2 * time.Second):
		t.Fatal("Connect did not finish")
	}

	client.mu.Lock()
	conn := client.conn
	client.mu.Unlock()
	if conn != nil || state.connected("ws") {
		t.Fatal("stale Connect replaced closed ChatClient state")
	}
}

func TestUDPWorker_StopReturnsPromptlyAndUnsubscribesFromSameSocket(t *testing.T) {
	server, err := net.ListenUDP("udp4", &net.UDPAddr{IP: net.IPv4(127, 0, 0, 1)})
	if err != nil {
		t.Fatal(err)
	}
	defer server.Close()

	state := NewAppState(nil, nil, "", "", server.LocalAddr().String(), "")
	state.setSession("tok", "u-1", "alice")
	worker := NewUDPWorker(state)
	worker.Start()

	_ = server.SetReadDeadline(time.Now().Add(2 * time.Second))
	buf := make([]byte, 256)
	_, subAddr, err := server.ReadFromUDP(buf)
	if err != nil {
		t.Fatalf("did not receive subscribe packet: %v", err)
	}
	if _, err := server.WriteToUDP([]byte(`{"type":"subscribed","status":"ok"}`), subAddr); err != nil {
		t.Fatal(err)
	}

	deadline := time.Now().Add(2 * time.Second)
	for !state.connected("udp") && time.Now().Before(deadline) {
		time.Sleep(5 * time.Millisecond)
	}
	if !state.connected("udp") {
		t.Fatal("UDP subscription not confirmed")
	}

	start := time.Now()
	worker.Stop()
	if elapsed := time.Since(start); elapsed > 100*time.Millisecond {
		t.Fatalf("UDPWorker.Stop() took too long: %v", elapsed)
	}
	if state.connected("udp") {
		t.Fatal("UDP state still connected after Stop")
	}

	_ = server.SetReadDeadline(time.Now().Add(2 * time.Second))
	n, unsubAddr, err := server.ReadFromUDP(buf)
	if err != nil {
		t.Fatalf("did not receive unsubscribe packet: %v", err)
	}
	if !strings.Contains(string(buf[:n]), `"unsubscribe"`) || unsubAddr.Port != subAddr.Port {
		t.Fatalf("expected unsubscribe from port %d, got %q from port %d", subAddr.Port, string(buf[:n]), unsubAddr.Port)
	}
}

func TestAppState_AddNotificationNilAppAndEscaping(t *testing.T) {
	t.Run("nil app and nil view does not panic", func(t *testing.T) {
		state := NewAppState(nil, nil, "", "", "", "")
		state.AddNotification("[red]alert[-]")

		state.mu.RLock()
		defer state.mu.RUnlock()
		if len(state.NotificationList) != 1 {
			t.Fatalf("expected 1 notification, got %d", len(state.NotificationList))
		}
		if !strings.Contains(state.NotificationList[0], "[red]alert[-]") {
			t.Fatalf("notification text missing: %q", state.NotificationList[0])
		}
	})

	t.Run("escapes markup brackets and avoids duplicate lightning emoji", func(t *testing.T) {
		state := NewAppState(nil, nil, "", "", "", "")
		state.NotifView = tview.NewTextView().SetDynamicColors(true)

		state.AddNotification("[red]alert[-]")
		plain := state.NotifView.GetText(true)
		if !strings.Contains(plain, "The latest from your reading world") {
			t.Fatalf("expected consistent notifications header, got: %q", plain)
		}
		if !strings.Contains(plain, "[red]alert[-]") {
			t.Fatalf("expected literal bracket markup to be escaped and preserved, got: %q", plain)
		}
		if strings.Count(plain, "⚡") != 1 {
			t.Fatalf("expected 1 lightning icon for plain notification, got %d in %q", strings.Count(plain, "⚡"), plain)
		}

		state.AddNotification("⚡ NEW CHAPTER: 'One Piece' Chapter 1100 is released!")
		plain2 := state.NotifView.GetText(true)
		if strings.Count(plain2, "⚡") != 2 {
			t.Fatalf("expected 2 total lightning icons (no duplicate prefix on ⚡ alert), got %d in %q", strings.Count(plain2, "⚡"), plain2)
		}
	})
}
