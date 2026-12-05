package websocket

import (
	"context"
	"encoding/json"
	"sync"
	"time"

	"github.com/gorilla/websocket"
)

// Message represents a chat or system message sent over WebSocket
type Message struct {
	UserID    string `json:"-"`
	CreatedAt string `json:"created_at,omitempty"`
	ID        string `json:"id,omitempty"`   // Echoed to confirm delivery through the Hub.
	Type      string `json:"type"`           // Message type: chat, system, etc.
	Username  string `json:"username"`       // Sender username
	Text      string `json:"text"`           // Message content
	Time      string `json:"time"`           // Display time (HH:MM)
	Room      string `json:"room,omitempty"` // Chat room (optional in JSON)
}

// Client represents a single WebSocket connection
type Client struct {
	Registered chan struct{}
	UserID     string
	Hub        *Hub            // Reference to the central hub
	Conn       *websocket.Conn // WebSocket connection
	Send       chan []byte     // Outgoing message channel
	Username   string          // Client username
	Room       string          // Room the client joined
}

// Hub manages all WebSocket clients and rooms
type Hub struct {
	store      MessageStore
	clients    map[*Client]bool            // All connected clients
	rooms      map[string]map[*Client]bool // Room → clients mapping
	Broadcast  chan []byte                 // Messages to broadcast
	Register   chan *Client                // New client registration
	Unregister chan *Client                // Client disconnection
	mu         sync.RWMutex                // Protects clients & rooms

	messageHistory []Message    // Last 50 messages (all rooms)
	historyMu      sync.RWMutex // Protects message history
}

// Creates and initializes a new Hub instance
func NewHub() *Hub {
	return &Hub{
		clients:        make(map[*Client]bool),            // Initialize client map
		rooms:          make(map[string]map[*Client]bool), // Initialize rooms
		Broadcast:      make(chan []byte, 256),            // Buffered broadcast channel
		Register:       make(chan *Client),                // Register channel
		Unregister:     make(chan *Client),                // Unregister channel
		messageHistory: make([]Message, 0, 50),            // Pre-allocate history
	}
}

// Main event loop of the Hub
func (h *Hub) Run() {
	for {
		select {

		// Handle new client connection
		case client := <-h.Register:
			if h.store != nil {
				ctx, cancel := context.WithTimeout(context.Background(), 2*time.Second)
				history, err := h.store.Recent(ctx, client.Room, 50)
				cancel()
				var frame []byte
				if err != nil {
					frame, _ = json.Marshal(Message{Type: "error", Room: client.Room, Text: "Could not load discussion history"})
				} else {
					frame, _ = json.Marshal(struct {
						Type     string    `json:"type"`
						Room     string    `json:"room"`
						Messages []Message `json:"messages"`
					}{"history", client.Room, history})
				}
				client.Send <- frame // Queued before membership and subsequent live events.
			}
			h.mu.Lock()
			h.clients[client] = true

			// Create room if it doesn't exist
			if h.rooms[client.Room] == nil {
				h.rooms[client.Room] = make(map[*Client]bool)
			}

			// Add client to room
			h.rooms[client.Room][client] = true
			h.mu.Unlock()
			if client.Registered != nil {
				close(client.Registered)
			}

		// Handle client disconnection
		case client := <-h.Unregister:
			var removed bool
			h.mu.Lock()
			if _, ok := h.clients[client]; ok {
				removed = true
				delete(h.clients, client)
				close(client.Send)

				// Remove client from its room
				if roomClients, exists := h.rooms[client.Room]; exists {
					delete(roomClients, client)
					if len(roomClients) == 0 {
						delete(h.rooms, client.Room)
					}
				}
			}
			h.mu.Unlock()

			if !removed {
				continue
			}

			// Broadcast system "leave" message directly without re-entering h.Broadcast
			leaveMsg := Message{
				Type: "system",
				Text: client.Username + " left the room",
				Time: time.Now().Format("15:04"),
				Room: client.Room,
			}
			h.recordHistory(leaveMsg)
			if data, err := json.Marshal(leaveMsg); err == nil {
				h.broadcastRoomPayload(leaveMsg.Room, data)
			}

		// Handle incoming broadcast messages
		case data := <-h.Broadcast:
			var msg Message

			// Decode message to inspect its content
			if err := json.Unmarshal(data, &msg); err != nil {
				continue
			}

			// Save chat & system messages to history
			h.recordHistory(msg)

			// Send message to clients in the same room
			h.broadcastRoomPayload(msg.Room, data)
		}
	}
}

func (h *Hub) recordHistory(msg Message) {
	if msg.Type != "chat" && msg.Type != "system" {
		return
	}
	h.historyMu.Lock()
	h.messageHistory = append(h.messageHistory, msg)

	// Keep only last 50 messages
	if len(h.messageHistory) > 50 {
		h.messageHistory = h.messageHistory[1:]
	}
	h.historyMu.Unlock()
}

func (h *Hub) broadcastRoomPayload(room string, data []byte) {
	var droppedClients []*Client
	h.mu.RLock()
	if roomClients, exists := h.rooms[room]; exists {
		for client := range roomClients {
			select {
			case client.Send <- data:
				// Message sent successfully
			default:
				// Client send buffer full → mark for disconnection
				droppedClients = append(droppedClients, client)
			}
		}
	}
	h.mu.RUnlock()

	// Safely clean up disconnected clients under write lock
	if len(droppedClients) > 0 {
		h.mu.Lock()
		for _, client := range droppedClients {
			if _, ok := h.clients[client]; ok {
				close(client.Send)
				delete(h.clients, client)
				if roomClients, exists := h.rooms[client.Room]; exists {
					delete(roomClients, client)
					if len(roomClients) == 0 {
						delete(h.rooms, client.Room)
					}
				}
			}
		}
		h.mu.Unlock()
	}
}

// Returns message history for a specific room
func (h *Hub) GetMessageHistory(room string) []Message {
	h.historyMu.RLock()
	defer h.historyMu.RUnlock()

	var history []Message
	for _, msg := range h.messageHistory {
		if msg.Room == room {
			history = append(history, msg)
		}
	}
	return history
}

// Returns total number of connected WebSocket clients
func (h *Hub) GetClientCount() int {
	h.mu.RLock()
	defer h.mu.RUnlock()
	return len(h.clients)
}
