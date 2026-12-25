"use client";

import { useQuery } from "@tanstack/react-query";

import { api, call, setCsrfToken, type Me } from "@/lib/api";

export function useSession() {
  return useQuery<Me>({
    queryKey: ["me"],
    queryFn: async () => {
      const me = await call(api.GET("/auth/me"));
      setCsrfToken(me.csrf_token);
      return me;
    },
    staleTime: 60_000,
    retry: false,
  });
}
