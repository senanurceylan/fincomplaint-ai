import { QueryClientProvider } from "@tanstack/react-query";
import { useState } from "react";
import { BrowserRouter, Link, Route, Routes } from "react-router-dom";
import type { Me } from "./api/types";
import { AuthProvider } from "./auth/AuthContext";
import { RequireRole } from "./auth/RequireRole";
import { Layout } from "./components/Layout";
import { AnalyzePage } from "./pages/AnalyzePage";
import { DashboardPage } from "./pages/DashboardPage";
import { LoginPage } from "./pages/LoginPage";
import { MonitoringPage } from "./pages/MonitoringPage";
import { ReviewPage } from "./pages/ReviewPage";
import { makeQueryClient } from "./queryClient";

export function AppRoutes() {
  return (
    <Routes>
      <Route path="/giris" element={<LoginPage />} />
      <Route
        element={
          <RequireRole>
            <Layout />
          </RequireRole>
        }
      >
        <Route index element={<DashboardPage />} />
        <Route path="analiz" element={<AnalyzePage />} />
        <Route
          path="inceleme"
          element={
            <RequireRole roles={["expert", "admin"]}>
              <ReviewPage />
            </RequireRole>
          }
        />
        <Route path="model" element={<MonitoringPage />} />
        <Route
          path="*"
          element={
            <div className="text-sm text-slate-600">
              Sayfa bulunamadı. <Link className="text-teal-700 underline" to="/">Dashboard'a dön</Link>
            </div>
          }
        />
      </Route>
    </Routes>
  );
}

export default function App({ initialUser = null }: { initialUser?: Me | null }) {
  const [client] = useState(makeQueryClient);
  return (
    <QueryClientProvider client={client}>
      <AuthProvider initialUser={initialUser}>
        <BrowserRouter>
          <AppRoutes />
        </BrowserRouter>
      </AuthProvider>
    </QueryClientProvider>
  );
}
