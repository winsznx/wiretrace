"use client";

import { createContext, useContext, useEffect, useState, type ReactNode } from "react";
import { ApiError, apiGet, apiSend, setCsrf } from "@/lib/api";
import type { SessionInfo } from "@/lib/types";

type Ctx = { session: SessionInfo | null; error: ApiError | null };
const SessionContext = createContext<Ctx>({ session: null, error: null });

async function startSession(): Promise<SessionInfo> {
  try {
    return (await apiGet<SessionInfo>("/session")).data;
  } catch (e) {
    if (!(e instanceof ApiError) || e.status !== 401) throw e;
  }
  const version = await fetch("/api/v1/version", { cache: "no-store" }).then((r) => r.json() as Promise<{ mode: string }>);
  const path = version.mode === "hosted" ? "/sessions/guest" : "/sessions/local";
  return (await apiSend<SessionInfo>("POST", path)).data;
}

export function SessionProvider({ children }: { children: ReactNode }) {
  const [state, setState] = useState<Ctx>({ session: null, error: null });
  useEffect(() => {
    let alive = true;
    startSession()
      .then((s) => {
        setCsrf(s.csrf_token);
        if (alive) setState({ session: s, error: null });
      })
      .catch((e: unknown) => alive && setState({ session: null, error: e instanceof ApiError ? e : null }));
    return () => {
      alive = false;
    };
  }, []);
  return <SessionContext.Provider value={state}>{children}</SessionContext.Provider>;
}

export function useSession() {
  return useContext(SessionContext);
}
