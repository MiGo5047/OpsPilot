"use client";

import { useQuery } from "@tanstack/react-query";
import { Search } from "lucide-react";
import { useSearchParams } from "next/navigation";
import { Suspense, useDeferredValue, useState } from "react";

import { PageHeader } from "@/components/page-header";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Skeleton } from "@/components/ui/skeleton";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { useSession } from "@/hooks/use-session";
import { api, call, can } from "@/lib/api";
import { fmtMoney } from "@/lib/format";

import { MovementDialog, NewProductDialog } from "./product-dialogs";

function InventoryView() {
  const { data: me } = useSession();
  const params = useSearchParams();
  const [search, setSearch] = useState("");
  const [lowOnly, setLowOnly] = useState(params.get("low") === "1");
  const q = useDeferredValue(search);
  const products = useQuery({
    queryKey: ["inventory", "products", { q, lowOnly }],
    queryFn: () =>
      call(
        api.GET("/inventory/products", {
          params: { query: { search: q || undefined, low_only: lowOnly } },
        }),
      ),
    placeholderData: (prev) => prev,
  });
  const canWrite = can(me, "inventory:write");

  return (
    <>
      <PageHeader
        title="Inventory"
        description="Products, stock on hand and reorder points"
        actions={canWrite && <NewProductDialog />}
      />
      <div className="mb-4 flex flex-wrap items-center gap-2">
        <div className="relative w-72">
          <Search className="absolute top-2 left-2.5 size-4 text-muted-foreground" aria-hidden />
          <Input
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Search name or SKU"
            className="pl-8"
            aria-label="Search products"
          />
        </div>
        <Button
          variant={lowOnly ? "secondary" : "outline"}
          onClick={() => setLowOnly((v) => !v)}
          aria-pressed={lowOnly}
        >
          Low stock only
        </Button>
      </div>
      <Card className="py-0">
        <Table>
          <TableHeader>
            <TableRow>
              <TableHead className="pl-4">Product</TableHead>
              <TableHead>Category</TableHead>
              <TableHead className="text-right">Unit cost</TableHead>
              <TableHead className="text-right">On hand</TableHead>
              <TableHead className="text-right">Reorder at</TableHead>
              <TableHead>Status</TableHead>
              {canWrite && <TableHead className="pr-4" />}
            </TableRow>
          </TableHeader>
          <TableBody>
            {products.isPending &&
              Array.from({ length: 6 }).map((_, i) => (
                <TableRow key={i}>
                  <TableCell colSpan={7}>
                    <Skeleton className="h-5" />
                  </TableCell>
                </TableRow>
              ))}
            {products.data?.map((p) => (
              <TableRow key={p.id}>
                <TableCell className="pl-4">
                  <div className="font-medium">{p.name}</div>
                  <div className="text-xs text-muted-foreground">{p.sku}</div>
                </TableCell>
                <TableCell>{p.category}</TableCell>
                <TableCell className="text-right tabular-nums">{fmtMoney(p.unit_cost)}</TableCell>
                <TableCell className="text-right tabular-nums">
                  {p.quantity_on_hand} <span className="text-muted-foreground">{p.unit}</span>
                </TableCell>
                <TableCell className="text-right tabular-nums">{p.reorder_point}</TableCell>
                <TableCell>
                  {p.is_low ? (
                    <Badge variant="outline" className="border-amber-500/50 text-amber-700 dark:text-amber-400">
                      Reorder
                    </Badge>
                  ) : (
                    <Badge variant="outline" className="text-muted-foreground">
                      OK
                    </Badge>
                  )}
                </TableCell>
                {canWrite && (
                  <TableCell className="pr-4 text-right">
                    <MovementDialog product={p} />
                  </TableCell>
                )}
              </TableRow>
            ))}
            {products.data?.length === 0 && (
              <TableRow>
                <TableCell colSpan={7} className="py-10 text-center text-muted-foreground">
                  No products match.
                </TableCell>
              </TableRow>
            )}
          </TableBody>
        </Table>
      </Card>
    </>
  );
}

export default function InventoryPage() {
  return (
    <Suspense>
      <InventoryView />
    </Suspense>
  );
}
