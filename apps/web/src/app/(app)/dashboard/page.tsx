"use client";

import { useQuery } from "@tanstack/react-query";
import { AlertTriangle } from "lucide-react";
import Link from "next/link";

import { CategoryValueChart } from "@/components/charts/category-value-chart";
import { PageHeader } from "@/components/page-header";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import { useSession } from "@/hooks/use-session";
import { api, call } from "@/lib/api";
import { fmtMoney, fmtNum } from "@/lib/format";

function Stat({ label, value, hint }: { label: string; value: string; hint?: React.ReactNode }) {
  return (
    <Card className="gap-1 py-4">
      <CardContent className="px-4">
        <div className="text-xs font-medium text-muted-foreground">{label}</div>
        <div className="mt-1 text-2xl font-semibold tabular-nums tracking-tight">{value}</div>
        {hint && <div className="mt-1 text-xs text-muted-foreground">{hint}</div>}
      </CardContent>
    </Card>
  );
}

export default function DashboardPage() {
  const { data: me } = useSession();
  const summary = useQuery({
    queryKey: ["inventory", "summary"],
    queryFn: () => call(api.GET("/inventory/summary")),
  });
  const low = useQuery({
    queryKey: ["inventory", "products", { low: true }],
    queryFn: () => call(api.GET("/inventory/products", { params: { query: { low_only: true } } })),
  });
  const pending = useQuery({
    queryKey: ["proposals", "pending"],
    queryFn: () =>
      call(api.GET("/proposals", { params: { query: { status_filter: "pending" } } })),
  });

  const s = summary.data;
  return (
    <>
      <PageHeader
        title={`Good to see you, ${me?.display_name.split(" ")[0] ?? ""}`}
        description={`${me?.tenant_name} at a glance`}
      />
      <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
        {s ? (
          <>
            <Stat label="Stock value" value={fmtMoney(s.stock_value)} hint="at unit cost" />
            <Stat label="Products" value={fmtNum(s.product_count)} />
            <Stat label="Units on hand" value={fmtNum(s.total_units)} />
            <Stat
              label="Need reordering"
              value={fmtNum(s.low_stock_count)}
              hint={
                <Link href="/inventory?low=1" className="underline-offset-2 hover:underline">
                  View list
                </Link>
              }
            />
          </>
        ) : (
          Array.from({ length: 4 }).map((_, i) => <Skeleton key={i} className="h-24" />)
        )}
      </div>

      <div className="mt-6 grid gap-6 lg:grid-cols-5">
        <Card className="self-start lg:col-span-3">
          <CardHeader>
            <CardTitle>Stock value by category</CardTitle>
            <CardDescription>US dollars, at unit cost</CardDescription>
          </CardHeader>
          <CardContent>
            {s ? <CategoryValueChart data={s.by_category} /> : <Skeleton className="h-48" />}
          </CardContent>
        </Card>

        <div className="space-y-6 lg:col-span-2">
          <Card>
            <CardHeader>
              <CardTitle className="flex items-center gap-2">
                <AlertTriangle className="size-4 text-amber-600" aria-hidden /> Low stock
              </CardTitle>
              <CardDescription>At or below reorder point</CardDescription>
            </CardHeader>
            <CardContent>
              {low.data?.length === 0 && (
                <p className="text-sm text-muted-foreground">Everything is above its reorder point.</p>
              )}
              <ul className="divide-y">
                {low.data?.slice(0, 6).map((p) => (
                  <li key={p.id} className="flex items-center justify-between py-2 text-sm">
                    <span className="min-w-0">
                      <span className="block truncate font-medium">{p.name}</span>
                      <span className="text-xs text-muted-foreground">{p.sku}</span>
                    </span>
                    <span className="shrink-0 text-right tabular-nums">
                      {p.quantity_on_hand}
                      <span className="text-muted-foreground"> / {p.reorder_point}</span>
                    </span>
                  </li>
                ))}
              </ul>
            </CardContent>
          </Card>

          <Card>
            <CardHeader>
              <CardTitle>Waiting for approval</CardTitle>
              <CardDescription>Changes the assistant proposed</CardDescription>
            </CardHeader>
            <CardContent>
              <div className="flex items-center justify-between">
                <span className="text-3xl font-semibold tabular-nums">
                  {pending.data?.length ?? "–"}
                </span>
                <Link href="/approvals">
                  <Badge variant="outline">Review</Badge>
                </Link>
              </div>
            </CardContent>
          </Card>
        </div>
      </div>
    </>
  );
}
