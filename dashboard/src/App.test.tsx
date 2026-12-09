import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { readFileSync } from "node:fs";
import { join } from "node:path";
import { afterEach, describe, expect, it, vi } from "vitest";
import { App } from "./App";

const DATA = join(__dirname, "..", "public", "data");
const files: Record<string, unknown> = {
  "./data/results.json": JSON.parse(readFileSync(join(DATA, "results.json"), "utf8")),
  "./data/examples.json": JSON.parse(readFileSync(join(DATA, "examples.json"), "utf8")),
  "./data/graph.json": JSON.parse(readFileSync(join(DATA, "graph.json"), "utf8")),
};

function serve(overrides: Record<string, { status: number; body?: unknown }> = {}) {
  vi.stubGlobal("fetch", vi.fn(async (url: string) => {
    const o = overrides[url];
    const status = o?.status ?? 200;
    const body = o?.body ?? files[url];
    return { ok: status < 400, status, json: async () => body } as Response;
  }));
}

afterEach(() => vi.unstubAllGlobals());

describe("dashboard", () => {
  it("shows a skeleton, then the design matrix with every design", async () => {
    serve();
    render(<App />);
    expect(screen.getByRole("status", { name: "Loading results" })).toBeTruthy();
    await screen.findByText("Five ways to answer the same questions");
    for (const d of ["Model alone", "Retrieve documents", "LLM-built graph", "Verified graph", "Verified graph + checker"]) {
      expect(screen.getByRole("rowheader", { name: d })).toBeTruthy();
    }
  });

  it("switches the matrix between explanations and previews", async () => {
    serve();
    render(<App />);
    await screen.findByText("Five ways to answer the same questions");
    const prev = screen.getByRole("radio", { name: "Who is exposed" });
    fireEvent.click(prev);
    expect(prev.getAttribute("aria-checked")).toBe("true");
  });

  it("shows an error with a working retry", async () => {
    serve({ "./data/results.json": { status: 500 } });
    render(<App />);
    await screen.findByRole("alert");
    serve();
    fireEvent.click(screen.getByRole("button", { name: "Try again" }));
    await screen.findByText("Five ways to answer the same questions");
  });

  it("explains an empty results file instead of rendering nothing", async () => {
    serve({ "./data/results.json": { status: 200, body: { designs: {} } } });
    render(<App />);
    await screen.findByText("No results yet");
  });

  it("inspector shows every design's text for the chosen move", async () => {
    serve();
    render(<App />);
    fireEvent.click(screen.getByRole("button", { name: "One move" }));
    await screen.findByText("One move, every design");
    expect(screen.getAllByRole("article").length).toBe(5);
  });

  it("graph view lists suppliers and opens their source sentences", async () => {
    serve();
    render(<App />);
    fireEvent.click(screen.getByRole("button", { name: "Graph" }));
    await screen.findByText("Verified supply links, with their sources");
    const links = screen.getAllByRole("button", { expanded: false });
    fireEvent.click(links[0]!);
    await waitFor(() => expect(document.querySelector(".sources")).toBeTruthy());
  });

  it("loop view shows the gate's decisions", async () => {
    serve();
    render(<App />);
    fireEvent.click(screen.getByRole("button", { name: "Loop & gate" }));
    await screen.findByText("What the loop learned, and what the gate let through");
    expect(screen.getAllByText("block").length).toBeGreaterThan(0);
    expect(screen.getAllByText("ship").length).toBeGreaterThan(0);
  });
});
