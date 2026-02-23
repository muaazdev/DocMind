"use client";

import { useAuth } from "@/lib/auth-context";
import { ChatWindow } from "@/components/chat/ChatWindow";

export default function ChatPage() {
  const { apiKey } = useAuth();
  if (!apiKey) return null;
  return <ChatWindow apiKey={apiKey} />;
}
