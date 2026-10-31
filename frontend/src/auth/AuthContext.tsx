import { useQueryClient } from "@tanstack/react-query";
import { useCallback, useEffect, useMemo, useState, type ReactNode } from "react";
import { api } from "../api/endpoints";
import type { Me, Role } from "../api/types";
import { AuthContext } from "./context";
import { onSessionExpired, setToken } from "./tokenStore";

export function AuthProvider({ children, initialUser = null }: { children: ReactNode; initialUser?: Me | null }) {
  const [user, setUser] = useState<Me | null>(initialUser);
  const [expired, setExpired] = useState(false);
  const qc = useQueryClient();

  useEffect(
    () =>
      onSessionExpired(() => {
        setUser(null);
        setExpired(true);
        qc.clear();
      }),
    [qc],
  );

  const login = useCallback(
    async (token: string) => {
      // Token önce doğrulanır, ancak başarılıysa belleğe alınır.
      const me = await api.me(token);
      qc.clear();
      setToken(token);
      setExpired(false);
      setUser(me);
      return me;
    },
    [qc],
  );

  const logout = useCallback(() => {
    setToken(null);
    setUser(null);
    setExpired(false);
    qc.clear();
  }, [qc]);

  const hasRole = useCallback((...roles: Role[]) => !!user && roles.includes(user.role), [user]);

  const value = useMemo(() => ({ user, expired, login, logout, hasRole }), [user, expired, login, logout, hasRole]);
  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}
