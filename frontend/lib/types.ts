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
  created_at: string;
};

export type ConversationSummary = {
  conversation_id: string;
  last_message_at: string;
  preview: string | null;
};

export type UiMessage = {
  id: string;
  role: "user" | "assistant";
  content: string;
  sources?: string[];
  toolName?: string;
  streaming?: boolean;
};
