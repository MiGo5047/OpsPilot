"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { FileUp } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { toast } from "sonner";

import { PageHeader } from "@/components/page-header";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { api, call, uploadImport, type ImportJob } from "@/lib/api";
import { fmtDateTime, fmtMoney } from "@/lib/format";

const STATUS_STYLE: Record<ImportJob["status"], string> = {
  queued: "text-muted-foreground",
  processing: "border-blue-500/50 text-blue-700 dark:text-blue-400",
  completed: "border-emerald-500/50 text-emerald-700 dark:text-emerald-400",
  failed: "border-red-500/50 text-red-700 dark:text-red-400",
};

const SAMPLE = `sku,name,category,unit,unit_cost,reorder_point,quantity
NW-2001,Spirit level 600mm,Tools,each,14.20,4,10
NW-2002,Masking tape 25mm,Supplies,roll,1.95,24,60
NW-1003,Safety goggles,Safety,each,3.20,25,150
`;

export default function ImportsPage() {
  const qc = useQueryClient();
  const input = useRef<HTMLInputElement>(null);
  const [selected, setSelected] = useState<string | null>(null);

  const jobs = useQuery({
    queryKey: ["imports"],
    queryFn: () => call(api.GET("/imports")),
    // Poll only while a job is still running.
    refetchInterval: (q) =>
      q.state.data?.some((j) => j.status === "queued" || j.status === "processing") ? 1500 : false,
  });
  const upload = useMutation({
    mutationFn: uploadImport,
    onSuccess: (job) => {
      toast.success(`Uploaded ${job.filename}; processing in the background`);
      setSelected(job.id);
      qc.invalidateQueries({ queryKey: ["imports"] });
    },
    onError: (e) => toast.error(e.message),
  });

  const job = jobs.data?.find((j) => j.id === selected) ?? jobs.data?.[0];
  const finishedKey = job?.status === "completed" ? job.id : null;
  useEffect(() => {
    // A finished import changed stock: refresh inventory views.
    if (finishedKey) qc.invalidateQueries({ queryKey: ["inventory"] });
  }, [finishedKey, qc]);

  const sampleHref = `data:text/csv;charset=utf-8,${encodeURIComponent(SAMPLE)}`;

  return (
    <>
      <PageHeader
        title="Imports"
        description="Bulk-update products and stock from a CSV file"
        actions={
          <>
            <Button variant="ghost" asChild>
              <a href={sampleHref} download="opspilot-sample.csv">
                Sample CSV
              </a>
            </Button>
            <input
              ref={input}
              type="file"
              accept=".csv,text/csv"
              className="hidden"
              onChange={(e) => {
                const f = e.target.files?.[0];
                if (f) upload.mutate(f);
                e.target.value = "";
              }}
            />
            <Button onClick={() => input.current?.click()} disabled={upload.isPending}>
              <FileUp className="size-4" />
              {upload.isPending ? "Uploading…" : "Upload CSV"}
            </Button>
          </>
        }
      />

      <Card className="mb-6 bg-muted/30">
        <CardContent className="text-sm text-muted-foreground">
          Columns: <code>sku</code> and <code>name</code> are required; <code>category</code>,{" "}
          <code>unit</code>, <code>unit_cost</code>, <code>reorder_point</code> and{" "}
          <code>quantity</code> are optional. New SKUs are created. For existing SKUs, details are
          updated and <code>quantity</code> is treated as a stocktake. Invalid rows are skipped
          and listed. Maximum 10,000 rows or 10 MB.
        </CardContent>
      </Card>

      <div className="grid gap-6 lg:grid-cols-5">
        <Card className="py-0 lg:col-span-2">
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead className="pl-4">File</TableHead>
                <TableHead className="pr-4">Status</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {jobs.data?.map((j) => (
                <TableRow
                  key={j.id}
                  onClick={() => setSelected(j.id)}
                  className="cursor-pointer"
                  data-state={j.id === job?.id ? "selected" : undefined}
                >
                  <TableCell className="pl-4">
                    <div className="max-w-48 truncate font-medium">{j.filename}</div>
                    <div className="text-xs text-muted-foreground">{fmtDateTime(j.created_at)}</div>
                  </TableCell>
                  <TableCell className="pr-4">
                    <Badge variant="outline" className={`capitalize ${STATUS_STYLE[j.status]}`}>
                      {j.status}
                    </Badge>
                  </TableCell>
                </TableRow>
              ))}
              {jobs.data?.length === 0 && (
                <TableRow>
                  <TableCell colSpan={2} className="py-10 text-center text-muted-foreground">
                    No imports yet.
                  </TableCell>
                </TableRow>
              )}
            </TableBody>
          </Table>
        </Card>

        <div className="lg:col-span-3">
          {job && (
            <Card>
              <CardHeader>
                <CardTitle className="truncate">{job.filename}</CardTitle>
                <CardDescription className="capitalize">{job.status}</CardDescription>
              </CardHeader>
              <CardContent className="space-y-6">
                {job.status === "completed" && (
                  <dl className="grid grid-cols-4 gap-4 text-center">
                    {[
                      ["Rows", job.rows_total],
                      ["Created", job.rows_created],
                      ["Updated", job.rows_updated],
                      ["Skipped", job.rows_rejected],
                    ].map(([k, v]) => (
                      <div key={k} className="rounded-lg border p-3">
                        <dt className="text-xs text-muted-foreground">{k}</dt>
                        <dd className="text-xl font-semibold tabular-nums">{v}</dd>
                      </div>
                    ))}
                  </dl>
                )}
                {job.status === "completed" && Array.isArray(job.profile.by_category) && (
                  <div>
                    <h3 className="mb-2 text-sm font-medium">Imported rows by category</h3>
                    <Table>
                      <TableHeader>
                        <TableRow>
                          <TableHead>Category</TableHead>
                          <TableHead className="text-right">Products</TableHead>
                          <TableHead className="text-right">Units</TableHead>
                          <TableHead className="text-right">Value (USD)</TableHead>
                        </TableRow>
                      </TableHeader>
                      <TableBody>
                        {(
                          job.profile.by_category as {
                            category: string;
                            products: number;
                            units: number;
                            value: number;
                          }[]
                        ).map((c) => (
                          <TableRow key={c.category}>
                            <TableCell>{c.category}</TableCell>
                            <TableCell className="text-right tabular-nums">{c.products}</TableCell>
                            <TableCell className="text-right tabular-nums">{c.units}</TableCell>
                            <TableCell className="text-right tabular-nums">{fmtMoney(c.value)}</TableCell>
                          </TableRow>
                        ))}
                      </TableBody>
                    </Table>
                  </div>
                )}
                {job.errors.length > 0 && (
                  <div>
                    <h3 className="mb-2 text-sm font-medium">
                      {job.status === "failed" ? "Error" : "Skipped rows"}
                    </h3>
                    <ul className="max-h-72 divide-y overflow-auto rounded-lg border text-sm">
                      {job.errors.map((e, i) => (
                        <li key={i} className="flex gap-3 px-3 py-2">
                          {e.line != null && (
                            <span className="w-16 shrink-0 text-muted-foreground">Line {String(e.line)}</span>
                          )}
                          <span className="min-w-0">
                            {e.sku ? <span className="font-medium">{String(e.sku)}: </span> : null}
                            {(e.problems as string[]).join("; ")}
                          </span>
                        </li>
                      ))}
                    </ul>
                  </div>
                )}
                {(job.status === "queued" || job.status === "processing") && (
                  <p className="text-sm text-muted-foreground">
                    The worker is validating the file. This page updates by itself.
                  </p>
                )}
              </CardContent>
            </Card>
          )}
        </div>
      </div>
    </>
  );
}
