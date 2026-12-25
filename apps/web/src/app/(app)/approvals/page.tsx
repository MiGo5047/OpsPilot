"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Bot } from "lucide-react";
import { useState } from "react";
import { toast } from "sonner";

import { PageHeader } from "@/components/page-header";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Tabs, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { useSession } from "@/hooks/use-session";
import { api, call, can, type Proposal } from "@/lib/api";
import { fmtDateTime } from "@/lib/format";

const STATUS_STYLE: Record<Proposal["status"], string> = {
  pending: "border-amber-500/50 text-amber-700 dark:text-amber-400",
  approved: "border-emerald-500/50 text-emerald-700 dark:text-emerald-400",
  rejected: "text-muted-foreground",
  failed: "border-red-500/50 text-red-700 dark:text-red-400",
};

function ProposalCard({ p, canDecide, isMine }: { p: Proposal; canDecide: boolean; isMine: boolean }) {
  const qc = useQueryClient();
  const [note, setNote] = useState("");
  const decide = useMutation({
    mutationFn: (action: "approve" | "reject") => {
      const opts = { params: { path: { proposal_id: p.id } }, body: { note } };
      return call(
        action === "approve"
          ? api.POST("/proposals/{proposal_id}/approve", opts)
          : api.POST("/proposals/{proposal_id}/reject", opts),
      );
    },
    onSuccess: (r) => {
      toast.success(r.status === "approved" ? "Approved and applied" : "Rejected");
      qc.invalidateQueries({ queryKey: ["proposals"] });
      qc.invalidateQueries({ queryKey: ["inventory"] });
    },
    onError: (e) => toast.error(e.message),
  });

  return (
    <Card>
      <CardContent className="space-y-3">
        <div className="flex flex-wrap items-start justify-between gap-2">
          <div>
            <div className="font-medium">{p.summary}</div>
            <div className="mt-0.5 flex items-center gap-1.5 text-xs text-muted-foreground">
              <Bot className="size-3.5" aria-hidden /> Proposed by the assistant ·{" "}
              {fmtDateTime(p.created_at)}
              {isMine && " · you asked for this"}
            </div>
          </div>
          <Badge variant="outline" className={`capitalize ${STATUS_STYLE[p.status]}`}>
            {p.status}
          </Badge>
        </div>
        {p.rationale && (
          <p className="rounded-md bg-muted px-3 py-2 text-sm text-muted-foreground">{p.rationale}</p>
        )}
        {p.status === "pending" && canDecide && (
          <div className="flex flex-wrap items-center gap-2">
            <Input
              value={note}
              onChange={(e) => setNote(e.target.value)}
              placeholder="Note (optional)"
              maxLength={500}
              className="max-w-xs"
              aria-label="Decision note"
            />
            <Button
              onClick={() => decide.mutate("approve")}
              disabled={decide.isPending || isMine}
              title={isMine ? "Another manager must approve a proposal you requested" : undefined}
            >
              Approve
            </Button>
            <Button variant="outline" onClick={() => decide.mutate("reject")} disabled={decide.isPending}>
              Reject
            </Button>
            {isMine && (
              <span className="text-xs text-muted-foreground">
                You requested this, so another manager must approve it.
              </span>
            )}
          </div>
        )}
        {p.status !== "pending" && p.decided_at && (
          <p className="text-xs text-muted-foreground">
            Decided {fmtDateTime(p.decided_at)}
            {p.decision_note && ` · “${p.decision_note}”`}
          </p>
        )}
      </CardContent>
    </Card>
  );
}

export default function ApprovalsPage() {
  const { data: me } = useSession();
  const [tab, setTab] = useState<"pending" | "all">("pending");
  const proposals = useQuery({
    queryKey: ["proposals", tab],
    queryFn: () =>
      call(
        api.GET("/proposals", {
          params: { query: tab === "pending" ? { status_filter: "pending" } : {} },
        }),
      ),
  });
  const canDecide = can(me, "proposals:decide");

  return (
    <>
      <PageHeader
        title="Approvals"
        description="Nothing the assistant proposes changes your data until a manager approves it."
      />
      <Tabs value={tab} onValueChange={(v) => setTab(v as "pending" | "all")} className="mb-4">
        <TabsList>
          <TabsTrigger value="pending">Pending</TabsTrigger>
          <TabsTrigger value="all">History</TabsTrigger>
        </TabsList>
      </Tabs>
      <div className="space-y-3">
        {proposals.data?.map((p) => (
          <ProposalCard key={p.id} p={p} canDecide={canDecide} isMine={p.requested_by_user_id === me?.user_id} />
        ))}
        {proposals.data?.length === 0 && (
          <p className="py-10 text-center text-sm text-muted-foreground">
            {tab === "pending" ? "Nothing is waiting for approval." : "No proposals yet."}
          </p>
        )}
      </div>
    </>
  );
}
