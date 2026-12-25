"use client";

import { useQueryClient } from "@tanstack/react-query";
import {
  Bot,
  CheckCheck,
  FileUp,
  LayoutDashboard,
  LogOut,
  Package,
  ScrollText,
} from "lucide-react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect } from "react";

import { Button } from "@/components/ui/button";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuLabel,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import { Skeleton } from "@/components/ui/skeleton";
import { useSession } from "@/hooks/use-session";
import { ApiError, api, can } from "@/lib/api";
import { cn } from "@/lib/utils";

const NAV = [
  { href: "/dashboard", label: "Dashboard", icon: LayoutDashboard, permission: "inventory:read" },
  { href: "/inventory", label: "Inventory", icon: Package, permission: "inventory:read" },
  { href: "/imports", label: "Imports", icon: FileUp, permission: "imports:run" },
  { href: "/assistant", label: "Assistant", icon: Bot, permission: "ai:use" },
  { href: "/approvals", label: "Approvals", icon: CheckCheck, permission: "proposals:read" },
  { href: "/audit", label: "Audit log", icon: ScrollText, permission: "audit:read" },
];

export default function AppLayout({ children }: { children: React.ReactNode }) {
  const { data: me, error, isPending } = useSession();
  const router = useRouter();
  const pathname = usePathname();
  const qc = useQueryClient();

  useEffect(() => {
    if (error instanceof ApiError && error.status === 401) router.replace("/login");
  }, [error, router]);

  async function signOut() {
    await api.POST("/auth/logout");
    qc.clear();
    router.replace("/login");
  }

  if (isPending || !me) {
    return (
      <div className="flex min-h-screen">
        <div className="w-60 border-r p-4">
          <Skeleton className="h-8 w-32" />
        </div>
        <div className="flex-1 p-8">
          <Skeleton className="h-8 w-64" />
        </div>
      </div>
    );
  }

  return (
    <div className="flex min-h-screen">
      <aside className="sticky top-0 flex h-screen w-60 shrink-0 flex-col border-r bg-sidebar">
        <div className="flex items-center gap-2 px-4 py-4">
          <div className="flex size-8 items-center justify-center rounded-lg bg-primary text-sm font-semibold text-primary-foreground">
            OP
          </div>
          <div className="min-w-0">
            <div className="text-sm font-semibold">OpsPilot</div>
            <div className="truncate text-xs text-muted-foreground">{me.tenant_name}</div>
          </div>
        </div>
        <nav className="flex-1 space-y-0.5 px-2">
          {NAV.filter((n) => can(me, n.permission)).map(({ href, label, icon: Icon }) => (
            <Link
              key={href}
              href={href}
              className={cn(
                "flex items-center gap-2.5 rounded-md px-2.5 py-2 text-sm text-muted-foreground transition-colors hover:bg-muted hover:text-foreground",
                pathname.startsWith(href) && "bg-muted font-medium text-foreground",
              )}
            >
              <Icon className="size-4" />
              {label}
            </Link>
          ))}
        </nav>
        <div className="border-t p-2">
          <DropdownMenu>
            <DropdownMenuTrigger asChild>
              <Button variant="ghost" className="h-auto w-full justify-start px-2 py-2">
                <div className="flex size-7 items-center justify-center rounded-full bg-muted text-xs font-medium">
                  {me.display_name.slice(0, 1)}
                </div>
                <div className="min-w-0 text-left">
                  <div className="truncate text-sm">{me.display_name}</div>
                  <div className="text-xs capitalize text-muted-foreground">{me.role}</div>
                </div>
              </Button>
            </DropdownMenuTrigger>
            <DropdownMenuContent align="start" className="w-56">
              <DropdownMenuLabel className="font-normal">
                <div className="text-sm">{me.display_name}</div>
                <div className="text-xs text-muted-foreground">{me.email}</div>
              </DropdownMenuLabel>
              <DropdownMenuSeparator />
              <DropdownMenuItem onClick={signOut}>
                <LogOut className="size-4" /> Sign out
              </DropdownMenuItem>
            </DropdownMenuContent>
          </DropdownMenu>
        </div>
      </aside>
      <main className="min-w-0 flex-1">
        <div className="mx-auto max-w-6xl px-8 py-8">{children}</div>
      </main>
    </div>
  );
}
