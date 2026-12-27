import api from "./api";

export const messageService = {
  contacts: () => api.get("/messages/contacts").then((r) => r.data),
  conversations: () => api.get("/messages/conversations").then((r) => r.data),
  thread: (userId, afterId = 0) => api.get(`/messages/with/${userId}`, { params: { after_id: afterId } }).then((r) => r.data),
  send: (recipientId, body) => api.post("/messages", { recipient_id: recipientId, body }).then((r) => r.data),
  unreadCount: () => api.get("/messages/unread-count").then((r) => r.data.unread),
};
