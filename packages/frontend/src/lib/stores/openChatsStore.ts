import { create } from 'zustand';
import { agentChatApi } from '../agentChat/api';
import type { OpenChat } from '../agentChat/types';

interface OpenChatsStore {
  chats: Record<string, OpenChat>;
  refresh: () => Promise<void>;
}

/** Which chats work or wait for the person, also those that are not on the screen. */
export const useOpenChats = create<OpenChatsStore>()((set) => ({
  chats: {},
  refresh: async () => {
    try {
      const chats = await agentChatApi.now();
      set({ chats: Object.fromEntries(chats.map((chat) => [chat.id, chat])) });
    } catch {
      // The chat itself says why the backend cannot be reached.
      set({ chats: {} });
    }
  },
}));
