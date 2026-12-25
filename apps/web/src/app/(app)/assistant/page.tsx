"use client";

import { useMutation, useQueryClient } from "@tanstack/react-query";
import { AnimatePresence, motion } from "motion/react";
import { Bot, SendHorizontal, ShieldCheck, Wrench } from "lucide-react";
import Link from "next/link";
import { useEffect, useRef, useState } from "react";

import { PageHeader } from "@/components/page-header";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Textarea } from "@/components/ui/textarea";
import { api, call } from "@/lib/api";
import { cn } from "@/lib/utils";
import { useChatStore } from "@/stores/chat-store";

const SUGGESTIONS = [
  "What is low on stock?",
  "Give me an inventory summary",
  "Find goggles",
  "Add 20 units of NW-1002",
];

export default function AssistantPage() {
  const { messages, add, clear } = useChatStore();
  const [text, setText] = useState("");
  const bottom = useRef<HTMLDivElement>(null);
  const qc = useQueryClient();

  const send = useMutation({
    mutationFn: (message: string) =>
      call(
        api.POST("/ai/chat", {
          body: {
            message,
            history: messages
              .filter((m) => !m.error)
              .slice(-10)
              .map((m) => ({ role: m.role, content: m.content })),
          },
        }),
      ),
    onSuccess: (r) => {
      add({
        role: "assistant",
        content: r.answer,
        toolCalls: r.tool_calls,
        proposalIds: r.proposal_ids,
        model: r.model,
      });
      if (r.proposal_ids.length) qc.invalidateQueries({ queryKey: ["proposals"] });
    },
    onError: (e) => add({ role: "assistant", content: e.message, error: true }),
  });

  function submit(message: string) {
    const m = message.trim();
    if (!m || send.isPending) return;
    add({ role: "user", content: m });
    setText("");
    send.mutate(m);
  }

  useEffect(() => {
    bottom.current?.scrollIntoView({ behavior: "smooth", block: "end" });
  }, [messages.length, send.isPending]);

  return (
    <>
      <PageHeader
        title="Assistant"
        description="Ask about your inventory. It can look things up and propose changes; it never changes data itself."
        actions={
          messages.length > 0 && (
            <Button variant="ghost" onClick={clear}>
              Clear chat
            </Button>
          )
        }
      />
      <Card className="flex h-[calc(100vh-14rem)] min-h-96 flex-col gap-0 py-0">
        <div className="flex-1 space-y-4 overflow-y-auto p-6" aria-live="polite">
          {messages.length === 0 && (
            <div className="mx-auto flex max-w-md flex-col items-center pt-10 text-center">
              <div className="mb-3 flex size-10 items-center justify-center rounded-full bg-muted">
                <Bot className="size-5" />
              </div>
              <p className="text-sm text-muted-foreground">
                Try one of these, or ask your own question.
              </p>
              <div className="mt-4 flex flex-wrap justify-center gap-2">
                {SUGGESTIONS.map((s) => (
                  <Button key={s} variant="outline" size="sm" onClick={() => submit(s)}>
                    {s}
                  </Button>
                ))}
              </div>
            </div>
          )}
          <AnimatePresence initial={false}>
            {messages.map((m) => (
              <motion.div
                key={m.id}
                initial={{ opacity: 0, y: 6 }}
                animate={{ opacity: 1, y: 0 }}
                transition={{ duration: 0.18 }}
                className={cn("flex", m.role === "user" ? "justify-end" : "justify-start")}
              >
                <div
                  className={cn(
                    "max-w-[80%] rounded-2xl px-4 py-2.5 text-sm",
                    m.role === "user"
                      ? "bg-primary text-primary-foreground"
                      : m.error
                        ? "border border-destructive/40 bg-destructive/5"
                        : "bg-muted",
                  )}
                >
                  <div className="whitespace-pre-wrap">{m.content}</div>
                  {(m.toolCalls?.length || m.proposalIds?.length) ? (
                    <div className="mt-2 flex flex-wrap items-center gap-1.5 border-t border-foreground/10 pt-2">
                      {m.toolCalls?.map((t, i) => (
                        <Badge key={i} variant="outline" className="gap-1 bg-background font-mono text-[11px]">
                          <Wrench className="size-3" aria-hidden /> {t}
                        </Badge>
                      ))}
                      {m.proposalIds?.map((id) => (
                        <Link key={id} href="/approvals">
                          <Badge className="gap-1">
                            <ShieldCheck className="size-3" aria-hidden /> Proposal awaiting approval
                          </Badge>
                        </Link>
                      ))}
                    </div>
                  ) : null}
                </div>
              </motion.div>
            ))}
          </AnimatePresence>
          {send.isPending && (
            <div className="flex">
              <div className="rounded-2xl bg-muted px-4 py-2.5 text-sm text-muted-foreground">
                Thinking…
              </div>
            </div>
          )}
          <div ref={bottom} />
        </div>
        <form
          className="flex items-end gap-2 border-t p-3"
          onSubmit={(e) => {
            e.preventDefault();
            submit(text);
          }}
        >
          <Textarea
            value={text}
            onChange={(e) => setText(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === "Enter" && !e.shiftKey) {
                e.preventDefault();
                submit(text);
              }
            }}
            placeholder="Ask about stock, reorders, products…"
            rows={1}
            maxLength={4000}
            className="max-h-40 min-h-10 resize-none"
            aria-label="Message"
          />
          <Button type="submit" size="icon" disabled={!text.trim() || send.isPending} aria-label="Send">
            <SendHorizontal className="size-4" />
          </Button>
        </form>
      </Card>
    </>
  );
}
