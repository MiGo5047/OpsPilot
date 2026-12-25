"use client";

import { useQuery } from "@tanstack/react-query";
import { useState } from "react";

import { PageHeader } from "@/components/page-header";
import { Badge } from "@/components/ui/badge";
import { Card } from "@/components/ui/card";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { api, call } from "@/lib/api";
import { fmtDateTime } from "@/lib/format";

const FILTERS = [
  { value: "all", label: "All events" },
  { value: "ai.", label: "AI activity" },
  { value: "proposal.", label: "Proposals" },
  { value: "stock.", label: "Stock movements" },
  { value: "import.", label: "Imports" },
  { value: "product.", label: "Products" },
];

function describe(details: Record<string, unknown>): string {
  const parts = Object.entries(details)
    .filter(([, v]) => v !== null && v !== "" && !(Array.isArray(v) && v.length === 0))
    .map(([k, v]) => `${k}: ${typeof v === "object" ? JSON.stringify(v) : String(v)}`);
  return parts.join(" · ");
}

export default function AuditPage() {
  const [filter, setFilter] = useState("all");
  const events = useQuery({
    queryKey: ["audit", filter],
    queryFn: () =>
      call(
        api.GET("/audit", {
          params: { query: { action: filter === "all" ? undefined : filter, limit: 200 } },
        }),
      ),
  });

  return (
    <>
      <PageHeader
        title="Audit log"
        description="Append-only record of every change and every AI tool call"
        actions={
          <Select value={filter} onValueChange={setFilter}>
            <SelectTrigger className="w-44" aria-label="Filter events">
              <SelectValue />
            </SelectTrigger>
            <SelectContent>
              {FILTERS.map((f) => (
                <SelectItem key={f.value} value={f.value}>
                  {f.label}
                </SelectItem>
              ))}
            </SelectContent>
          </Select>
        }
      />
      <Card className="py-0">
        <Table>
          <TableHeader>
            <TableRow>
              <TableHead className="pl-4">When</TableHead>
              <TableHead>Actor</TableHead>
              <TableHead>Action</TableHead>
              <TableHead className="pr-4">Details</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {events.data?.map((e) => (
              <TableRow key={e.id}>
                <TableCell className="pl-4 whitespace-nowrap text-muted-foreground">
                  {fmtDateTime(e.created_at)}
                </TableCell>
                <TableCell>
                  <Badge variant={e.actor_kind === "ai" ? "secondary" : "outline"} className="uppercase">
                    {e.actor_kind}
                  </Badge>
                </TableCell>
                <TableCell className="font-mono text-xs">
                  {e.action}
                  {e.target_type === "tool" && e.target_id ? ` (${e.target_id})` : ""}
                </TableCell>
                <TableCell className="max-w-md truncate pr-4 text-xs text-muted-foreground" title={describe(e.details)}>
                  {describe(e.details)}
                </TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
      </Card>
    </>
  );
}
