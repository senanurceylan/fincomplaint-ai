import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { AppRoutes } from "../App";
import type { Me, Role } from "../api/types";
import { AuthProvider } from "../auth/AuthContext";
import { setToken } from "../auth/tokenStore";
import { TOKENS, USERS } from "./fixtures";

export function renderApp(path = "/", role: Role | null = null) {
  let user: Me | null = null;
  if (role) {
    setToken(TOKENS[role]);
    user = USERS[TOKENS[role]];
  }
  const client = new QueryClient({ defaultOptions: { queries: { retry: false }, mutations: { retry: false } } });
  return render(
    <QueryClientProvider client={client}>
      <AuthProvider initialUser={user}>
        <MemoryRouter initialEntries={[path]}>
          <AppRoutes />
        </MemoryRouter>
      </AuthProvider>
    </QueryClientProvider>,
  );
}
