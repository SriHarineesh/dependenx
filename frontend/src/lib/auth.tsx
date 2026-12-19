import { createContext, useCallback, useContext, useEffect, useState, type ReactNode } from "react";
import { api } from "./api";
import type { AuthConfig, AuthUser } from "./types";

interface AuthState {
  config: AuthConfig | null;
  user: AuthUser | null;
  ready: boolean;
  signIn: (credential: string) => Promise<AuthUser>;
  signOut: () => Promise<void>;
}

const Ctx = createContext<AuthState | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [config, setConfig] = useState<AuthConfig | null>(null);
  const [user, setUser] = useState<AuthUser | null>(null);
  const [ready, setReady] = useState(false);

  useEffect(() => {
    let alive = true;
    Promise.all([api.authConfig().catch(() => null), api.me().catch(() => ({ user: null }))]).then(([c, m]) => {
      if (!alive) return;
      setConfig(c);
      setUser(m.user);
      setReady(true);
    });
    return () => {
      alive = false;
    };
  }, []);

  const signIn = useCallback(async (credential: string) => {
    const r = await api.googleLogin(credential);
    setUser(r.user);
    return r.user;
  }, []);
  const signOut = useCallback(async () => {
    await api.logout().catch(() => undefined);
    window.google?.accounts.id.disableAutoSelect();
    setUser(null);
  }, []);

  return <Ctx.Provider value={{ config, user, ready, signIn, signOut }}>{children}</Ctx.Provider>;
}

export function useAuth(): AuthState {
  const v = useContext(Ctx);
  if (!v) throw new Error("useAuth outside AuthProvider");
  return v;
}

/* Google Identity Services (loaded from accounts.google.com only on the sign-in page). */
interface GsiButtonOptions {
  type?: "standard" | "icon";
  theme?: "outline" | "filled_blue" | "filled_black";
  size?: "large" | "medium" | "small";
  text?: "signin_with" | "signup_with" | "continue_with" | "signin";
  shape?: "rectangular" | "pill" | "circle" | "square";
  logo_alignment?: "left" | "center";
  width?: number;
}
declare global {
  interface Window {
    google?: {
      accounts: {
        id: {
          initialize: (o: { client_id: string; callback: (r: { credential: string }) => void; ux_mode?: "popup"; auto_select?: boolean }) => void;
          renderButton: (el: HTMLElement, o: GsiButtonOptions) => void;
          disableAutoSelect: () => void;
        };
      };
    };
  }
}

let gsiPromise: Promise<void> | null = null;
export function loadGoogleScript(): Promise<void> {
  if (window.google?.accounts?.id) return Promise.resolve();
  if (!gsiPromise) {
    gsiPromise = new Promise((resolve, reject) => {
      const s = document.createElement("script");
      s.src = "https://accounts.google.com/gsi/client";
      s.async = true;
      s.onload = () => resolve();
      s.onerror = () => {
        gsiPromise = null;
        reject(new Error("Could not load Google sign-in. Check your connection and try again."));
      };
      document.head.appendChild(s);
    });
  }
  return gsiPromise;
}
