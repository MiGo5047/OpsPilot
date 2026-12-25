"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useRouter } from "next/navigation";
import { toast } from "sonner";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import { api, call } from "@/lib/api";

export default function LoginPage() {
  const router = useRouter();
  const qc = useQueryClient();
  const config = useQuery({
    queryKey: ["auth-config"],
    queryFn: () => call(api.GET("/auth/config")),
  });
  const devLogin = useMutation({
    mutationFn: (email: string) => call(api.POST("/auth/dev-login", { body: { email } })),
    onSuccess: async () => {
      await qc.invalidateQueries({ queryKey: ["me"] });
      router.push("/dashboard");
    },
    onError: (e) => toast.error(e.message),
  });

  return (
    <main className="flex min-h-screen items-center justify-center bg-muted/40 p-6">
      <Card className="w-full max-w-md">
        <CardHeader>
          <div className="mb-2 flex items-center gap-2">
            <div className="flex size-8 items-center justify-center rounded-lg bg-primary text-sm font-semibold text-primary-foreground">
              OP
            </div>
            <span className="text-lg font-semibold">OpsPilot</span>
          </div>
          <CardTitle>Sign in</CardTitle>
          <CardDescription>Use your organisation&apos;s single sign-on.</CardDescription>
        </CardHeader>
        <CardContent className="space-y-6">
          {config.isPending ? (
            <Skeleton className="h-9 w-full" />
          ) : (
            <>
              {config.data?.oidc_enabled && (
                <Button asChild className="w-full">
                  <a href="/api/auth/login">Continue with SSO</a>
                </Button>
              )}
              {config.data?.dev_login_enabled && (
                <div className="space-y-2">
                  <p className="text-xs font-medium uppercase tracking-wide text-muted-foreground">
                    Local development: sign in as
                  </p>
                  <ul className="divide-y rounded-lg border">
                    {config.data.dev_users.map((u) => (
                      <li key={u.email}>
                        <button
                          type="button"
                          disabled={devLogin.isPending}
                          onClick={() => devLogin.mutate(u.email)}
                          className="flex w-full items-center justify-between gap-3 px-3 py-2.5 text-left text-sm hover:bg-muted disabled:opacity-50"
                        >
                          <span>
                            <span className="block font-medium">{u.name}</span>
                            <span className="block text-xs text-muted-foreground">
                              {u.tenant} · {u.email}
                            </span>
                          </span>
                          <Badge variant="secondary" className="capitalize">
                            {u.role}
                          </Badge>
                        </button>
                      </li>
                    ))}
                  </ul>
                </div>
              )}
              {!config.data?.oidc_enabled && !config.data?.dev_login_enabled && (
                <p className="text-sm text-muted-foreground">
                  Sign-in is not configured. Ask your administrator.
                </p>
              )}
            </>
          )}
        </CardContent>
      </Card>
    </main>
  );
}
