import type { ReactNode } from "react";
import { Navigate, useLocation } from "react-router-dom";
import type { Role } from "../api/types";
import { useAuth } from "./context";
import { ForbiddenNotice } from "../components/Feedback";

/**
 * Arayüz tarafı koruma: yalnızca görünümü seçer. Asıl yetki kararı backend'dedir; her uç nokta rolü yeniden denetler
 * ve 403 döndürür. Bu bileşen yanlış rolün o ekranı hiç açmamasını ve gereksiz istek atmamasını sağlar.
 */
export function RequireRole({ roles, children }: { roles?: Role[]; children: ReactNode }) {
  const { user } = useAuth();
  const location = useLocation();
  if (!user) return <Navigate to="/giris" replace state={{ from: location.pathname }} />;
  if (roles && !roles.includes(user.role)) return <ForbiddenNotice roles={roles} />;
  return <>{children}</>;
}
