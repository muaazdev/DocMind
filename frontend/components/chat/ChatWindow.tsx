"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { Send, Plus, AlertCircle } from "lucide-react";
import { Button } from "@/components/ui/button";
import { MessageBubble, type Message } from "@/components/chat/MessageBubble";
import { streamChat, type Citation } from "@/lib/streaming";
import { cn } from "@/lib/utils";

interface Props {
  apiKey: string;
  collectionName?: string;
}

let msgCounter = 0;
function nextId() {
  return `msg-${++msgCounter}`;
}

export function ChatWindow({ apiKey, collectionName = "default" }: Props) {
  const [messages, setMessages] = useState<Message[]>([]);
  const [input, setInput] = useState("");
  const [isStreaming, setIsStreaming] = useState(false);
  const [conversationId, setConversationId] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const bottomRef = useRef<HTMLDivElement>(null);
  const textareaRef = useRef<HTMLTextAreaElement>(null);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages]);

  const handleNewChat = useCallback(() => {
    setMessages([]);
    setConversationId(null);
    setError(null);
    setInput("");
    textareaRef.current?.focus();
  }, []);

  const handleSubmit = useCallback(async () => {
    const query = input.trim();
    if (!query || isStreaming) return;

    setError(null);
    setInput("");

    const userMsg: Message = { id: nextId(), role: "user", content: query };
    const assistantId = nextId();
    const assistantMsg: Message = {
      id: assistantId,
      role: "assistant",
      content: "",
      isStreaming: true,
    };

    setMessages((prev) => [...prev, userMsg, assistantMsg]);
    setIsStreaming(true);

    try {
      let accumulated = "";
      let finalCitations: Citation[] = [];

      for await (const event of streamChat(apiKey, query, collectionName, conversationId)) {
        if (event.type === "token") {
          accumulated += event.content;
          setMessages((prev) =>
            prev.map((m) =>
              m.id === assistantId ? { ...m, content: accumulated } : m
            )
          );
        } else if (event.type === "citations") {
          finalCitations = event.citations;
        } else if (event.type === "done") {
          setConversationId(event.conversation_id);
          setMessages((prev) =>
            prev.map((m) =>
              m.id === assistantId
                ? { ...m, content: accumulated, citations: finalCitations, isStreaming: false }
                : m
            )
          );
        } else if (event.type === "error") {
          setError(event.message);
          setMessages((prev) => prev.filter((m) => m.id !== assistantId));
        }
      }
    } catch (e) {
      setError(e instanceof Error ? e.message : "Something went wrong");
      setMessages((prev) => prev.filter((m) => m.id !== assistantId));
    } finally {
      setIsStreaming(false);
    }
  }, [apiKey, collectionName, conversationId, input, isStreaming]);

  function handleKeyDown(e: React.KeyboardEvent<HTMLTextAreaElement>) {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      handleSubmit();
    }
  }

  return (
    <div className="flex h-full flex-col">
      {/* Header */}
      <div className="flex items-center justify-between border-b px-6 py-4">
        <div>
          <h1 className="text-lg font-semibold">Chat</h1>
          <p className="text-xs text-muted-foreground">
            {conversationId ? `Session: ${conversationId}` : "Ask anything about your documents"}
          </p>
        </div>
        <Button variant="outline" size="sm" onClick={handleNewChat} className="gap-2">
          <Plus className="h-4 w-4" />
          New chat
        </Button>
      </div>

      {/* Messages */}
      <div className="flex-1 overflow-y-auto px-6 py-4 space-y-4">
        {messages.length === 0 && (
          <div className="flex h-full items-center justify-center">
            <div className="text-center space-y-2">
              <p className="text-sm font-medium text-muted-foreground">No messages yet</p>
              <p className="text-xs text-muted-foreground">
                Upload documents, then start asking questions
              </p>
            </div>
          </div>
        )}

        {messages.map((msg) => (
          <MessageBubble key={msg.id} message={msg} />
        ))}

        {error && (
          <div className="flex items-center gap-2 rounded-lg border border-destructive/50 bg-destructive/10 px-4 py-3 text-sm text-destructive">
            <AlertCircle className="h-4 w-4 shrink-0" />
            {error}
          </div>
        )}

        <div ref={bottomRef} />
      </div>

      {/* Input */}
      <div className="border-t px-6 py-4">
        <div className="flex items-end gap-3 rounded-xl border bg-background px-4 py-3 focus-within:ring-2 focus-within:ring-ring">
          <textarea
            ref={textareaRef}
            value={input}
            onChange={(e) => setInput(e.target.value)}
            onKeyDown={handleKeyDown}
            placeholder="Ask a question about your documents..."
            rows={1}
            className={cn(
              "flex-1 resize-none bg-transparent text-sm outline-none placeholder:text-muted-foreground",
              "max-h-40 overflow-y-auto"
            )}
            style={{ minHeight: "24px" }}
            disabled={isStreaming}
          />
          <Button
            size="icon"
            className="h-8 w-8 shrink-0"
            onClick={handleSubmit}
            disabled={!input.trim() || isStreaming}
          >
            <Send className="h-4 w-4" />
          </Button>
        </div>
        <p className="mt-1.5 text-xs text-muted-foreground">
          Enter to send · Shift+Enter for new line
        </p>
      </div>
    </div>
  );
}
