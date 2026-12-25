"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { useForm, useWatch } from "react-hook-form";
import { toast } from "sonner";
import { z } from "zod";

import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
  DialogTrigger,
} from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { api, call, type Product } from "@/lib/api";

function Field({
  id,
  label,
  error,
  children,
}: {
  id: string;
  label: string;
  error?: string;
  children: React.ReactNode;
}) {
  return (
    <div className="space-y-1.5">
      <Label htmlFor={id}>{label}</Label>
      {children}
      {error && <p className="text-xs text-destructive">{error}</p>}
    </div>
  );
}

// Mirrors the API's ProductCreate rules so users get errors before submitting.
const productSchema = z.object({
  sku: z
    .string()
    .min(1, "Required")
    .max(64)
    .regex(/^[A-Za-z0-9._-]+$/, "Letters, digits, dot, dash and underscore only"),
  name: z.string().min(1, "Required").max(200),
  category: z.string().max(100),
  unit: z.string().min(1).max(20),
  unit_cost: z.coerce.number<string>().min(0, "Cannot be negative"),
  reorder_point: z.coerce.number<string>().int("Whole number").min(0),
  initial_quantity: z.coerce.number<string>().int("Whole number").min(0),
});
type ProductForm = z.input<typeof productSchema>;

export function NewProductDialog() {
  const [open, setOpen] = useState(false);
  const qc = useQueryClient();
  const form = useForm<ProductForm, unknown, z.output<typeof productSchema>>({
    resolver: zodResolver(productSchema),
    defaultValues: {
      sku: "",
      name: "",
      category: "General",
      unit: "each",
      unit_cost: "0",
      reorder_point: "0",
      initial_quantity: "0",
    },
  });
  const create = useMutation({
    mutationFn: (body: z.output<typeof productSchema>) =>
      call(api.POST("/inventory/products", { body: { ...body, unit_cost: body.unit_cost.toFixed(2) } })),
    onSuccess: (p) => {
      toast.success(`Added ${p.name}`);
      qc.invalidateQueries({ queryKey: ["inventory"] });
      form.reset();
      setOpen(false);
    },
    onError: (e) => toast.error(e.message),
  });
  const err = form.formState.errors;

  return (
    <Dialog open={open} onOpenChange={setOpen}>
      <DialogTrigger asChild>
        <Button>New product</Button>
      </DialogTrigger>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>New product</DialogTitle>
          <DialogDescription>Adds a product to this workspace&apos;s inventory.</DialogDescription>
        </DialogHeader>
        <form
          id="new-product"
          onSubmit={form.handleSubmit((v) => create.mutate(v))}
          className="grid grid-cols-2 gap-4"
        >
          <Field id="sku" label="SKU" error={err.sku?.message}>
            <Input id="sku" {...form.register("sku")} aria-invalid={!!err.sku} />
          </Field>
          <Field id="category" label="Category" error={err.category?.message}>
            <Input id="category" {...form.register("category")} />
          </Field>
          <div className="col-span-2">
            <Field id="name" label="Name" error={err.name?.message}>
              <Input id="name" {...form.register("name")} aria-invalid={!!err.name} />
            </Field>
          </div>
          <Field id="unit" label="Unit" error={err.unit?.message}>
            <Input id="unit" {...form.register("unit")} />
          </Field>
          <Field id="unit_cost" label="Unit cost (USD)" error={err.unit_cost?.message}>
            <Input id="unit_cost" inputMode="decimal" {...form.register("unit_cost")} />
          </Field>
          <Field id="reorder_point" label="Reorder point" error={err.reorder_point?.message}>
            <Input id="reorder_point" inputMode="numeric" {...form.register("reorder_point")} />
          </Field>
          <Field id="initial_quantity" label="Opening quantity" error={err.initial_quantity?.message}>
            <Input id="initial_quantity" inputMode="numeric" {...form.register("initial_quantity")} />
          </Field>
        </form>
        <DialogFooter>
          <Button type="submit" form="new-product" disabled={create.isPending}>
            {create.isPending ? "Saving…" : "Add product"}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}

const movementSchema = z.object({
  direction: z.enum(["in", "out"]),
  quantity: z.coerce.number<string>().int("Whole number").min(1, "At least 1"),
  reason: z.enum(["receipt", "sale", "adjustment"]),
  note: z.string().max(500),
});
type MovementForm = z.input<typeof movementSchema>;

export function MovementDialog({ product }: { product: Product }) {
  const [open, setOpen] = useState(false);
  const qc = useQueryClient();
  const form = useForm<MovementForm, unknown, z.output<typeof movementSchema>>({
    resolver: zodResolver(movementSchema),
    defaultValues: { direction: "in", quantity: "1", reason: "receipt", note: "" },
  });
  const direction = useWatch({ control: form.control, name: "direction" });
  const reason = useWatch({ control: form.control, name: "reason" });
  const move = useMutation({
    mutationFn: (v: z.output<typeof movementSchema>) =>
      call(
        api.POST("/inventory/products/{product_id}/movements", {
          params: { path: { product_id: product.id } },
          body: {
            quantity_delta: v.direction === "in" ? v.quantity : -v.quantity,
            reason: v.reason,
            note: v.note,
          },
        }),
      ),
    onSuccess: () => {
      toast.success(`Stock updated for ${product.sku}`);
      qc.invalidateQueries({ queryKey: ["inventory"] });
      form.reset();
      setOpen(false);
    },
    onError: (e) => toast.error(e.message),
  });
  const err = form.formState.errors;

  return (
    <Dialog open={open} onOpenChange={setOpen}>
      <DialogTrigger asChild>
        <Button variant="outline" size="sm">
          Adjust
        </Button>
      </DialogTrigger>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>Adjust stock</DialogTitle>
          <DialogDescription>
            {product.name} ({product.sku}) · {product.quantity_on_hand} {product.unit} on hand
          </DialogDescription>
        </DialogHeader>
        <form
          id="movement"
          onSubmit={form.handleSubmit((v) => move.mutate(v))}
          className="grid grid-cols-2 gap-4"
        >
          <Field id="direction" label="Direction">
            <Select
              value={direction}
              onValueChange={(v) => form.setValue("direction", v as "in" | "out")}
            >
              <SelectTrigger id="direction" className="w-full">
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                <SelectItem value="in">Add stock</SelectItem>
                <SelectItem value="out">Remove stock</SelectItem>
              </SelectContent>
            </Select>
          </Field>
          <Field id="quantity" label="Quantity" error={err.quantity?.message}>
            <Input id="quantity" inputMode="numeric" {...form.register("quantity")} />
          </Field>
          <Field id="reason" label="Reason">
            <Select
              value={reason}
              onValueChange={(v) => form.setValue("reason", v as "receipt" | "sale" | "adjustment")}
            >
              <SelectTrigger id="reason" className="w-full">
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                <SelectItem value="receipt">Receipt</SelectItem>
                <SelectItem value="sale">Sale</SelectItem>
                <SelectItem value="adjustment">Adjustment</SelectItem>
              </SelectContent>
            </Select>
          </Field>
          <Field id="note" label="Note" error={err.note?.message}>
            <Input id="note" {...form.register("note")} />
          </Field>
        </form>
        <DialogFooter>
          <Button type="submit" form="movement" disabled={move.isPending}>
            {move.isPending ? "Saving…" : "Save"}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
