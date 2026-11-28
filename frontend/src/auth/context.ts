import { createContext, useContext } from "react";
import type { Me, Role } from "../api/types";

export interface AuthState {
  user: Me | null;
  /** Oturum 401 ile kapandıysa giriş ekranında gösterilecek not */
  expired: boolean;
  login: (token: string) => Promise<Me>;
  logout: () => void;
  hasRole: (...roles: Role[]) => boolean;
}

export const AuthContext = createContext<AuthState | null>(null);

export function useAuth(): AuthState {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useAuth AuthProvider dışında kullanıldı");
  return ctx;
}

export const ROLE_LABELS: Record<Role, string> = {
  intake: "Şikâyet girişi",
  expert: "Uzman",
  admin: "Yönetici",
};
