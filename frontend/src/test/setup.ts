import "@testing-library/jest-dom/vitest";
import { cleanup } from "@testing-library/react";
import { afterAll, afterEach, beforeAll } from "vitest";
import { setToken } from "../auth/tokenStore";
import { server } from "./server";

// Recharts ResponsiveContainer jsdom'da ResizeObserver ister
class RO {
  observe() {}
  unobserve() {}
  disconnect() {}
}
globalThis.ResizeObserver ??= RO as unknown as typeof ResizeObserver;

beforeAll(() => server.listen({ onUnhandledRequest: "error" }));
afterEach(() => {
  cleanup();
  server.resetHandlers();
  setToken(null);
  localStorage.clear();
  sessionStorage.clear();
});
afterAll(() => server.close());
