package main

import (
	"bufio"
	"encoding/json"
	"net"
	"net/http"
	"strings"
	"testing"
	"time"

	"mangahub/internal/auth"
	"mangahub/internal/database"
	"mangahub/internal/tcp"
	"mangahub/pkg/models"
)

func TestNormalizeReadingStatus(t *testing.T) {
	cases := []struct {
		input string
		want  string
		valid bool
	}{
		{"", "", true},
		{"reading", "reading", true},
		{"completed", "completed", true},
		{"plan_to_read", "plan_to_read", true},
		{"plan-to-read", "plan_to_read", true},
		{"on-hold", "on-hold", true},
		{"dropped", "dropped", true},
		{"paused", "paused", false},
		{"plan to read", "plan to read", false},
		{"PLAN-TO-READ", "PLAN-TO-READ", false},
	}

	for _, tc := range cases {
		if got := normalizeReadingStatus(tc.input); got != tc.want {
			t.Errorf("normalizeReadingStatus(%q) = %q, want %q", tc.input, got, tc.want)
		}
		if got := validReadingStatus(tc.input); got != tc.valid {
			t.Errorf("validReadingStatus(%q) = %v, want %v", tc.input, got, tc.valid)
		}
	}
}

func TestBackend_PlanToReadStatusNormalization(t *testing.T) {
	router, token := readinessBackend(t)

	// 1. POST /api/library with Spec-literal "plan-to-read" -> 200 OK and stored as "plan_to_read"
	wAdd := readinessRequest(router, "POST", "/api/library", token, `{"manga_id":"new-plan-manga","status":"plan-to-read"}`)
	if wAdd.Code != http.StatusOK {
		t.Fatalf("POST /api/library with plan-to-read failed: got %d (%s)", wAdd.Code, wAdd.Body.String())
	}
	var storedStatus string
	if err := database.DB.QueryRow(
		"SELECT status FROM user_progress WHERE user_id = ? AND manga_id = ?",
		"review-user", "new-plan-manga",
	).Scan(&storedStatus); err != nil {
		t.Fatalf("failed to query stored status after POST: %v", err)
	}
	if storedStatus != "plan_to_read" {
		t.Errorf("expected normalized status plan_to_read after POST, got %q", storedStatus)
	}

	// 2. POST /api/library with canonical "plan_to_read" -> 200 OK
	wAddCanon := readinessRequest(router, "POST", "/api/library", token, `{"manga_id":"canon-plan-manga","status":"plan_to_read"}`)
	if wAddCanon.Code != http.StatusOK {
		t.Fatalf("POST /api/library with plan_to_read failed: got %d (%s)", wAddCanon.Code, wAddCanon.Body.String())
	}

	// 3. POST /api/library with invalid status -> 400 Bad Request
	wAddBad := readinessRequest(router, "POST", "/api/library", token, `{"manga_id":"bad-status-manga","status":"invalid-status"}`)
	if wAddBad.Code != http.StatusBadRequest {
		t.Errorf("POST /api/library with invalid status: want 400, got %d (%s)", wAddBad.Code, wAddBad.Body.String())
	}

	// 4. PUT /api/library/:mangaId/progress with Spec-literal "plan-to-read" -> 200 OK and stored as "plan_to_read"
	wPut := readinessRequest(router, "PUT", "/api/library/review-manga/progress", token, `{"current_chapter":7,"status":"plan-to-read"}`)
	if wPut.Code != http.StatusOK {
		t.Fatalf("PUT /api/library/:mangaId/progress with plan-to-read failed: got %d (%s)", wPut.Code, wPut.Body.String())
	}
	if err := database.DB.QueryRow(
		"SELECT status FROM user_progress WHERE user_id = ? AND manga_id = ?",
		"review-user", "review-manga",
	).Scan(&storedStatus); err != nil {
		t.Fatalf("failed to query stored status after PUT: %v", err)
	}
	if storedStatus != "plan_to_read" {
		t.Errorf("expected normalized status plan_to_read after PUT, got %q", storedStatus)
	}

	// 5. PUT /api/library/:mangaId/progress with canonical "plan_to_read" -> 200 OK
	wPutCanon := readinessRequest(router, "PUT", "/api/library/review-manga/progress", token, `{"current_chapter":8,"status":"plan_to_read"}`)
	if wPutCanon.Code != http.StatusOK {
		t.Fatalf("PUT /api/library/:mangaId/progress with plan_to_read failed: got %d (%s)", wPutCanon.Code, wPutCanon.Body.String())
	}

	// 6. Legacy PUT /users/progress with Spec-literal "plan-to-read" -> 200 OK
	wLegacy := readinessRequest(router, "PUT", "/users/progress", token, `{"manga_id":"review-manga","current_chapter":9,"status":"plan-to-read"}`)
	if wLegacy.Code != http.StatusOK {
		t.Fatalf("PUT /users/progress with plan-to-read failed: got %d (%s)", wLegacy.Code, wLegacy.Body.String())
	}

	// 7. PUT /api/library/:mangaId/progress with invalid status -> 400 Bad Request and status unchanged
	wPutBad := readinessRequest(router, "PUT", "/api/library/review-manga/progress", token, `{"current_chapter":10,"status":"not-a-valid-status"}`)
	if wPutBad.Code != http.StatusBadRequest {
		t.Errorf("PUT /api/library/:mangaId/progress with invalid status: want 400, got %d (%s)", wPutBad.Code, wPutBad.Body.String())
	}
	if err := database.DB.QueryRow(
		"SELECT status FROM user_progress WHERE user_id = ? AND manga_id = ?",
		"review-user", "review-manga",
	).Scan(&storedStatus); err != nil {
		t.Fatalf("failed to query stored status after invalid PUT: %v", err)
	}
	if storedStatus != "plan_to_read" {
		t.Errorf("invalid PUT mutated stored status to %q", storedStatus)
	}
}

func TestBackend_TCPPingRoutesThroughWritePumpWithoutRace(t *testing.T) {
	previousHub := tcp.GlobalHub
	testHub := tcp.NewHub()
	tcp.GlobalHub = testHub
	go testHub.Run()
	t.Cleanup(func() { tcp.GlobalHub = previousHub })

	token, err := auth.GenerateToken("tcp-ping-user", "pinger")
	if err != nil {
		t.Fatalf("failed to generate token: %v", err)
	}

	serverConn, clientConn := net.Pipe()
	done := make(chan struct{})
	go func() {
		defer close(done)
		handleTCPConnection(serverConn)
	}()

	_ = clientConn.SetDeadline(time.Now().Add(3 * time.Second))
	authFrame, _ := json.Marshal(map[string]string{
		"type":  "auth",
		"token": token,
	})
	if _, err := clientConn.Write(append(authFrame, '\n')); err != nil {
		t.Fatalf("failed to write auth frame: %v", err)
	}

	reader := bufio.NewReader(clientConn)
	authResp, err := reader.ReadString('\n')
	if err != nil || !strings.Contains(authResp, `"authenticated"`) {
		t.Fatalf("expected authenticated frame, got %q (err=%v)", authResp, err)
	}

	// Interleave PING frames from client with concurrent Hub progress broadcasts
	// to verify single-goroutine writes (WritePump owns Conn.Write) under -race.
	go func() {
		for i := 1; i <= 5; i++ {
			testHub.BroadcastProgress(models.UserProgress{
				UserID:         "tcp-ping-user",
				MangaID:        "manga-1",
				CurrentChapter: i,
				Status:         "reading",
				Version:        i,
			}, "pinger", "Manga 1", "")
		}
	}()

	for i := 0; i < 5; i++ {
		if _, err := clientConn.Write([]byte("PING\n")); err != nil {
			t.Fatalf("failed to write PING #%d: %v", i, err)
		}
	}

	pongs := 0
	updates := 0
	for pongs < 5 || updates < 5 {
		line, err := reader.ReadString('\n')
		if err != nil {
			t.Fatalf("read failed after %d pongs and %d updates: %v", pongs, updates, err)
		}
		trimmed := strings.TrimSpace(line)
		switch {
		case trimmed == "PONG":
			pongs++
		case strings.Contains(trimmed, `"progress_updated"`):
			updates++
		}
	}

	_ = clientConn.Close()
	select {
	case <-done:
	case <-time.After(2 * time.Second):
		t.Fatal("handleTCPConnection did not exit after client disconnect")
	}
}
