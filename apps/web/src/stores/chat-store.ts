import { create } from "zustand";

// Genuinely shared client state: the conversation survives page navigation.
// Not persisted to storage on purpose (it can contain business data).
export type ChatMessage = {
  id: string;
  role: "user" | "assistant";
  content: string;
  toolCalls?: string[];
  proposalIds?: string[];
  model?: string;
  error?: boolean;
};

type ChatState = {
  messages: ChatMessage[];
  add: (m: Omit<ChatMessage, "id">) => void;
  clear: () => void;
};

export const useChatStore = create<ChatState>((set) => ({
  messages: [],
  add: (m) => set((s) => ({ messages: [...s.messages, { ...m, id: crypto.randomUUID() }] })),
  clear: () => set({ messages: [] }),
}));
