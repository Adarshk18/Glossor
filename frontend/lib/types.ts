export type DocumentStatus = "pending" | "processing" | "completed" | "failed";

export type User = {
  id: string;
  email: string;
  created_at: string;
};

export type Token = {
  access_token: string;
  token_type: string;
};

export type DocumentItem = {
  id: string;
  filename: string;
  status: DocumentStatus;
  error_message: string | null;
  page_count: number | null;
  created_at: string;
};

export type DocumentList = {
  documents: DocumentItem[];
  total: number;
};

export type ChatMessage = {
  id: string;
  role: "user" | "assistant";
  content: string | null;
  conversation_id: string;
  reply_to_id: string | null;
  sources: string[] | null;
  created_at: string;
};

export type ConversationSummary = {
  conversation_id: string;
  last_message_at: string;
  preview: string | null;
};

export type UiMessage = {
  /** Key for React; a server id once the message is saved, else a local id. */
  id: string;
  /** The saved message's id, needed to edit or tag it. */
  serverId?: string;
  role: "user" | "assistant";
  content: string;
  /** On a question: the server id of the message the user tagged. */
  replyToId?: string;
  sources?: string[];
  status?: string;
  streaming?: boolean;
  stopped?: boolean;
};
