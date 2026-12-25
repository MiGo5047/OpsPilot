"use client";

import { useState } from "react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  LabelList,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";

import { Button } from "@/components/ui/button";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { fmtMoney, fmtMoneyCompact } from "@/lib/format";

type Row = { category: string; stock_value: string; product_count: number };

/**
 * Stock value by category. One measure across items -> horizontal bars, one hue,
 * sorted by value, no legend (single series), hover tooltip, and a table view.
 */
export function CategoryValueChart({ data }: { data: Row[] }) {
  const [asTable, setAsTable] = useState(false);
  const rows = data
    .map((d) => ({ ...d, value: Number(d.stock_value) }))
    .sort((a, b) => b.value - a.value);
  const height = Math.max(160, rows.length * 36 + 32);

  return (
    <div>
      <div className="mb-2 flex justify-end">
        <Button variant="ghost" size="xs" onClick={() => setAsTable((v) => !v)}>
          {asTable ? "Show chart" : "Show table"}
        </Button>
      </div>
      {asTable ? (
        <Table>
          <TableHeader>
            <TableRow>
              <TableHead>Category</TableHead>
              <TableHead className="text-right">Products</TableHead>
              <TableHead className="text-right">Stock value (USD)</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {rows.map((r) => (
              <TableRow key={r.category}>
                <TableCell>{r.category}</TableCell>
                <TableCell className="text-right tabular-nums">{r.product_count}</TableCell>
                <TableCell className="text-right tabular-nums">{fmtMoney(r.value)}</TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
      ) : (
        <div style={{ height }} role="img" aria-label="Stock value by category, in US dollars">
          <ResponsiveContainer width="100%" height="100%">
            <BarChart data={rows} layout="vertical" margin={{ top: 0, right: 56, bottom: 0, left: 8 }}>
              <CartesianGrid horizontal={false} stroke="var(--border)" strokeDasharray="0" />
              <XAxis
                type="number"
                tickFormatter={fmtMoneyCompact}
                tick={{ fill: "var(--muted-foreground)", fontSize: 12 }}
                axisLine={false}
                tickLine={false}
              />
              <YAxis
                type="category"
                dataKey="category"
                width={96}
                tick={{ fill: "var(--foreground)", fontSize: 12 }}
                axisLine={false}
                tickLine={false}
              />
              <Tooltip
                cursor={{ fill: "var(--muted)", opacity: 0.6 }}
                content={({ active, payload }) => {
                  if (!active || !payload?.length) return null;
                  const r = payload[0].payload as (typeof rows)[number];
                  return (
                    <div className="rounded-md border bg-popover px-3 py-2 text-xs text-popover-foreground shadow-sm">
                      <div className="font-medium">{r.category}</div>
                      <div className="tabular-nums">{fmtMoney(r.value)}</div>
                      <div className="text-muted-foreground">{r.product_count} products</div>
                    </div>
                  );
                }}
              />
              <Bar
                dataKey="value"
                fill="var(--series-1)"
                radius={[0, 4, 4, 0]}
                barSize={18}
              >
                {/* Selective direct labels: one value at each bar end, in a text token. */}
                <LabelList
                  dataKey="value"
                  position="right"
                  offset={8}
                  formatter={(v) => fmtMoneyCompact(Number(v))}
                  style={{ fill: "var(--muted-foreground)", fontSize: 12 }}
                />
              </Bar>
            </BarChart>
          </ResponsiveContainer>
        </div>
      )}
    </div>
  );
}
