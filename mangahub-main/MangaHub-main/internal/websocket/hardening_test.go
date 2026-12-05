package websocket

import (
	"encoding/json"
	"net/http"
	"net/http/httptest"
	"strings"
	"testing"
	"time"

	gorilla "github.com/gorilla/websocket"
)

func TestWebSocketHub_UnregisterDoesNotDeadlockWhenBroadcastFull(t *testing.T) {
	t.Run("unbuffered_broadcast_channel", func(t *testing.T) {
		hub := NewHub()
		// Zero-capacity Broadcast guarantees zero free slots when Hub.Run handles Unregister.
		hub.Broadcast = make(chan []byte)
		go hub.Run()

		leaving := &Client{
			Registered: make(chan struct{}),
			Hub:        hub,
			Send:       make(chan []byte, 4),
			Username:   "alice",
			Room:       "general",
		}
		peer := &Client{
			Registered: make(chan struct{}),
			Hub:        hub,
			Send:       make(chan []byte, 4),
			Username:   "bob",
			Room:       "general",
		}

		hub.Register <- leaving
		<-leaving.Registered
		hub.Register <- peer
		<-peer.Registered

		unregistered := make(chan struct{})
		go func() {
			hub.Unregister <- leaving
			close(unregistered)
		}()

		select {
		case <-unregistered:
		case <-time.After(time.Second):
			t.Fatal("Hub.Run deadlocked on Unregister with zero-buffer Broadcast channel")
		}

		// Verify leaving.Send was closed by Unregister.
		select {
		case _, ok := <-leaving.Send:
			if ok {
				t.Fatal("expected leaving.Send to be closed after Unregister")
			}
		case <-time.After(time.Second):
			t.Fatal("timed out waiting for leaving.Send closure")
		}

		// Verify peer still received the system leave notice directly.
		select {
		case raw := <-peer.Send:
			var msg Message
			if err := json.Unmarshal(raw, &msg); err != nil {
				t.Fatalf("failed to decode leave notice: %v", err)
			}
			if msg.Type != "system" || msg.Text != "alice left the room" || msg.Room != "general" {
				t.Errorf("unexpected leave message: %+v", msg)
			}
		case <-time.After(time.Second):
			t.Fatal("peer did not receive leave notice")
		}

		if got := hub.GetClientCount(); got != 1 {
			t.Errorf("expected 1 remaining client, got %d", got)
		}
	})

	t.Run("full_buffered_broadcast_channel", func(t *testing.T) {
		hub := NewHub()
		leaving := &Client{
			Hub:      hub,
			Send:     make(chan []byte, 4),
			Username: "alice",
			Room:     "general",
		}
		peer := &Client{
			Hub:      hub,
			Send:     make(chan []byte, 4),
			Username: "bob",
			Room:     "general",
		}

		// Seed membership before starting Hub.Run so Broadcast can be completely filled first.
		hub.clients[leaving] = true
		hub.clients[peer] = true
		hub.rooms["general"] = map[*Client]bool{
			leaving: true,
			peer:    true,
		}

		filler, _ := json.Marshal(Message{
			Type:     "chat",
			Username: "spammer",
			Text:     "fill broadcast buffer",
			Room:     "other-room",
		})
		for i := 0; i < cap(hub.Broadcast); i++ {
			hub.Broadcast <- filler
		}

		stopFeeder := make(chan struct{})
		feederDone := make(chan struct{})
		go func() {
			defer close(feederDone)
			for {
				select {
				case hub.Broadcast <- filler:
				case <-stopFeeder:
					return
				}
			}
		}()

		go hub.Run()

		unregistered := make(chan struct{})
		go func() {
			hub.Unregister <- leaving
			close(unregistered)
		}()

		select {
		case <-unregistered:
		case <-time.After(2 * time.Second):
			close(stopFeeder)
			<-feederDone
			t.Fatal("Hub.Run deadlocked on Unregister while Broadcast buffer was completely full")
		}

		select {
		case raw := <-peer.Send:
			var msg Message
			if err := json.Unmarshal(raw, &msg); err != nil {
				t.Fatalf("failed to decode leave notice: %v", err)
			}
			if msg.Type != "system" || msg.Text != "alice left the room" {
				t.Errorf("unexpected leave notice: %+v", msg)
			}
		case <-time.After(2 * time.Second):
			close(stopFeeder)
			<-feederDone
			t.Fatal("peer did not receive leave notice while Broadcast was saturated")
		}

		close(stopFeeder)
		<-feederDone
	})
}

func TestWebSocketHub_EvictedSlowClientDoesNotEmitDuplicateLeaveNotice(t *testing.T) {
	hub := NewHub()
	go hub.Run()

	slow := &Client{
		Registered: make(chan struct{}),
		Hub:        hub,
		Send:       make(chan []byte, 1),
		Username:   "slow_user",
		Room:       "general",
	}
	peer := &Client{
		Registered: make(chan struct{}),
		Hub:        hub,
		Send:       make(chan []byte, 16),
		Username:   "fast_peer",
		Room:       "general",
	}
	observer := &Client{
		Registered: make(chan struct{}),
		Hub:        hub,
		Send:       make(chan []byte, 16),
		Username:   "observer",
		Room:       "general",
	}

	hub.Register <- slow
	<-slow.Registered
	hub.Register <- peer
	<-peer.Registered
	hub.Register <- observer
	<-observer.Registered

	// Fill slow client's send buffer so the next broadcast evicts it.
	slow.Send <- []byte(`{"type":"chat","text":"backlog"}`)

	trigger, _ := json.Marshal(Message{
		Type:     "chat",
		Username: "fast_peer",
		Text:     "trigger eviction",
		Room:     "general",
	})
	hub.Broadcast <- trigger

	// Wait until peer receives the broadcast, proving Hub.Run processed it.
	select {
	case raw := <-peer.Send:
		var msg Message
		_ = json.Unmarshal(raw, &msg)
		if msg.Text != "trigger eviction" {
			t.Fatalf("unexpected message for peer: %+v", msg)
		}
	case <-time.After(time.Second):
		t.Fatal("peer did not receive trigger broadcast")
	}
	// Drain observer's copy of the trigger broadcast too.
	select {
	case <-observer.Send:
	case <-time.After(time.Second):
		t.Fatal("observer did not receive trigger broadcast")
	}

	// Confirm slow client was evicted and its Send channel was closed.
	<-slow.Send // drain backlog item
	if _, ok := <-slow.Send; ok {
		t.Fatal("expected slow client's Send channel to be closed upon eviction")
	}
	if got := hub.GetClientCount(); got != 2 {
		t.Fatalf("expected 2 clients after slow eviction, got %d", got)
	}

	// Simulate slow client's ReadPump defer sending Unregister after eviction (twice).
	hub.Unregister <- slow
	hub.Unregister <- slow

	// Ensure neither peer nor observer receives any leave notice for the already-evicted slow client.
	select {
	case raw := <-peer.Send:
		t.Fatalf("evicted slow client unexpectedly emitted leave notice to peer: %s", string(raw))
	case <-time.After(150 * time.Millisecond):
	}

	for _, h := range hub.GetMessageHistory("general") {
		if strings.Contains(h.Text, "slow_user left the room") {
			t.Fatalf("evicted slow client unexpectedly recorded leave notice in history: %+v", h)
		}
	}

	// Now verify a normal client emits exactly one leave notice even if Unregister is sent twice.
	hub.Unregister <- peer
	hub.Unregister <- peer

	select {
	case raw := <-observer.Send:
		var msg Message
		if err := json.Unmarshal(raw, &msg); err != nil {
			t.Fatalf("failed to decode leave notice: %v", err)
		}
		if msg.Type != "system" || msg.Text != "fast_peer left the room" {
			t.Fatalf("unexpected leave notice: %+v", msg)
		}
	case <-time.After(time.Second):
		t.Fatal("observer did not receive normal leave notice for fast_peer")
	}

	select {
	case raw := <-observer.Send:
		t.Fatalf("duplicate Unregister emitted second leave notice: %s", string(raw))
	case <-time.After(150 * time.Millisecond):
	}
}

func TestWebSocketClient_WritePumpExitsOnWriteError(t *testing.T) {
	upgrader := gorilla.Upgrader{}
	serverConnCh := make(chan *gorilla.Conn, 1)

	srv := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		conn, err := upgrader.Upgrade(w, r, nil)
		if err != nil {
			return
		}
		serverConnCh <- conn
	}))
	defer srv.Close()

	wsURL := "ws" + strings.TrimPrefix(srv.URL, "http")
	clientConn, _, err := gorilla.DefaultDialer.Dial(wsURL, nil)
	if err != nil {
		t.Fatalf("failed to dial test websocket server: %v", err)
	}
	defer clientConn.Close()

	var serverConn *gorilla.Conn
	select {
	case serverConn = <-serverConnCh:
	case <-time.After(time.Second):
		t.Fatal("timed out waiting for upgraded server websocket conn")
	}

	client := &Client{
		Conn: serverConn,
		Send: make(chan []byte, 4),
	}

	// Close the underlying connection before writing so WriteMessage immediately fails.
	_ = serverConn.Close()

	done := make(chan struct{})
	go func() {
		defer close(done)
		client.WritePump()
	}()

	client.Send <- []byte(`{"type":"chat","text":"should trigger write error exit"}`)

	select {
	case <-done:
	case <-time.After(time.Second):
		t.Fatal("WritePump did not return promptly after WriteMessage error")
	}
}
